# Run with OpenSTA (sta) from repository root. Requires PHASE5_LIBERTY,
# PHASE5_NETLIST, PHASE5_SDC, and PHASE5_REPORT_DIR environment variables.
set liberty $env(PHASE5_LIBERTY)
set netlist $env(PHASE5_NETLIST)
set sdc $env(PHASE5_SDC)
set out $env(PHASE5_REPORT_DIR)
file mkdir $out

read_liberty $liberty
read_verilog $netlist
link_design dot_product_top
read_sdc $sdc

report_checks -path_delay max -digits 4 > [file join $out checks_max.rpt]
report_wns -max -digits 6 > [file join $out wns.rpt]
report_tns -max -digits 6 > [file join $out tns.rpt]
# report_wns clamps positive slack to zero; worst_slack preserves the actual
# positive margin needed to bracket Fmax. All three are genuine OpenSTA reports.
report_worst_slack -max -digits 6 > [file join $out worst_slack.rpt]
exit
