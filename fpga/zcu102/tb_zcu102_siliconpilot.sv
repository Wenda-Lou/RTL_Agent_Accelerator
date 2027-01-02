`timescale 1ns / 1ps

// Self-checking Vivado XSim testbench for zcu102_siliconpilot_top.
// Drives real 8N1 UART frames into uart_rx_i and decodes uart_tx_o responses.
// Uses BAUD=5_000_000 at CLK_HZ=50_000_000 (10 clocks/bit) so the entire
// directed suite finishes quickly in behavioral simulation.
module tb_zcu102_siliconpilot;
    localparam int CLK_HZ       = 50_000_000;
    localparam int SIM_BAUD     = 5_000_000;
    localparam int CLKS_PER_BIT = CLK_HZ / SIM_BAUD; // 10

    reg        clk_50m = 1'b0;
    reg        sys_rst = 1'b1;
    reg        uart_rx_i = 1'b1;
    wire       uart_tx_o;
    wire [7:0] led_o;

    always #10 clk_50m = ~clk_50m; // 50 MHz (20 ns period)

    zcu102_siliconpilot_top #(
        .CLK_HZ(CLK_HZ),
        .BAUD  (SIM_BAUD)
    ) dut (
        .clk_50m  (clk_50m),
        .sys_rst  (sys_rst),
        .uart_rx_i(uart_rx_i),
        .uart_tx_o(uart_tx_o),
        .led_o    (led_o)
    );

    integer pass_cnt = 0;
    integer fail_cnt = 0;

    task automatic uart_send_byte(input [7:0] b);
        integer i;
        begin
            // Start bit
            uart_rx_i = 1'b0;
            repeat (CLKS_PER_BIT) @(posedge clk_50m);
            // Data bits LSB-first
            for (i = 0; i < 8; i = i + 1) begin
                uart_rx_i = b[i];
                repeat (CLKS_PER_BIT) @(posedge clk_50m);
            end
            // Stop bit
            uart_rx_i = 1'b1;
            repeat (CLKS_PER_BIT) @(posedge clk_50m);
        end
    endtask

    task automatic uart_recv_byte(output [7:0] b);
        integer i;
        begin
            @(negedge uart_tx_o);
            repeat (CLKS_PER_BIT / 2) @(posedge clk_50m);
            if (uart_tx_o !== 1'b0) begin
                $display("FAIL: framing error (start bit not low)");
                fail_cnt = fail_cnt + 1;
            end
            for (i = 0; i < 8; i = i + 1) begin
                repeat (CLKS_PER_BIT) @(posedge clk_50m);
                b[i] = uart_tx_o;
            end
            repeat (CLKS_PER_BIT) @(posedge clk_50m);
            if (uart_tx_o !== 1'b1) begin
                $display("FAIL: framing error (stop bit not high)");
                fail_cnt = fail_cnt + 1;
            end
        end
    endtask

    task automatic xfer(
        input  [7:0] c0, c1, c2,
        output [7:0] r0, r1, r2
    );
        begin
            fork
                begin
                    uart_send_byte(c0);
                    uart_send_byte(c1);
                    uart_send_byte(c2);
                end
                begin
                    uart_recv_byte(r0);
                    uart_recv_byte(r1);
                    uart_recv_byte(r2);
                end
            join
        end
    endtask

    task automatic cmd_ping(output [7:0] uio_oe, output [7:0] ctrl);
        reg [7:0] r0;
        begin
            xfer(8'h03, 8'h00, 8'h00, r0, uio_oe, ctrl);
            if (r0 !== 8'h5A) begin
                $display("FAIL: PING resp0=%02x expected 5a", r0);
                fail_cnt = fail_cnt + 1;
            end
        end
    endtask

    task automatic cmd_set_ctrl(input rst_n, input ena, output [7:0] uo, output [7:0] uio);
        reg [7:0] r0;
        begin
            xfer(8'h02, {6'd0, ena, rst_n}, 8'h00, r0, uo, uio);
            if (r0 !== 8'hA2) begin
                $display("FAIL: SET_CTRL resp0=%02x expected a2", r0);
                fail_cnt = fail_cnt + 1;
            end
        end
    endtask

    task automatic cmd_reset(input [7:0] cycles);
        reg [7:0] r0, r1, r2;
        begin
            xfer(8'h04, cycles, 8'h00, r0, r1, r2);
            if (r0 !== 8'hA4) begin
                $display("FAIL: RESET resp0=%02x expected a4", r0);
                fail_cnt = fail_cnt + 1;
            end
        end
    endtask

    task automatic cmd_step(
        input  [7:0] ui,
        input        wr_en,
        input        rd_en,
        input  [5:0] resv,
        output [7:0] uo,
        output [7:0] uio
    );
        reg [7:0] r0;
        begin
            xfer(8'h01, ui, {resv, rd_en, wr_en}, r0, uo, uio);
            if (r0 !== 8'h01) begin
                $display("FAIL: STEP resp0=%02x expected 01", r0);
                fail_cnt = fail_cnt + 1;
            end
        end
    endtask

    task automatic write_frame(input [63:0] frame);
        integer i;
        reg [7:0] uo, uio;
        integer guard;
        begin
            for (i = 0; i < 8; i = i + 1) begin
                guard = 0;
                cmd_set_ctrl(1'b1, 1'b1, uo, uio);
                while (!uio[2] && guard < 20) begin
                    cmd_step(8'hA5, 1'b0, 1'b0, 6'd0, uo, uio);
                    guard = guard + 1;
                end
                if (!uio[2]) begin
                    $display("FAIL: wr_ready timeout on byte %0d", i);
                    fail_cnt = fail_cnt + 1;
                end
                cmd_step(frame[8*i +: 8], 1'b1, 1'b0, 6'd0, uo, uio);
            end
        end
    endtask

    task automatic read_and_check(input [23:0] expected, input [127:0] label);
        reg [7:0] uo, uio;
        reg [7:0] bytes [0:2];
        integer idx;
        integer guard;
        reg [23:0] got;
        begin
            idx = 0;
            guard = 0;
            while (idx < 3 && guard < 30) begin
                cmd_set_ctrl(1'b1, 1'b1, uo, uio);
                if (uio[3]) begin
                    bytes[idx] = uo;
                    cmd_step(8'h00, 1'b0, 1'b1, 6'd0, uo, uio);
                    idx = idx + 1;
                end else begin
                    cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
                end
                guard = guard + 1;
            end
            got = {bytes[2], bytes[1], bytes[0]};
            if (idx != 3 || got !== expected) begin
                $display("FAIL [%0s]: got %06x expected %06x (idx=%0d)", label, got, expected, idx);
                fail_cnt = fail_cnt + 1;
            end else begin
                $display("PASS [%0s]: %06x", label, got);
                pass_cnt = pass_cnt + 1;
            end
        end
    endtask

    function automatic [63:0] pack(
        input signed [7:0] x0, x1, x2, x3,
        input signed [7:0] w0, w1, w2, w3
    );
        pack = {w3, w2, w1, w0, x3, x2, x1, x0};
    endfunction

    reg [7:0] uio_oe, ctrl, uo, uio;
    integer k;

    initial begin
        sys_rst = 1'b1;
        repeat (10) @(posedge clk_50m);
        sys_rst = 1'b0;
        repeat (10) @(posedge clk_50m);

        // 1. PING check
        cmd_ping(uio_oe, ctrl);
        if (uio_oe !== 8'hFC) begin
            $display("FAIL: uio_oe=%02x expected fc", uio_oe);
            fail_cnt = fail_cnt + 1;
        end else begin
            $display("PASS [PING]: uio_oe=%02x", uio_oe);
            pass_cnt = pass_cnt + 1;
        end

        // 2. Arithmetic extremes
        cmd_reset(8'd4);
        write_frame(pack(-8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128));
        read_and_check(24'h010000, "+65536");

        write_frame(pack(-8'sd128, -8'sd128, -8'sd128, -8'sd128, 8'sd127, 8'sd127, 8'sd127, 8'sd127));
        read_and_check(24'hFF0200, "-65024");

        write_frame(pack(-8'sd128, 8'sd0, 8'sd0, 8'sd0, 8'sd1, 8'sd0, 8'sd0, 8'sd0));
        read_and_check(24'hFFFF80, "-128");

        write_frame(pack(8'sd0, 8'sd0, 8'sd0, 8'sd0, 8'sd0, 8'sd0, 8'sd0, 8'sd0));
        read_and_check(24'h000000, "zero");

        // 3. Mid-frame synchronous reset (3 partial bytes)
        cmd_reset(8'd4);
        cmd_step(8'h55, 1'b1, 1'b0, 6'd0, uo, uio);
        cmd_step(8'h66, 1'b1, 1'b0, 6'd0, uo, uio);
        cmd_step(8'h77, 1'b1, 1'b0, 6'd0, uo, uio);
        cmd_reset(8'd4);
        write_frame(pack(8'sd1, 8'sd2, 8'sd3, 8'sd4, 8'sd1, 8'sd1, 8'sd1, 8'sd1));
        read_and_check(24'h00000A, "mid_rst_10");

        // 4. ena == 0 isolation & resume
        cmd_reset(8'd4);
        write_frame(pack(8'sd10, 8'sd20, 8'sd30, 8'sd40, 8'sd1, 8'sd2, 8'sd3, 8'sd4));
        for (k = 0; k < 8; k = k + 1)
            cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        cmd_set_ctrl(1'b1, 1'b0, uo, uio);
        if (uio[2] !== 1'b0 || uio[3] !== 1'b0) begin
            $display("FAIL [ena=0]: handshakes not masked uio=%02x", uio);
            fail_cnt = fail_cnt + 1;
        end else begin
            $display("PASS [ena=0]: handshakes masked");
            pass_cnt = pass_cnt + 1;
        end
        cmd_step(8'hAA, 1'b1, 1'b1, 6'd0, uo, uio);
        cmd_set_ctrl(1'b1, 1'b1, uo, uio);
        read_and_check(24'h00012C, "ena_resume_300");

        // 5. Six-frame saturation & 7th refusal
        cmd_reset(8'd4);
        write_frame(pack(8'sd1, 8'sd2, 8'sd3, 8'sd4, 8'sd5, 8'sd6, 8'sd7, 8'sd8));     // 70
        cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        write_frame(pack(8'sd10, -8'sd2, 8'sd4, 8'sd1, 8'sd1, -8'sd3, 8'sd2, 8'sd4)); // 28
        cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        write_frame(pack(-8'sd128, -8'sd128, -8'sd128, -8'sd128, 8'sd127, 8'sd127, 8'sd127, 8'sd127)); // -65024
        cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        write_frame(pack(-8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128, -8'sd128)); // +65536
        cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        write_frame(pack(-8'sd128, 8'sd0, 8'sd0, 8'sd0, 8'sd1, 8'sd0, 8'sd0, 8'sd0)); // -128
        cmd_step(8'h00, 1'b0, 1'b0, 6'd0, uo, uio);
        write_frame(pack(8'sd127, 8'sd0, 8'sd0, 8'sd0, 8'sd127, 8'sd0, 8'sd0, 8'sd0)); // 16129

        cmd_step(8'hA5, 1'b1, 1'b0, 6'd0, uo, uio);
        if (uio[2] !== 1'b0) begin
            $display("FAIL [sat_7th]: wr_ready should be 0 at 6-frame saturation, uio=%02x", uio);
            fail_cnt = fail_cnt + 1;
        end else begin
            $display("PASS [sat_7th]: 7th frame refused (wr_ready=0)");
            pass_cnt = pass_cnt + 1;
        end

        read_and_check(24'h000046, "sat_0_70");
        read_and_check(24'h00001C, "sat_1_28");
        read_and_check(24'hFF0200, "sat_2_-65024");
        read_and_check(24'h010000, "sat_3_+65536");
        read_and_check(24'hFFFF80, "sat_4_-128");
        read_and_check(24'h003F01, "sat_5_16129");

        $display("=============================================");
        $display("ZCU102 UART TB SUMMARY: %0d PASS, %0d FAIL", pass_cnt, fail_cnt);
        $display("=============================================");
        if (fail_cnt != 0)
            $fatal(1, "Simulation failed with %0d errors", fail_cnt);
        $finish;
    end
endmodule
