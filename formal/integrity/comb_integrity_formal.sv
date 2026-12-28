`default_nettype none

// Phase 3A.3 Strategy C proof obligation (a): standalone combinational proof
// of each actual RTL lane product and the actual RTL adder tree against an
// independent wide-signed reference model.  No sequential state and no
// environment assumptions are used.
module comb_integrity_formal (
    input  logic [63:0] in_data,
    input  logic signed [15:0] add_product0,
    input  logic signed [15:0] add_product1,
    input  logic signed [15:0] add_product2,
    input  logic signed [15:0] add_product3
);
    localparam logic signed [33:0] REF_MIN = -34'sd65024;
    localparam logic signed [33:0] REF_MAX = 34'sd65536;

    function automatic logic signed [33:0] ref_lane(
        input logic [63:0] data,
        input int lane
    );
        logic [7:0] x_byte;
        logic [7:0] w_byte;
        logic signed [33:0] x_ext;
        logic signed [33:0] w_ext;
        begin
            x_byte = data[8 * lane +: 8];
            w_byte = data[32 + 8 * lane +: 8];
            x_ext = {{26{x_byte[7]}}, x_byte};
            w_ext = {{26{w_byte[7]}}, w_byte};
            ref_lane = x_ext * w_ext;
        end
    endfunction

    function automatic logic signed [33:0] ref_dot(input logic [63:0] data);
        logic signed [33:0] sum;
        integer i;
        begin
            sum = '0;
            for (i = 0; i < 4; i = i + 1) begin
                sum = sum + ref_lane(data, i);
            end
            ref_dot = sum;
        end
    endfunction

    function automatic logic signed [33:0] ref_sum4(
        input logic signed [15:0] p0,
        input logic signed [15:0] p1,
        input logic signed [15:0] p2,
        input logic signed [15:0] p3
    );
        logic signed [33:0] e0;
        logic signed [33:0] e1;
        logic signed [33:0] e2;
        logic signed [33:0] e3;
        begin
            e0 = {{18{p0[15]}}, p0};
            e1 = {{18{p1[15]}}, p1};
            e2 = {{18{p2[15]}}, p2};
            e3 = {{18{p3[15]}}, p3};
            ref_sum4 = e0 + e1 + e2 + e3;
        end
    endfunction

    logic signed [15:0] lane0;
    logic signed [15:0] lane1;
    logic signed [15:0] lane2;
    logic signed [15:0] lane3;
    logic signed [17:0] tree_sum;

    int8_multiply_lanes u_lanes (
        .in_data (in_data),
        .product0(lane0),
        .product1(lane1),
        .product2(lane2),
        .product3(lane3)
    );

    dot_product_add_tree u_add_tree (
        .product0(add_product0),
        .product1(add_product1),
        .product2(add_product2),
        .product3(add_product3),
        .result  (tree_sum)
    );

    always_comb begin
        C_T01_lane_product0_matches_ref:
            assert ($signed(lane0) == ref_lane(in_data, 0));
        C_T02_lane_product1_matches_ref:
            assert ($signed(lane1) == ref_lane(in_data, 1));
        C_T03_lane_product2_matches_ref:
            assert ($signed(lane2) == ref_lane(in_data, 2));
        C_T04_lane_product3_matches_ref:
            assert ($signed(lane3) == ref_lane(in_data, 3));
        C_T05_sum_comb_matches_reference_sum:
            assert ($signed(tree_sum) ==
                    ref_sum4(add_product0, add_product1,
                             add_product2, add_product3));
        C_T06_reference_range:
            assert ((ref_dot(in_data) >= REF_MIN) &&
                    (ref_dot(in_data) <= REF_MAX));
        C_T07_reference_extreme_constants:
            assert ((ref_dot(64'h8080808080808080) == 34'sd65536) &&
                    (ref_dot(64'h7f7f7f7f80808080) == -34'sd65024));
        C_T08_reference_dot_matches_lane_sum:
            assert (ref_dot(in_data) == ref_sum4(lane0, lane1, lane2, lane3));
    end
endmodule

`default_nettype wire
