`timescale 1ns / 1ps

// Async-assert, sync-deassert reset synchronizer (one per clock domain)
module reset_sync (
    input  wire clk,
    input  wire arst_n,
    output wire rst_n
);
    (* ASYNC_REG = "TRUE" *) reg [1:0] q;

    always @(posedge clk or negedge arst_n) begin
        if (!arst_n) q <= 2'b00;
        else         q <= {q[0], 1'b1};
    end

    assign rst_n = q[1];
endmodule
