`timescale 1ns / 1ps

module vga_timing_generator (
    input  wire       clk_pixel,
    input  wire       rst_n,
    output wire       hsync,
    output wire       vsync,
    output wire       active_video,
    output wire [9:0] pixel_x,
    output wire [9:0] pixel_y
);

    localparam H_ACTIVE = 640;
    localparam H_FRONT  = 16;
    localparam H_SYNC   = 96;
    localparam H_BACK   = 48;
    localparam H_TOTAL  = 800;

    localparam V_ACTIVE = 480;
    localparam V_FRONT  = 10;
    localparam V_SYNC   = 2;
    localparam V_BACK   = 33;
    localparam V_TOTAL  = 525;

    reg [9:0] h_count;
    reg [9:0] v_count;

    always @(posedge clk_pixel or negedge rst_n) begin
        if (!rst_n) begin
            h_count <= 10'd0;
        end else begin
            if (h_count == H_TOTAL - 1) h_count <= 10'd0;
            else                        h_count <= h_count + 1'b1;
        end
    end

    always @(posedge clk_pixel or negedge rst_n) begin
        if (!rst_n) begin
            v_count <= 10'd0;
        end else begin
            if (h_count == H_TOTAL - 1) begin
                if (v_count == V_TOTAL - 1) v_count <= 10'd0;
                else                        v_count <= v_count + 1'b1;
            end
        end
    end

    assign hsync = ~((h_count >= (H_ACTIVE + H_FRONT)) &&
                     (h_count <  (H_ACTIVE + H_FRONT + H_SYNC)));

    assign vsync = ~((v_count >= (V_ACTIVE + V_FRONT)) &&
                     (v_count <  (V_ACTIVE + V_FRONT + V_SYNC)));

    assign active_video = (h_count < H_ACTIVE) && (v_count < V_ACTIVE);

    assign pixel_x = (active_video) ? h_count : 10'd0;
    assign pixel_y = (active_video) ? v_count : 10'd0;

endmodule
