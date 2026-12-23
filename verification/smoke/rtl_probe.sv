// Phase 0 infrastructure probe only. This is not accelerator RTL.
module siliconpilot_rtl_probe (
    input  logic       clk,
    input  logic [7:0] data_in,
    output logic [7:0] data_out
);
    always_ff @(posedge clk) begin
        data_out <= data_in;
    end
endmodule
