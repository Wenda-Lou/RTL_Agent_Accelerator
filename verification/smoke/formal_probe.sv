// Phase 0 infrastructure probe only. This is not an accelerator property.
module siliconpilot_formal_probe (
    input  logic clk,
    input  logic rst,
    input  logic data_in,
    output logic data_out
);
    logic past_valid = 1'b0;
    logic past_rst = 1'b0;

    always_ff @(posedge clk) begin
        if (rst) begin
            data_out <= 1'b0;
        end else begin
            data_out <= data_in;
        end
    end

    always_ff @(posedge clk) begin
        past_valid <= 1'b1;
        past_rst <= rst;
    end

    always_ff @(posedge clk) begin
        if (past_valid && past_rst) begin
            assert (data_out == 1'b0);
        end
    end
endmodule
