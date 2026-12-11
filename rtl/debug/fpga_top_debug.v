`timescale 1ns / 1ps

// TEMPORARY bring-up design for the EDGE ZYNQ board. Add it to the project and right-click -> Set as Top;
// it has the same ports as fpga_top, so constraints.xdc works unchanged. Build, program, read the LEDs:
//   LED0 (D4) : blinks ~1.3 s period  -> 50 MHz clock + pins OK
//   LED1 (D5) : lights ~0.3 s whenever the UART RX pin sees activity
//   LED2 (D6) : follows the dump button SW7 (on while pressed)
//   LED3 (D7) : follows the reset button SW5 (on while pressed)
// uart_tx is wired to uart_rx (loopback): bytes sent from the PC come straight back.
module fpga_top_debug (
    input  wire        sys_clk,
    input  wire        btn_rst,
    input  wire        btn_dump,
    input  wire        uart_rx,
    output wire        uart_tx,

    output wire [3:0]  vga_r,
    output wire [3:0]  vga_g,
    output wire [3:0]  vga_b,
    output wire        vga_hsync,
    output wire        vga_vsync,

    output wire [3:0]  led
);

    reg [25:0] hb = 26'd0;
    always @(posedge sys_clk) hb <= hb + 1'b1;

    (* ASYNC_REG = "TRUE" *) reg [1:0] rx_sync = 2'b11;
    reg [23:0] stretch = 24'd0;
    always @(posedge sys_clk) begin
        rx_sync <= {rx_sync[0], uart_rx};
        if (rx_sync[1] == 1'b0)         stretch <= 24'hFFFFFF;
        else if (stretch != 24'd0)      stretch <= stretch - 1'b1;
    end

    assign led[0] = hb[25];
    assign led[1] = (stretch != 24'd0);
    assign led[2] = btn_dump;
    assign led[3] = btn_rst;

    assign uart_tx = uart_rx;

    assign vga_r = 4'd0;
    assign vga_g = 4'd0;
    assign vga_b = 4'd0;
    assign vga_hsync = 1'b1;
    assign vga_vsync = 1'b1;

endmodule
