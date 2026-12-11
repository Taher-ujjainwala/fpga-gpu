`timescale 1ns / 1ps

// Self-checking testbench for the corrected RTL in gpu_rtl/.
// Needs: clk_wiz_0 sim model, vga_timing_generator, vga_scanout_mux (unchanged).
module tb_fpga_top;

    localparam CLK_FREQ     = 50_000_000;
    localparam BAUD_RATE    = 115_200;
    localparam CLKS_PER_BIT = CLK_FREQ / BAUD_RATE;
    localparam real BIT_NS  = CLKS_PER_BIT * 20.0;

    int pass_count = 0;
    int fail_count = 0;

    task automatic check_eq(string name, logic [31:0] actual, logic [31:0] expected);
        if (actual === expected) begin
            pass_count++;
            $display("[%0t] PASS : %-58s (got 0x%0h)", $time, name, actual);
        end else begin
            fail_count++;
            $display("[%0t] **** FAIL: %-58s expected 0x%0h, got 0x%0h ****",
                       $time, name, expected, actual);
        end
    endtask

    task automatic check_true(string name, logic cond);
        if (cond === 1'b1) begin
            pass_count++;
            $display("[%0t] PASS : %-58s", $time, name);
        end else begin
            fail_count++;
            $display("[%0t] **** FAIL: %-58s (condition was false) ****", $time, name);
        end
    endtask

    // -------------------------------------------------------------------
    // DUT I/O
    // -------------------------------------------------------------------
    reg         sys_clk;
    reg         btn_rst_n;
    reg         btn_dump;
    reg         uart_rx;
    wire        uart_tx;
    wire [3:0]  vga_r, vga_g, vga_b;
    wire        vga_hsync, vga_vsync;
    wire [3:0]  led;

    fpga_top u_dut (
        .sys_clk(sys_clk), .btn_rst(~btn_rst_n), .btn_dump(btn_dump),
        .uart_rx(uart_rx), .uart_tx(uart_tx),
        .vga_r(vga_r), .vga_g(vga_g), .vga_b(vga_b),
        .vga_hsync(vga_hsync), .vga_vsync(vga_vsync), .led(led)
    );

    initial sys_clk = 1'b0;
    always #10 sys_clk = ~sys_clk;

    initial begin
        $dumpfile("tb_fpga_top.vcd");
        $dumpvars(0, tb_fpga_top);
    end

    // Pre-initialize both framebuffer banks so background checks are defined
    integer init_i;
    initial begin
        for (init_i = 0; init_i < 153600; init_i = init_i + 1)
            u_dut.u_framebuffer.mem[init_i] = 8'h00;
    end

    // -------------------------------------------------------------------
    // Monitors
    // -------------------------------------------------------------------
    // Latched "cmd_busy went high" (cleared by send_command). Replaces the old
    // level-polling that raced with short commands such as a 50-pixel line.
    reg saw_busy = 1'b0;
    always @(posedge u_dut.cmd_busy) saw_busy = 1'b1;

    // Page flips must only happen during the vsync pulse
    reg monitor_en    = 1'b0;
    reg flip_seen     = 1'b0;
    reg flip_in_vsync = 1'b1;
    always @(u_dut.front_buf_sel) begin
        if (monitor_en) begin
            flip_seen = 1'b1;
            if (vga_vsync !== 1'b0) flip_in_vsync = 1'b0;
        end
    end

    initial begin
        #400_000_000; // 400 ms absolute ceiling
        $display("[%0t] **** FAIL: GLOBAL TIMEOUT - simulation hung ****", $time);
        fail_count++;
        print_summary();
        $finish;
    end

    task automatic print_summary;
        $display("\n==================================================================");
        $display("                     TESTBENCH SUMMARY");
        $display("==================================================================");
        $display(" Total checks : %0d", pass_count + fail_count);
        $display(" Passed       : %0d", pass_count);
        $display(" Failed       : %0d", fail_count);
        if (fail_count == 0)
            $display(" RESULT       : *** ALL TESTS PASSED ***");
        else
            $display(" RESULT       : *** %0d TEST(S) FAILED ***", fail_count);
        $display("==================================================================\n");
    endtask

    // -------------------------------------------------------------------
    // UART helpers
    // -------------------------------------------------------------------
    task automatic uart_send_byte(input [7:0] data);
        integer i;
        begin
            uart_rx = 1'b0;
            #(BIT_NS);
            for (i = 0; i < 8; i = i + 1) begin
                uart_rx = data[i];
                #(BIT_NS);
            end
            uart_rx = 1'b1;
            #(BIT_NS);
        end
    endtask

    // 6-byte packet: byte0 = {x1_w[8], x0[8], op[5:0]}
    task automatic send_command(
        input [7:0] op, input [8:0] x0, input [7:0] y0,
        input [8:0] x1w, input [7:0] y1h, input [7:0] color
    );
        begin
            $display("[%0t] TB: CMD op=0x%02h x0=%0d y0=%0d x1/w=%0d y1/h=%0d color=0x%02h",
                       $time, op, x0, y0, x1w, y1h, color);
            saw_busy = 1'b0;
            uart_send_byte({x1w[8], x0[8], op[5:0]});
            uart_send_byte(x0[7:0]);
            uart_send_byte(y0);
            uart_send_byte(x1w[7:0]);
            uart_send_byte(y1h);
            uart_send_byte(color);
        end
    endtask

    task automatic uart_capture_byte(output [7:0] byte_out, output logic timeout_flag,
                                     input integer timeout_ns);
        integer j;
        begin
            timeout_flag = 1'b0;
            fork : wait_start
                begin @(negedge uart_tx); disable wait_start; end
                begin #(timeout_ns); timeout_flag = 1'b1; disable wait_start; end
            join
            if (!timeout_flag) begin
                #(BIT_NS/2.0);
                #(BIT_NS);
                for (j = 0; j < 8; j = j + 1) begin
                    byte_out[j] = uart_tx;
                    #(BIT_NS);
                end
            end
        end
    endtask

    // Poll until the command pipeline (FIFO + engines + pending flip) is idle
    task automatic wait_idle(input integer timeout_ns, output logic timed_out);
        integer waited;
        begin
            waited = 0;
            while ((u_dut.cmd_busy !== 1'b0) && (waited < timeout_ns)) begin
                #100;
                waited = waited + 100;
            end
            timed_out = (u_dut.cmd_busy !== 1'b0);
            #200;
        end
    endtask

    // Pixel access: buffer 0 = [0,76799], buffer 1 = [76800,153599]
    function automatic [7:0] get_pixel(input sel, input [8:0] x, input [7:0] y);
        logic [17:0] lin;
        begin
            lin = (y << 8) + (y << 6) + x;
            get_pixel = u_dut.u_framebuffer.mem[sel ? (lin + 18'd76800) : lin];
        end
    endfunction

    function automatic [7:0] get_back_pixel(input [8:0] x, input [7:0] y);
        get_back_pixel = get_pixel(u_dut.back_buf_sel, x, y);
    endfunction

    function automatic [7:0] get_front_pixel(input [8:0] x, input [7:0] y);
        get_front_pixel = get_pixel(u_dut.front_buf_sel, x, y);
    endfunction

    // -------------------------------------------------------------------
    // Test sequence
    // -------------------------------------------------------------------
    logic       idle_to;
    logic       front_before, back_before;

    initial begin
        btn_rst_n = 1'b0;
        btn_dump  = 1'b0;
        uart_rx   = 1'b1;
        #10;

        // ===================== TEST 0 =====================
        $display("\n===== TEST 0: Reset / Clock Lock =====");
        #200;
        btn_rst_n = 1'b1;
        fork : t0
            begin wait (led[0] == 1'b1); disable t0; end
            begin #5000; disable t0; end
        join
        check_true("clk_locked (led[0]) asserts after reset release", led[0] === 1'b1);
        #1000;
        check_eq("front_buf_sel == 0 after reset", u_dut.front_buf_sel, 1'b0);
        check_eq("back_buf_sel == 1 after reset",  u_dut.back_buf_sel,  1'b1);
        check_true("front/back complementary at reset",
                    u_dut.front_buf_sel !== u_dut.back_buf_sel);
        monitor_en = 1'b1;

        // ===================== TEST 1: Rect Fill =====================
        $display("\n===== TEST 1: Rectangle Fill Engine =====");
        send_command(8'h01, 9'd10, 8'd10, 9'd20, 8'd20, 8'hE0);
        check_true("cmd_busy pulsed for rect command", saw_busy);
        wait_idle(1_000_000, idle_to);
        check_true("rect command completed (no hang)", !idle_to);
        check_eq("Pixel (15,15) inside rect == 0xE0",         get_back_pixel(9'd15, 8'd15), 8'hE0);
        check_eq("Pixel (29,29) bottom-right corner == 0xE0", get_back_pixel(9'd29, 8'd29), 8'hE0);
        check_eq("Pixel (30,30) just outside == 0x00",        get_back_pixel(9'd30, 8'd30), 8'h00);
        check_eq("Pixel (10,10) top-left corner == 0xE0",     get_back_pixel(9'd10, 8'd10), 8'hE0);
        check_eq("Pixel (9,9) just outside == 0x00",          get_back_pixel(9'd9,  8'd9),  8'h00);

        // ===================== TEST 2: Bresenham Line =====================
        $display("\n===== TEST 2: Bresenham Line Engine =====");
        send_command(8'h02, 9'd0, 8'd0, 9'd50, 8'd50, 8'h1C);
        check_true("cmd_busy pulsed for line command", saw_busy);
        wait_idle(1_000_000, idle_to);
        check_true("line command completed (no hang)", !idle_to);
        check_eq("Line start (0,0) == 0x1C (first-pixel fix)", get_back_pixel(9'd0, 8'd0),   8'h1C);
        check_eq("Line end (50,50) == 0x1C",                   get_back_pixel(9'd50, 8'd50), 8'h1C);
        check_eq("Line midpoint (25,25) == 0x1C",              get_back_pixel(9'd25, 8'd25), 8'h1C);
        check_eq("Off-line (250,10) == 0x00",                  get_back_pixel(9'd250, 8'd10), 8'h00);

        // ===================== TEST 3: Command queued while busy =====================
        $display("\n===== TEST 3: Command Injected While Busy Is Queued =====");
        send_command(8'h01, 9'd100, 8'd100, 9'd40, 8'd40, 8'hAA);
        check_true("cmd_busy high before injection", u_dut.cmd_busy === 1'b1);

        @(negedge u_dut.clk_gpu);          // force for exactly one rising edge
        force u_dut.cmd_op    = 8'h01;
        force u_dut.cmd_x0    = 9'd200;
        force u_dut.cmd_y0    = 8'd200;
        force u_dut.cmd_x1_w  = 9'd10;
        force u_dut.cmd_y1_h  = 8'd10;
        force u_dut.cmd_color = 8'hFF;
        force u_dut.cmd_start = 1'b1;
        @(posedge u_dut.clk_gpu); #1;
        check_true("rect_start NOT asserted while engine busy", u_dut.rect_start === 1'b0);
        release u_dut.cmd_start;
        release u_dut.cmd_op;   release u_dut.cmd_x0;    release u_dut.cmd_y0;
        release u_dut.cmd_x1_w; release u_dut.cmd_y1_h;  release u_dut.cmd_color;

        wait_idle(2_000_000, idle_to);
        check_true("both commands drained (no hang)", !idle_to);
        check_eq("Original rect (105,105) == 0xAA",          get_back_pixel(9'd105, 8'd105), 8'hAA);
        check_eq("Queued injected rect (205,205) ran == 0xFF", get_back_pixel(9'd205, 8'd205), 8'hFF);
        check_eq("cmd_overflow not set", u_dut.cmd_overflow, 1'b0);

        // ===================== TEST 4: Page Flip =====================
        $display("\n===== TEST 4: Page Flip (swap only during vsync) =====");
        front_before = u_dut.front_buf_sel;
        back_before  = u_dut.back_buf_sel;
        flip_seen     = 1'b0;
        flip_in_vsync = 1'b1;

        send_command(8'h04, 9'd0, 8'd0, 9'd0, 8'd0, 8'h00);
        wait_idle(25_000_000, idle_to);
        check_true("flip completed within ~1.5 frames (decoder released)", !idle_to);
        check_true("front_buf_sel toggled", u_dut.front_buf_sel !== front_before);
        check_true("back_buf_sel toggled",  u_dut.back_buf_sel  !== back_before);
        check_true("front/back complementary after flip",
                    u_dut.front_buf_sel !== u_dut.back_buf_sel);
        check_true("swap observed", flip_seen);
        check_true("swap happened while vga_vsync was low", flip_in_vsync);

        // ===================== TEST 5: VGA Timing =====================
        $display("\n===== TEST 5: VGA Timing Generator =====");
        begin
            time t1, t2;
            integer h_period, v_low_width;

            @(negedge vga_hsync); t1 = $time;
            @(negedge vga_hsync); t2 = $time;
            h_period = t2 - t1;
            check_eq("HSYNC period == 32000 ns", h_period, 32000);

            v_low_width = -1;
            fork : vsync_meas
                begin
                    @(negedge vga_vsync); t1 = $time;
                    @(posedge vga_vsync); t2 = $time;
                    v_low_width = t2 - t1;
                    disable vsync_meas;
                end
                begin #40_000_000; disable vsync_meas; end
            join
            check_eq("VSYNC active-low pulse width == 64000 ns", v_low_width, 64000);
        end

        // ===================== TEST 6: Clipping / degenerate rects =====================
        $display("\n===== TEST 6: Clipping and Degenerate Rectangles =====");
        // 100x100 rect at (300,220) must be clipped to x<=319, y<=239
        send_command(8'h01, 9'd300, 8'd220, 9'd100, 8'd100, 8'h77);
        wait_idle(1_000_000, idle_to);
        check_true("clipped rect completed", !idle_to);
        check_eq("Clipped rect corner (319,239) == 0x77", get_back_pixel(9'd319, 8'd239), 8'h77);
        check_eq("Clipped rect origin (300,220) == 0x77", get_back_pixel(9'd300, 8'd220), 8'h77);
        check_eq("Left of rect (299,220) == 0x00",        get_back_pixel(9'd299, 8'd220), 8'h00);
        check_eq("No row wrap: (0,221) == 0x00",          get_back_pixel(9'd0,   8'd221), 8'h00);
        check_eq("No row wrap: (5,222) == 0x00",          get_back_pixel(9'd5,   8'd222), 8'h00);

        // w == 0 and h == 0 must be ignored and must not hang the engine
        send_command(8'h01, 9'd50, 8'd50, 9'd0, 8'd10, 8'h99);
        wait_idle(1_000_000, idle_to);
        check_true("w==0 rect does not hang", !idle_to);
        send_command(8'h01, 9'd50, 8'd50, 9'd10, 8'd0, 8'h99);
        wait_idle(1_000_000, idle_to);
        check_true("h==0 rect does not hang", !idle_to);
        check_eq("Degenerate rects draw nothing at (50,50)", get_back_pixel(9'd50, 8'd50), 8'h00);

        // Fully off-screen in X must not wrap onto the next row
        send_command(8'h01, 9'd330, 8'd10, 9'd5, 8'd5, 8'h88);
        wait_idle(1_000_000, idle_to);
        check_true("off-screen rect does not hang", !idle_to);
        check_eq("Off-screen rect did not wrap: (10,11) == 0x00", get_back_pixel(9'd10, 8'd11), 8'h00);
        check_eq("Off-screen rect did not wrap: (10,10) == 0x00", get_back_pixel(9'd10, 8'd10), 8'h00);

        // ===================== TEST 7: FIFO back-to-back commands =====================
        $display("\n===== TEST 7: Back-to-back commands are queued, not dropped =====");
        // Full-screen fill takes ~1.5 ms; the next two packets arrive while it runs.
        send_command(8'h01, 9'd0, 8'd0, 9'd320, 8'd240, 8'h03);
        send_command(8'h02, 9'd0, 8'd0, 9'd319, 8'd239, 8'hFC);
        send_command(8'h01, 9'd160, 8'd120, 9'd4, 8'd4, 8'h0F);
        wait_idle(6_000_000, idle_to);
        check_true("queued sequence drained (no hang)", !idle_to);
        check_eq("Fill reached (10,200) == 0x03",           get_back_pixel(9'd10,  8'd200), 8'h03);
        check_eq("Fill reached (300,50) == 0x03",           get_back_pixel(9'd300, 8'd50),  8'h03);
        check_eq("Line drawn AFTER fill: (0,0) == 0xFC",    get_back_pixel(9'd0,   8'd0),   8'hFC);
        check_eq("Line end (319,239) == 0xFC",              get_back_pixel(9'd319, 8'd239), 8'hFC);
        check_eq("3rd command ran last: (161,121) == 0x0F", get_back_pixel(9'd161, 8'd121), 8'h0F);
        check_eq("cmd_overflow still 0", u_dut.cmd_overflow, 1'b0);

        // ===================== TEST 8: UART resync after lost bytes =====================
        $display("\n===== TEST 8: UART packet resync (inter-byte timeout) =====");
        uart_send_byte(8'h01);          // partial packet: only 3 of 6 bytes
        uart_send_byte(8'd10);
        uart_send_byte(8'd10);
        #(11_000_000);                  // > 10 ms timeout -> receiver drops the stub
        send_command(8'h01, 9'd200, 8'd100, 9'd5, 8'd5, 8'h42);
        wait_idle(1_000_000, idle_to);
        check_true("post-resync command completed", !idle_to);
        check_eq("Resynced rect drawn: (202,102) == 0x42",        get_back_pixel(9'd202, 8'd102), 8'h42);
        check_eq("Stub did not corrupt frame: (10,10) == 0x03",   get_back_pixel(9'd10,  8'd10),  8'h03);

        // ===================== TEST 9: Second flip + markers =====================
        $display("\n===== TEST 9: Flip back, verify displayed frame =====");
        send_command(8'h01, 9'd1, 8'd0, 9'd1, 8'd1, 8'h5A);   // marker (1,0)
        send_command(8'h01, 9'd2, 8'd0, 9'd1, 8'd1, 8'hA5);   // marker (2,0)
        front_before = u_dut.front_buf_sel;
        back_before  = u_dut.back_buf_sel;
        send_command(8'h04, 9'd0, 8'd0, 9'd0, 8'd0, 8'h00);   // flip queued behind markers
        wait_idle(25_000_000, idle_to);
        check_true("second flip completed", !idle_to);
        check_true("front_buf_sel toggled back", u_dut.front_buf_sel !== front_before);
        check_true("back_buf_sel toggled back",  u_dut.back_buf_sel  !== back_before);
        check_true("all swaps happened during vsync", flip_in_vsync);
        check_eq("Displayed (0,0) == 0xFC", get_front_pixel(9'd0, 8'd0), 8'hFC);
        check_eq("Displayed (1,0) == 0x5A", get_front_pixel(9'd1, 8'd0), 8'h5A);
        check_eq("Displayed (2,0) == 0xA5", get_front_pixel(9'd2, 8'd0), 8'hA5);

        // ===================== TEST 10: Dump button debounce + UART dump =====================
        $display("\n===== TEST 10: Debounce + UART Frame Dumper =====");
        // A 1 us glitch must NOT start a dump
        btn_dump = 1'b1; #1000; btn_dump = 1'b0;
        #200_000;
        check_true("1us glitch on btn_dump ignored by debounce", led[2] === 1'b0);

        begin
            reg [7:0] got0, got1, got2;
            logic to0, to1, to2;

            // Hold the button > 20 ms; start listening immediately so byte 0 is not missed
            btn_dump = 1'b1;
            uart_capture_byte(got0, to0, 40_000_000);
            check_true("dumper_active (led[2]) high during dump", led[2] === 1'b1);
            uart_capture_byte(got1, to1, 4_000_000);
            uart_capture_byte(got2, to2, 4_000_000);
            btn_dump = 1'b0;

            check_true("dump byte 0 captured", !to0);
            check_true("dump byte 1 captured", !to1);
            check_true("dump byte 2 captured", !to2);
            check_eq("Dumped byte[0] == framebuffer (0xFC)", got0, 8'hFC);
            check_eq("Dumped byte[1] == framebuffer (0x5A)", got1, 8'h5A);
            check_eq("Dumped byte[2] == framebuffer (0xA5)", got2, 8'hA5);
            check_eq("Dumped byte[0] matches front buffer", got0, get_front_pixel(9'd0, 8'd0));
            check_eq("Dumped byte[1] matches front buffer", got1, get_front_pixel(9'd1, 8'd0));
            check_eq("Dumped byte[2] matches front buffer", got2, get_front_pixel(9'd2, 8'd0));
        end

        check_eq("cmd_overflow never set during run", u_dut.cmd_overflow, 1'b0);

        #2000;
        print_summary();
        $finish;
    end

endmodule
