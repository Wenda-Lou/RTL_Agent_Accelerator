`default_nettype none

// Phase 6B formal environment for the promoted Tiny Tapeout wrapper.
//
// The promoted wrapper and the four frozen core RTL modules are instantiated
// unchanged.  Hierarchical references are resolved by Yosys' read_slang
// frontend, exactly as in the Phase 3A.1/3A.2/3A.3 environments.
//
// Environment assumptions: only an initial synchronous reset edge.  After that
// rst_n, ena, ui_in and uio_in (including all reserved bits) are completely
// unconstrained on every cycle.  No fairness or liveness assumptions are used.
module tt_wrapper_formal #(
    parameter int FIFO_DEPTH = 4
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       ena,
    input  wire [7:0] ui_in,
    input  wire [7:0] uio_in,
    output wire [7:0] uo_out,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe
);
    localparam logic [7:0] UIO_OE_EXPECTED = 8'b1111_1100;
    localparam int FIFO_COUNT_WIDTH = $clog2(FIFO_DEPTH + 1);

    // The actual promoted wrapper and its untouched frozen core.
    tt_um_wenda_siliconpilot #(
        .FIFO_DEPTH(FIFO_DEPTH)
    ) dut (
        .ui_in   (ui_in),
        .uo_out  (uo_out),
        .uio_in  (uio_in),
        .uio_out (uio_out),
        .uio_oe  (uio_oe),
        .ena     (ena),
        .clk     (clk),
        .rst_n   (rst_n)
    );

    // Direct hierarchical observations.  These are aliases of the DUT's own
    // signals, not a second implementation.
    wire        wr_en;
    wire        rd_en;
    wire        wr_ready;
    wire        rd_valid;
    wire        in_frame_start;
    wire        out_byte0;
    wire        core_in_valid;
    wire [63:0] core_in_data;
    wire        core_in_ready;
    wire        core_out_valid;
    wire        core_out_ready;
    wire [17:0] core_out_data;
    wire [2:0]  wr_idx_q;
    wire [1:0]  rd_idx_q;
    wire        in_buf_valid_q;
    wire [63:0] in_buf_q;
    wire [7:0]  selected_byte;
    wire        core_stage1_valid;
    wire        core_stage2_valid;
    wire        core_advance;
    wire [FIFO_COUNT_WIDTH-1:0] core_fifo_count;

    assign wr_en = dut.wr_en;
    assign rd_en = dut.rd_en;
    assign wr_ready = dut.wr_ready;
    assign rd_valid = dut.rd_valid;
    assign in_frame_start = dut.in_frame_start;
    assign out_byte0 = dut.out_byte0;
    assign core_in_valid = dut.core_in_valid;
    assign core_in_data = dut.core_in_data;
    assign core_in_ready = dut.core_in_ready;
    assign core_out_valid = dut.core_out_valid;
    assign core_out_ready = dut.core_out_ready;
    assign core_out_data = dut.core_out_data;
    assign wr_idx_q = dut.wr_idx_q;
    assign rd_idx_q = dut.rd_idx_q;
    assign in_buf_valid_q = dut.in_buf_valid_q;
    assign in_buf_q = dut.in_buf_q;
    assign selected_byte = dut.selected_byte;
    assign core_stage1_valid = dut.u_core.stage1_valid;
    assign core_stage2_valid = dut.u_core.stage2_valid;
    assign core_advance = dut.u_core.advance;
    assign core_fifo_count = dut.u_core.u_output_fifo.count;

    // Pin-level host handshakes.
    wire host_write_fire;
    wire host_read_fire;
    assign host_write_fire = wr_en && wr_ready;
    assign host_read_fire = rd_en && rd_valid;

    wire [17:0] core_out_data_18;
    assign core_out_data_18 = core_out_data;

    // Initialized history and pin-level transaction monitors.
    logic       f_past_valid = 1'b0;
    logic [2:0] f_wr_idx = 3'd0;
    logic       f_in_buf_valid = 1'b0;
    logic [1:0] f_rd_idx = 2'd0;
    logic [3:0] f_accepted_bytes_since_reset = 4'd0;
    logic       f_result_seen = 1'b0;
    logic       f_reset_mid_frame_seen = 1'b0;

    always_ff @(posedge clk) begin
        f_past_valid <= 1'b1;

        if (!rst_n) begin
            f_wr_idx <= 3'd0;
            f_in_buf_valid <= 1'b0;
            f_rd_idx <= 2'd0;
            f_accepted_bytes_since_reset <= 4'd0;
        end else begin
            if (host_write_fire) begin
                if (f_accepted_bytes_since_reset < 4'd8) begin
                    f_accepted_bytes_since_reset <= f_accepted_bytes_since_reset + 4'd1;
                end
                if (!f_in_buf_valid) begin
                    if (f_wr_idx == 3'd7) begin
                        f_wr_idx <= 3'd0;
                        f_in_buf_valid <= 1'b1;
                    end else begin
                        f_wr_idx <= f_wr_idx + 3'd1;
                    end
                end
            end
            if (f_in_buf_valid && core_in_valid && core_in_ready) begin
                f_in_buf_valid <= 1'b0;
            end
            if (host_read_fire) begin
                if (f_rd_idx == 2'd2) begin
                    f_rd_idx <= 2'd0;
                end else begin
                    f_rd_idx <= f_rd_idx + 2'd1;
                end
            end
        end

        if (core_out_valid) begin
            f_result_seen <= 1'b1;
        end
        if (!rst_n && (f_wr_idx != 3'd0)) begin
            f_reset_mid_frame_seen <= 1'b1;
        end
    end

    always_ff @(posedge clk) begin
        // Initial synchronous reset edge; every later cycle is unrestricted.
        if (!f_past_valid) begin
            A_initial_reset: assume (!rst_n);
        end

        // ------------------------------------------------------------------
        // Always-true frozen-contract output properties.
        // ------------------------------------------------------------------
        A01_uio_oe_constant:
            assert (uio_oe == UIO_OE_EXPECTED);
        A02_uio_out_low_bits_zero:
            assert (uio_out[1:0] == 2'b00);
        A03_uio_out_pin_map:
            assert (uio_out == {in_buf_valid_q, core_in_ready, out_byte0,
                                in_frame_start, rd_valid, wr_ready, 2'b00});
        A04_wr_ready_equation:
            assert (wr_ready == (rst_n && ena && !in_buf_valid_q));
        A05_rd_valid_equation:
            assert (rd_valid == (rst_n && ena && core_out_valid));
        A06_in_frame_start_equation:
            assert (in_frame_start == (wr_ready && (wr_idx_q == 3'd0)));
        A07_out_byte0_equation:
            assert (out_byte0 == (rd_valid && (rd_idx_q == 2'd0)));
        A08_core_input_aliases:
            assert ((core_in_valid == in_buf_valid_q) &&
                    (core_in_data == in_buf_q));
        A25_invalid_core_output_is_zero:
            assert (!core_out_valid -> (uo_out == 8'h00));

        // Byte-slice and sign-extension contract for valid core output.
        if (core_out_valid) begin
            if (rd_idx_q == 2'd0) begin
                A26a_byte0_is_result_lsb: assert (uo_out == core_out_data_18[7:0]);
            end
            if (rd_idx_q == 2'd1) begin
                A26b_byte1_is_result_mid: assert (uo_out == core_out_data_18[15:8]);
            end
            if (rd_idx_q == 2'd2) begin
                A26c_byte2_sign_extends_int18:
                    assert (uo_out == {{6{core_out_data_18[17]}},
                                       core_out_data_18[17:16]});
            end
        end

        if (f_past_valid) begin
            // Pin-level monitors must agree with the wrapper's own state.
            A09_monitor_wr_idx_equiv:
                assert (f_wr_idx == wr_idx_q);
            A10_monitor_in_buf_valid_equiv:
                assert (f_in_buf_valid == in_buf_valid_q);
            A11_monitor_rd_idx_equiv:
                assert (f_rd_idx == rd_idx_q);

            // Before the first completed frame the saturating accepted-byte
            // monitor equals the host write index.  This is the inductive
            // link between pin-level accepted writes and the wrapper's write
            // phase register.
            A12a_accepted_byte_monitor_relation:
                assert ((f_accepted_bytes_since_reset < 4'd8) ->
                        (f_accepted_bytes_since_reset == {1'b0, f_wr_idx}));
            A12b_accepted_byte_monitor_bound:
                assert (f_accepted_bytes_since_reset <= 4'd8);
            A12c_no_frame_valid_before_eight_bytes:
                assert ((f_accepted_bytes_since_reset < 4'd8) ->
                        !f_in_buf_valid);

            // No core input valid before eight accepted host bytes.
            A12_no_core_valid_before_frame:
                assert (core_in_valid ->
                        (f_in_buf_valid && (f_wr_idx == 3'd0) &&
                         (f_accepted_bytes_since_reset == 4'd8)));
            A09b_core_in_valid_only_after_frame:
                assert (core_in_valid -> (in_buf_valid_q && (wr_idx_q == 3'd0)));
            A10b_rd_idx_bounds:
                assert (rd_idx_q <= 2'd2);

            // A stalled core input offer must remain valid and stable unless
            // the current cycle resets the wrapper.
            if ($past(rst_n) && $past(core_in_valid) && !$past(core_in_ready) && rst_n) begin
                A13_core_input_stall_valid_stable: assert (core_in_valid);
                A14_core_input_stall_data_stable:
                    assert (core_in_data == $past(core_in_data));
            end

            // The core FIFO may be popped only by the third (byte-2) read
            // handshake, which is exactly the byte-2 read transfer.
            A15_core_out_ready_only_byte2_handshake:
                assert (!core_out_ready ||
                        (rd_valid && rd_en && (f_rd_idx == 2'd2) &&
                         (rd_idx_q == 2'd2)));
            A15b_core_out_ready_equation:
                assert (core_out_ready ==
                        (rd_valid && rd_en && (rd_idx_q == 2'd2)));

            // A sampled reset edge clears all three host-visible control
            // registers (the data register is deliberately not reset).
            if (!$past(rst_n)) begin
                A16_reset_clears_wr_idx: assert (wr_idx_q == 3'd0);
                A17_reset_clears_rd_idx: assert (rd_idx_q == 2'd0);
                A18_reset_clears_in_buf_valid: assert (!in_buf_valid_q);
            end

            // Host handshakes are isolated while ena is low or rst_n is low.
            if (!rst_n || !ena) begin
                A19_ena_or_reset_masks_host_handshake:
                    assert (!wr_ready && !rd_valid && !in_frame_start &&
                            !out_byte0 && !core_out_ready);
            end

            // A full input holding buffer refuses host writes.
            A20_busy_write_refused:
                assert (in_buf_valid_q -> !wr_ready);

            // Write/read phase indices only move on their pin-level
            // handshake and only clear on a sampled reset edge.
            if ($past(rst_n) && rst_n) begin
                if (!$past(host_write_fire)) begin
                    A21_wr_idx_holds_without_handshake:
                        assert (wr_idx_q == $past(wr_idx_q));
                end
                if (!$past(host_read_fire)) begin
                    A22_rd_idx_holds_without_handshake:
                        assert (rd_idx_q == $past(rd_idx_q));
                end
                if ($past(core_in_valid) && $past(core_in_ready)) begin
                    A23_core_handoff_clears_input_buffer:
                        assert (!in_buf_valid_q);
                end
            end
        end

        // ------------------------------------------------------------------
        // Non-vacuity and reachability covers.
        // ------------------------------------------------------------------
        if (f_past_valid) begin
            C01_first_write_byte_accepted:
                cover (host_write_fire && (wr_idx_q == 3'd0));
            C02_frame_buffer_filled:
                cover (in_buf_valid_q);
            C03_core_input_handshake:
                cover (core_in_valid && core_in_ready);
            C04_core_input_stall:
                cover (core_in_valid && !core_in_ready);
            C05_core_result_valid:
                cover (core_out_valid);
            C06_read_byte0_handshake:
                cover (host_read_fire && (rd_idx_q == 2'd0));
            C07_read_byte1_handshake:
                cover (host_read_fire && (rd_idx_q == 2'd1));
            C08_read_byte2_handshake_pops:
                cover (host_read_fire && (rd_idx_q == 2'd2) && core_out_ready);
            C09_ena_low_blocks_pending_result:
                cover (!ena && core_out_valid && !rd_valid && !wr_ready);
            C10_busy_write_rejected:
                cover (in_buf_valid_q && uio_in[0] && !uio_out[2]);
            C11_mid_frame_reset_asserted:
                cover (!rst_n && (f_wr_idx != 3'd0));
            C12_six_frame_saturation:
                cover (core_fifo_count == FIFO_DEPTH[FIFO_COUNT_WIDTH-1:0] &&
                       core_stage2_valid && !core_stage1_valid &&
                       in_buf_valid_q && !core_advance && !wr_ready);
            C13_seventh_frame_refused:
                cover (in_buf_valid_q && !wr_ready && uio_in[0] &&
                       (wr_idx_q == 3'd0));
            C14_reset_after_a_result:
                cover (!rst_n && f_result_seen);
            C15_recovered_frame_after_reset:
                cover (rst_n && f_result_seen && f_reset_mid_frame_seen &&
                       core_out_valid && rd_valid);
        end
    end
endmodule

`default_nettype wire
