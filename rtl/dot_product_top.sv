`default_nettype none

// Four-lane signed INT8 streaming dot-product accelerator (Phase 1).
//
// Pipeline:
//   stage 1: four registered signed 16-bit lane products
//   stage 2: balanced adder tree -> registered signed 18-bit sum
//   output : one synchronous FIFO of parameterizable depth
//
// The compute stages share a global advance enable. The FIFO drains
// independently and reports whether it can accept stage 2 on this edge.
module dot_product_top #(
    parameter int FIFO_DEPTH = 4
) (
    input  logic               clk,
    input  logic               rst_n,
    input  logic               in_valid,
    output logic               in_ready,
    input  logic [63:0]        in_data,
    output logic               out_valid,
    input  logic               out_ready,
    output logic signed [17:0] out_data
);
    logic signed [15:0] lane_product0;
    logic signed [15:0] lane_product1;
    logic signed [15:0] lane_product2;
    logic signed [15:0] lane_product3;

    logic signed [15:0] product0_q;
    logic signed [15:0] product1_q;
    logic signed [15:0] product2_q;
    logic signed [15:0] product3_q;
    logic signed [17:0] sum_comb;
    logic signed [17:0] sum_q;

    logic stage1_valid;
    logic stage2_valid;
    logic fifo_in_valid;
    logic fifo_in_ready;
    logic advance;

    assign advance = !stage2_valid || fifo_in_ready;
    assign in_ready = rst_n && advance;
    assign fifo_in_valid = stage2_valid;

    int8_multiply_lanes u_multiply_lanes (
        .in_data (in_data),
        .product0(lane_product0),
        .product1(lane_product1),
        .product2(lane_product2),
        .product3(lane_product3)
    );

    dot_product_add_tree u_add_tree (
        .product0(product0_q),
        .product1(product1_q),
        .product2(product2_q),
        .product3(product3_q),
        .result  (sum_comb)
    );

    // Valid bits and their associated data advance together on every enabled
    // edge, including bubble cycles. When the last valid bit is low, the
    // corresponding data is not a transaction. On a global stall, both
    // stages keep their previous contents.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            stage1_valid <= 1'b0;
            stage2_valid <= 1'b0;
        end else if (advance) begin
            stage1_valid <= in_valid && in_ready;
            product0_q <= lane_product0;
            product1_q <= lane_product1;
            product2_q <= lane_product2;
            product3_q <= lane_product3;
            stage2_valid <= stage1_valid;
            sum_q <= sum_comb;
        end
    end

    sync_fifo #(
        .DATA_WIDTH(18),
        .DEPTH     (FIFO_DEPTH)
    ) u_output_fifo (
        .clk      (clk),
        .rst_n    (rst_n),
        .in_valid (fifo_in_valid),
        .in_data  (sum_q),
        .in_ready (fifo_in_ready),
        .out_valid(out_valid),
        .out_ready(out_ready),
        .out_data (out_data)
    );
endmodule

`default_nettype wire
