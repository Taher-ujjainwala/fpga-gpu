`timescale 1ns / 1ps

module fpga_top (
    input  wire        sys_clk,       // 50 MHz Onboard PL Oscillator
    input  wire        btn_rst,       // Reset button, active-high (pressed = 1)
    input  wire        btn_dump,      // Pushbutton to trigger UART Frame Dump
    input  wire        uart_rx,       // Serial RX from USB-UART
    output wire        uart_tx,       // Serial TX to laptop (Frame dumper)

    output wire [3:0]  vga_r,
    output wire [3:0]  vga_g,
    output wire [3:0]  vga_b,
    output wire        vga_hsync,
    output wire        vga_vsync,

    output wire [3:0]  led
);

    // -------------------------------------------------------------------------
    // 1. Clocks and resets (one synchronized reset per clock domain)
    // -------------------------------------------------------------------------
    wire clk_gpu;   // 50.0 MHz
    wire clk_pixel; // 25.0 MHz
    wire clk_locked;

    wire rst_btn_n = ~btn_rst;      // board buttons read 1 when pressed

    clk_wiz_0 u_clocks (
        .clk_in1   (sys_clk),
        .clk_gpu   (clk_gpu),
        .clk_pixel (clk_pixel),
        .resetn    (rst_btn_n),
        .locked    (clk_locked)
    );

    wire arst_n = rst_btn_n & clk_locked;
    wire rst_gpu_n, rst_pix_n;

    reset_sync u_rst_gpu (.clk(clk_gpu),   .arst_n(arst_n), .rst_n(rst_gpu_n));
    reset_sync u_rst_pix (.clk(clk_pixel), .arst_n(arst_n), .rst_n(rst_pix_n));

    // Debounced dump button
    wire dump_clean;
    debounce #(.CLK_FREQ(50_000_000), .STABLE_MS(20)) u_db_dump (
        .clk   (clk_gpu),
        .rst_n (rst_gpu_n),
        .noisy (btn_dump),
        .clean (dump_clean)
    );

    // -------------------------------------------------------------------------
    // 2. UART command receiver
    // -------------------------------------------------------------------------
    wire        cmd_start;
    wire [7:0]  cmd_op;
    wire [8:0]  cmd_x0;
    wire [7:0]  cmd_y0;
    wire [8:0]  cmd_x1_w;
    wire [7:0]  cmd_y1_h;
    wire [7:0]  cmd_color;

    uart_cmd_receiver #(
        .CLK_FREQ  (50_000_000),
        .BAUD_RATE (115_200)
    ) u_uart_rx (
        .clk_gpu   (clk_gpu),
        .rst_n     (rst_gpu_n),
        .uart_rx   (uart_rx),
        .cmd_start (cmd_start),
        .cmd_op    (cmd_op),
        .cmd_x0    (cmd_x0),
        .cmd_y0    (cmd_y0),
        .cmd_x1_w  (cmd_x1_w),
        .cmd_y1_h  (cmd_y1_h),
        .cmd_color (cmd_color)
    );

    // -------------------------------------------------------------------------
    // 3. Command FIFO / decoder / bus arbiter
    // -------------------------------------------------------------------------
    wire [8:0] eng_x0;
    wire [7:0] eng_y0;
    wire [8:0] eng_x1_w;
    wire [7:0] eng_y1_h;
    wire [7:0] eng_color;

    wire        rect_start, rect_busy, rect_we;
    wire [16:0] rect_addr;
    wire [7:0]  rect_din;

    wire        line_start, line_busy, line_we;
    wire [16:0] line_addr;
    wire [7:0]  line_din;

    wire        fb_we_a;
    wire [16:0] fb_addr_a;
    wire [7:0]  fb_din_a;
    wire        cmd_busy, cmd_overflow;

    wire        flip_req, flip_busy;
    wire        back_buf_sel, front_buf_sel;

    cmd_decoder u_cmd_decoder (
        .clk_gpu      (clk_gpu),
        .rst_n        (rst_gpu_n),
        .cmd_start    (cmd_start),
        .cmd_op       (cmd_op),
        .cmd_x0       (cmd_x0),
        .cmd_y0       (cmd_y0),
        .cmd_x1_w     (cmd_x1_w),
        .cmd_y1_h     (cmd_y1_h),
        .cmd_color    (cmd_color),
        .cmd_busy     (cmd_busy),
        .cmd_overflow (cmd_overflow),
        .eng_x0       (eng_x0),
        .eng_y0       (eng_y0),
        .eng_x1_w     (eng_x1_w),
        .eng_y1_h     (eng_y1_h),
        .eng_color    (eng_color),
        .rect_start   (rect_start),
        .rect_busy    (rect_busy),
        .rect_we      (rect_we),
        .rect_addr    (rect_addr),
        .rect_din     (rect_din),
        .line_start   (line_start),
        .line_busy    (line_busy),
        .line_we      (line_we),
        .line_addr    (line_addr),
        .line_din     (line_din),
        .fb_we_a      (fb_we_a),
        .fb_addr_a    (fb_addr_a),
        .fb_din_a     (fb_din_a),
        .flip_req     (flip_req),
        .flip_busy    (flip_busy)
    );

    // -------------------------------------------------------------------------
    // 4. Double-buffer page flip (swap on vsync, CDC-safe)
    // -------------------------------------------------------------------------
    page_flip_ctrl u_flip (
        .clk_gpu       (clk_gpu),
        .rst_gpu_n     (rst_gpu_n),
        .clk_pixel     (clk_pixel),
        .rst_pix_n     (rst_pix_n),
        .flip_req      (flip_req),
        .vsync         (vga_vsync),
        .flip_busy     (flip_busy),
        .back_buf_sel  (back_buf_sel),
        .front_buf_sel (front_buf_sel)
    );

    // -------------------------------------------------------------------------
    // 5. Primitive raster engines
    // -------------------------------------------------------------------------
    rect_fill_engine u_rect (
        .clk_gpu  (clk_gpu),
        .rst_n    (rst_gpu_n),
        .start    (rect_start),
        .in_x     (eng_x0),
        .in_y     (eng_y0),
        .in_w     (eng_x1_w),
        .in_h     (eng_y1_h),
        .in_color (eng_color),
        .busy     (rect_busy),
        .done     (),
        .we_a     (rect_we),
        .addr_a   (rect_addr),
        .din_a    (rect_din)
    );

    bresenham_line_engine u_line (
        .clk_gpu (clk_gpu),
        .rst_n   (rst_gpu_n),
        .start   (line_start),
        .x0      (eng_x0),
        .y0      (eng_y0),
        .x1      (eng_x1_w),
        .y1      (eng_y1_h),
        .color   (eng_color),
        .busy    (line_busy),
        .done    (),
        .we_a    (line_we),
        .addr_a  (line_addr),
        .din_a   (line_din)
    );

    // -------------------------------------------------------------------------
    // 6. Dual-port framebuffer (VRAM)
    // -------------------------------------------------------------------------
    wire [16:0] vga_addr_b;
    wire [7:0]  vga_dout_b;
    wire [16:0] dumper_addr;
    wire        dumper_active;

    wire [16:0] fb_addr_b = dumper_active ? dumper_addr : vga_addr_b;

    framebuffer_bram u_framebuffer (
        .clk_a         (clk_gpu),
        .we_a          (fb_we_a),
        .back_buf_sel  (back_buf_sel),
        .addr_a        (fb_addr_a),
        .din_a         (fb_din_a),
        .clk_b         (clk_pixel),
        .front_buf_sel (front_buf_sel),
        .addr_b        (fb_addr_b),
        .dout_b        (vga_dout_b)
    );

    // -------------------------------------------------------------------------
    // 7. VGA timing and scanout (unchanged modules)
    // -------------------------------------------------------------------------
    wire [9:0]  raw_x;
    wire [9:0]  raw_y;
    wire        active_video;
    wire        gen_hsync, gen_vsync;
    wire [11:0] rgb_out;

    vga_timing_generator u_timing (
        .clk_pixel    (clk_pixel),
        .rst_n        (rst_pix_n),
        .hsync        (gen_hsync),
        .vsync        (gen_vsync),
        .active_video (active_video),
        .pixel_x      (raw_x),
        .pixel_y      (raw_y)
    );

    vga_scanout_mux u_scanout (
        .clk_pixel (clk_pixel),
        .rst_n     (rst_pix_n),
        .pixel_x   (raw_x),
        .pixel_y   (raw_y),
        .hsync_in  (gen_hsync),
        .vsync_in  (gen_vsync),
        .active_in (active_video),
        .fb_addr_b (vga_addr_b),
        .fb_dout_b (vga_dout_b),
        .hsync_out (vga_hsync),
        .vsync_out (vga_vsync),
        .rgb_out   (rgb_out)
    );

    assign vga_r = rgb_out[11:8];
    assign vga_g = rgb_out[7:4];
    assign vga_b = rgb_out[3:0];

    // -------------------------------------------------------------------------
    // 8. UART frame dumper
    // -------------------------------------------------------------------------
    uart_frame_dumper #(
        .CLK_FREQ  (50_000_000),
        .BAUD_RATE (115_200)
    ) u_dumper (
        .clk           (clk_gpu),
        .rst_n         (rst_gpu_n),
        .trigger_dump  (dump_clean),
        .dumper_addr   (dumper_addr),
        .dumper_data   (vga_dout_b),
        .dumper_active (dumper_active),
        .uart_tx       (uart_tx)
    );

    // -------------------------------------------------------------------------
    // 9. Diagnostic LEDs
    // -------------------------------------------------------------------------
    assign led[0] = clk_locked;
    assign led[1] = cmd_busy;
    assign led[2] = dumper_active;
    assign led[3] = front_buf_sel;
    // cmd_overflow (sticky "command dropped") is available for an ILA/LED if wanted.

endmodule
