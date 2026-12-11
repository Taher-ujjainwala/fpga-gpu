`timescale 1ns / 1ps

// 2-flop synchronizer + stable-for-N-ms debounce (active-high button)
module debounce #(
    parameter CLK_FREQ  = 50_000_000,
    parameter STABLE_MS = 20
)(
    input  wire clk,
    input  wire rst_n,
    input  wire noisy,
    output reg  clean
);
    localparam CNT_MAX = (CLK_FREQ / 1000) * STABLE_MS;

    (* ASYNC_REG = "TRUE" *) reg [1:0] sync;
    reg [23:0] cnt;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sync  <= 2'b00;
            cnt   <= 24'd0;
            clean <= 1'b0;
        end else begin
            sync <= {sync[0], noisy};
            if (sync[1] != clean) begin
                if (cnt == CNT_MAX - 1) begin
                    clean <= sync[1];
                    cnt   <= 24'd0;
                end else begin
                    cnt <= cnt + 1'b1;
                end
            end else begin
                cnt <= 24'd0;
            end
        end
    end
endmodule
