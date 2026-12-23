`timescale 1ns/1ps

// Checks one register transfer to prove that a simulator can build and run.
module siliconpilot_tb_probe;
    logic       clk = 1'b0;
    logic [7:0] data_in = 8'h00;
    logic [7:0] data_out;

    siliconpilot_rtl_probe dut (
        .clk     (clk),
        .data_in (data_in),
        .data_out(data_out)
    );

    always #5 clk = ~clk;

    initial begin
        @(negedge clk);
        data_in = 8'h5a;
        @(posedge clk);
        #1;
        if (data_out !== 8'h5a) begin
            $display("SMOKE FAIL: expected 8'h5a, got %h", data_out);
            $fatal(1);
        end
        $display("SMOKE PASS: rtl_probe register transfer");
        $finish;
    end
endmodule
