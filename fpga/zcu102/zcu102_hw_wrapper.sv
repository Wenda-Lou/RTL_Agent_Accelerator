`timescale 1ns / 1ps

// Board-level ZCU102 wrapper for real bitstream & XSA generation.
// Uses verified ZCU102 Rev 1.0/1.1 pins (from Vivado zcu102/3.4 board XML):
//   - user_si570_sysclk_p/n (AL8/AL7, DIFF_SSTL12, 300 MHz) -> MMCME4_BASE -> 50 MHz
//   - cpu_reset (AM13, LVCMOS33, active-high)
//   - uart2_PL_RX (E13, LVCMOS33) / uart2_PL_TX (F13, LVCMOS33) via CP2108 USB-UART
//   - GPIO_LED_0..7 (AG14, AF13, AE13, AJ14, AJ15, AH13, AH14, AL12; LVCMOS33)
module zcu102_hw_wrapper (
    input  wire       sysclk_300_p,
    input  wire       sysclk_300_n,
    input  wire       cpu_reset,
    input  wire       uart_rx_i,
    output wire       uart_tx_o,
    output wire [7:0] led_o
);
    // Differential 300 MHz input buffer
    wire clk_300_ibuf;
    IBUFDS #(
        .DIFF_TERM  ("FALSE"),
        .IBUF_LOW_PWR("FALSE")
    ) u_ibufds_sysclk (
        .I (sysclk_300_p),
        .IB(sysclk_300_n),
        .O (clk_300_ibuf)
    );

    // 300 MHz * 4 / 1 = 1200 MHz VCO; 1200 / 24 = 50.000 MHz
    wire clk_fb_raw, clk_fb;
    wire clk_50m_raw, clk_50m;
    wire mmcm_locked;

    MMCME4_BASE #(
        .BANDWIDTH       ("OPTIMIZED"),
        .CLKIN1_PERIOD   (3.333),
        .DIVCLK_DIVIDE   (1),
        .CLKFBOUT_MULT_F (4.0),
        .CLKOUT0_DIVIDE_F(24.0),
        .CLKOUT0_PHASE   (0.0),
        .CLKOUT0_DUTY_CYCLE(0.5)
    ) u_mmcm_50m (
        .CLKIN1  (clk_300_ibuf),
        .RST     (1'b0),
        .PWRDWN  (1'b0),
        .CLKFBIN (clk_fb),
        .CLKFBOUT(clk_fb_raw),
        .CLKOUT0 (clk_50m_raw),
        .LOCKED  (mmcm_locked)
    );

    BUFG u_bufg_fb (
        .I(clk_fb_raw),
        .O(clk_fb)
    );

    BUFG u_bufg_50m (
        .I(clk_50m_raw),
        .O(clk_50m)
    );

    // Synchronize active-high reset to clk_50m
    reg [2:0] rst_sync_q = 3'b111;
    always @(posedge clk_50m or negedge mmcm_locked) begin
        if (!mmcm_locked) begin
            rst_sync_q <= 3'b111;
        end else begin
            rst_sync_q <= {rst_sync_q[1:0], cpu_reset};
        end
    end
    wire sys_rst = rst_sync_q[2];

    // Core PL UART bridge wrapping untouched tt_um_wenda_siliconpilot (D-09-A4)
    zcu102_siliconpilot_top #(
        .CLK_HZ(50_000_000),
        .BAUD  (115_200)
    ) u_bridge (
        .clk_50m  (clk_50m),
        .sys_rst  (sys_rst),
        .uart_rx_i(uart_rx_i),
        .uart_tx_o(uart_tx_o),
        .led_o    (led_o)
    );
endmodule
