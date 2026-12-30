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

redirect [file join $out checks_max.rpt]  { report_checks -path_delay max -digits 4 }
redirect [file join $out wns.rpt]         { report_wns -max -digits 6 }
redirect [file join $out tns.rpt]         { report_tns -max -digits 6 }
redirect [file join $out worst_slack.rpt] { report_worst_slack -max -digits 6 }
exit
