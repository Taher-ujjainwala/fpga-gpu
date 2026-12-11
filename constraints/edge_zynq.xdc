## EDGE ZYNQ (Invent Logics) - constraints for the GPU design.
## Pins taken from the board's master XDC (rev 2.1).

## 50 MHz PL clock
set_property -dict { PACKAGE_PIN U18 IOSTANDARD LVCMOS33 } [get_ports { sys_clk }];
create_clock -period 20.000 -name sys_clk_pin -waveform {0.000 10.000} [get_ports { sys_clk }];
## Only if Vivado reports a clock-placement error for sys_clk, uncomment:
#set_property CLOCK_DEDICATED_ROUTE FALSE [get_nets -of_objects [get_ports sys_clk]]

## Push buttons (pressed = 1, 10k pull-downs on the board)
set_property -dict { PACKAGE_PIN V15 IOSTANDARD LVCMOS33 } [get_ports { btn_rst  }]; # SW5 = reset
set_property -dict { PACKAGE_PIN W15 IOSTANDARD LVCMOS33 } [get_ports { btn_dump }]; # SW7 = frame dump

## LEDs (1 = on)
set_property -dict { PACKAGE_PIN R16 IOSTANDARD LVCMOS33 } [get_ports { led[0] }]; # D4
set_property -dict { PACKAGE_PIN R17 IOSTANDARD LVCMOS33 } [get_ports { led[1] }]; # D5
set_property -dict { PACKAGE_PIN T17 IOSTANDARD LVCMOS33 } [get_ports { led[2] }]; # D6
set_property -dict { PACKAGE_PIN R18 IOSTANDARD LVCMOS33 } [get_ports { led[3] }]; # D7

## UART via an EXTERNAL 3.3 V USB-serial adapter on expansion connector J13.
## The on-board USB-UART goes to the ARM (PS) side and is not reachable from the PL.
##   adapter TX  -> J13 pin 5 (J20)  = FPGA uart_rx
##   adapter RX  <- J13 pin 6 (H20)  = FPGA uart_tx
##   adapter GND -> J13 pin 4 (GND)      (do NOT connect adapter VCC/5V)
set_property -dict { PACKAGE_PIN J20 IOSTANDARD LVCMOS33 PULLUP true } [get_ports { uart_rx }];
set_property -dict { PACKAGE_PIN H20 IOSTANDARD LVCMOS33 } [get_ports { uart_tx }];

## VGA, 12-bit, connector P1
set_property -dict { PACKAGE_PIN G18 IOSTANDARD LVCMOS33 } [get_ports { vga_hsync }];
set_property -dict { PACKAGE_PIN G17 IOSTANDARD LVCMOS33 } [get_ports { vga_vsync }];
set_property -dict { PACKAGE_PIN E18 IOSTANDARD LVCMOS33 } [get_ports { vga_r[0] }];
set_property -dict { PACKAGE_PIN E19 IOSTANDARD LVCMOS33 } [get_ports { vga_r[1] }];
set_property -dict { PACKAGE_PIN F16 IOSTANDARD LVCMOS33 } [get_ports { vga_r[2] }];
set_property -dict { PACKAGE_PIN F17 IOSTANDARD LVCMOS33 } [get_ports { vga_r[3] }];
set_property -dict { PACKAGE_PIN E17 IOSTANDARD LVCMOS33 } [get_ports { vga_g[0] }];
set_property -dict { PACKAGE_PIN D18 IOSTANDARD LVCMOS33 } [get_ports { vga_g[1] }];
set_property -dict { PACKAGE_PIN D19 IOSTANDARD LVCMOS33 } [get_ports { vga_g[2] }];
set_property -dict { PACKAGE_PIN D20 IOSTANDARD LVCMOS33 } [get_ports { vga_g[3] }];
set_property -dict { PACKAGE_PIN C20 IOSTANDARD LVCMOS33 } [get_ports { vga_b[0] }];
set_property -dict { PACKAGE_PIN B20 IOSTANDARD LVCMOS33 } [get_ports { vga_b[1] }];
set_property -dict { PACKAGE_PIN B19 IOSTANDARD LVCMOS33 } [get_ports { vga_b[2] }];
set_property -dict { PACKAGE_PIN A20 IOSTANDARD LVCMOS33 } [get_ports { vga_b[3] }];
