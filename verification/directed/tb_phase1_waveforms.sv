`timescale 1ns/1ps
`default_nettype none

// Short, self-checking waveform capture for Phase 1 evidence.
// Compile without STALLED_WAVE for normal operation, or define STALLED_WAVE
// for the output-backpressure scenario.
module tb_phase1_waveforms;
    localparam int FIFO_DEPTH = 4;
    localparam int MAX_EXPECTED = 64;

    logic clk = 1'b0;
    logic rst_n = 1'b0;
    logic in_valid = 1'b0;
    logic in_ready;
    logic [63:0] in_data = 64'd0;
    logic out_valid;
    logic out_ready = 1'b0;
    logic signed [17:0] out_data;

    logic signed [17:0] expected [0:MAX_EXPECTED-1];
    integer q_head = 0;
    integer q_tail = 0;
    integer accepted = 0;
    integer delivered = 0;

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

    function automatic logic [63:0] wave_word(input integer index);
        begin
            case (index)
                0: wave_word = pack_dot(0, 0, 0, 0, 0, 0, 0, 0);
                1: wave_word = pack_dot(1, 2, 3, 4, 5, 6, 7, 8);
                2: wave_word = pack_dot(
                    -128, -128, -128, -128, -128, -128, -128, -128
                );
                3: wave_word = pack_dot(
                    -128, -128, -128, -128, 127, 127, 127, 127
                );
                4: wave_word = pack_dot(-1, -2, -3, -4, 5, -6, 7, -8);
                5: wave_word = pack_dot(127, -128, 1, -1, 1, 1, 1, 1);
                6: wave_word = pack_dot(1, 1, 1, 1, 1, 2, 3, 4);
                default: wave_word = 64'd0;
            endcase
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

    task automatic fail(input string message);
        begin
            $display("FAIL [waveform]: %0s at time %0t", message, $time);
            $fatal(1);
        end
    endtask

    always @(posedge clk) begin : wave_scoreboard
        if (!rst_n) begin
            q_head = 0;
            q_tail = 0;
        end else begin
            if (out_valid && out_ready) begin
                if (q_head >= q_tail) fail("unexpected output transaction");
                if (out_data !== expected[q_head]) begin
                    $display(
                        "Expected 0x%05h, got 0x%05h",
                        expected[q_head], out_data
                    );
                    fail("waveform scenario arithmetic mismatch");
                end
                delivered = delivered + 1;
                q_head = q_head + 1;
            end
            if (in_valid && in_ready) begin
                if (q_tail >= MAX_EXPECTED) fail("waveform scoreboard overflow");
                expected[q_tail] = expected_dot(in_data);
                accepted = accepted + 1;
                q_tail = q_tail + 1;
            end
        end
    end

    task automatic wait_for_delivery(input integer target, input integer limit);
        integer waited;
        begin
            waited = 0;
            in_valid = 1'b0;
            out_ready = 1'b1;
            while ((delivered < target) && (waited < limit)) begin
                @(posedge clk);
                #1;
                @(negedge clk);
                waited = waited + 1;
            end
            if (delivered != target) fail("timed out waiting for expected outputs");
            @(posedge clk);
            #1;
            @(negedge clk);
            if (delivered != target) fail("unexpected extra output");
        end
    endtask

    initial begin : capture
        integer i;
        logic [63:0] held_word;
        logic signed [17:0] held_output;

`ifdef STALLED_WAVE
        $dumpfile("reports/phase1/waveforms/stalled.vcd");
`else
        $dumpfile("reports/phase1/waveforms/normal.vcd");
`endif
        $dumpvars(0, tb_phase1_waveforms);

        repeat (3) @(posedge clk);
        @(negedge clk);
        rst_n = 1'b1;
        #1;
        if (in_ready !== 1'b1 || out_valid !== 1'b0) begin
            fail("reset release did not produce idle-ready state");
        end

`ifdef STALLED_WAVE
        // Fill the FIFO and both compute stages with the sink not ready.
        out_ready = 1'b0;
        for (i = 0; i < FIFO_DEPTH + 2; i = i + 1) begin
            in_valid = 1'b1;
            in_data = wave_word(i);
            #1;
            if (in_ready !== 1'b1) begin
                fail("expected input acceptance while filling stalled pipeline");
            end
            @(posedge clk);
            #1;
            @(negedge clk);
        end
        if (accepted != FIFO_DEPTH + 2) fail("wrong number accepted before stall");
        if (out_valid !== 1'b1) fail("expected a valid stalled output");

        // Hold a seventh offer unchanged while the output stays stalled.
        held_word = wave_word(6);
        in_valid = 1'b1;
        in_data = held_word;
        #1;
        if (in_ready !== 1'b0) fail("in_ready was high at a full-FIFO stall");
        for (i = 0; i < 4; i = i + 1) begin
            held_output = out_data;
            @(posedge clk);
            #1;
            @(negedge clk);
            if (in_ready !== 1'b0) fail("in_ready rose without a FIFO pop");
            if (out_valid !== 1'b1) fail("out_valid dropped during output stall");
            if (out_data !== held_output) fail("out_data changed during output stall");
        end

        // Release the sink while the source is still holding its offer.
        out_ready = 1'b1;
        #1;
        if (in_ready !== 1'b1) fail("in_ready did not rise when the FIFO popped");
        @(posedge clk);
        #1;
        @(negedge clk);
        if (accepted != FIFO_DEPTH + 3) fail("held input was not accepted on release");
        if (delivered != 1) fail("stalled head output was not accepted on release");
        wait_for_delivery(FIFO_DEPTH + 3, 40);
        if (q_head != q_tail) fail("stalled waveform scenario did not drain");
        $display(
            "WAVEFORM PASS mode=stalled depth=%0d accepted=%0d delivered=%0d",
            FIFO_DEPTH, accepted, delivered
        );
`else
        // Six back-to-back input transactions while the sink is always ready.
        out_ready = 1'b1;
        for (i = 0; i < 6; i = i + 1) begin
            in_valid = 1'b1;
            in_data = wave_word(i);
            #1;
            if (in_ready !== 1'b1) fail("in_ready was low in normal streaming");
            @(posedge clk);
            #1;
            @(negedge clk);
        end
        if (accepted != 6) fail("normal waveform scenario did not accept six inputs");
        wait_for_delivery(6, 30);
        if (q_head != q_tail) fail("normal waveform scenario did not drain");
        $display(
            "WAVEFORM PASS mode=normal depth=%0d accepted=%0d delivered=%0d",
            FIFO_DEPTH, accepted, delivered
        );
`endif

        $finish;
    end
endmodule

`default_nettype wire
