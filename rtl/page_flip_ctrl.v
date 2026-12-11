`timescale 1ns / 1ps

// Safe double-buffer page flip.
//  - flip_req (1-cycle pulse, clk_gpu) toggles a request flag.
//  - The flag is synchronized into clk_pixel; the swap happens on the
//    falling edge of the (active-low) vsync, i.e. at the start of blanking.
//  - The ack toggle is synchronized back; flip_busy stays high until the
//    swap has really happened, so the decoder never draws into the buffer
//    that is about to become visible.
//  - front_buf_sel and back_buf_sel are always inverses.
module page_flip_ctrl (
    input  wire clk_gpu,
    input  wire rst_gpu_n,
    input  wire clk_pixel,
    input  wire rst_pix_n,

    input  wire flip_req,      // clk_gpu domain, 1-cycle pulse
    input  wire vsync,         // clk_pixel domain, active-low

    output wire flip_busy,     // clk_gpu domain
    output wire back_buf_sel,  // clk_gpu domain (render target)
    output wire front_buf_sel  // clk_pixel domain (display source)
);

    // ---------------- clk_gpu: request toggle ----------------
    reg req_tog;
    always @(posedge clk_gpu or negedge rst_gpu_n) begin
        if (!rst_gpu_n)    req_tog <= 1'b0;
        else if (flip_req) req_tog <= ~req_tog;
    end

    // ---------------- clk_pixel: swap on vsync fall ----------------
    (* ASYNC_REG = "TRUE" *) reg [1:0] req_sync;
    reg ack_tog;     // doubles as front_buf_sel (toggles once per flip)
    reg vs_d;

    wire pending = (req_sync[1] != ack_tog);

    always @(posedge clk_pixel or negedge rst_pix_n) begin
        if (!rst_pix_n) begin
            req_sync <= 2'b00;
            ack_tog  <= 1'b0;
            vs_d     <= 1'b1;
        end else begin
            req_sync <= {req_sync[0], req_tog};
            vs_d     <= vsync;
            if (pending && vs_d && !vsync)
                ack_tog <= req_sync[1];
        end
    end

    assign front_buf_sel = ack_tog;

    // ---------------- clk_gpu: ack back ----------------
    (* ASYNC_REG = "TRUE" *) reg [1:0] ack_sync;
    always @(posedge clk_gpu or negedge rst_gpu_n) begin
        if (!rst_gpu_n) ack_sync <= 2'b00;
        else            ack_sync <= {ack_sync[0], ack_tog};
    end

    assign flip_busy    = (req_tog != ack_sync[1]);
    assign back_buf_sel = ~ack_sync[1];

endmodule
