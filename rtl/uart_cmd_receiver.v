`timescale 1ns / 1ps

// 6-byte command packet (backward compatible with the old format for
// coordinates < 256):
//   byte0 : [5:0] opcode   [6] x0[8]   [7] x1_w[8]
//   byte1 : x0[7:0]
//   byte2 : y0
//   byte3 : x1_w[7:0]
//   byte4 : y1_h
//   byte5 : color
module uart_cmd_receiver #(
    parameter CLK_FREQ  = 50_000_000,
    parameter BAUD_RATE = 115_200
)(
    input  wire        clk_gpu,
    input  wire        rst_n,
    input  wire        uart_rx,

    output reg         cmd_start,
    output reg  [7:0]  cmd_op,
    output reg  [8:0]  cmd_x0,
    output reg  [7:0]  cmd_y0,
    output reg  [8:0]  cmd_x1_w,
    output reg  [7:0]  cmd_y1_h,
    output reg  [7:0]  cmd_color
);

    localparam CLKS_PER_BIT = CLK_FREQ / BAUD_RATE;
    localparam TIMEOUT_CLKS = CLK_FREQ / 100;      // 10 ms inter-byte timeout

    localparam S_RX_IDLE    = 3'd0,
               S_RX_START   = 3'd1,
               S_RX_DATA    = 3'd2,
               S_RX_STOP    = 3'd3,
               S_RX_RECOVER = 3'd4;

    reg [2:0]  rx_state;
    reg [15:0] clk_cnt;
    reg [2:0]  bit_idx;
    reg [7:0]  rx_byte;
    reg        rx_done;

    (* ASYNC_REG = "TRUE" *) reg rx_sync_1, rx_sync_2;
    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            rx_sync_1 <= 1'b1;
            rx_sync_2 <= 1'b1;
        end else begin
            rx_sync_1 <= uart_rx;
            rx_sync_2 <= rx_sync_1;
        end
    end

    // ---------------- Physical UART deserializer ----------------
    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            rx_state <= S_RX_IDLE;
            clk_cnt  <= 16'd0;
            bit_idx  <= 3'd0;
            rx_byte  <= 8'd0;
            rx_done  <= 1'b0;
        end else begin
            rx_done <= 1'b0;

            case (rx_state)
                S_RX_IDLE: begin
                    clk_cnt <= 16'd0;
                    bit_idx <= 3'd0;
                    if (rx_sync_2 == 1'b0)
                        rx_state <= S_RX_START;
                end

                S_RX_START: begin
                    if (clk_cnt == (CLKS_PER_BIT / 2)) begin
                        if (rx_sync_2 == 1'b0) begin
                            clk_cnt  <= 16'd0;
                            rx_state <= S_RX_DATA;
                        end else begin
                            rx_state <= S_RX_IDLE;   // glitch
                        end
                    end else begin
                        clk_cnt <= clk_cnt + 1'b1;
                    end
                end

                S_RX_DATA: begin
                    if (clk_cnt == CLKS_PER_BIT - 1) begin
                        clk_cnt          <= 16'd0;
                        rx_byte[bit_idx] <= rx_sync_2;
                        if (bit_idx == 3'd7) begin
                            bit_idx  <= 3'd0;
                            rx_state <= S_RX_STOP;
                        end else begin
                            bit_idx <= bit_idx + 1'b1;
                        end
                    end else begin
                        clk_cnt <= clk_cnt + 1'b1;
                    end
                end

                // Sample the stop bit at its centre; reject the byte on a framing error
                S_RX_STOP: begin
                    if (clk_cnt == CLKS_PER_BIT - 1) begin
                        clk_cnt <= 16'd0;
                        if (rx_sync_2) begin
                            rx_done  <= 1'b1;
                            rx_state <= S_RX_IDLE;
                        end else begin
                            rx_state <= S_RX_RECOVER;
                        end
                    end else begin
                        clk_cnt <= clk_cnt + 1'b1;
                    end
                end

                // Framing error: wait for the line to return high before listening again
                S_RX_RECOVER: begin
                    if (rx_sync_2) rx_state <= S_RX_IDLE;
                end

                default: rx_state <= S_RX_IDLE;
            endcase
        end
    end

    // ---------------- Packet assembler ----------------
    reg [2:0]  byte_count;
    reg [23:0] idle_cnt;
    reg [7:0]  packet_buf [0:4];

    // no reset needed for the storage array
    always @(posedge clk_gpu) begin
        if (rx_done && byte_count != 3'd5)
            packet_buf[byte_count] <= rx_byte;
    end

    always @(posedge clk_gpu or negedge rst_n) begin
        if (!rst_n) begin
            byte_count <= 3'd0;
            idle_cnt   <= 24'd0;
            cmd_start  <= 1'b0;
            cmd_op     <= 8'd0;
            cmd_x0     <= 9'd0;
            cmd_y0     <= 8'd0;
            cmd_x1_w   <= 9'd0;
            cmd_y1_h   <= 8'd0;
            cmd_color  <= 8'd0;
        end else begin
            cmd_start <= 1'b0;

            if (rx_done) begin
                idle_cnt <= 24'd0;
                if (byte_count == 3'd5) begin
                    byte_count <= 3'd0;
                    cmd_op     <= {2'b00, packet_buf[0][5:0]};
                    cmd_x0     <= {packet_buf[0][6], packet_buf[1]};
                    cmd_y0     <= packet_buf[2];
                    cmd_x1_w   <= {packet_buf[0][7], packet_buf[3]};
                    cmd_y1_h   <= packet_buf[4];
                    cmd_color  <= rx_byte;
                    cmd_start  <= 1'b1;
                end else begin
                    byte_count <= byte_count + 1'b1;
                end
            end else if (byte_count != 3'd0) begin
                // Resynchronize if a packet stalls mid-way (lost byte)
                if (idle_cnt == TIMEOUT_CLKS - 1) begin
                    byte_count <= 3'd0;
                    idle_cnt   <= 24'd0;
                end else begin
                    idle_cnt <= idle_cnt + 1'b1;
                end
            end
        end
    end

endmodule
