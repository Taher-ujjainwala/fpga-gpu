`timescale 1ns / 1ps

module framebuffer_bram (
    // Port A: Render/Write Port (clk_gpu domain)
    input  wire        clk_a,
    input  wire        we_a,
    input  wire        back_buf_sel,  // 0: Buffer 0, 1: Buffer 1
    input  wire [16:0] addr_a,
    input  wire [7:0]  din_a,

    // Port B: Display/Scanout Port (clk_pixel domain)
    input  wire        clk_b,
    input  wire        front_buf_sel, // 0: Buffer 0, 1: Buffer 1
    input  wire [16:0] addr_b,
    output reg  [7:0]  dout_b
);

    localparam FB_SIZE = 76800;                 // 320 x 240

    // Two back-to-back frames: buffer 0 = [0, 76799], buffer 1 = [76800, 153599]
    (* ram_style = "block" *) reg [7:0] mem [0:2*FB_SIZE-1];

    wire [17:0] full_addr_a = back_buf_sel  ? ({1'b0, addr_a} + FB_SIZE) : {1'b0, addr_a};
    wire [17:0] full_addr_b = front_buf_sel ? ({1'b0, addr_b} + FB_SIZE) : {1'b0, addr_b};

    // Writes outside the 320x240 frame are discarded so one buffer can never
    // corrupt the other.
    wire in_range_a = (addr_a < FB_SIZE);

    always @(posedge clk_a) begin
        if (we_a && in_range_a)
            mem[full_addr_a] <= din_a;
    end

    always @(posedge clk_b) begin
        dout_b <= mem[full_addr_b];
    end

endmodule
