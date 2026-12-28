`default_nettype none

// Phase 3A.3 Stage A prototype: end-to-end payload integrity and ordering.
//
// The DUT is the actual frozen dot_product_top and its children.  The
// reference function decodes the 64-bit pin-level input independently and uses
// wide signed (34-bit) arithmetic.  f_track_sel is unconstrained formal input.
module top_integrity_formal #(
    parameter int FIFO_DEPTH = 4
) (
    input  logic               clk,
    input  logic               rst_n,
    input  logic               in_valid,
    output logic               in_ready,
    input  logic [63:0]        in_data,
    input  logic               f_track_sel,
    output logic               out_valid,
    input  logic               out_ready,
    output logic signed [17:0] out_data
);
    localparam int FIFO_ADDR_WIDTH = (FIFO_DEPTH > 1) ? $clog2(FIFO_DEPTH) : 1;
    localparam int FIFO_COUNT_WIDTH = $clog2(FIFO_DEPTH + 1);
    localparam logic [FIFO_ADDR_WIDTH-1:0] FIFO_LAST_ADDR =
        FIFO_ADDR_WIDTH'(FIFO_DEPTH - 1);
    localparam logic [FIFO_COUNT_WIDTH-1:0] FIFO_FULL_COUNT =
        FIFO_COUNT_WIDTH'(FIFO_DEPTH);
    localparam int GHOST_WIDTH = 4;
    localparam int GHOST_EXT_WIDTH = GHOST_WIDTH + 1;
    localparam logic [GHOST_EXT_WIDTH-1:0] GHOST_CAPACITY =
        GHOST_EXT_WIDTH'(FIFO_DEPTH + 2);
    localparam logic [GHOST_WIDTH-1:0] MAX_AHEAD =
        GHOST_WIDTH'(FIFO_DEPTH + 1);
    localparam logic signed [33:0] REF_MIN = -34'sd65024;
    localparam logic signed [33:0] REF_MAX = 34'sd65536;

    // Independent pin-level reference.  x_i is in_data[8*i +: 8], w_i is
    // in_data[32 + 8*i +: 8].  Each byte is explicitly sign-extended to 34
    // signed bits before multiplication and summation.
    function automatic logic signed [33:0] ref_lane(
        input logic [63:0] data,
        input int lane
    );
        logic [7:0] x_byte;
        logic [7:0] w_byte;
        logic signed [33:0] x_ext;
        logic signed [33:0] w_ext;
        begin
            x_byte = data[8 * lane +: 8];
            w_byte = data[32 + 8 * lane +: 8];
            x_ext = {{26{x_byte[7]}}, x_byte};
            w_ext = {{26{w_byte[7]}}, w_byte};
            ref_lane = x_ext * w_ext;
        end
    endfunction

    function automatic logic signed [33:0] ref_dot(input logic [63:0] data);
        logic signed [33:0] sum;
        integer i;
        begin
            sum = '0;
            for (i = 0; i < 4; i = i + 1) begin
                sum = sum + ref_lane(data, i);
            end
            ref_dot = sum;
        end
    endfunction

    function automatic logic signed [33:0] ref_sum4(
        input logic signed [15:0] p0,
        input logic signed [15:0] p1,
        input logic signed [15:0] p2,
        input logic signed [15:0] p3
    );
        logic signed [33:0] e0;
        logic signed [33:0] e1;
        logic signed [33:0] e2;
        logic signed [33:0] e3;
        begin
            e0 = {{18{p0[15]}}, p0};
            e1 = {{18{p1[15]}}, p1};
            e2 = {{18{p2[15]}}, p2};
            e3 = {{18{p3[15]}}, p3};
            ref_sum4 = e0 + e1 + e2 + e3;
        end
    endfunction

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

    // Direct hierarchical observations used by the integrity properties.
    wire signed [15:0] obs_lane_product0;
    wire signed [15:0] obs_lane_product1;
    wire signed [15:0] obs_lane_product2;
    wire signed [15:0] obs_lane_product3;
    wire signed [15:0] obs_product0_q;
    wire signed [15:0] obs_product1_q;
    wire signed [15:0] obs_product2_q;
    wire signed [15:0] obs_product3_q;
    wire signed [17:0] obs_sum_comb;
    wire signed [17:0] obs_sum_q;
    wire obs_stage1_valid;
    wire obs_stage2_valid;
    wire obs_advance;
    wire [FIFO_COUNT_WIDTH-1:0] obs_fifo_count;
    wire [FIFO_ADDR_WIDTH-1:0] obs_fifo_read_ptr;
    wire [FIFO_ADDR_WIDTH-1:0] obs_fifo_write_ptr;
    wire obs_fifo_in_ready;

    assign obs_lane_product0 = dut.lane_product0;
    assign obs_lane_product1 = dut.lane_product1;
    assign obs_lane_product2 = dut.lane_product2;
    assign obs_lane_product3 = dut.lane_product3;
    assign obs_product0_q = dut.product0_q;
    assign obs_product1_q = dut.product1_q;
    assign obs_product2_q = dut.product2_q;
    assign obs_product3_q = dut.product3_q;
    assign obs_sum_comb = dut.sum_comb;
    assign obs_sum_q = dut.sum_q;
    assign obs_stage1_valid = dut.stage1_valid;
    assign obs_stage2_valid = dut.stage2_valid;
    assign obs_advance = dut.advance;
    assign obs_fifo_count = dut.u_output_fifo.count;
    assign obs_fifo_read_ptr = dut.u_output_fifo.read_ptr;
    assign obs_fifo_write_ptr = dut.u_output_fifo.write_ptr;
    assign obs_fifo_in_ready = dut.u_output_fifo.in_ready;

    wire top_in_fire;
    wire top_out_fire;
    assign top_in_fire = in_valid && in_ready;
    assign top_out_fire = out_valid && out_ready;

    // Independent ghost outstanding counter, from external handshakes only.
    logic [GHOST_WIDTH-1:0] ghost_count = '0;
    wire [GHOST_EXT_WIDTH-1:0] ghost_count_ext;
    wire [GHOST_EXT_WIDTH-1:0] ghost_next_ext;
    wire [GHOST_WIDTH-1:0] ghost_minus_out;
    assign ghost_count_ext = {1'b0, ghost_count};
    assign ghost_next_ext = ghost_count_ext
                            + {{GHOST_WIDTH{1'b0}}, top_in_fire}
                            - {{GHOST_WIDTH{1'b0}}, top_out_fire};
    assign ghost_minus_out = ghost_count - GHOST_WIDTH'(top_out_fire);

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            ghost_count <= '0;
        end else begin
            ghost_count <= ghost_next_ext[GHOST_WIDTH-1:0];
        end
    end

    // Symbolic single-transaction tracker.  f_track_sel is arbitrary.
    logic f_past_valid = 1'b0;
    logic f_tracking = 1'b0;
    logic [63:0] f_trk_data = '0;
    logic [GHOST_WIDTH-1:0] f_trk_ahead = '0;
    logic signed [15:0] f_trk_lane0 = '0;
    logic signed [15:0] f_trk_lane1 = '0;
    logic signed [15:0] f_trk_lane2 = '0;
    logic signed [15:0] f_trk_lane3 = '0;
    logic [1:0] f_trk_stall_run = '0;
    logic [1:0] f_trk_head_stall_run = '0;
    logic f_trk_seen_max_ahead = 1'b0;
    logic f_trk_wrap_seen = 1'b0;
    localparam logic [1:0] R_IDLE = 2'd0;
    localparam logic [1:0] R_CANCELLED = 2'd1;
    localparam logic [1:0] R_NEW_TRACKED = 2'd2;
    localparam logic [1:0] R_DONE = 2'd3;
    logic [1:0] f_reset_recovery_stage = '0;

    always_ff @(posedge clk) begin
        f_past_valid <= 1'b1;
        if (!rst_n) begin
            f_tracking <= 1'b0;
            f_trk_data <= '0;
            f_trk_ahead <= '0;
            f_trk_lane0 <= '0;
            f_trk_lane1 <= '0;
            f_trk_lane2 <= '0;
            f_trk_lane3 <= '0;
            f_trk_stall_run <= '0;
            f_trk_head_stall_run <= '0;
            f_trk_seen_max_ahead <= 1'b0;
            f_trk_wrap_seen <= 1'b0;
        end else if (!f_tracking) begin
            f_trk_stall_run <= '0;
            f_trk_head_stall_run <= '0;
            if (top_in_fire && f_track_sel) begin
                f_tracking <= 1'b1;
                f_trk_data <= in_data;
                f_trk_ahead <= ghost_minus_out;
                f_trk_lane0 <= obs_lane_product0;
                f_trk_lane1 <= obs_lane_product1;
                f_trk_lane2 <= obs_lane_product2;
                f_trk_lane3 <= obs_lane_product3;
                f_trk_seen_max_ahead <= (ghost_minus_out == MAX_AHEAD);
                f_trk_wrap_seen <= 1'b0;
            end
        end else begin
            if (top_out_fire) begin
                if (f_trk_ahead == '0) begin
                    f_tracking <= 1'b0;
                end else begin
                    f_trk_ahead <= f_trk_ahead - 1'b1;
                end
            end
            if (obs_advance) begin
                f_trk_stall_run <= '0;
            end else if (f_trk_stall_run != 2'd3) begin
                f_trk_stall_run <= f_trk_stall_run + 1'b1;
            end
            if ((f_trk_ahead == '0) && out_valid && !out_ready) begin
                if (f_trk_head_stall_run != 2'd3) begin
                    f_trk_head_stall_run <= f_trk_head_stall_run + 1'b1;
                end
            end else begin
                f_trk_head_stall_run <= '0;
            end
            if ((f_trk_ahead == GHOST_WIDTH'(obs_fifo_count)) &&
                obs_stage2_valid && obs_fifo_in_ready &&
                (obs_fifo_write_ptr == FIFO_LAST_ADDR)) begin
                f_trk_wrap_seen <= 1'b1;
            end
            if (f_trk_ahead == MAX_AHEAD) begin
                f_trk_seen_max_ahead <= 1'b1;
            end
        end
    end

    // Remember: later sampled reset with a live tracked transaction cancels
    // tracking; after release a new tracked acceptance and delivery is needed.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            if (f_tracking) begin
                f_reset_recovery_stage <= R_CANCELLED;
            end else if (f_reset_recovery_stage == R_CANCELLED) begin
                f_reset_recovery_stage <= R_CANCELLED;
            end else begin
                f_reset_recovery_stage <= R_IDLE;
            end
        end else begin
            case (f_reset_recovery_stage)
                R_IDLE: ;
                R_CANCELLED:
                    if (top_in_fire && f_track_sel && !f_tracking) begin
                        f_reset_recovery_stage <= R_NEW_TRACKED;
                    end
                R_NEW_TRACKED:
                    if (f_tracking && (f_trk_ahead == '0) &&
                        out_valid && out_ready) begin
                        f_reset_recovery_stage <= R_DONE;
                    end
                R_DONE: f_reset_recovery_stage <= R_DONE;
                default: f_reset_recovery_stage <= R_IDLE;
            endcase
        end
    end

    // Wrapped address of the tracked entry while it is in the FIFO.
    wire [GHOST_WIDTH-1:0] trk_fifo_sum;
    wire [GHOST_WIDTH-1:0] trk_fifo_reduced;
    wire [GHOST_WIDTH-1:0] nf_ext;
    wire [GHOST_WIDTH-1:0] s2_ext;
    wire [GHOST_WIDTH-1:0] s1_ext;
    assign trk_fifo_sum = GHOST_WIDTH'(obs_fifo_read_ptr) + f_trk_ahead;
    assign trk_fifo_reduced =
        (trk_fifo_sum >= GHOST_WIDTH'(FIFO_DEPTH))
            ? (trk_fifo_sum - GHOST_WIDTH'(FIFO_DEPTH))
            : trk_fifo_sum;
    assign nf_ext = GHOST_WIDTH'(obs_fifo_count);
    assign s2_ext = GHOST_WIDTH'(obs_stage2_valid);
    assign s1_ext = GHOST_WIDTH'(obs_stage1_valid);

    // Supporting FIFO pointer relation (needed for induction/wrap).
    localparam int FIFO_SUM_WIDTH =
        ((FIFO_ADDR_WIDTH > FIFO_COUNT_WIDTH) ? FIFO_ADDR_WIDTH : FIFO_COUNT_WIDTH) + 1;
    wire [FIFO_SUM_WIDTH-1:0] read_plus_count;
    wire [FIFO_SUM_WIDTH-1:0] reduced_write_ptr;
    assign read_plus_count =
        FIFO_SUM_WIDTH'(obs_fifo_read_ptr) + FIFO_SUM_WIDTH'(obs_fifo_count);
    assign reduced_write_ptr =
        (read_plus_count >= FIFO_SUM_WIDTH'(FIFO_FULL_COUNT))
            ? (read_plus_count - FIFO_SUM_WIDTH'(FIFO_FULL_COUNT))
            : read_plus_count;

    always_ff @(posedge clk) begin
        if (!f_past_valid) begin
            A_initial_reset: assume (!rst_n);
        end
        if (f_past_valid) begin
            if ($past(rst_n) && $past(in_valid) && !$past(in_ready) && rst_n) begin
                A_source_holds_valid: assume (in_valid);
                A_source_holds_data: assume (in_data == $past(in_data));
            end

            // Combinational datapath lemmas against the independent reference.
`ifndef TRANSPORT_ONLY
                C_T01_lane_product0_matches_ref:
                    assert ($signed(obs_lane_product0) == ref_lane(in_data, 0));
                C_T02_lane_product1_matches_ref:
                    assert ($signed(obs_lane_product1) == ref_lane(in_data, 1));
                C_T03_lane_product2_matches_ref:
                    assert ($signed(obs_lane_product2) == ref_lane(in_data, 2));
                C_T04_lane_product3_matches_ref:
                    assert ($signed(obs_lane_product3) == ref_lane(in_data, 3));
`endif
            C_T05_sum_comb_matches_reference_sum:
                assert ($signed(obs_sum_comb) ==
                        ref_sum4(obs_product0_q, obs_product1_q,
                                 obs_product2_q, obs_product3_q));
`ifndef TRANSPORT_ONLY
                C_T06_reference_range:
                    assert ((ref_dot(in_data) >= REF_MIN) &&
                            (ref_dot(in_data) <= REF_MAX));
                C_T07_reference_extreme_constants:
                    assert ((ref_dot(64'h8080808080808080) == 34'sd65536) &&
                            (ref_dot(64'h7f7f7f7f80808080) == -34'sd65024));
`endif

            // E01: tracked transaction at the oldest position.
            if (f_tracking && (f_trk_ahead == '0)) begin
`ifdef TRANSPORT_ONLY
                    E01_transport_output_payload:
                        assert (!out_valid ||
                                ($signed(out_data) ==
                                 ref_sum4(f_trk_lane0, f_trk_lane1,
                                          f_trk_lane2, f_trk_lane3)));
`else
                    E01_tracked_output_payload:
                        assert (!out_valid ||
                                ($signed(out_data) == ref_dot(f_trk_data)));
                    E01_reference_in_range:
                        assert ((ref_dot(f_trk_data) >= REF_MIN) &&
                                (ref_dot(f_trk_data) <= REF_MAX));
`endif
            end
            if (f_tracking) begin
                E02_tracked_ahead_lt_ghost:
                    assert (f_trk_ahead < ghost_count);
            end
            if (!$past(rst_n)) begin
                E03_reset_ends_tracking:
                    assert (!f_tracking && (ghost_count == '0));
            end

            // Ghost/control strengthening re-established in this proof.
            S_T01_ghost_conservation:
                assert (ghost_count_ext ==
                        GHOST_EXT_WIDTH'(obs_fifo_count) +
                        GHOST_EXT_WIDTH'(obs_stage1_valid) +
                        GHOST_EXT_WIDTH'(obs_stage2_valid));
            S_T02_ghost_capacity_bound:
                assert (ghost_count_ext <= GHOST_CAPACITY);
            S_T03_no_output_without_outstanding:
                assert (!top_out_fire || (ghost_count != '0));
            S_T04_ghost_next_in_range:
                assert (ghost_next_ext <= GHOST_CAPACITY);

            // Location-mapping strengthening invariants.
            if (rst_n && f_tracking && (f_trk_ahead < nf_ext)) begin
`ifdef TRANSPORT_ONLY
                S_T05_tracked_fifo_recorded_value:
                    assert ($signed(dut.u_output_fifo.memory[trk_fifo_reduced[FIFO_ADDR_WIDTH-1:0]])
                            == ref_sum4(f_trk_lane0, f_trk_lane1,
                                        f_trk_lane2, f_trk_lane3));
`else
                S_T05_tracked_fifo_location:
                    assert ($signed(dut.u_output_fifo.memory[trk_fifo_reduced[FIFO_ADDR_WIDTH-1:0]])
                            == ref_dot(f_trk_data));
`endif
            end
            if (rst_n && f_tracking && (f_trk_ahead == nf_ext) && obs_stage2_valid) begin
`ifdef TRANSPORT_ONLY
                    S_T06_tracked_stage2_recorded_value:
                        assert ($signed(obs_sum_q) ==
                                ref_sum4(f_trk_lane0, f_trk_lane1,
                                         f_trk_lane2, f_trk_lane3));
`else
                    S_T06_tracked_stage2_value:
                        assert ($signed(obs_sum_q) == ref_dot(f_trk_data));
`endif
            end
            if (rst_n && f_tracking && (f_trk_ahead == (nf_ext + s2_ext))) begin
                S_T07_tracked_stage1_valid: assert (obs_stage1_valid);
`ifdef TRANSPORT_ONLY
                    S_T07_tracked_stage1_recorded_lane0:
                        assert ($signed(obs_product0_q) == f_trk_lane0);
                    S_T07_tracked_stage1_recorded_lane1:
                        assert ($signed(obs_product1_q) == f_trk_lane1);
                    S_T07_tracked_stage1_recorded_lane2:
                        assert ($signed(obs_product2_q) == f_trk_lane2);
                    S_T07_tracked_stage1_recorded_lane3:
                        assert ($signed(obs_product3_q) == f_trk_lane3);
`else
                    S_T07_tracked_stage1_lane0:
                        assert ($signed(obs_product0_q) == ref_lane(f_trk_data, 0));
                    S_T07_tracked_stage1_lane1:
                        assert ($signed(obs_product1_q) == ref_lane(f_trk_data, 1));
                    S_T07_tracked_stage1_lane2:
                        assert ($signed(obs_product2_q) == ref_lane(f_trk_data, 2));
                    S_T07_tracked_stage1_lane3:
                        assert ($signed(obs_product3_q) == ref_lane(f_trk_data, 3));
`endif
            end
            if (rst_n && f_tracking) begin
                S_T08_tracked_within_total_occupancy:
                    assert (f_trk_ahead < (nf_ext + s2_ext + s1_ext));
            end
`ifndef TRANSPORT_ONLY
            if (f_tracking) begin
                S_T09_recorded_lane0_matches_ref:
                    assert (f_trk_lane0 == ref_lane(f_trk_data, 0));
                S_T09_recorded_lane1_matches_ref:
                    assert (f_trk_lane1 == ref_lane(f_trk_data, 1));
                S_T09_recorded_lane2_matches_ref:
                    assert (f_trk_lane2 == ref_lane(f_trk_data, 2));
                S_T09_recorded_lane3_matches_ref:
                    assert (f_trk_lane3 == ref_lane(f_trk_data, 3));
            end
`endif

            // Supporting FIFO control invariants.
            S_TF01_fifo_count_bound: assert (obs_fifo_count <= FIFO_FULL_COUNT);
            S_TF02_fifo_pointer_count_relation:
                assert (obs_fifo_write_ptr == reduced_write_ptr[FIFO_ADDR_WIDTH-1:0]);
            S_TF03_fifo_read_pointer_bound: assert (obs_fifo_read_ptr <= FIFO_LAST_ADDR);
            S_TF04_fifo_write_pointer_bound: assert (obs_fifo_write_ptr <= FIFO_LAST_ADDR);
            S_TF05_fifo_partial_pointers_differ:
                assert (((obs_fifo_count > 0) && (obs_fifo_count < FIFO_FULL_COUNT)) ->
                        (obs_fifo_read_ptr != obs_fifo_write_ptr));
            S_TF06_fifo_empty_full_pointers_equal:
                assert (((obs_fifo_count == '0) || (obs_fifo_count == FIFO_FULL_COUNT)) ->
                        (obs_fifo_read_ptr == obs_fifo_write_ptr));
            S_TF07_fifo_out_data_is_head:
                assert (out_data == dut.u_output_fifo.memory[obs_fifo_read_ptr]);
        end
    end

    // Non-vacuity covers required by the Stage A integrity design.
    generate
        always_ff @(posedge clk) begin
            if (f_past_valid) begin
                CV_T01_tracked_delivery_zero_ahead:
                    cover (rst_n && f_tracking && (f_trk_ahead == '0) &&
                           out_valid && out_ready);
                CV_T02_tracked_at_max_ahead:
                    cover (rst_n && f_tracking && (f_trk_ahead == MAX_AHEAD));
                CV_T03_tracked_delivery_after_max_ahead:
                    cover (rst_n && f_tracking && f_trk_seen_max_ahead &&
                           (f_trk_ahead == '0) && out_valid && out_ready);
                CV_T04_tracked_accept_full_fifo_simultaneous_pop:
                    cover (rst_n && top_in_fire && f_track_sel && !f_tracking &&
                           (obs_fifo_count == FIFO_FULL_COUNT) && top_out_fire);
                CV_T05_tracked_pushed_at_last_addr:
                    cover (rst_n && f_tracking && f_trk_wrap_seen &&
                           (obs_fifo_write_ptr == '0));
                CV_T06_tracked_popped_after_wrap:
                    cover (rst_n && f_tracking && f_trk_wrap_seen &&
                           (f_trk_ahead == '0) && out_valid && out_ready);
                CV_T07_tracked_two_consecutive_global_stalls:
                    cover (rst_n && f_tracking && !obs_advance &&
                           (f_trk_stall_run >= 1));
                CV_T08_tracked_delivered_after_two_output_stalls:
                    cover (rst_n && f_tracking && (f_trk_ahead == '0) &&
                           out_valid && out_ready && (f_trk_head_stall_run >= 2));
                CV_T09_tracked_delivery_65536:
                    cover (rst_n && f_tracking && (f_trk_ahead == '0) &&
                           out_valid && out_ready &&
                           (f_trk_data == 64'h8080808080808080));
                CV_T10_tracked_delivery_minus65024:
                    cover (rst_n && f_tracking && (f_trk_ahead == '0) &&
                           out_valid && out_ready &&
                           (f_trk_data == 64'h7f7f7f7f80808080));
                CV_T11_tracking_cancelled_occupied_reset_then_delivery:
                    cover (rst_n && (f_reset_recovery_stage == R_DONE));
            end
        end
    endgenerate
endmodule

`default_nettype wire
