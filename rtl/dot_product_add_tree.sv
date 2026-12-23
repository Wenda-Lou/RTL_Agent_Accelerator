`default_nettype none

// Combinational balanced adder tree for four signed 16-bit lane products.
// Pair sums are signed 17-bit; the final exact sum is signed 18-bit.
module dot_product_add_tree (
    input  logic signed [15:0] product0,
    input  logic signed [15:0] product1,
    input  logic signed [15:0] product2,
    input  logic signed [15:0] product3,
    output logic signed [17:0] result
);
    logic signed [16:0] product0_ext;
    logic signed [16:0] product1_ext;
    logic signed [16:0] product2_ext;
    logic signed [16:0] product3_ext;
    logic signed [16:0] sum01;
    logic signed [16:0] sum23;
    logic signed [17:0] sum01_ext;
    logic signed [17:0] sum23_ext;

    assign product0_ext = {product0[15], product0};
    assign product1_ext = {product1[15], product1};
    assign product2_ext = {product2[15], product2};
    assign product3_ext = {product3[15], product3};

    assign sum01 = product0_ext + product1_ext;
    assign sum23 = product2_ext + product3_ext;

    assign sum01_ext = {sum01[16], sum01};
    assign sum23_ext = {sum23[16], sum23};
    assign result = sum01_ext + sum23_ext;
endmodule

`default_nettype wire
