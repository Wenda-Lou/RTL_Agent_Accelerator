`default_nettype none

// Combinational four-lane signed INT8 multiplier datapath.
// Each lane explicitly sign-extends its operands and produces a signed
// 16-bit product. The four products are the inputs to the registered stage 1.
module int8_multiply_lanes (
    input  logic [63:0]        in_data,
    output logic signed [15:0] product0,
    output logic signed [15:0] product1,
    output logic signed [15:0] product2,
    output logic signed [15:0] product3
);
    function automatic logic signed [15:0] multiply_int8(
        input logic signed [7:0] left,
        input logic signed [7:0] right
    );
        logic signed [15:0] left_ext;
        logic signed [15:0] right_ext;
        begin
            left_ext = {{8{left[7]}}, left};
            right_ext = {{8{right[7]}}, right};
            // Both operands are 16-bit signed before multiplication. Their
            // exact product fits signed 16 bits, so the 16-bit result context
            // is unambiguous and lossless.
            multiply_int8 = left_ext * right_ext;
        end
    endfunction

    logic signed [7:0] x0;
    logic signed [7:0] x1;
    logic signed [7:0] x2;
    logic signed [7:0] x3;
    logic signed [7:0] w0;
    logic signed [7:0] w1;
    logic signed [7:0] w2;
    logic signed [7:0] w3;

    assign x0 = in_data[7:0];
    assign x1 = in_data[15:8];
    assign x2 = in_data[23:16];
    assign x3 = in_data[31:24];
    assign w0 = in_data[39:32];
    assign w1 = in_data[47:40];
    assign w2 = in_data[55:48];
    assign w3 = in_data[63:56];

    assign product0 = multiply_int8(x0, w0);
    assign product1 = multiply_int8(x1, w1);
    assign product2 = multiply_int8(x2, w2);
    assign product3 = multiply_int8(x3, w3);
endmodule

`default_nettype wire
