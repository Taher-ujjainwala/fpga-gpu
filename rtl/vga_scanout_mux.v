`timescale 1ns / 1ps

module vga_scanout_mux (
    input  wire        clk_pixel,
    input  wire        rst_n,

    input  wire [9:0]  pixel_x,
    input  wire [9:0]  pixel_y,
    input  wire        hsync_in,
    input  wire        vsync_in,
    input  wire        active_in,

    output wire [16:0] fb_addr_b,
    input  wire [7:0]  fb_dout_b,

    output wire        hsync_out,
    output wire        vsync_out,
    output wire [11:0] rgb_out
);

    wire [8:0] fb_x = pixel_x[9:1]; // 0 to 319
    wire [7:0] fb_y = pixel_y[9:1]; // 0 to 239

    assign fb_addr_b = (fb_y << 8) + (fb_y << 6) + fb_x;

    reg hsync_d;
    reg vsync_d;
    reg active_d;

    always @(posedge clk_pixel or negedge rst_n) begin
        if (!rst_n) begin
            hsync_d  <= 1'b1;
            vsync_d  <= 1'b1;
            active_d <= 1'b0;
        end else begin
            hsync_d  <= hsync_in;
            vsync_d  <= vsync_in;
            active_d <= active_in;
        end
    end

    assign hsync_out = hsync_d;
    assign vsync_out = vsync_d;

    assign rgb_out = (!active_d) ? 12'h000 : {
        fb_dout_b[7:5], fb_dout_b[7],
        fb_dout_b[4:2], fb_dout_b[4],
        fb_dout_b[1:0], fb_dout_b[1:0]
    };

endmodule
