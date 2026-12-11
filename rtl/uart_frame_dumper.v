`timescale 1ns / 1ps

module uart_frame_dumper #(
    parameter CLK_FREQ  = 50_000_000,
    parameter BAUD_RATE = 115_200
)(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        trigger_dump,

    // BRAM Port B snoop interface (BRAM is clocked by the 25 MHz pixel clock)
    output reg  [16:0] dumper_addr,
    input  wire [7:0]  dumper_data,

    output reg         dumper_active,
    output reg         uart_tx
);

    localparam TOTAL_PIXELS = 76800;
    localparam CLKS_PER_BIT = CLK_FREQ / BAUD_RATE;

    localparam S_IDLE      = 3'd0,
               S_WAIT_MEM  = 3'd1,
               S_START_BIT = 3'd2,
               S_DATA_BITS = 3'd3,
               S_STOP_BIT  = 3'd4;

    reg [2:0]  state;
    reg [2:0]  wait_cnt;
    reg [15:0] baud_cnt;
    reg [2:0]  bit_idx;
    reg [7:0]  tx_byte;
    reg [16:0] pixel_cnt;

    reg trigger_d1, trigger_d2;
    wire trigger_pulse = trigger_d1 && !trigger_d2;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            trigger_d1 <= 1'b0;
            trigger_d2 <= 1'b0;
        end else begin
            trigger_d1 <= trigger_dump;
            trigger_d2 <= trigger_d1;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state         <= S_IDLE;
            dumper_active <= 1'b0;
            uart_tx       <= 1'b1;
            dumper_addr   <= 17'd0;
            pixel_cnt     <= 17'd0;
            baud_cnt      <= 16'd0;
            bit_idx       <= 3'd0;
            tx_byte       <= 8'd0;
            wait_cnt      <= 3'd0;
        end else begin
            case (state)
                S_IDLE: begin
                    uart_tx  <= 1'b1;
                    baud_cnt <= 16'd0;
                    bit_idx  <= 3'd0;
                    if (trigger_pulse) begin
                        dumper_active <= 1'b1;
                        pixel_cnt     <= 17'd0;
                        dumper_addr   <= 17'd0;
                        wait_cnt      <= 3'd0;
                        state         <= S_WAIT_MEM;
                    end
                end

                // The BRAM read register runs on the 25 MHz pixel clock, so give the
                // new address several 50 MHz cycles to propagate before sampling.
                S_WAIT_MEM: begin
                    if (wait_cnt == 3'd3) begin
                        tx_byte  <= dumper_data;
                        baud_cnt <= 16'd0;
                        state    <= S_START_BIT;
                    end else begin
                        wait_cnt <= wait_cnt + 1'b1;
                    end
                end

                S_START_BIT: begin
                    uart_tx <= 1'b0;
                    if (baud_cnt == CLKS_PER_BIT - 1) begin
                        baud_cnt <= 16'd0;
                        state    <= S_DATA_BITS;
                    end else begin
                        baud_cnt <= baud_cnt + 1'b1;
                    end
                end

                S_DATA_BITS: begin
                    uart_tx <= tx_byte[bit_idx];
                    if (baud_cnt == CLKS_PER_BIT - 1) begin
                        baud_cnt <= 16'd0;
                        if (bit_idx == 3'd7) begin
                            bit_idx <= 3'd0;
                            state   <= S_STOP_BIT;
                        end else begin
                            bit_idx <= bit_idx + 1'b1;
                        end
                    end else begin
                        baud_cnt <= baud_cnt + 1'b1;
                    end
                end

                S_STOP_BIT: begin
                    uart_tx <= 1'b1;
                    if (baud_cnt == CLKS_PER_BIT - 1) begin
                        baud_cnt <= 16'd0;
                        if (pixel_cnt == TOTAL_PIXELS - 1) begin
                            dumper_active <= 1'b0;
                            state         <= S_IDLE;
                        end else begin
                            pixel_cnt   <= pixel_cnt + 1'b1;
                            dumper_addr <= pixel_cnt + 1'b1;
                            wait_cnt    <= 3'd0;
                            state       <= S_WAIT_MEM;
                        end
                    end else begin
                        baud_cnt <= baud_cnt + 1'b1;
                    end
                end

                default: state <= S_IDLE;
            endcase
        end
    end

endmodule
