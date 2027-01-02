# One-shot Vivado project creation + XSim behavioral simulation script
# for SiliconPilot-V on ZCU102 (xczu9eg-ffvb1156-2-e).
#
# Run in batch mode from the repository root:
#   vivado -mode batch -source fpga/zcu102/create_vivado_project.tcl
# Or open the GUI after creation:
#   vivado fpga/zcu102/vivado_proj/zcu102_siliconpilot.xpr

set script_dir [file dirname [file normalize [info script]]]
set repo_root  [file normalize [file join $script_dir ".." ".."]]
set proj_dir   [file join $script_dir "vivado_proj"]
set proj_name  "zcu102_siliconpilot"
set part_name  "xczu9eg-ffvb1156-2-e"

create_project -force $proj_name $proj_dir -part $part_name

# Frozen ASIC core + D-09-A4 wrapper (UNMODIFIED)
add_files -fileset sources_1 [list \
    [file join $repo_root "rtl" "sync_fifo.sv"] \
    [file join $repo_root "rtl" "int8_multiply_lanes.sv"] \
    [file join $repo_root "rtl" "dot_product_add_tree.sv"] \
    [file join $repo_root "rtl" "dot_product_top.sv"] \
    [file join $repo_root "asic" "rtl" "tt_um_wenda_siliconpilot.sv"] \
    [file join $script_dir "uart_rx.sv"] \
    [file join $script_dir "uart_tx.sv"] \
    [file join $script_dir "zcu102_siliconpilot_top.sv"] \
]
set_property file_type SystemVerilog [get_files *.sv]
set_property top zcu102_siliconpilot_top [get_filesets sources_1]

# Pin constraints template (fill in verified ZCU102 Master XDC pins before impl)
add_files -fileset constrs_1 [list \
    [file join $script_dir "zcu102_pins_template.xdc"] \
]

# Self-checking UART testbench
add_files -fileset sim_1 [list \
    [file join $script_dir "tb_zcu102_siliconpilot.sv"] \
]
set_property file_type SystemVerilog [get_files -of_objects [get_filesets sim_1] *.sv]
set_property top tb_zcu102_siliconpilot [get_filesets sim_1]
set_property -name {xsim.simulate.runtime} -value {all} -objects [get_filesets sim_1]

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

puts "INFO: Project created at [file join $proj_dir ${proj_name}.xpr]"
puts "INFO: Launching Vivado XSim behavioral simulation..."
launch_simulation
puts "INFO: Vivado XSim simulation finished."
