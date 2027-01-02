# Build real ZCU102 bitstream (.bit) and hardware platform (.xsa)
# for SiliconPilot-V (frozen D-09-A4 tt_um_wenda_siliconpilot + PL UART bridge).
#
# Run:
#   E:\2026.1\Vivado\bin\vivado.bat -mode batch -nojournal -nolog -source fpga/zcu102/build_zcu102_bit_xsa.tcl

set script_dir [file dirname [file normalize [info script]]]
set repo_root  [file normalize [file join $script_dir ".." ".."]]
set proj_dir   [file join $script_dir "vivado_proj"]
set proj_name  "zcu102_siliconpilot"
set part_name  "xczu9eg-ffvb1156-2-e"
set out_dir    [file join $script_dir "out"]
file mkdir $out_dir

create_project -force $proj_name $proj_dir -part $part_name

# Frozen ASIC core + D-09-A4 wrapper (UNMODIFIED in repository).
# Vivado synth_design raises [Synth 8-6735] on `input logic` under
# `default_nettype none`. Stage a build-only copy of the 4 core files inside
# vivado_proj/rtl_vivado_compat/ with only that directive changed to `wire`
# (zero logic changes; repository rtl/*.sv stay byte-identical).
set compat_dir [file join $proj_dir "rtl_vivado_compat"]
file mkdir $compat_dir
set staged_rtl {}
foreach fname {sync_fifo.sv int8_multiply_lanes.sv dot_product_add_tree.sv dot_product_top.sv} {
    set src [file join $repo_root "rtl" $fname]
    set dst [file join $compat_dir $fname]
    set fh [open $src r]
    set text [read $fh]
    close $fh
    regsub -all {`default_nettype\s+none} $text {`default_nettype wire} text
    set ofh [open $dst w]
    puts -nonewline $ofh $text
    close $ofh
    lappend staged_rtl $dst
}

add_files -fileset sources_1 [concat $staged_rtl [list \
    [file join $repo_root "asic" "rtl" "tt_um_wenda_siliconpilot.sv"] \
    [file join $script_dir "uart_rx.sv"] \
    [file join $script_dir "uart_tx.sv"] \
    [file join $script_dir "zcu102_siliconpilot_top.sv"] \
    [file join $script_dir "zcu102_hw_wrapper.sv"] \
]]
set_property file_type SystemVerilog [get_files *.sv]
set_property top zcu102_hw_wrapper [get_filesets sources_1]

# Verified ZCU102 pin constraints
add_files -fileset constrs_1 [list \
    [file join $script_dir "zcu102_hw.xdc"] \
]

# Keep simulation testbench configured in sim_1
add_files -fileset sim_1 [list \
    [file join $script_dir "tb_zcu102_siliconpilot.sv"] \
]
set_property file_type SystemVerilog [get_files -of_objects [get_filesets sim_1] *.sv]
set_property top tb_zcu102_siliconpilot [get_filesets sim_1]

update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# Synthesis
launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] != "100%"} {
    error "Synthesis failed! Check synth_1 run log."
}

# Implementation + write_bitstream
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] != "100%"} {
    error "Implementation/write_bitstream failed! Check impl_1 run log."
}

# Open implemented design for reports + export .bit and .xsa
open_run impl_1
report_timing_summary -delay_type min_max -report_unconstrained -max_paths 5 \
    -file [file join $out_dir "timing_summary.rpt"]
report_utilization -file [file join $out_dir "utilization.rpt"]

set bit_src [file join $proj_dir "${proj_name}.runs" "impl_1" "zcu102_hw_wrapper.bit"]
set bit_dst [file join $out_dir "zcu102_siliconpilot.bit"]
file copy -force $bit_src $bit_dst

set xsa_dst [file join $out_dir "zcu102_siliconpilot.xsa"]
write_hw_platform -fixed -include_bit -force -file $xsa_dst

puts "========================================================="
puts "EXPORTED BIT: $bit_dst"
puts "EXPORTED XSA: $xsa_dst"
puts "========================================================="
