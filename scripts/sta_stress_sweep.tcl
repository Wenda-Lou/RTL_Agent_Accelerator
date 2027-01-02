# Reusable OpenSTA post-route stress-sweep script for SiliconPilot-V.
# Reads a finalized gate-level netlist + SPEF + target-PDK Liberty file,
# applies parameterized timing constraints matching LibreLane's post-PnR SDC
# (plus optional derate, uncertainty, load, and I/O delay overrides), and
# writes machine-parseable reports for a single (pdk, corner, sweep_point).
#
# Required environment variables:
#   DESIGN_NAME      Top module name (tt_um_wenda_siliconpilot)
#   LIB_FILE         Target-PDK standard cell Liberty (.lib)
#   NETLIST_FILE     Post-route gate-level Verilog netlist (.nl.v)
#   SPEF_FILE        Extracted parasitics (.spef)
#   CLOCK_PORT       Clock port name (clk)
#   CLOCK_PERIOD     Clock period in ns
#   CLOCK_TRANSITION Clock transition in ns (baseline: 0.15)
#   CLOCK_UNCERT     Clock uncertainty in ns (baseline: 0.25)
#   IO_DELAY_NS      Input/output delay in ns (baseline: 0.20 * CLOCK_PERIOD)
#   OUTPUT_LOAD_PF   Output pin load in pF (baseline: 0.006 for IHP / check SDC)
#   DRIVING_CELL     Data-input driving cell (e.g. sky130_fd_sc_hd__inv_2)
#   DRIVING_PIN      Data-input driving cell output pin (e.g. Y)
#   CLK_DRIVING_CELL Clock-port driving cell (e.g. sky130_fd_sc_hd__clkinv_2)
#   CLK_DRIVING_PIN  Clock-port driving cell output pin (e.g. Y)
#   DERATE_EARLY     Early timing derate factor (baseline: 0.95)
#   DERATE_LATE      Late timing derate factor (baseline: 1.05)
#   MAX_FANOUT       Max fanout constraint (baseline: 10.0)
#   MAX_TRANSITION   Optional max transition constraint in ns (SKY: 0.75)
#   MAX_CAPACITANCE  Optional max capacitance constraint in pF (SKY: 0.2)
#   OUT_PREFIX       Output file prefix (creates .summary.txt, .max.rpt, .min.rpt, .viol.rpt)

proc env_req {name} {
    if {![info exists ::env($name)] || $::env($name) eq ""} {
        puts stderr "ERROR: missing required env var $name"
        exit 2
    }
    return $::env($name)
}

proc env_opt {name} {
    if {[info exists ::env($name)]} {
        return $::env($name)
    }
    return ""
}

set design_name      [env_req DESIGN_NAME]
set lib_file         [env_req LIB_FILE]
set netlist_file     [env_req NETLIST_FILE]
set spef_file        [env_req SPEF_FILE]
set clock_port       [env_req CLOCK_PORT]
set clock_period     [expr {double([env_req CLOCK_PERIOD])}]
set clock_transition [expr {double([env_req CLOCK_TRANSITION])}]
set clock_uncert     [expr {double([env_req CLOCK_UNCERT])}]
set io_delay_ns      [expr {double([env_req IO_DELAY_NS])}]
set output_load_pf   [expr {double([env_req OUTPUT_LOAD_PF])}]
set driving_cell     [env_req DRIVING_CELL]
set driving_pin      [env_req DRIVING_PIN]
set clk_driving_cell [env_req CLK_DRIVING_CELL]
set clk_driving_pin  [env_req CLK_DRIVING_PIN]
set derate_early     [expr {double([env_req DERATE_EARLY])}]
set derate_late      [expr {double([env_req DERATE_LATE])}]
set max_fanout       [expr {double([env_req MAX_FANOUT])}]
set max_transition   [env_opt MAX_TRANSITION]
set max_capacitance  [env_opt MAX_CAPACITANCE]
set out_prefix       [env_req OUT_PREFIX]

set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um
read_liberty $lib_file
read_verilog $netlist_file
link_design $design_name
read_spef $spef_file

# Apply parameterized constraints matching LibreLane post-PnR SDC.
create_clock -name clk -period $clock_period [get_ports $clock_port]
set_clock_transition $clock_transition [get_clocks {clk}]
set_clock_uncertainty $clock_uncert [get_clocks {clk}]
set_propagated_clock [get_clocks {clk}]

set data_inputs [remove_from_collection [all_inputs] [get_ports $clock_port]]
set_input_delay $io_delay_ns -clock [get_clocks {clk}] -add_delay $data_inputs
set_output_delay $io_delay_ns -clock [get_clocks {clk}] -add_delay [all_outputs]

set_load -pin_load $output_load_pf [all_outputs]
set_driving_cell -lib_cell $driving_cell -pin $driving_pin \
    -input_transition_rise 0.0000 -input_transition_fall 0.0000 $data_inputs
set_driving_cell -lib_cell $clk_driving_cell -pin $clk_driving_pin \
    -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports $clock_port]

set_timing_derate -early $derate_early
set_timing_derate -late $derate_late
if {$max_transition ne ""} {
    set_max_transition [expr {double($max_transition)}] [current_design]
}
if {$max_capacitance ne ""} {
    set_max_capacitance [expr {double($max_capacitance)}] [current_design]
}
set_max_fanout $max_fanout [current_design]

# Capture human-readable detailed reports for worst setup/hold paths and DRV violators.
report_checks -path_delay max -format full_clock_expanded -group_path_count 1 -digits 4 \
    > "${out_prefix}.max.rpt"
report_checks -path_delay min -format full_clock_expanded -group_path_count 1 -digits 4 \
    > "${out_prefix}.min.rpt"
report_check_types -max_slew -max_capacitance -max_fanout -violators -digits 4 \
    > "${out_prefix}.viol.rpt"

# Write compact summary values via OpenSTA's standard report commands.
set fh [open "${out_prefix}.summary.txt" w]
puts $fh "design=$design_name"
puts $fh "clock_period=$clock_period"
puts $fh "clock_uncert=$clock_uncert"
puts $fh "io_delay_ns=$io_delay_ns"
puts $fh "output_load_pf=$output_load_pf"
puts $fh "derate_early=$derate_early"
puts $fh "derate_late=$derate_late"
close $fh

report_worst_slack -max -digits 6 >> "${out_prefix}.summary.txt"
report_wns -digits 6 >> "${out_prefix}.summary.txt"
report_tns -digits 6 >> "${out_prefix}.summary.txt"
report_worst_slack -min -digits 6 >> "${out_prefix}.summary.txt"

exit 0
