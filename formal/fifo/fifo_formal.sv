`default_nettype none

// Phase 3A.1 formal environment for the actual rtl/sync_fifo.sv module.
//
// The checked RTL is instantiated unchanged below.  Yosys' slang frontend
// (read_slang) resolves the hierarchical references to the DUT's count,
// pointers, push/pop logic and memory; checked signals are therefore DUT
// signals, not a second FIFO implementation.
//
// Environment assumptions:
//   A_initial_reset: the first sampled edge is a synchronous reset edge.
//   A_source_holds_valid/data: a stalled offered input is held until
//       acceptance or reset (current rst_n low allows the source to drop it).
// Downstream out_ready is completely unconstrained, including long stalls.
// After the first edge, rst_n is arbitrary on every later cycle.
// No fairness or liveness assumptions are used.
module fifo_formal #(
    parameter int DATA_WIDTH = 18,
    parameter int DEPTH      = 4
) (
    input  logic                  clk,
    input  logic                  rst_n,
    input  logic                  in_valid,
    input  logic [DATA_WIDTH-1:0] in_data,
    output logic                  in_ready,
    output logic                  out_valid,
    input  logic                  out_ready,
    output logic [DATA_WIDTH-1:0] out_data
);
    localparam int ADDR_WIDTH  = (DEPTH > 1) ? $clog2(DEPTH) : 1;
    localparam int COUNT_WIDTH = $clog2(DEPTH + 1);
    localparam int SUM_WIDTH   = ((ADDR_WIDTH > COUNT_WIDTH) ? ADDR_WIDTH : COUNT_WIDTH) + 1;
    localparam logic [ADDR_WIDTH-1:0]  LAST_ADDR = ADDR_WIDTH'(DEPTH - 1);
    localparam logic [COUNT_WIDTH-1:0] FULL_COUNT = COUNT_WIDTH'(DEPTH);

    // The DUT under verification: the actual frozen RTL, unchanged.
    sync_fifo #(
        .DATA_WIDTH(DATA_WIDTH),
        .DEPTH(DEPTH)
    ) dut (
        .clk(clk),
        .rst_n(rst_n),
        .in_valid(in_valid),
        .in_data(in_data),
        .in_ready(in_ready),
        .out_valid(out_valid),
        .out_ready(out_ready),
        .out_data(out_data)
    );

    // DUT-internal signals observed through read_slang's supported
    // hierarchical-reference elaboration.  These are direct aliases of the
    // instantiated DUT's signals.
    wire [COUNT_WIDTH-1:0] dut_count;
    wire [ADDR_WIDTH-1:0] dut_read_ptr;
    wire [ADDR_WIDTH-1:0] dut_write_ptr;
    wire dut_push;
    wire dut_pop;
    assign dut_count = dut.count;
    assign dut_read_ptr = dut.read_ptr;
    assign dut_write_ptr = dut.write_ptr;
    assign dut_push = dut.push;
    assign dut_pop = dut.pop;

    // Auxiliary invariants for the next-state pointer/occupancy relation.
    wire [SUM_WIDTH-1:0] read_plus_count;
    wire [SUM_WIDTH-1:0] reduced_write_ptr;
    wire [SUM_WIDTH-1:0] full_count_ext;
    assign read_plus_count = SUM_WIDTH'(dut_read_ptr) + SUM_WIDTH'(dut_count);
    assign full_count_ext = SUM_WIDTH'(FULL_COUNT);
    assign reduced_write_ptr =
        (read_plus_count >= full_count_ext)
            ? (read_plus_count - full_count_ext)
            : read_plus_count;

    wire [ADDR_WIDTH-1:0] write_ptr_inc;
    wire [ADDR_WIDTH-1:0] read_ptr_inc;
    assign write_ptr_inc =
        (dut_write_ptr == LAST_ADDR) ? '0 : (dut_write_ptr + 1'b1);
    assign read_ptr_inc =
        (dut_read_ptr == LAST_ADDR) ? '0 : (dut_read_ptr + 1'b1);

    localparam [2:0] R_IDLE = 3'd0;
    localparam [2:0] R_PRE_ACCEPTED = 3'd1;
    localparam [2:0] R_IN_RESET = 3'd2;
    localparam [2:0] R_RELEASED = 3'd3;
    localparam [2:0] R_POST_ACCEPTED = 3'd4;

    wire ext_push;
    wire ext_pop;
    assign ext_push = in_valid && in_ready;
    assign ext_pop = out_valid && out_ready;

    // Initialized history-valid guard.  Every $past use below is guarded by
    // this register; its initial value is zero, so the first sampled edge
    // cannot make an uninitialized-history assertion or assumption.
    logic f_past_valid = 1'b0;
    logic f_full_seen = 1'b0;
    logic [3:0] f_stall_run = '0;
    logic f_reset_seen = 1'b0;
    logic f_post_reset_input = 1'b0;
    logic f_active_seen = 1'b0;
    logic [2:0] f_recovery_stage = R_IDLE;

    // History used only by cover goals.  f_stall_run counts completed
    // consecutive stalled cycles; >=2 before the current cycle's third stall.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            f_full_seen <= 1'b0;
            f_stall_run <= '0;
            f_reset_seen <= 1'b1;
            f_post_reset_input <= 1'b0;
        end else begin
            if (dut_count == FULL_COUNT) begin
                f_full_seen <= 1'b1;
            end else if (dut_count == '0) begin
                f_full_seen <= 1'b0;
            end
            if (out_valid && !out_ready) begin
                if (f_stall_run != 4'hf) begin
                    f_stall_run <= f_stall_run + 1'b1;
                end
            end else begin
                f_stall_run <= '0;
            end
            if (f_reset_seen && ext_push) begin
                f_post_reset_input <= 1'b1;
            end
        end
    end

    // True after at least one active (rst_n high) sampled cycle.  It is not
    // cleared by reset, so V06 can distinguish a later reset from the
    // initialization-only reset that may immediately follow the first edge.
    always_ff @(posedge clk) begin
        if (rst_n) begin
            f_active_seen <= 1'b1;
        end
    end

    // Recovery sequence state, all cover-only history:
    //   IDLE -> PRE_ACCEPTED on an accepted input;
    //   PRE_ACCEPTED -> IN_RESET only if reset is sampled while occupied;
    //   IN_RESET survives consecutive reset cycles, then -> RELEASED or
    //   directly -> POST_ACCEPTED on the first released edge if a new input
    //   is accepted there;
    //   RELEASED -> POST_ACCEPTED on a new accepted input;
    //   POST_ACCEPTED -> stays until reset or the recovery output cover fires.
    // Any reset in RELEASED or POST_ACCEPTED discards that failed attempt.
    // Other reset cycles without PRE_ACCEPTED+occupied clear the history.
    // The state is zero-initialized (verified from RTLIL), not an assumption.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            case (f_recovery_stage)
                R_PRE_ACCEPTED:
                    f_recovery_stage <= (dut_count != '0) ? R_IN_RESET : R_IDLE;
                R_IN_RESET:
                    f_recovery_stage <= R_IN_RESET;
                default:
                    f_recovery_stage <= R_IDLE;
            endcase
        end else begin
            case (f_recovery_stage)
                R_IDLE:
                    if (ext_push) f_recovery_stage <= R_PRE_ACCEPTED;
                R_PRE_ACCEPTED: ;
                R_IN_RESET:
                    f_recovery_stage <= ext_push ? R_POST_ACCEPTED : R_RELEASED;
                R_RELEASED:
                    if (ext_push) f_recovery_stage <= R_POST_ACCEPTED;
                R_POST_ACCEPTED: ;
                default:
                    f_recovery_stage <= R_IDLE;
            endcase
        end
    end

    always_ff @(posedge clk) begin
        f_past_valid <= 1'b1;

        // Initial synchronous reset edge.  The only reset restriction before
        // initialization; later cycles may assert rst_n arbitrarily.
        if (!f_past_valid) begin
            A_initial_reset: assume (!rst_n);
        end

        // Reset masks the DUT's handshake outputs combinationally.
        if (!rst_n) begin
            F07_handshakes_masked_in_reset: assert (!in_ready && !out_valid);
        end

        if (f_past_valid) begin
            // Ready/valid source contract.  A stalled valid offer stays valid
            // with stable data unless the current cycle asserts reset.
            if ($past(rst_n) && $past(in_valid) && !$past(in_ready) && rst_n) begin
                A_source_holds_valid: assume (in_valid);
                A_source_holds_data: assume (in_data == $past(in_data));
            end

            // F01: occupancy bounds after initialization.
            F01_occupancy_bounds: assert (dut_count <= FULL_COUNT);

            // F02: an empty FIFO never pops.
            if (dut_count == '0) begin
                F02_no_underflow: assert (!dut_pop);
            end

            // F03: a full FIFO never pushes unless it also pops.
            if ((dut_count == FULL_COUNT) && dut_push) begin
                F03_no_overflow: assert (dut_pop);
            end

            // F04/F05: pointer address bounds.  Depth 1 forces the one-bit
            // pointer to its sole legal value zero.
            F04_read_pointer_bounds: assert (dut_read_ptr <= LAST_ADDR);
            F05_write_pointer_bounds: assert (dut_write_ptr <= LAST_ADDR);

            // F06: state transition cases derived from externally sampled
            // admissions (in_valid && in_ready), not internal push/pop.
            if ($past(rst_n)) begin
                case ({$past(in_valid) && $past(in_ready),
                       $past(out_valid) && $past(out_ready)})
                    2'b10: F06_push_only_increments:
                        assert (dut_count == ($past(dut_count) + 1'b1));
                    2'b01: F06_pop_only_decrements:
                        assert (dut_count == ($past(dut_count) - 1'b1));
                    2'b11: F06_simultaneous_holds:
                        assert (dut_count == $past(dut_count));
                    default: F06_idle_holds:
                        assert (dut_count == $past(dut_count));
                endcase
            end

            // F07: after a sampled reset edge, control state is cleared and
            // no stale output remains valid.  Memory is deliberately not
            // checked and is not required to reset.
            if (!$past(rst_n)) begin
                F07_reset_clears_control:
                    assert ((dut_count == '0) &&
                            (dut_read_ptr == '0) &&
                            (dut_write_ptr == '0));
                F07_reset_invalidates_output: assert (!out_valid);
            end

            // F08: a stalled valid output remains stable through the next
            // active cycle.  Current rst_n low is the reset exception.
            if ($past(rst_n) && $past(out_valid) && !$past(out_ready) && rst_n) begin
                F08_stall_valid_stable: assert (out_valid);
                F08_stall_data_stable: assert (out_data == $past(out_data));
            end

            // Strengthening invariants.  These are assertions, not
            // environmental assumptions; each is proved with the safety set.
            S01_pointer_count_relation:
                assert (dut_write_ptr == reduced_write_ptr[ADDR_WIDTH-1:0]);
            S02_ready_equation:
                assert (in_ready == (rst_n && ((dut_count != FULL_COUNT) ||
                                               (out_valid && out_ready))));
            S03_valid_equation:
                assert (out_valid == (rst_n && (dut_count != '0)));
            S04_internal_push_matches_external:
                assert (dut_push == (in_valid && in_ready));
            S05_internal_pop_matches_external:
                assert (dut_pop == (out_valid && out_ready));
            S06_partial_occupancy_pointers_differ:
                assert ((dut_count > 0 && dut_count < FULL_COUNT) ->
                        (dut_read_ptr != dut_write_ptr));
            S07_empty_or_full_pointers_equal:
                assert (((dut_count == '0) || (dut_count == FULL_COUNT)) ->
                        (dut_read_ptr == dut_write_ptr));
            S08_out_data_is_head:
                assert (out_data == dut.memory[dut_read_ptr]);

            if ($past(rst_n)) begin
                if ($past(in_valid) && $past(in_ready)) begin
                    S09_write_ptr_advances:
                        assert (dut_write_ptr == $past(write_ptr_inc));
                end else begin
                    S10_write_ptr_holds:
                        assert (dut_write_ptr == $past(dut_write_ptr));
                end
                if ($past(out_valid) && $past(out_ready)) begin
                    S11_read_ptr_advances:
                        assert (dut_read_ptr == $past(read_ptr_inc));
                end else begin
                    S12_read_ptr_holds:
                        assert (dut_read_ptr == $past(dut_read_ptr));
                end
            end

            // Required cover goals.  These are reachability witnesses only,
            // not safety proof.  For DEPTH=1, LAST_ADDR=0 so the three
            // pointer checks are explicitly adapted: a pop/push at the sole
            // legal address is the zero-distance wrap-to-self event.
            C01_fifo_becomes_full:
                cover (dut_count == FULL_COUNT);
            C02_fifo_drains_from_full_to_empty:
                cover ((dut_count == '0) && f_full_seen);
            C03_simultaneous_push_pop:
                cover (ext_push && ext_pop);
            C04_simultaneous_push_pop_full:
                cover ((dut_count == FULL_COUNT) && ext_push && ext_pop);
            C05_read_pointer_wraparound:
                cover (f_past_valid && rst_n && $past(rst_n) &&
                       $past(out_valid) && $past(out_ready) &&
                       ($past(dut_read_ptr) == LAST_ADDR) &&
                       (dut_read_ptr == '0));
            C06_write_pointer_wraparound:
                cover (f_past_valid && rst_n && $past(rst_n) &&
                       $past(in_valid) && $past(in_ready) &&
                       ($past(dut_write_ptr) == LAST_ADDR) &&
                       (dut_write_ptr == '0));
            C07_extended_output_stall_3plus:
                cover (out_valid && !out_ready && (f_stall_run >= 2));
            C08_recovery_after_output_stall:
                cover (out_valid && out_ready && (f_stall_run > 0));
            C09_reset_while_fifo_occupied:
                cover (!rst_n && (dut_count != '0));
            C10_successful_post_reset_transaction:
                cover (out_valid && out_ready && f_post_reset_input);
            C11_recovery_after_occupied_reset:
                cover (rst_n && (f_recovery_stage == R_POST_ACCEPTED) && ext_pop);

            // Additional cover goals for the explicit vacuity/overconstraint
            // audit: the assumptions must not exclude normal traffic,
            // backpressure or later arbitrary resets.
            V01_accepted_input:
                cover (ext_push);
            V02_accepted_output:
                cover (ext_pop);
            V03_empty_after_traffic:
                cover ((dut_count == '0) && ($past(dut_count) != '0) && $past(rst_n));
            V04_output_backpressure:
                cover (out_valid && !out_ready);
            V05_input_backpressure:
                cover (rst_n && in_valid && !in_ready &&
                       (dut_count == FULL_COUNT));
            V06_later_arbitrary_reset:
                cover (!rst_n && f_active_seen);
        end
    end
endmodule

`default_nettype wire
