`timescale 1ns / 1ps

module bresenham_line_engine (
    input  wire        clk_gpu,
    input  wire        rst_n,

    input  wire        start,
    input  wire [8:0]  x0,
    input  wire [7:0]  y0,
    input  wire [8:0]  x1,
    input  wire [7:0]  y1,
    input  wire [7:0]  color,
    output reg         busy,
    output reg         done,

    output reg         we_a,
    output wire [16:0] addr_a,
    output reg  [7:0]  din_a
);

    localparam S_IDLE = 2'd0,
               S_INIT = 2'd1,
               S_DRAW = 2'd2,
               S_DONE = 2'd3;

    reg [1:0] state;

    reg signed [10:0] cur_x, cur_y, tgt_x, tgt_y;
    reg signed [10:0] dx;      // |x1-x0|   (>= 0)
    reg signed [10:0] dy;      // -|y1-y0|  (<= 0)
    reg signed [11:0] err;
    reg signed [1:0]  step_x, step_y;

    // Endpoints are clamped to the 320x240 frame so the line can never leave it
    wire [8:0] cx0 = (x0 > 9'd319) ? 9'd319 : x0;
    wire [8:0] cx1 = (x1 > 9'd319) ? 9'd319 : x1;
    wire [7:0] cy0 = (y0 > 8'd239) ? 8'd239 : y0;
    wire [7:0] cy1 = (y1 > 8'd239) ? 8'd239 : y1;

    // addr = cur_y*320 + cur_x  (cur_x/cur_y are always >= 0 here)
    wire [16:0] y17 = {9'd0, cur_y[7:0]};
    assign addr_a = (y17 << 8) + (y17 << 6) + {8'd0, cur_x[8:0]};

    wire signed [10:0] adx     = (tgt_x >= cur_x) ? (tgt_x - cur_x) : (cur_x - tgt_x);
    wire signed [10:0] ady_neg = (tgt_y >= cur_y) ? (cur_y - tgt_y) : (tgt_y - cur_y);
    wire signed [12:0] err2    = err <<< 1;

    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            state  <= S_IDLE;
            busy   <= 1'b0;
            done   <= 1'b0;
            we_a   <= 1'b0;
            din_a  <= 8'd0;
            cur_x  <= 11'sd0;
            cur_y  <= 11'sd0;
            tgt_x  <= 11'sd0;
            tgt_y  <= 11'sd0;
            dx     <= 11'sd0;
            dy     <= 11'sd0;
            err    <= 12'sd0;
            step_x <= 2'sd0;
            step_y <= 2'sd0;
        end else begin
            done <= 1'b0;

            case (state)
                S_IDLE: begin
                    we_a <= 1'b0;
                    if (start) begin
                        busy  <= 1'b1;
                        cur_x <= $signed({2'b00, cx0});
                        cur_y <= $signed({3'b000, cy0});
                        tgt_x <= $signed({2'b00, cx1});
                        tgt_y <= $signed({3'b000, cy1});
                        din_a <= color;
                        state <= S_INIT;
                    end
                end

                S_INIT: begin
                    dx     <= adx;
                    dy     <= ady_neg;
                    err    <= adx + ady_neg;
                    step_x <= (tgt_x >= cur_x) ? 2'sd1 : -2'sd1;
                    step_y <= (tgt_y >= cur_y) ? 2'sd1 : -2'sd1;
                    we_a   <= 1'b1;          // pixel P0 is written on the first S_DRAW cycle
                    state  <= S_DRAW;
                end

                S_DRAW: begin
                    // we_a=1 and addr_a=(cur_x,cur_y): this edge writes the current pixel
                    if (cur_x == tgt_x && cur_y == tgt_y) begin
                        we_a  <= 1'b0;
                        state <= S_DONE;
                    end else begin
                        if (err2 >= dy && err2 <= dx) begin
                            err   <= err + dy + dx;
                            cur_x <= cur_x + step_x;
                            cur_y <= cur_y + step_y;
                        end else if (err2 >= dy) begin
                            err   <= err + dy;
                            cur_x <= cur_x + step_x;
                        end else begin
                            err   <= err + dx;
                            cur_y <= cur_y + step_y;
                        end
                    end
                end

                S_DONE: begin
                    busy  <= 1'b0;
                    done  <= 1'b1;
                    state <= S_IDLE;
                end

                default: state <= S_IDLE;
            endcase
        end
    end

endmodule
