# ZCU102 (xczu9eg-ffvb1156-2-e) pin-constraint template for
# zcu102_siliconpilot_top.
#
# IMPORTANT: Do NOT guess pin numbers! Copy the exact PACKAGE_PIN and IOSTANDARD
# values from the official AMD/Xilinx ZCU102 Master XDC for YOUR board revision
# (Rev 1.0 vs Rev 1.1) before running implementation.
#
# Typical ZCU102 sources to map:
#   - clk_50m   : Output of Vivado Clocking Wizard (MMCM) fed by USER_SI570 (300 MHz)
#                 or CLK_125 (125 MHz) differential pair on ZCU102.
#   - sys_rst   : ~mmcm_locked | synchronized CPU_RESET button.
#   - uart_rx_i : ZCU102 PL USB-UART RX (FT4232HL Channel, NOT PS MIO UART0/1),
#                 OR a PMOD USB-UART adapter.
#   - uart_tx_o : ZCU102 PL USB-UART TX (same channel as uart_rx_i).
#   - led_o[7:0]: ZCU102 GPIO_LED_0 .. GPIO_LED_7 (LVCMOS33).

# Example clock constraint (if driving clk_50m directly from a top-level port):
# create_clock -period 20.000 -name clk_50m [get_ports clk_50m]

# TODO: Fill in exact verified PACKAGE_PIN and IOSTANDARD lines from ZCU102 Master XDC:
# set_property -dict {PACKAGE_PIN <PIN> IOSTANDARD LVCMOS33} [get_ports uart_rx_i]
# set_property -dict {PACKAGE_PIN <PIN> IOSTANDARD LVCMOS33} [get_ports uart_tx_o]
# set_property -dict {PACKAGE_PIN <PIN> IOSTANDARD LVCMOS33} [get_ports {led_o[0]}]
# ...
# set_property -dict {PACKAGE_PIN <PIN> IOSTANDARD LVCMOS33} [get_ports {led_o[7]}]
