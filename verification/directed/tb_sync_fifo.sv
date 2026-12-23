`timescale 1ns/1ps
`default_nettype none

`ifndef TEST_FIFO_DEPTH
`define TEST_FIFO_DEPTH 4
`endif

`ifndef TEST_FIFO_WIDTH
`define TEST_FIFO_WIDTH 18
`endif

// Directed bring-up testbench for sync_fifo.
// The scoreboard models accepted pushes and pops on rising clock edges.
module tb_sync_fifo #(
    parameter int FIFO_DEPTH = `TEST_FIFO_DEPTH,
    parameter int FIFO_WIDTH = `TEST_FIFO_WIDTH
);
    localparam int MAX_QUEUE = 4096;

    logic clk = 1'b0;
    logic rst_n = 1'b0;
    logic in_valid = 1'b0;
    logic [FIFO_WIDTH-1:0] in_data = '0;
    logic in_ready;
    logic out_valid;
    logic out_ready = 1'b0;
    logic [FIFO_WIDTH-1:0] out_data;

    logic [FIFO_WIDTH-1:0] expected [0:MAX_QUEUE-1];
    integer q_head = 0;
    integer q_tail = 0;
    integer cycle = 0;
    integer pushes = 0;
    integer pops = 0;
    integer discarded = 0;
    logic last_in_accepted = 1'b0;
    logic last_out_accepted = 1'b0;
    logic stalled_before = 1'b0;
    logic [FIFO_WIDTH-1:0] stalled_data = '0;

    sync_fifo #(
        .DATA_WIDTH(FIFO_WIDTH),
        .DEPTH     (FIFO_DEPTH)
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

    always #5 clk = ~clk;

    function automatic logic [FIFO_WIDTH-1:0] next_value(input integer n);
        integer raw;
        begin
            raw = n * 13 + 5;
            next_value = raw[FIFO_WIDTH-1:0];
        end
    endfunction

    task automatic fail(input string message);
        begin
            $display(
                "FAIL [fifo depth=%0d width=%0d cycle=%0d]: %0s",
                FIFO_DEPTH, FIFO_WIDTH, cycle, message
            );
            $fatal(1);
        end
    endtask

    always @(posedge clk) begin : fifo_scoreboard
        integer occupancy;
        logic expected_ready;
        cycle = cycle + 1;
        last_in_accepted = 1'b0;
        last_out_accepted = 1'b0;

        if (!rst_n) begin
            if (in_ready !== 1'b0) fail("in_ready was not masked during reset");
            if (out_valid !== 1'b0) fail("out_valid was not masked during reset");
            discarded = discarded + (q_tail - q_head);
            q_head = 0;
            q_tail = 0;
            stalled_before = 1'b0;
        end else begin
            occupancy = q_tail - q_head;

            if (out_valid !== (occupancy > 0)) begin
                fail("out_valid did not match FIFO occupancy");
            end

            expected_ready = (occupancy < FIFO_DEPTH) ||
                             (out_ready && (occupancy > 0));
            if (in_ready !== expected_ready) begin
                fail("in_ready did not match capacity/pop rule");
            end

            if (stalled_before) begin
                if (out_valid !== 1'b1) fail("out_valid dropped during a stall");
                if (out_data !== stalled_data) fail("out_data changed during a stall");
            end

            if (out_valid && out_ready) begin
                if (occupancy == 0) fail("attempted to pop an empty FIFO");
                if (out_data !== expected[q_head]) begin
                    $display(
                        "Expected FIFO data 0x%0h, got 0x%0h",
                        expected[q_head], out_data
                    );
                    fail("FIFO output data or order was wrong");
                end
                last_out_accepted = 1'b1;
                pops = pops + 1;
                q_head = q_head + 1;
            end

            if (in_valid && in_ready) begin
                if (q_tail >= MAX_QUEUE) fail("testbench scoreboard overflow");
                expected[q_tail] = in_data;
                last_in_accepted = 1'b1;
                pushes = pushes + 1;
                q_tail = q_tail + 1;
            end

            if (out_valid && !out_ready) begin
                stalled_before = 1'b1;
                stalled_data = out_data;
            end else begin
                stalled_before = 1'b0;
            end
        end
    end

    // Call only while the testbench is at a falling edge.
    task automatic tick(
        input logic in_valid_drive,
        input logic out_ready_drive,
        input logic [FIFO_WIDTH-1:0] data_drive
    );
        begin
            in_valid = in_valid_drive;
            out_ready = out_ready_drive;
            in_data = data_drive;
            @(posedge clk);
            #1;
            @(negedge clk);
        end
    endtask

    task automatic reset_dut(input integer edges);
        begin
            rst_n = 1'b0;
            in_valid = 1'b0;
            out_ready = 1'b0;
            in_data = '0;
            #1;
            if (in_ready !== 1'b0 || out_valid !== 1'b0) begin
                fail("handshakes were not masked when reset was asserted");
            end
            repeat (edges) begin
                @(posedge clk);
                #1;
            end
            if (q_head != 0 || q_tail != 0) fail("reset did not clear model queue");
            @(negedge clk);
            rst_n = 1'b1;
        end
    endtask

    task automatic drain(input integer limit);
        integer waited;
        begin
            in_valid = 1'b0;
            out_ready = 1'b1;
            waited = 0;
            while ((q_head != q_tail) && (waited < limit)) begin
                tick(1'b0, 1'b1, '0);
                waited = waited + 1;
            end
            if (q_head != q_tail) fail("timed out while draining FIFO");
            tick(1'b0, 1'b1, '0);
            if (last_out_accepted) fail("empty FIFO produced an output");
        end
    endtask

    initial begin : stimulus
        integer i;
        integer stream_count;
        integer next_word;
        integer discarded_before;
        integer pushes_before;

        @(negedge clk);
        reset_dut(3);
        $display("[FIFO depth=%0d width=%0d] reset complete", FIFO_DEPTH, FIFO_WIDTH);

        // Fill every entry with out_ready low.
        for (i = 0; i < FIFO_DEPTH; i = i + 1) begin
            tick(1'b1, 1'b0, next_value(i));
            if (!last_in_accepted) fail("fill push was not accepted");
        end
        if (q_tail - q_head != FIFO_DEPTH) fail("FIFO did not reach full occupancy");

        // A full FIFO without a pop must not accept another push.
        tick(1'b1, 1'b0, next_value(FIFO_DEPTH));
        if (last_in_accepted) fail("full FIFO accepted without a pop");

        // Full FIFO with a valid pop must accept a simultaneous push.
        // Keep the stream running long enough to wrap the pointers many times.
        next_word = FIFO_DEPTH + 1;
        for (i = 0; i < FIFO_DEPTH + 3; i = i + 1) begin
            tick(1'b1, 1'b1, next_value(next_word));
            next_word = next_word + 1;
            if (!last_in_accepted || !last_out_accepted) begin
                fail("full FIFO did not perform simultaneous push and pop");
            end
        end

        // Stop pushing and drain the still-full FIFO.
        for (i = 0; i < FIFO_DEPTH; i = i + 1) begin
            tick(1'b0, 1'b1, '0);
            if (!last_out_accepted) fail("drain pop was missing");
            if (last_in_accepted) fail("unexpected push during drain");
        end
        drain(4);

        // Sustained simultaneous push/pop from empty exercises pointer wrap
        // and non-power-of-two address sequences for every supported depth.
        stream_count = 3 * FIFO_DEPTH + 7;
        next_word = 100;
        for (i = 0; i < stream_count; i = i + 1) begin
            tick(1'b1, 1'b1, next_value(next_word));
            next_word = next_word + 1;
            if (!last_in_accepted) fail("sustained stream push was not accepted");
            if ((i > 0) && !last_out_accepted) begin
                fail("sustained stream pop was missing after warm-up");
            end
        end
        drain(8);
        if (pushes - pops != discarded) fail("FIFO transaction conservation failed");

        // Hold valid output data under a deliberate output stall.
        tick(1'b1, 1'b0, next_value(500));
        if (!last_in_accepted) fail("single push before stall was not accepted");
        tick(1'b0, 1'b0, '0);
        tick(1'b0, 1'b0, '0);
        tick(1'b0, 1'b1, '0);
        if (!last_out_accepted) fail("stalled output was not accepted when ready rose");
        drain(4);

        // Reset with a queued word must discard it and release cleanly.
        tick(1'b1, 1'b0, next_value(600));
        discarded_before = discarded;
        reset_dut(2);
        if (discarded - discarded_before != 1) fail("reset did not discard queued FIFO word");
        if (out_valid !== 1'b0) fail("out_valid was high immediately after reset");
        tick(1'b0, 1'b1, '0);
        if (out_valid !== 1'b0) fail("pre-reset data reappeared after reset");

        // Post-reset traffic must work normally.
        pushes_before = pushes;
        tick(1'b1, 1'b1, next_value(700));
        if (!last_in_accepted) fail("post-reset push was not accepted");
        drain(4);
        if (pushes - pushes_before != 1) fail("post-reset push count was wrong");
        if (q_head != q_tail) fail("FIFO left unexpected queued entries");
        if (pushes != pops + discarded) fail("final FIFO conservation failed");

        $display(
            "FIFO PASS depth=%0d width=%0d pushes=%0d pops=%0d discarded=%0d",
            FIFO_DEPTH, FIFO_WIDTH, pushes, pops, discarded
        );
        $finish;
    end
endmodule

`default_nettype wire
