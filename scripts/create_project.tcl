# Recreates the Vivado project for the EDGE ZYNQ board.
# Usage (from the repository root):  vivado -mode batch -source scripts/create_project.tcl
# NOTE: not tested on every Vivado version - if the clocking wizard step complains, create
#       clk_wiz_0 by hand in the IP Catalog (settings are in the README) and re-run the rest.

set proj_name  fpga_gpu
set proj_dir   [file normalize ./vivado_project]
set part       xc7z010clg400-1

create_project $proj_name $proj_dir -part $part -force

add_files -fileset sources_1 [glob ./rtl/*.v]
add_files -fileset constrs_1 ./constraints/edge_zynq.xdc
add_files -fileset sim_1     ./sim/tb_fpga_top.sv
set_property file_type SystemVerilog [get_files tb_fpga_top.sv]

# Clocking wizard: 50 MHz in -> clk_gpu 50 MHz, clk_pixel 25 MHz, active-low resetn
create_ip -name clk_wiz -vendor xilinx.com -library ip -module_name clk_wiz_0
set_property -dict [list \
    CONFIG.PRIM_IN_FREQ {50.000} \
    CONFIG.CLKOUT1_USED {true} CONFIG.CLKOUT2_USED {true} \
    CONFIG.CLK_OUT1_PORT {clk_gpu} CONFIG.CLK_OUT2_PORT {clk_pixel} \
    CONFIG.CLKOUT1_REQUESTED_OUT_FREQ {50.000} CONFIG.CLKOUT2_REQUESTED_OUT_FREQ {25.000} \
    CONFIG.USE_RESET {true} CONFIG.RESET_TYPE {ACTIVE_LOW} CONFIG.RESET_PORT {resetn} \
    CONFIG.USE_LOCKED {true} \
] [get_ips clk_wiz_0]
generate_target all [get_ips clk_wiz_0]

set_property top fpga_top [current_fileset]
set_property top tb_fpga_top [get_filesets sim_1]
update_compile_order -fileset sources_1
puts "Project created in $proj_dir"
