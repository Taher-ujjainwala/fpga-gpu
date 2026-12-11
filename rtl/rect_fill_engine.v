`timescale 1ns / 1ps

module rect_fill_engine (
    input  wire        clk_gpu,
    input  wire        rst_n,

    input  wire        start,
    input  wire [8:0]  in_x,
    input  wire [7:0]  in_y,
    input  wire [8:0]  in_w,
    input  wire [7:0]  in_h,
    input  wire [7:0]  in_color,
    output wire        busy,
    output reg         done,

    output reg         we_a,
    output wire [16:0] addr_a,
    output reg  [7:0]  din_a
);

    localparam S_IDLE = 1'b0;
    localparam S_DRAW = 1'b1;

    reg state;

    reg [8:0] reg_x;
    reg [8:0] x_last;
    reg [7:0] y_last;
    reg [8:0] curr_x;
    reg [7:0] curr_y;

    // ---- Clipping to the 320x240 frame ----
    wire [9:0] x_sum  = {1'b0, in_x} + {1'b0, in_w};
    wire [8:0] y_sum  = {1'b0, in_y} + {1'b0, in_h};
    wire [8:0] x_last_w = (x_sum > 10'd320) ? 9'd319 : (x_sum[8:0] - 9'd1);
    wire [7:0] y_last_w = (y_sum > 9'd240)  ? 8'd239 : (y_sum[7:0] - 8'd1);

    // Zero-size or fully off-screen rectangles are skipped
    wire bad_rect = (in_w == 9'd0) || (in_h == 8'd0) ||
                    (in_x >= 9'd320) || (in_y >= 8'd240);

    // addr = curr_y*320 + curr_x
    wire [16:0] y17 = {9'd0, curr_y};
    assign addr_a = (y17 << 8) + (y17 << 6) + {8'd0, curr_x};
    assign busy   = (state != S_IDLE);

    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            state  <= S_IDLE;
            done   <= 1'b0;
            we_a   <= 1'b0;
            din_a  <= 8'h00;
            curr_x <= 9'd0;
            curr_y <= 8'd0;
            reg_x  <= 9'd0;
            x_last <= 9'd0;
            y_last <= 8'd0;
        end else begin
            done <= 1'b0;

            case (state)
                S_IDLE: begin
                    we_a <= 1'b0;
                    if (start) begin
                        if (bad_rect) begin
                            done <= 1'b1;
                        end else begin
                            reg_x  <= in_x;
                            x_last <= x_last_w;
                            y_last <= y_last_w;
                            curr_x <= in_x;
                            curr_y <= in_y;
                            din_a  <= in_color;
                            we_a   <= 1'b1;
                            state  <= S_DRAW;
                        end
                    end
                end

                S_DRAW: begin
                    if (curr_x < x_last) begin
                        curr_x <= curr_x + 1'b1;
                    end else begin
                        curr_x <= reg_x;
                        if (curr_y < y_last) begin
                            curr_y <= curr_y + 1'b1;
                        end else begin
                            we_a  <= 1'b0;
                            done  <= 1'b1;
                            state <= S_IDLE;
                        end
                    end
                end
            endcase
        end
    end

endmodule
