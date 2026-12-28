`default_nettype none

// Phase 3A.3 Stage A prototype: symbolic single-transaction FIFO ordering.
//
// The DUT is the actual frozen rtl/sync_fifo.sv.  f_track_sel is an
// unconstrained formal choice.  At most one accepted push is tracked; reset
// ends the tracking epoch.  The tracking state is formal-only and never feeds
// the DUT.
module fifo_ordering_formal #(
    parameter int DATA_WIDTH = 18,
    parameter int DEPTH      = 4
) (
    input  logic                  clk,
    input  logic                  rst_n,
    input  logic                  in_valid,
    input  logic [DATA_WIDTH-1:0] in_data,
    input  logic                  f_track_sel,
    output logic                  in_ready,
    output logic                  out_valid,
    input  logic                  out_ready,
    output logic [DATA_WIDTH-1:0] out_data
);
    localparam int ADDR_WIDTH  = (DEPTH > 1) ? $clog2(DEPTH) : 1;
    localparam int COUNT_WIDTH = $clog2(DEPTH + 1);
    localparam int SUM_WIDTH =
        ((ADDR_WIDTH > COUNT_WIDTH) ? ADDR_WIDTH : COUNT_WIDTH) + 1;
    localparam logic [ADDR_WIDTH-1:0] LAST_ADDR = ADDR_WIDTH'(DEPTH - 1);
    localparam logic [COUNT_WIDTH-1:0] FULL_COUNT = COUNT_WIDTH'(DEPTH);

    sync_fifo #(
        .DATA_WIDTH(DATA_WIDTH),
        .DEPTH(DEPTH)
    ) dut (
        .clk      (clk),
        .rst_n    (rst_n),
        .in_valid (in_valid),
        .in_data  (in_data),
        .in_ready (in_ready),
        .out_valid(out_valid),
        .out_ready(out_ready),
        .out_data (out_data)
    );

    wire [COUNT_WIDTH-1:0] obs_fifo_count;
    wire [ADDR_WIDTH-1:0] obs_fifo_read_ptr;
    wire [ADDR_WIDTH-1:0] obs_fifo_write_ptr;
    wire obs_fifo_push;
    wire obs_fifo_pop;
    assign obs_fifo_count = dut.count;
    assign obs_fifo_read_ptr = dut.read_ptr;
    assign obs_fifo_write_ptr = dut.write_ptr;
    assign obs_fifo_push = dut.push;
    assign obs_fifo_pop = dut.pop;

    wire ext_push = in_valid && in_ready;
    wire ext_pop = out_valid && out_ready;

    logic f_past_valid = 1'b0;
    logic f_tracking = 1'b0;
    logic [DATA_WIDTH-1:0] f_trk_data = '0;
    logic [COUNT_WIDTH-1:0] f_trk_ahead = '0;

    // Explicit non-power-of-two wrapped index of the tracked transaction.
    wire [SUM_WIDTH-1:0] trk_sum;
    wire [SUM_WIDTH-1:0] trk_reduced;
    wire [SUM_WIDTH-1:0] depth_ext;
    wire [SUM_WIDTH-1:0] read_plus_count;
    wire [SUM_WIDTH-1:0] reduced_write_ptr;
    wire [ADDR_WIDTH-1:0] trk_addr;
    wire [ADDR_WIDTH-1:0] write_ptr_inc;
    wire [ADDR_WIDTH-1:0] read_ptr_inc;

    assign trk_sum = SUM_WIDTH'(obs_fifo_read_ptr) + SUM_WIDTH'(f_trk_ahead);
    assign depth_ext = SUM_WIDTH'(DEPTH);
    assign trk_reduced = (trk_sum >= depth_ext) ? (trk_sum - depth_ext) : trk_sum;
    assign read_plus_count = SUM_WIDTH'(obs_fifo_read_ptr) + SUM_WIDTH'(obs_fifo_count);
    assign reduced_write_ptr =
        (read_plus_count >= SUM_WIDTH'(FULL_COUNT))
            ? (read_plus_count - SUM_WIDTH'(FULL_COUNT))
            : read_plus_count;
    assign trk_addr = trk_reduced[ADDR_WIDTH-1:0];
    assign write_ptr_inc = (obs_fifo_write_ptr == LAST_ADDR) ? '0 : (obs_fifo_write_ptr + 1'b1);
    assign read_ptr_inc = (obs_fifo_read_ptr == LAST_ADDR) ? '0 : (obs_fifo_read_ptr + 1'b1);

    always_ff @(posedge clk) begin
        f_past_valid <= 1'b1;
        if (!rst_n) begin
            f_tracking <= 1'b0;
            f_trk_data <= '0;
            f_trk_ahead <= '0;
        end else if (!f_tracking) begin
            if (ext_push && f_track_sel) begin
                f_tracking <= 1'b1;
                f_trk_data <= in_data;
                f_trk_ahead <= obs_fifo_count - ext_pop;
            end
        end else if (ext_pop) begin
            if (f_trk_ahead == '0) begin
                f_tracking <= 1'b0;
            end else begin
                f_trk_ahead <= f_trk_ahead - 1'b1;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (!f_past_valid) begin
            A_initial_reset: assume (!rst_n);
        end
        if (f_past_valid) begin
            if ($past(rst_n) && $past(in_valid) && !$past(in_ready) && rst_n) begin
                A_source_holds_valid: assume (in_valid);
                A_source_holds_data: assume (in_data == $past(in_data));
            end

            // Main FIFO ordering lemma (L).
            if (f_tracking && (f_trk_ahead == '0) && rst_n) begin
                L01_tracked_head_valid: assert (out_valid);
                L01_tracked_head_data: assert (out_data == f_trk_data);
            end
            if (f_tracking) begin
                L02_tracked_ahead_lt_count: assert (f_trk_ahead < obs_fifo_count);
            end
            if (!$past(rst_n)) begin
                L03_reset_ends_tracking: assert (!f_tracking);
            end

            // Proved FIFO control invariants and payload-location strengthening.
            S_F01_count_bound: assert (obs_fifo_count <= FULL_COUNT);
            if (obs_fifo_count == '0) begin
                S_F02_no_underflow: assert (!obs_fifo_pop);
            end
            if ((obs_fifo_count == FULL_COUNT) && obs_fifo_push) begin
                S_F03_no_overflow: assert (obs_fifo_pop);
            end
            S_F04_read_pointer_bound: assert (obs_fifo_read_ptr <= LAST_ADDR);
            S_F05_write_pointer_bound: assert (obs_fifo_write_ptr <= LAST_ADDR);
            S_F06_pointer_count_relation:
                assert (obs_fifo_write_ptr == reduced_write_ptr[ADDR_WIDTH-1:0]);
            S_F07_partial_pointers_differ:
                assert (((obs_fifo_count > 0) && (obs_fifo_count < FULL_COUNT)) ->
                        (obs_fifo_read_ptr != obs_fifo_write_ptr));
            S_F08_empty_full_pointers_equal:
                assert (((obs_fifo_count == '0) || (obs_fifo_count == FULL_COUNT)) ->
                        (obs_fifo_read_ptr == obs_fifo_write_ptr));
            if (rst_n && f_tracking) begin
                S_F10_tracked_memory_location:
                    assert (dut.memory[trk_addr] == f_trk_data);
            end

            S_F11_push_matches_external: assert (obs_fifo_push == ext_push);
            S_F12_pop_matches_external: assert (obs_fifo_pop == ext_pop);
            S_F13_ready_equation:
                assert (in_ready == (rst_n && ((obs_fifo_count != FULL_COUNT) ||
                                              (out_valid && out_ready))));
            S_F14_valid_equation:
                assert (out_valid == (rst_n && (obs_fifo_count != '0)));
            if ($past(rst_n)) begin
                case ({$past(ext_push), $past(ext_pop)})
                    2'b10: S_F15_push_only_increments:
                        assert (obs_fifo_count == ($past(obs_fifo_count) + 1'b1));
                    2'b01: S_F16_pop_only_decrements:
                        assert (obs_fifo_count == ($past(obs_fifo_count) - 1'b1));
                    2'b11: S_F17_simultaneous_holds:
                        assert (obs_fifo_count == $past(obs_fifo_count));
                    default: S_F18_idle_holds:
                        assert (obs_fifo_count == $past(obs_fifo_count));
                endcase
            end
            if ($past(rst_n)) begin
                if ($past(ext_push)) begin
                    S_F19_write_ptr_advances:
                        assert (obs_fifo_write_ptr == $past(write_ptr_inc));
                end else begin
                    S_F20_write_ptr_holds:
                        assert (obs_fifo_write_ptr == $past(obs_fifo_write_ptr));
                end
                if ($past(ext_pop)) begin
                    S_F21_read_ptr_advances:
                        assert (obs_fifo_read_ptr == $past(read_ptr_inc));
                end else begin
                    S_F22_read_ptr_holds:
                        assert (obs_fifo_read_ptr == $past(obs_fifo_read_ptr));
                end
            end
            if (!$past(rst_n)) begin
                S_F23_reset_clears_control:
                    assert ((obs_fifo_count == '0) && (obs_fifo_read_ptr == '0) &&
                            (obs_fifo_write_ptr == '0));
            end
        end
    end

    // Non-vacuity for the tracked-item machinery (no timing assumptions).
    generate
        always_ff @(posedge clk) begin
            if (f_past_valid) begin
                CV_F01_tracking_started:
                    cover (f_tracking && $past(!f_tracking) &&
                           $past(rst_n && ext_push && f_track_sel));
                CV_F02_tracked_delivery_at_head:
                    cover (rst_n && f_tracking && (f_trk_ahead == '0) &&
                           out_valid && out_ready);
                CV_F03_tracked_ahead_max:
                    cover (f_tracking && (f_trk_ahead == FULL_COUNT - 1'b1) &&
                           (obs_fifo_count == FULL_COUNT));
            end
        end
    endgenerate
endmodule

`default_nettype wire
