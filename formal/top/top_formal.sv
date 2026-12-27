`default_nettype none

// Phase 3A.2 formal environment for the actual rtl/dot_product_top.sv.
//
// The actual frozen accelerator top and all of its children are instantiated
// unchanged below.  Hierarchical references are resolved by read_slang; the
// runner audits every observed signal against the raw elaborated RTLIL.
//
// General environment assumptions (TIMING_MODE == 0):
//   A_initial_reset: the first sampled edge is a synchronous reset edge.
//   A_source_holds_valid/data: a stalled offered input is held until accepted
//       or reset; current rst_n=0 cancels the source obligation.
// No assumption restricts reset after the first edge, input data values,
// input bubbles, downstream out_ready, simultaneous handshakes or progress.
//
// TIMING_MODE == 1 is a separate conditional timing scenario.  Only that
// scenario assumes no reset after the initial edge, continuous in_valid and
// out_ready.  Its assumptions are not active in the general safety tasks.
module top_formal #(
    parameter int FIFO_DEPTH  = 4,
    parameter int TIMING_MODE = 0
) (
    input  logic               clk,
    input  logic               rst_n,
    input  logic               in_valid,
    output logic               in_ready,
    input  logic [63:0]        in_data,
    output logic               out_valid,
    input  logic               out_ready,
    output logic signed [17:0] out_data
);
    localparam int FIFO_ADDR_WIDTH =
        (FIFO_DEPTH > 1) ? $clog2(FIFO_DEPTH) : 1;
    localparam int FIFO_COUNT_WIDTH = $clog2(FIFO_DEPTH + 1);
    localparam int FIFO_SUM_WIDTH =
        ((FIFO_ADDR_WIDTH > FIFO_COUNT_WIDTH)
             ? FIFO_ADDR_WIDTH
             : FIFO_COUNT_WIDTH) + 1;
    localparam logic [FIFO_ADDR_WIDTH-1:0] FIFO_LAST_ADDR =
        FIFO_ADDR_WIDTH'(FIFO_DEPTH - 1);
    localparam logic [FIFO_COUNT_WIDTH-1:0] FIFO_FULL_COUNT =
        FIFO_COUNT_WIDTH'(FIFO_DEPTH);

    // Fixed enough width to represent depth+2 and to expose 5-bit arithmetic
    // for the three authorized configurations (capacities 3, 5 and 6).
    localparam int GHOST_WIDTH = 4;
    localparam int GHOST_EXT_WIDTH = GHOST_WIDTH + 1;
    localparam logic [GHOST_EXT_WIDTH-1:0] GHOST_CAPACITY =
        GHOST_EXT_WIDTH'(FIFO_DEPTH + 2);

    dot_product_top #(
        .FIFO_DEPTH(FIFO_DEPTH)
    ) dut (
        .clk      (clk),
        .rst_n    (rst_n),
        .in_valid (in_valid),
        .in_ready (in_ready),
        .in_data  (in_data),
        .out_valid(out_valid),
        .out_ready(out_ready),
        .out_data (out_data)
    );

    // Direct hierarchical observations.  These names are the complete set of
    // internal DUT signals referenced by the properties; top_formal.sby tasks
    // are accompanied by an RTLIL connection/width audit for every one.
    wire obs_stage1_valid;
    wire obs_stage2_valid;
    wire obs_advance;
    wire obs_fifo_in_valid;
    wire obs_fifo_in_ready;
    wire signed [15:0] obs_product0_q;
    wire signed [15:0] obs_product1_q;
    wire signed [15:0] obs_product2_q;
    wire signed [15:0] obs_product3_q;
    wire signed [15:0] obs_lane_product0;
    wire signed [15:0] obs_lane_product1;
    wire signed [15:0] obs_lane_product2;
    wire signed [15:0] obs_lane_product3;
    wire signed [17:0] obs_sum_comb;
    wire signed [17:0] obs_sum_q;
    wire [FIFO_COUNT_WIDTH-1:0] obs_fifo_count;
    wire [FIFO_ADDR_WIDTH-1:0] obs_fifo_read_ptr;
    wire [FIFO_ADDR_WIDTH-1:0] obs_fifo_write_ptr;
    wire obs_fifo_push;
    wire obs_fifo_pop;
    wire [17:0] obs_fifo_in_data;
    wire obs_fifo_out_valid;
    wire [17:0] obs_fifo_out_data;

    assign obs_stage1_valid = dut.stage1_valid;
    assign obs_stage2_valid = dut.stage2_valid;
    assign obs_advance = dut.advance;
    assign obs_fifo_in_valid = dut.fifo_in_valid;
    assign obs_fifo_in_ready = dut.fifo_in_ready;
    assign obs_product0_q = dut.product0_q;
    assign obs_product1_q = dut.product1_q;
    assign obs_product2_q = dut.product2_q;
    assign obs_product3_q = dut.product3_q;
    assign obs_lane_product0 = dut.lane_product0;
    assign obs_lane_product1 = dut.lane_product1;
    assign obs_lane_product2 = dut.lane_product2;
    assign obs_lane_product3 = dut.lane_product3;
    assign obs_sum_comb = dut.sum_comb;
    assign obs_sum_q = dut.sum_q;
    assign obs_fifo_count = dut.u_output_fifo.count;
    assign obs_fifo_read_ptr = dut.u_output_fifo.read_ptr;
    assign obs_fifo_write_ptr = dut.u_output_fifo.write_ptr;
    assign obs_fifo_push = dut.u_output_fifo.push;
    assign obs_fifo_pop = dut.u_output_fifo.pop;
    assign obs_fifo_in_data = dut.u_output_fifo.in_data;
    assign obs_fifo_out_valid = dut.u_output_fifo.out_valid;
    assign obs_fifo_out_data = dut.u_output_fifo.out_data;

    // Independent protocol reference expressions.  They are deliberately
    // written from external handshakes plus occupancy/stage-2 state, not by
    // copying the DUT's advance / fifo_in_ready assignments.
    wire top_in_fire;
    wire top_out_fire;
    wire ref_out_valid;
    wire ref_pop;
    wire ref_fifo_in_ready;
    wire ref_advance;
    wire ref_in_ready;
    wire ref_stage2_push;

    assign top_in_fire = in_valid && in_ready;
    assign top_out_fire = out_valid && out_ready;
    assign ref_out_valid = rst_n && (obs_fifo_count != '0);
    assign ref_pop = ref_out_valid && out_ready;
    assign ref_fifo_in_ready =
        rst_n && ((obs_fifo_count != FIFO_FULL_COUNT) || ref_pop);
    assign ref_advance = !obs_stage2_valid || ref_fifo_in_ready;
    assign ref_in_ready = rst_n && ref_advance;
    assign ref_stage2_push = obs_stage2_valid && ref_fifo_in_ready;

    // FIFO pointer/count strengthening helpers.
    wire [FIFO_SUM_WIDTH-1:0] fifo_read_plus_count;
    wire [FIFO_SUM_WIDTH-1:0] fifo_reduced_write_ptr;
    wire [FIFO_SUM_WIDTH-1:0] fifo_full_count_ext;
    wire [FIFO_ADDR_WIDTH-1:0] fifo_write_ptr_inc;
    wire [FIFO_ADDR_WIDTH-1:0] fifo_read_ptr_inc;

    assign fifo_read_plus_count =
        FIFO_SUM_WIDTH'(obs_fifo_read_ptr) + FIFO_SUM_WIDTH'(obs_fifo_count);
    assign fifo_full_count_ext = FIFO_SUM_WIDTH'(FIFO_FULL_COUNT);
    assign fifo_reduced_write_ptr =
        (fifo_read_plus_count >= fifo_full_count_ext)
            ? (fifo_read_plus_count - fifo_full_count_ext)
            : fifo_read_plus_count;
    assign fifo_write_ptr_inc =
        (obs_fifo_write_ptr == FIFO_LAST_ADDR)
            ? '0
            : (obs_fifo_write_ptr + 1'b1);
    assign fifo_read_ptr_inc =
        (obs_fifo_read_ptr == FIFO_LAST_ADDR)
            ? '0
            : (obs_fifo_read_ptr + 1'b1);

    // Independent ghost outstanding counter.  Its only inputs are external
    // handshakes and reset; it never reads DUT occupancy or valid bits.
    logic [GHOST_WIDTH-1:0] ghost_count = '0;
    wire [GHOST_EXT_WIDTH-1:0] ghost_count_ext;
    wire [GHOST_EXT_WIDTH-1:0] ghost_next_ext;

    assign ghost_count_ext = {1'b0, ghost_count};
    assign ghost_next_ext =
        ghost_count_ext
        + {{GHOST_WIDTH{1'b0}}, top_in_fire}
        - {{GHOST_WIDTH{1'b0}}, top_out_fire};

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            ghost_count <= '0;
        end else begin
            ghost_count <= ghost_next_ext[GHOST_WIDTH-1:0];
        end
    end

    // History-valid guard and cover/timing-history registers.  Every register
    // is explicitly initialized and checked by the RTLIL instrumentation
    // audit.  None of these registers feeds a DUT input or an assumption.
    logic f_past_valid = 1'b0;
    logic f_active_seen = 1'b0;
    logic [3:0] f_stream_run = '0;
    logic [3:0] f_global_stall_run = '0;
    logic [3:0] f_out_stall_run = '0;
    logic [2:0] f_post_reset_age = '0;
    logic f_post_reset_input = 1'b0;
    logic f_saw_max = 1'b0;
    logic [1:0] f_single_stage = '0;
    // Cover-only recovery tracker.  It survives reset so it can remember a
    // later sampled reset that found outstanding transactions, then requires
    // a new post-reset acceptance and a successful output completion without
    // an intervening reset.  It does not feed any DUT signal.
    localparam logic [1:0] F_LR_IDLE     = 2'd0;
    localparam logic [1:0] F_LR_RESET    = 2'd1;
    localparam logic [1:0] F_LR_RELEASED = 2'd2;
    localparam logic [1:0] F_LR_ACCEPTED = 2'd3;
    logic [1:0] f_later_reset_stage = '0;

    always_ff @(posedge clk) begin
        if (rst_n) begin
            f_active_seen <= 1'b1;
        end

        if (!rst_n) begin
            f_stream_run <= '0;
            f_global_stall_run <= '0;
            f_out_stall_run <= '0;
            f_post_reset_age <= '0;
            f_post_reset_input <= 1'b0;
            f_saw_max <= 1'b0;
            f_single_stage <= '0;
        end else begin
            if (top_in_fire && top_out_fire) begin
                if (f_stream_run != 4'hf) begin
                    f_stream_run <= f_stream_run + 1'b1;
                end
            end else begin
                f_stream_run <= '0;
            end

            if (!obs_advance) begin
                if (f_global_stall_run != 4'hf) begin
                    f_global_stall_run <= f_global_stall_run + 1'b1;
                end
            end else begin
                f_global_stall_run <= '0;
            end

            if (out_valid && !out_ready) begin
                if (f_out_stall_run != 4'hf) begin
                    f_out_stall_run <= f_out_stall_run + 1'b1;
                end
            end else begin
                f_out_stall_run <= '0;
            end

            if (f_post_reset_age != 3'd7) begin
                f_post_reset_age <= f_post_reset_age + 1'b1;
            end

            if (top_in_fire) begin
                f_post_reset_input <= 1'b1;
            end

            if (ghost_count_ext == GHOST_CAPACITY) begin
                f_saw_max <= 1'b1;
            end

            case (f_single_stage)
                2'd0:
                    if (top_in_fire) begin
                        f_single_stage <= 2'd1;
                    end
                2'd1:
                    if (top_in_fire) begin
                        f_single_stage <= 2'd2;
                    end else if (top_out_fire) begin
                        f_single_stage <= 2'd0;
                    end
                default: f_single_stage <= f_single_stage;
            endcase
        end
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            if (ghost_count != '0) begin
                f_later_reset_stage <= F_LR_RESET;
            end else if (f_later_reset_stage == F_LR_RESET) begin
                f_later_reset_stage <= F_LR_RESET;
            end else begin
                f_later_reset_stage <= F_LR_IDLE;
            end
        end else begin
            case (f_later_reset_stage)
                F_LR_IDLE: ;
                F_LR_RESET:
                    if (top_in_fire) begin
                        f_later_reset_stage <= F_LR_ACCEPTED;
                    end else begin
                        f_later_reset_stage <= F_LR_RELEASED;
                    end
                F_LR_RELEASED:
                    if (top_in_fire) begin
                        f_later_reset_stage <= F_LR_ACCEPTED;
                    end
                F_LR_ACCEPTED: begin
                    f_later_reset_stage <= F_LR_ACCEPTED;
                end
                default: f_later_reset_stage <= F_LR_IDLE;
            endcase
        end
    end

    always_ff @(posedge clk) begin
        f_past_valid <= 1'b1;

        if (!f_past_valid) begin
            A_initial_reset: assume (!rst_n);
        end

        // T01: current-cycle combinational interface masking.
        if (!rst_n) begin
            T01_reset_masks_interface: assert (!in_ready && !out_valid);
        end

        if (f_past_valid) begin
            // Permitted ready/valid source contract.
            if ($past(rst_n) && $past(in_valid) && !$past(in_ready) && rst_n) begin
                A_source_holds_valid: assume (in_valid);
                A_source_holds_data: assume (in_data == $past(in_data));
            end

            // T01: distinguish state cleared by the previous sampled reset
            // edge from current-cycle reset output masking.
            if (!$past(rst_n)) begin
                T01_post_reset_clears_pipeline_valids:
                    assert (!obs_stage1_valid && !obs_stage2_valid);
                T01_post_reset_clears_fifo_occupancy:
                    assert (obs_fifo_count == '0);
                T09_reset_cancels_outstanding:
                    assert (ghost_count == '0);
            end

            // T02: top-level output stability under output backpressure.
            if ($past(rst_n) && $past(out_valid) && !$past(out_ready) && rst_n) begin
                T02_out_valid_stable_under_stall: assert (out_valid);
                T02_out_data_stable_under_stall:
                    assert (out_data == $past(out_data));
            end

            // T04: registered state after an active advancing edge.
            if ($past(rst_n) && $past(obs_advance)) begin
                T04_stage1_valid_captures_input_handshake:
                    assert (obs_stage1_valid ==
                            ($past(in_valid) && $past(in_ready)));
                T04_stage2_valid_follows_stage1:
                    assert (obs_stage2_valid == $past(obs_stage1_valid));
                if (!$past(in_valid && in_ready)) begin
                    T04_stage1_bubble_from_no_input_fire:
                        assert (!obs_stage1_valid);
                end
                if (!$past(obs_stage1_valid)) begin
                    T04_stage2_bubble_from_empty_stage1:
                        assert (!obs_stage2_valid);
                end
                T04_product_registers_capture_lane_products:
                    assert ({obs_product3_q, obs_product2_q,
                             obs_product1_q, obs_product0_q} ==
                            {$past(obs_lane_product3), $past(obs_lane_product2),
                             $past(obs_lane_product1), $past(obs_lane_product0)});
                T04_sum_q_captures_sum_comb:
                    assert (obs_sum_q == $past(obs_sum_comb));
            end

            // T03: a blocked active edge holds both valid bits and every
            // stage data register.  Current reset is excluded.
            if ($past(rst_n) && !$past(obs_advance) && rst_n) begin
                T03_stage1_valid_holds:
                    assert (obs_stage1_valid == $past(obs_stage1_valid));
                T03_stage2_valid_holds:
                    assert (obs_stage2_valid == $past(obs_stage2_valid));
                T03_product0_q_holds:
                    assert (obs_product0_q == $past(obs_product0_q));
                T03_product1_q_holds:
                    assert (obs_product1_q == $past(obs_product1_q));
                T03_product2_q_holds:
                    assert (obs_product2_q == $past(obs_product2_q));
                T03_product3_q_holds:
                    assert (obs_product3_q == $past(obs_product3_q));
                T03_sum_q_holds:
                    assert (obs_sum_q == $past(obs_sum_q));
            end

            // T05: independently expressed global advance/input-ready rules.
            T05_fifo_in_ready_reference:
                assert (obs_fifo_in_ready == ref_fifo_in_ready);
            T05_advance_reference:
                assert (obs_advance == ref_advance);
            T05_in_ready_reference:
                assert (in_ready == ref_in_ready);
            TS01_fifo_out_valid_reference:
                assert (out_valid == ref_out_valid);

            if (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                obs_stage2_valid && !out_ready) begin
                T05_full_stage2_no_pop_blocks:
                    assert (!obs_advance && !in_ready && !obs_fifo_in_ready);
            end
            if (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                obs_stage2_valid && out_ready) begin
                T05_full_simultaneous_pop_allows_replacement:
                    assert (obs_advance && in_ready && obs_fifo_in_ready);
            end
            if (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                !obs_stage2_valid) begin
                T05_full_empty_stage2_advances:
                    assert (obs_advance && in_ready);
            end
            if ($past(rst_n) && $past(obs_stage2_valid) &&
                ($past(obs_fifo_count) == FIFO_FULL_COUNT) &&
                !$past(out_ready) && rst_n && out_ready) begin
                T05_immediate_recovery_after_block:
                    assert (obs_advance && in_ready && obs_fifo_in_ready);
            end

            // T06: ghost accounting and conservation.
            if (!$past(rst_n)) begin
                T06_ghost_clears_on_reset: assert (ghost_count == '0);
            end else begin
                T06_ghost_update_matches_external_handshakes:
                    assert (ghost_count_ext ==
                            $past(ghost_count_ext) +
                            $past(top_in_fire) -
                            $past(top_out_fire));
            end
            T06_ghost_conservation:
                assert (ghost_count_ext ==
                        GHOST_EXT_WIDTH'(obs_fifo_count) +
                        GHOST_EXT_WIDTH'(obs_stage1_valid) +
                        GHOST_EXT_WIDTH'(obs_stage2_valid));
            T06_ghost_no_underflow:
                assert (!top_out_fire || (ghost_count != '0));
            T06_ghost_no_overflow:
                assert (!top_in_fire || top_out_fire ||
                        (ghost_count_ext < GHOST_CAPACITY));
            T06_ghost_next_in_range:
                assert (ghost_next_ext <= GHOST_CAPACITY);

            // T07: capacity bound and output-without-outstanding exclusion.
            T07_capacity_bound:
                assert (ghost_count_ext <= GHOST_CAPACITY);
            T07_no_output_fire_without_outstanding:
                assert (!top_out_fire || (ghost_count != '0));

            // T08: actual top-to-FIFO integration and occupancy transitions.
            T08_fifo_input_valid_wired:
                assert (obs_fifo_in_valid == obs_stage2_valid);
            T08_fifo_input_data_wired:
                assert (obs_fifo_in_data == obs_sum_q);
            T08_fifo_output_ports_wired:
                assert ((obs_fifo_out_valid == out_valid) &&
                        (obs_fifo_out_data == out_data));
            T08_fifo_push_equals_stage2_transfer:
                assert (obs_fifo_push == ref_stage2_push);
            T08_fifo_pop_equals_output_fire:
                assert (obs_fifo_pop == ref_pop);

            if ($past(rst_n)) begin
                case ({$past(ref_stage2_push), $past(ref_pop)})
                    2'b10: T08_occupancy_push_only_increments:
                        assert (obs_fifo_count ==
                                ($past(obs_fifo_count) + 1'b1));
                    2'b01: T08_occupancy_pop_only_decrements:
                        assert (obs_fifo_count ==
                                ($past(obs_fifo_count) - 1'b1));
                    2'b11: T08_occupancy_simultaneous_holds:
                        assert (obs_fifo_count == $past(obs_fifo_count));
                    default: T08_occupancy_idle_holds:
                        assert (obs_fifo_count == $past(obs_fifo_count));
                endcase
            end

            if (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                obs_stage2_valid && out_ready) begin
                T08_full_fifo_replacement_accepts_stage2:
                    assert (obs_fifo_push && obs_fifo_pop);
            end

            if ($past(rst_n) && $past(obs_stage2_valid) &&
                !$past(obs_fifo_in_ready) && rst_n) begin
                T08_stage2_retained_when_fifo_blocked:
                    assert (obs_stage2_valid &&
                            (obs_sum_q == $past(obs_sum_q)));
            end

            // T09: post-reset output cannot appear before transaction
            // progress; no output may be valid without outstanding work.
            if (f_post_reset_age < 3) begin
                T09_no_output_before_three_active_edges: assert (!out_valid);
            end
            T09_output_valid_requires_outstanding:
                assert (!out_valid || (ghost_count != '0));

            // Strengthening: FIFO pointer/occupancy and reset-state facts
            // carried into the top-level induction set as proved assertions.
            TS02_fifo_count_bound:
                assert (obs_fifo_count <= FIFO_FULL_COUNT);
            TS03_fifo_pointer_count_relation:
                assert (obs_fifo_write_ptr ==
                        fifo_reduced_write_ptr[FIFO_ADDR_WIDTH-1:0]);
            TS04_fifo_partial_pointers_differ:
                assert ((obs_fifo_count > 0 &&
                         obs_fifo_count < FIFO_FULL_COUNT) ->
                        (obs_fifo_read_ptr != obs_fifo_write_ptr));
            TS05_fifo_empty_or_full_pointers_equal:
                assert (((obs_fifo_count == '0) ||
                         (obs_fifo_count == FIFO_FULL_COUNT)) ->
                        (obs_fifo_read_ptr == obs_fifo_write_ptr));
            TS06_fifo_out_data_is_head:
                assert (out_data == dut.u_output_fifo.memory[obs_fifo_read_ptr]);
            TS11_fifo_read_pointer_bound:
                assert (obs_fifo_read_ptr <= FIFO_LAST_ADDR);
            TS12_fifo_write_pointer_bound:
                assert (obs_fifo_write_ptr <= FIFO_LAST_ADDR);

            if ($past(rst_n)) begin
                if ($past(ref_stage2_push)) begin
                    TS07_fifo_write_ptr_advances:
                        assert (obs_fifo_write_ptr == $past(fifo_write_ptr_inc));
                end else begin
                    TS08_fifo_write_ptr_holds:
                        assert (obs_fifo_write_ptr == $past(obs_fifo_write_ptr));
                end
                if ($past(ref_pop)) begin
                    TS09_fifo_read_ptr_advances:
                        assert (obs_fifo_read_ptr == $past(fifo_read_ptr_inc));
                end else begin
                    TS10_fifo_read_ptr_holds:
                        assert (obs_fifo_read_ptr == $past(obs_fifo_read_ptr));
                end
            end
        end
    end

    // General non-vacuity covers are compiled only for the general tasks.
    generate
        if (TIMING_MODE == 0) begin : g_general_covers
            always_ff @(posedge clk) begin
                if (f_past_valid) begin
                    TC01_initial_reset_release:
                        cover (rst_n && !$past(rst_n) && !f_active_seen &&
                               !obs_stage1_valid && !obs_stage2_valid &&
                               (obs_fifo_count == '0) && (ghost_count == '0));
                    TC02_single_transaction_complete:
                        cover ((f_single_stage == 2'd1) && top_out_fire &&
                               !top_in_fire);
                    TC03_continuous_input_output:
                        cover (top_in_fire && top_out_fire &&
                               (f_stream_run >= 4'd2));
                    TC04_bubble_propagates_to_stage2:
                        cover (rst_n && $past(rst_n) && $past(obs_advance) &&
                               !$past(obs_stage1_valid) &&
                               obs_stage1_valid && !obs_stage2_valid);
                    TC05_both_pipeline_stages_occupied:
                        cover (rst_n && obs_stage1_valid && obs_stage2_valid);
                    TC06_fifo_full:
                        cover (rst_n && (obs_fifo_count == FIFO_FULL_COUNT));
                    TC07_max_total_outstanding:
                        cover (rst_n && (ghost_count_ext == GHOST_CAPACITY));
                    TC08_genuine_global_pipeline_stall:
                        cover (rst_n && obs_stage2_valid &&
                               (obs_fifo_count == FIFO_FULL_COUNT) &&
                               !out_ready && !obs_advance);
                    TC09_three_consecutive_global_stalls:
                        cover (rst_n && !obs_advance &&
                               (f_global_stall_run >= 4'd2));
                    TC10_full_fifo_simultaneous_push_pop:
                        cover (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                               obs_fifo_push && obs_fifo_pop);
                    TC11_full_fifo_empty_stage2_advance:
                        cover (rst_n && (obs_fifo_count == FIFO_FULL_COUNT) &&
                               !obs_stage2_valid && !out_ready &&
                               !obs_fifo_in_ready && obs_advance && in_ready);
                    TC12_immediate_recovery_after_stall:
                        cover ($past(rst_n) && !$past(obs_advance) &&
                               rst_n && obs_advance && in_ready);
                    TC13_drain_after_maximum_occupancy:
                        cover (rst_n && f_saw_max &&
                               (ghost_count_ext == '0));
                    TC14_reset_during_active_computation:
                        cover (!rst_n && obs_stage1_valid && obs_stage2_valid);
                    TC15_reset_during_full_occupancy:
                        cover (!rst_n && (obs_fifo_count == FIFO_FULL_COUNT));
                    TC16_reset_while_output_stalled:
                        cover ($past(rst_n) && !$past(out_ready) &&
                               $past(out_valid) && !rst_n);
                    TC17_post_reset_transaction_completion:
                        cover (rst_n && top_out_fire && f_post_reset_input);
                    TC18_later_reset_outstanding_recovery_completion:
                        cover (rst_n && (f_later_reset_stage == F_LR_ACCEPTED) &&
                               top_out_fire);

                    TV01_accepted_input: cover (top_in_fire);
                    TV02_accepted_output: cover (top_out_fire);
                    TV03_input_bubble_with_active_state:
                        cover (rst_n && !in_valid &&
                               (obs_stage1_valid || obs_stage2_valid));
                    TV04_output_backpressure:
                        cover (rst_n && out_valid && !out_ready);
                    TV05_active_input_backpressure:
                        cover (rst_n && in_valid && !in_ready && !obs_advance);
                    TV06_later_arbitrary_reset:
                        cover (!rst_n && f_active_seen);
                    TV07_simultaneous_input_output_fire:
                        cover (top_in_fire && top_out_fire);
                    TV08_output_stall_threeplus:
                        cover (rst_n && out_valid && !out_ready &&
                               (f_out_stall_run >= 4'd2));
                end
            end
        end
    endgenerate

    // Independent conditional timing scenario.  These assumptions are compiled
    // only for TIMING_MODE tasks and never applied to general safety proofs.
    generate
        if (TIMING_MODE != 0) begin : g_timing_scenario
            always_ff @(posedge clk) begin
                if (f_past_valid) begin
                    A_timing_reset_free: assume (rst_n);
                    A_timing_continuous_input: assume (in_valid);
                    A_timing_continuous_output_ready: assume (out_ready);

                    if (f_post_reset_age == 0) begin
                        T10_first_input_acceptance_at_release:
                            assert (top_in_fire);
                    end
                    if (f_post_reset_age < 3) begin
                        T10_no_out_valid_before_third_sampled_edge:
                            assert (!out_valid);
                    end
                    if (f_post_reset_age >= 3) begin
                        T10_out_valid_presented_after_two_cycle_rise:
                            assert (out_valid);
                    end
                    if (f_post_reset_age == 3) begin
                        T10_output_handshake_latency_three_cycles:
                            assert (top_out_fire && $past(top_in_fire, 3));
                    end
                    if (f_post_reset_age >= 3) begin
                        T10_sustained_initiation_interval_one:
                            assert (top_in_fire && top_out_fire && in_ready);
                    end

                    if (f_post_reset_age == 3) begin
                        TT01_first_valid_latency_witness:
                            cover (out_valid && top_out_fire);
                    end
                    if (f_post_reset_age >= 4) begin
                        TT02_sustained_throughput_witness:
                            cover (top_in_fire && top_out_fire && in_ready);
                    end
                end
            end
        end
    endgenerate
endmodule

`default_nettype wire
