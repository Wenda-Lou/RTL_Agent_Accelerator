`timescale 1ns / 1ps

// ZCU102 PL-only UART bridge wrapping the UNTOUCHED frozen
// tt_um_wenda_siliconpilot (D-09-A4) and the four frozen rtl/*.sv files.
//
// Clocking note:
//   Feed a 50 MHz single-ended clock (`clk_50m`, e.g. from a Vivado Clocking
//   Wizard MMCM driven by ZCU102's USER_SI570 / CLK_125) and its active-high
//   synchronous reset (`sys_rst`, e.g. `~mmcm_locked | cpu_reset_sync`).
//
// DUT clock-gating/stepping note:
//   Because the host drives commands over 115200-baud UART while `clk_50m` runs
//   continuously, this bridge uses a gated single-cycle `dut_clk_en`? No! The
//   frozen wrapper has NO external clock-enable port on state updates when
//   `ena == 0` (its internal core continues advancing). To give the PC host
//   exact 1-cycle-per-STEP deterministic control WITHOUT modifying the frozen
//   RTL, we hold `dut_ena` as requested and drive a clean BUFGCE-equivalent
//   gated clock OR simple clock-pulse flop to the DUT in FPGA validation only.
//   In Vivado, `dut_clk` driven from a BUFGCE (`CE = dut_step_pulse`) gives
//   exact, glitch-free, cycle-accurate stepping of the frozen DUT at 50 MHz!
//
// UART 3-byte command -> 3-byte response protocol (8N1, 115200 baud):
//   0x01, ui_in, uio_in  : STEP 1 DUT clock cycle -> {0x01, uo_out, uio_out}
//   0x02, ctrl,  0x00    : SET_CTRL (ctrl[0]=rst_n, ctrl[1]=ena) -> {0xA2, uo_out, uio_out}
//   0x03, 0x00,  0x00    : PING -> {0x5A, uio_oe, {6'd0, dut_ena, dut_rst_n}}
//   0x04, n_cyc, 0x00    : RESET_PULSE (rst_n=0 for n_cyc cycles, min 1) -> {0xA4, uo_out, uio_out}

module zcu102_siliconpilot_top #(
    parameter int CLK_HZ = 50_000_000,
    parameter int BAUD   = 115_200
) (
    input  wire       clk_50m,
    input  wire       sys_rst,
    input  wire       uart_rx_i,
    output wire       uart_tx_o,
    output wire [7:0] led_o
);
    // UART RX / TX
    wire [7:0] rx_data;
    wire       rx_valid;
    reg  [7:0] tx_data_q;
    reg        tx_valid_q;
    wire       tx_ready;

    uart_rx #(
        .CLK_HZ(CLK_HZ),
        .BAUD  (BAUD)
    ) u_rx (
        .clk    (clk_50m),
        .rst    (sys_rst),
        .rx_i   (uart_rx_i),
        .data_o (rx_data),
        .valid_o(rx_valid)
    );

    uart_tx #(
        .CLK_HZ(CLK_HZ),
        .BAUD  (BAUD)
    ) u_tx (
        .clk    (clk_50m),
        .rst    (sys_rst),
        .data_i (tx_data_q),
        .valid_i(tx_valid_q),
        .ready_o(tx_ready),
        .tx_o   (uart_tx_o)
    );

    // DUT pin registers (all synchronous to clk_50m)
    (* mark_debug = "true" *) reg  [7:0] dut_ui_in_q;
    (* mark_debug = "true" *) reg  [7:0] dut_uio_in_q;
    (* mark_debug = "true" *) reg        dut_ena_q;
    (* mark_debug = "true" *) reg        dut_rst_n_q;

    (* mark_debug = "true" *) wire [7:0] dut_uo_out;
    (* mark_debug = "true" *) wire [7:0] dut_uio_out;
    (* mark_debug = "true" *) wire [7:0] dut_uio_oe;

    reg        dut_step_ce_q;
    wire       dut_clk;

`ifdef SYNTHESIS
    // Glitch-free Xilinx UltraScale+ global clock enable buffer.
    BUFGCE u_dut_clk_buf (
        .I (clk_50m),
        .CE(dut_step_ce_q),
        .O (dut_clk)
    );
`else
    // Glitch-free behavioral ICG matching BUFGCE (latches CE while clk_50m is low).
    reg ce_latched_q = 1'b0;
    always @(clk_50m or dut_step_ce_q) begin
        if (!clk_50m)
            ce_latched_q = dut_step_ce_q;
    end
    assign dut_clk = clk_50m & ce_latched_q;
`endif

    // Frozen, untouched D-09-A4 Tiny Tapeout wrapper.
    tt_um_wenda_siliconpilot #(
        .FIFO_DEPTH(4)
    ) u_dut (
        .ui_in  (dut_ui_in_q),
        .uo_out (dut_uo_out),
        .uio_in (dut_uio_in_q),
        .uio_out(dut_uio_out),
        .uio_oe (dut_uio_oe),
        .ena    (dut_ena_q),
        .clk    (dut_clk),
        .rst_n  (dut_rst_n_q)
    );

    // Command FSM
    localparam [2:0] ST_RX0       = 3'd0;
    localparam [2:0] ST_RX1       = 3'd1;
    localparam [2:0] ST_RX2       = 3'd2;
    localparam [2:0] ST_EXEC      = 3'd3;
    localparam [2:0] ST_STEP_WAIT = 3'd4;
    localparam [2:0] ST_TX0       = 3'd5;
    localparam [2:0] ST_TX1       = 3'd6;
    localparam [2:0] ST_TX2       = 3'd7;

    reg [2:0] state_q;
    reg [7:0] cmd0_q, cmd1_q, cmd2_q;
    reg [7:0] resp0_q, resp1_q, resp2_q;
    reg [7:0] step_rem_q;
    reg       rx_led_q;

    always @(posedge clk_50m) begin
        if (sys_rst) begin
            state_q       <= ST_RX0;
            cmd0_q        <= 8'd0;
            cmd1_q        <= 8'd0;
            cmd2_q        <= 8'd0;
            resp0_q       <= 8'd0;
            resp1_q       <= 8'd0;
            resp2_q       <= 8'd0;
            step_rem_q    <= 8'd0;
            tx_data_q     <= 8'd0;
            tx_valid_q    <= 1'b0;
            dut_ui_in_q   <= 8'd0;
            dut_uio_in_q  <= 8'd0;
            dut_ena_q     <= 1'b1;
            dut_rst_n_q   <= 1'b0;
            dut_step_ce_q <= 1'b0;
            rx_led_q      <= 1'b0;
        end else begin
            tx_valid_q    <= 1'b0;
            dut_step_ce_q <= 1'b0;

            case (state_q)
                ST_RX0: begin
                    if (rx_valid) begin
                        cmd0_q   <= rx_data;
                        rx_led_q <= ~rx_led_q;
                        state_q  <= ST_RX1;
                    end
                end

                ST_RX1: begin
                    if (rx_valid) begin
                        cmd1_q  <= rx_data;
                        state_q <= ST_RX2;
                    end
                end

                ST_RX2: begin
                    if (rx_valid) begin
                        cmd2_q  <= rx_data;
                        state_q <= ST_EXEC;
                    end
                end

                ST_EXEC: begin
                    case (cmd0_q)
                        8'h01: begin
                            // STEP: latch inputs, then emit 1 clean DUT clock edge.
                            dut_ui_in_q   <= cmd1_q;
                            dut_uio_in_q  <= cmd2_q;
                            dut_step_ce_q <= 1'b1;
                            step_rem_q    <= 8'd0;
                            state_q       <= ST_STEP_WAIT;
                        end

                        8'h02: begin
                            // SET_CTRL: update rst_n / ena without stepping clock,
                            // wait 1 cycle in ST_STEP_WAIT so combinational outputs reflect it.
                            dut_rst_n_q <= cmd1_q[0];
                            dut_ena_q   <= cmd1_q[1];
                            step_rem_q  <= 8'd0;
                            state_q     <= ST_STEP_WAIT;
                        end

                        8'h03: begin
                            // PING: verify link and constant uio_oe == 8'hFC.
                            resp0_q <= 8'h5A;
                            resp1_q <= dut_uio_oe;
                            resp2_q <= {6'd0, dut_ena_q, dut_rst_n_q};
                            state_q <= ST_TX0;
                        end

                        8'h04: begin
                            // RESET_PULSE: hold rst_n=0 for max(1, cmd1_q) cycles.
                            dut_rst_n_q   <= 1'b0;
                            dut_step_ce_q <= 1'b1;
                            step_rem_q    <= (cmd1_q == 8'd0) ? 8'd3 : (cmd1_q - 8'd1);
                            state_q       <= ST_STEP_WAIT;
                        end

                        default: begin
                            resp0_q <= 8'hEE;
                            resp1_q <= cmd0_q;
                            resp2_q <= 8'h00;
                            state_q <= ST_TX0;
                        end
                    endcase
                end

                ST_STEP_WAIT: begin
                    if (step_rem_q != 8'd0) begin
                        dut_step_ce_q <= 1'b1;
                        step_rem_q    <= step_rem_q - 8'd1;
                    end else begin
                        if (cmd0_q == 8'h04) begin
                            dut_rst_n_q <= 1'b1;
                            resp0_q     <= 8'hA4;
                        end else if (cmd0_q == 8'h02) begin
                            resp0_q     <= 8'hA2;
                        end else begin
                            resp0_q     <= 8'h01;
                        end
                        resp1_q <= dut_uo_out;
                        resp2_q <= dut_uio_out;
                        state_q <= ST_TX0;
                    end
                end

                ST_TX0: begin
                    if (tx_ready) begin
                        tx_data_q  <= resp0_q;
                        tx_valid_q <= 1'b1;
                        state_q    <= ST_TX1;
                    end
                end

                ST_TX1: begin
                    if (tx_ready && !tx_valid_q) begin
                        tx_data_q  <= resp1_q;
                        tx_valid_q <= 1'b1;
                        state_q    <= ST_TX2;
                    end
                end

                ST_TX2: begin
                    if (tx_ready && !tx_valid_q) begin
                        tx_data_q  <= resp2_q;
                        tx_valid_q <= 1'b1;
                        state_q    <= ST_RX0;
                    end
                end

                default: state_q <= ST_RX0;
            endcase
        end
    end

    // ZCU102 user LED status indicators
    assign led_o = {
        rx_led_q,
        dut_uio_out[7], // in_buf_valid_q
        dut_uio_out[6], // core_in_ready
        dut_uio_out[3], // rd_valid
        dut_uio_out[2], // wr_ready
        dut_ena_q,
        dut_rst_n_q,
        ~sys_rst
    };
endmodule
