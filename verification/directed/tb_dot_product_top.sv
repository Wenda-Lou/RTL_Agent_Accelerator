`timescale 1ns/1ps
`default_nettype none

`ifndef TEST_FIFO_DEPTH
`define TEST_FIFO_DEPTH 4
`endif

// Directed bring-up testbench for dot_product_top.
// All stimulus changes at falling edges; the monitor scores transfers on
// rising edges before nonblocking state updates take effect.
module tb_dot_product_top #(
    parameter int FIFO_DEPTH = `TEST_FIFO_DEPTH
);
    localparam int MAX_EXPECTED = 4096;

    logic clk = 1'b0;
    logic rst_n = 1'b0;
    logic in_valid = 1'b0;
    logic in_ready;
    logic [63:0] in_data = 64'd0;
    logic out_valid;
    logic out_ready = 1'b0;
    logic signed [17:0] out_data;

    logic signed [17:0] expected_values [0:MAX_EXPECTED-1];
    integer accepted_cycles [0:MAX_EXPECTED-1];
    integer delivered_latency [0:MAX_EXPECTED-1];
    integer q_head = 0;
    integer q_tail = 0;
    integer cycle = 0;
    integer accepted_count = 0;
    integer delivered_count = 0;
    integer discarded_count = 0;
    integer last_latency = 0;
    logic last_in_accepted = 1'b0;
    logic last_out_accepted = 1'b0;
    logic last_in_ready = 1'b0;
    logic last_out_valid = 1'b0;
    logic stalled_before = 1'b0;
    logic signed [17:0] stalled_data = 18'sd0;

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

    always #5 clk = ~clk;

    function automatic logic [63:0] pack_dot(
        input integer x0,
        input integer x1,
        input integer x2,
        input integer x3,
        input integer w0,
        input integer w1,
        input integer w2,
        input integer w3
    );
        begin
            pack_dot = {
                w3[7:0], w2[7:0], w1[7:0], w0[7:0],
                x3[7:0], x2[7:0], x1[7:0], x0[7:0]
            };
        end
    endfunction

    function automatic logic signed [17:0] expected_dot(input logic [63:0] data);
        integer i;
        integer xi;
        integer wi;
        integer total;
        begin
            total = 0;
            for (i = 0; i < 4; i = i + 1) begin
                xi = $signed(data[8*i +: 8]);
                wi = $signed(data[32 + 8*i +: 8]);
                total = total + xi * wi;
            end
            expected_dot = total[17:0];
        end
    endfunction

    function automatic logic [63:0] pattern_word(input integer index);
        integer x0;
        integer x1;
        integer x2;
        integer x3;
        integer w0;
        integer w1;
        integer w2;
        integer w3;
        begin
            x0 = ((index * 7 + 3) % 256) - 128;
            x1 = ((index * 11 + 29) % 256) - 128;
            x2 = ((index * 13 + 53) % 256) - 128;
            x3 = ((index * 17 + 97) % 256) - 128;
            w0 = ((index * 19 + 5) % 256) - 128;
            w1 = ((index * 23 + 41) % 256) - 128;
            w2 = ((index * 29 + 71) % 256) - 128;
            w3 = ((index * 31 + 113) % 256) - 128;
            pattern_word = pack_dot(x0, x1, x2, x3, w0, w1, w2, w3);
        end
    endfunction

    task automatic fail(input string message);
        begin
            $display(
                "FAIL [top depth=%0d cycle=%0d]: %0s",
                FIFO_DEPTH, cycle, message
            );
            $fatal(1);
        end
    endtask

    always @(posedge clk) begin : top_scoreboard
        logic signed [17:0] expected_now;
        cycle = cycle + 1;
        last_in_accepted = 1'b0;
        last_out_accepted = 1'b0;
        last_in_ready = in_ready;
        last_out_valid = out_valid;

        if (!rst_n) begin
            if (in_ready !== 1'b0) fail("in_ready was not masked during reset");
            if (out_valid !== 1'b0) fail("out_valid was not masked during reset");
            discarded_count = discarded_count + (q_tail - q_head);
            q_head = 0;
            q_tail = 0;
            stalled_before = 1'b0;
        end else begin
            if (stalled_before) begin
                if (out_valid !== 1'b1) fail("out_valid dropped during a stall");
                if (out_data !== stalled_data) fail("out_data changed during a stall");
            end

            if (out_valid && out_ready) begin
                if (q_head >= q_tail) fail("unexpected output transaction");
                expected_now = expected_values[q_head];
                if (out_data !== expected_now) begin
                    $display(
                        "Expected 0x%05h for transaction %0d, got 0x%05h",
                        expected_now, q_head, out_data
                    );
                    fail("output arithmetic or transaction order was wrong");
                end
                last_latency = cycle - accepted_cycles[q_head];
                delivered_latency[q_head] = last_latency;
                delivered_count = delivered_count + 1;
                last_out_accepted = 1'b1;
                q_head = q_head + 1;
            end

            if (in_valid && in_ready) begin
                if (q_tail >= MAX_EXPECTED) fail("testbench scoreboard overflow");
                expected_values[q_tail] = expected_dot(in_data);
                accepted_cycles[q_tail] = cycle;
                accepted_count = accepted_count + 1;
                last_in_accepted = 1'b1;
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
        input logic [63:0] data_drive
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
            in_data = 64'd0;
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
            #1;
            if (in_ready !== 1'b1) fail("in_ready did not recover after reset");
            if (out_valid !== 1'b0) fail("out_valid rose immediately after reset");
        end
    endtask

    task automatic drain(input integer limit);
        integer waited;
        begin
            in_valid = 1'b0;
            out_ready = 1'b1;
            waited = 0;
            while ((q_head != q_tail) && (waited < limit)) begin
                tick(1'b0, 1'b1, 64'd0);
                waited = waited + 1;
            end
            if (q_head != q_tail) fail("timed out while draining outputs");
            tick(1'b0, 1'b1, 64'd0);
            if (last_out_accepted) fail("extra output appeared after queue drained");
        end
    endtask

    task automatic send_single(input logic [63:0] data);
        begin
            in_valid = 1'b1;
            out_ready = 1'b1;
            in_data = data;
            @(posedge clk);
            #1;
            if (!last_in_accepted) fail("single input was not accepted");
            @(negedge clk);
            in_valid = 1'b0;
            drain(20);
        end
    endtask

    initial begin : stimulus
        integer i;
        integer k;
        integer start_tail;
        integer start_accepted;
        integer start_delivered;
        integer discarded_before;
        integer stream_count;
        logic [63:0] held_input;
        logic [63:0] word;

        @(negedge clk);
        reset_dut(3);
        $display("[top depth=%0d] reset-idle passed", FIFO_DEPTH);

        // Directed arithmetic boundaries through the complete top level.
        // Self-check the testbench oracle's named constants first so these
        // vectors really exercise 0, 70, +65536, -65024 and other signs.
        if (expected_dot(pack_dot(0, 0, 0, 0, 0, 0, 0, 0)) !== 18'sd0)
            fail("testbench arithmetic self-check failed for zero");
        if (expected_dot(pack_dot(1, 2, 3, 4, 5, 6, 7, 8)) !== 18'sd70)
            fail("testbench arithmetic self-check failed for positive sum");
        if (expected_dot(pack_dot(
                -128, -128, -128, -128, -128, -128, -128, -128
            )) !== 18'sd65536)
            fail("testbench arithmetic self-check failed for maximum");
        if (expected_dot(pack_dot(
                -128, -128, -128, -128, 127, 127, 127, 127
            )) !== -18'sd65024)
            fail("testbench arithmetic self-check failed for minimum");
        if (expected_dot(pack_dot(-1, -2, -3, -4, 5, -6, 7, -8)) !== 18'sd18)
            fail("testbench arithmetic self-check failed for mixed signs");

        send_single(pack_dot(0, 0, 0, 0, 0, 0, 0, 0));
        send_single(pack_dot(1, 2, 3, 4, 5, 6, 7, 8));
        send_single(pack_dot(-1, -2, -3, -4, 5, -6, 7, -8));
        send_single(pack_dot(-128, -128, -128, -128, -128, -128, -128, -128));
        send_single(pack_dot(-128, -128, -128, -128, 127, 127, 127, 127));
        send_single(pack_dot(127, 127, 127, 127, 127, 127, 127, 127));
        send_single(pack_dot(-128, 127, -1, 64, 127, 127, -128, 127));
        send_single(pack_dot(-128, 0, 0, 0, -128, 0, 0, 0));
        send_single(pack_dot(0, 0, 0, 127, 0, 0, 0, 127));
        send_single(pack_dot(0, 0, -128, 0, 0, 0, 127, 0));
        send_single(pack_dot(127, -128, 1, -1, -128, 127, -1, 1));
        if (delivered_count != 11) fail("not all arithmetic cases were delivered");
        $display("[top depth=%0d] arithmetic boundaries passed", FIFO_DEPTH);

        // Continuous traffic: every input edge accepts; outputs start three
        // edges later and then also appear one cycle apart.
        stream_count = 24;
        start_tail = q_tail;
        start_accepted = accepted_count;
        start_delivered = delivered_count;
        for (i = 0; i < stream_count; i = i + 1) begin
            tick(1'b1, 1'b1, pattern_word(i));
            if (!last_in_accepted) fail("continuous stream input was not accepted");
            if ((i >= 3) && !last_out_accepted) begin
                fail("continuous stream output was not accepted every cycle");
            end
        end
        drain(40);
        if (accepted_count - start_accepted != stream_count) begin
            fail("continuous stream lost or duplicated an accepted input");
        end
        if (delivered_count - start_delivered != stream_count) begin
            fail("continuous stream lost or duplicated an output");
        end
        for (k = 0; k < stream_count; k = k + 1) begin
            if (delivered_latency[start_tail + k] != 3) begin
                $display(
                    "Transaction %0d latency was %0d cycles",
                    k, delivered_latency[start_tail + k]
                );
                fail("input-to-output transaction latency was not 3 cycles");
            end
            if ((k > 0) &&
                (accepted_cycles[start_tail + k] !=
                 accepted_cycles[start_tail + k - 1] + 1)) begin
                fail("input initiation interval was not one cycle");
            end
        end
        $display(
            "[top depth=%0d] continuous stream passed: latency=3 cycles II=1",
            FIFO_DEPTH
        );

        // Input bubbles must not create transactions; accepted transactions
        // still drain with their own data.
        start_tail = q_tail;
        start_accepted = accepted_count;
        start_delivered = delivered_count;
        for (i = 0; i < 15; i = i + 1) begin
            if ((i % 4) == 1) begin
                tick(1'b0, 1'b1, 64'd0);
                if (last_in_accepted) fail("bubble was counted as an accepted input");
            end else begin
                tick(1'b1, 1'b1, pattern_word(60 + i));
                if (!last_in_accepted) fail("input around a bubble was not accepted");
            end
        end
        drain(30);
        if (accepted_count - start_accepted != delivered_count - start_delivered) begin
            fail("input bubbles caused transaction loss or duplication");
        end
        if (q_head != q_tail) fail("bubble phase left queued outputs");
        $display("[top depth=%0d] input bubbles passed", FIFO_DEPTH);

        // Fill the output FIFO and both compute stages with out_ready low.
        start_tail = q_tail;
        start_accepted = accepted_count;
        start_delivered = delivered_count;
        for (i = 0; i < FIFO_DEPTH + 2; i = i + 1) begin
            tick(1'b1, 1'b0, pattern_word(200 + i));
            if (!last_in_accepted) fail("expected input acceptance while filling");
            if (last_out_accepted) fail("output accepted while out_ready was low");
        end
        if (!out_valid) fail("out_valid was not high after filling with out_ready low");

        // The next offered word must remain offered unchanged until accepted.
        held_input = pattern_word(900);
        tick(1'b1, 1'b0, held_input);
        if (last_in_accepted) fail("accepted input while full and not popping");
        if (!out_valid) fail("output valid dropped at full-FIFO stall");
        held_input = in_data;

        tick(1'b1, 1'b0, held_input);
        if (last_in_accepted) fail("accepted input on a second stalled edge");
        tick(1'b1, 1'b0, held_input);
        if (last_in_accepted) fail("accepted input on a third stalled edge");

        // Release the downstream sink while holding the offered word: full
        // FIFO pop and push must occur on the same edge.
        tick(1'b1, 1'b1, held_input);
        if (!last_in_accepted) fail("full boundary rejected a new input with a pop");
        if (!last_out_accepted) fail("stalled output was not accepted on release");
        tick(1'b0, 1'b1, 64'd0);
        drain(50);
        if (accepted_count - start_accepted != FIFO_DEPTH + 3) begin
            fail("fill/drain phase accepted an unexpected number of inputs");
        end
        if (delivered_count - start_delivered != FIFO_DEPTH + 3) begin
            fail("fill/drain phase lost or duplicated outputs");
        end
        $display(
            "[top depth=%0d] FIFO fill, full boundary, and drain passed",
            FIFO_DEPTH
        );

        // Reset while idle.
        reset_dut(2);
        tick(1'b0, 1'b1, 64'd0);
        if (last_in_accepted || last_out_accepted) begin
            fail("idle reset was followed by a phantom handshake");
        end
        send_single(pattern_word(950));
        $display("[top depth=%0d] reset while idle passed", FIFO_DEPTH);

        // Reset while transactions are in flight in the compute pipeline.
        start_accepted = accepted_count;
        start_delivered = delivered_count;
        discarded_before = discarded_count;
        tick(1'b1, 1'b1, pattern_word(300));
        tick(1'b1, 1'b1, pattern_word(301));
        if (accepted_count - start_accepted != 2) begin
            fail("active-traffic reset setup did not accept two inputs");
        end
        if (out_valid) fail("active-traffic reset setup unexpectedly produced output");
        reset_dut(2);
        if (discarded_count - discarded_before != 2) begin
            fail("active-traffic reset did not discard both in-flight inputs");
        end
        repeat (2) tick(1'b0, 1'b1, 64'd0);
        if (delivered_count != start_delivered) begin
            fail("pre-reset pipeline data appeared after active-traffic reset");
        end
        send_single(pattern_word(951));
        $display("[top depth=%0d] reset during active traffic passed", FIFO_DEPTH);

        // Reset while output is valid, out_ready is low, and the FIFO is full.
        start_accepted = accepted_count;
        start_delivered = delivered_count;
        discarded_before = discarded_count;
        for (i = 0; i < FIFO_DEPTH + 2; i = i + 1) begin
            tick(1'b1, 1'b0, pattern_word(400 + i));
            if (!last_in_accepted) fail("stalled-reset setup push was not accepted");
        end
        if (!out_valid) fail("stalled-reset setup did not present a valid output");
        if (delivered_count != start_delivered) begin
            fail("stalled-reset setup unexpectedly consumed an output");
        end
        reset_dut(2);
        if (discarded_count - discarded_before != FIFO_DEPTH + 2) begin
            fail("output-stall reset did not discard the queued transactions");
        end
        repeat (3) tick(1'b0, 1'b1, 64'd0);
        if (delivered_count != start_delivered) begin
            fail("pre-reset FIFO data reappeared after output-stall reset");
        end
        if (q_head != q_tail) fail("reset during stall left phantom expected data");
        send_single(pattern_word(952));
        $display("[top depth=%0d] reset during output stall passed", FIFO_DEPTH);

        drain(8);
        if (q_head != q_tail) fail("final output queue was not empty");
        if (accepted_count != delivered_count + discarded_count) begin
            fail("global accepted/delivered/discarded transaction conservation failed");
        end
        if (accepted_cycles[0] == 0) fail("timestamp recording was not exercised");

        $display(
            "TOP PASS depth=%0d accepted=%0d delivered=%0d discarded=%0d",
            FIFO_DEPTH, accepted_count, delivered_count, discarded_count
        );
        $finish;
    end
endmodule

`default_nettype wire
