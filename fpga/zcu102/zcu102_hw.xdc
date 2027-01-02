# Verified ZCU102 (xczu9eg-ffvb1156-2-e) constraints
# Source: E:/2026.1/Vivado/data/xhub/boards/XilinxBoardStore/boards/Xilinx/zcu102/3.4/{part0_pins.xml,board.xml}

# 300 MHz differential system clock (user_si570_sysclk)
set_property -dict {PACKAGE_PIN AL8 IOSTANDARD DIFF_SSTL12} [get_ports sysclk_300_p]
set_property -dict {PACKAGE_PIN AL7 IOSTANDARD DIFF_SSTL12} [get_ports sysclk_300_n]
create_clock -period 3.333 -name sysclk_300 [get_ports sysclk_300_p]

# Active-high pushbutton reset (CPU_RESET)
set_property -dict {PACKAGE_PIN AM13 IOSTANDARD LVCMOS33} [get_ports cpu_reset]
set_false_path -from [get_ports cpu_reset]

# PL USB-UART via CP2108 (uart2_pl)
set_property -dict {PACKAGE_PIN E13 IOSTANDARD LVCMOS33} [get_ports uart_rx_i]
set_property -dict {PACKAGE_PIN F13 IOSTANDARD LVCMOS33} [get_ports uart_tx_o]
set_false_path -from [get_ports uart_rx_i]
set_false_path -to   [get_ports uart_tx_o]

# User LEDs (GPIO_LED_0_LS .. GPIO_LED_7_LS)
set_property -dict {PACKAGE_PIN AG14 IOSTANDARD LVCMOS33} [get_ports {led_o[0]}]
set_property -dict {PACKAGE_PIN AF13 IOSTANDARD LVCMOS33} [get_ports {led_o[1]}]
set_property -dict {PACKAGE_PIN AE13 IOSTANDARD LVCMOS33} [get_ports {led_o[2]}]
set_property -dict {PACKAGE_PIN AJ14 IOSTANDARD LVCMOS33} [get_ports {led_o[3]}]
set_property -dict {PACKAGE_PIN AJ15 IOSTANDARD LVCMOS33} [get_ports {led_o[4]}]
set_property -dict {PACKAGE_PIN AH13 IOSTANDARD LVCMOS33} [get_ports {led_o[5]}]
set_property -dict {PACKAGE_PIN AH14 IOSTANDARD LVCMOS33} [get_ports {led_o[6]}]
set_property -dict {PACKAGE_PIN AL12 IOSTANDARD LVCMOS33} [get_ports {led_o[7]}]
set_false_path -to [get_ports {led_o[*]}]

# Bitstream options for ZCU102
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
