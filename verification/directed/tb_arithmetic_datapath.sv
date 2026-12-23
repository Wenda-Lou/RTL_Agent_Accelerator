`timescale 1ns/1ps
`default_nettype none

// Module-level directed check of the combinational multiply lanes and adder
// tree. It observes all four registered-width products and the final sum.
module tb_arithmetic_datapath;
    logic [63:0] in_data = 64'd0;
    logic signed [15:0] product0;
    logic signed [15:0] product1;
    logic signed [15:0] product2;
    logic signed [15:0] product3;
    logic signed [17:0] result;
    integer checks = 0;

    int8_multiply_lanes u_multiply (
        .in_data (in_data),
        .product0(product0),
        .product1(product1),
        .product2(product2),
        .product3(product3)
    );

    dot_product_add_tree u_add_tree (
        .product0(product0),
        .product1(product1),
        .product2(product2),
        .product3(product3),
        .result  (result)
    );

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
            x0 = ((index * 5 + 7) % 256) - 128;
            x1 = ((index * 11 + 31) % 256) - 128;
            x2 = ((index * 17 + 67) % 256) - 128;
            x3 = ((index * 23 + 101) % 256) - 128;
            w0 = ((index * 29 + 13) % 256) - 128;
            w1 = ((index * 31 + 43) % 256) - 128;
            w2 = ((index * 37 + 79) % 256) - 128;
            w3 = ((index * 41 + 113) % 256) - 128;
            pattern_word = pack_dot(x0, x1, x2, x3, w0, w1, w2, w3);
        end
    endfunction

    task automatic fail(input string message);
        begin
            $display(
                "FAIL [arithmetic in_data=0x%016h]: %0s",
                in_data, message
            );
            $fatal(1);
        end
    endtask

    task automatic check_word(input logic [63:0] word);
        integer expected0;
        integer expected1;
        integer expected2;
        integer expected3;
        integer total;
        begin
            in_data = word;
            #1;
            expected0 = $signed(word[7:0]) * $signed(word[39:32]);
            expected1 = $signed(word[15:8]) * $signed(word[47:40]);
            expected2 = $signed(word[23:16]) * $signed(word[55:48]);
            expected3 = $signed(word[31:24]) * $signed(word[63:56]);
            total = expected0 + expected1 + expected2 + expected3;
            if (product0 !== expected0[15:0]) fail("product0 mismatch");
            if (product1 !== expected1[15:0]) fail("product1 mismatch");
            if (product2 !== expected2[15:0]) fail("product2 mismatch");
            if (product3 !== expected3[15:0]) fail("product3 mismatch");
            if (result !== total[17:0]) fail("adder-tree result mismatch");
            checks = checks + 1;
        end
    endtask

    initial begin : directed_vectors
        integer i;
        in_data = 64'd0;
        #1;

        check_word(pack_dot(0, 0, 0, 0, 0, 0, 0, 0));
        check_word(pack_dot(1, 2, 3, 4, 5, 6, 7, 8));
        check_word(pack_dot(-1, -2, -3, -4, 5, -6, 7, -8));
        check_word(pack_dot(-128, -128, -128, -128, -128, -128, -128, -128));
        check_word(pack_dot(-128, -128, -128, -128, 127, 127, 127, 127));
        check_word(pack_dot(127, 127, 127, 127, 127, 127, 127, 127));
        check_word(pack_dot(-128, 0, 0, 0, -128, 0, 0, 0));
        check_word(pack_dot(0, -128, 0, 0, 0, 127, 0, 0));
        check_word(pack_dot(0, 0, -128, 0, 0, 0, 127, 0));
        check_word(pack_dot(0, 0, 0, -128, 0, 0, 0, 127));
        check_word(pack_dot(-128, 127, -1, 64, 127, 127, -128, 127));

        for (i = 0; i < 64; i = i + 1) begin
            check_word(pattern_word(i));
        end

        $display("ARITHMETIC PASS words=%0d products_checked=%0d", checks, checks * 4);
        $finish;
    end
endmodule

`default_nettype wire
