`default_nettype none

// Reusable single-clock FIFO with ready/valid interfaces.
// Storage is a register array with a combinational read port and registered
// write. Memory contents are intentionally not reset.
module sync_fifo #(
    parameter int DATA_WIDTH = 18,
    parameter int DEPTH      = 4
) (
    input  logic                  clk,
    input  logic                  rst_n,
    input  logic                  in_valid,
    input  logic [DATA_WIDTH-1:0] in_data,
    output logic                  in_ready,
    output logic                  out_valid,
    input  logic                  out_ready,
    output logic [DATA_WIDTH-1:0] out_data
);
    localparam int ADDR_WIDTH  = (DEPTH > 1) ? $clog2(DEPTH) : 1;
    localparam int COUNT_WIDTH = $clog2(DEPTH + 1);
    localparam logic [ADDR_WIDTH-1:0] LAST_ADDR = ADDR_WIDTH'(DEPTH - 1);
    localparam logic [COUNT_WIDTH-1:0] FULL_COUNT = COUNT_WIDTH'(DEPTH);

    logic [DATA_WIDTH-1:0] memory [0:DEPTH-1];
    logic [ADDR_WIDTH-1:0] write_ptr;
    logic [ADDR_WIDTH-1:0] read_ptr;
    logic [COUNT_WIDTH-1:0] count;
    logic push;
    logic pop;

    // Valid configurations elaborate normally. Zero/negative widths or depths
    // intentionally fail elaboration with a named illegal-parameter instance.
    generate
        if (DEPTH < 1) begin : gen_invalid_depth
            fifo_illegal_parameter u_invalid_depth();
        end
        if (DATA_WIDTH < 1) begin : gen_invalid_width
            fifo_illegal_parameter u_invalid_width();
        end
    endgenerate

    assign out_valid = rst_n && (count != '0);
    assign pop = out_valid && out_ready;
    assign in_ready = rst_n && ((count != FULL_COUNT) || pop);
    assign push = in_valid && in_ready;

    // Combinational read of the stored head. There is no bypass from in_data.
    assign out_data = memory[read_ptr];

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            write_ptr <= '0;
            read_ptr <= '0;
            count <= '0;
        end else begin
            if (push) begin
                memory[write_ptr] <= in_data;
                if (write_ptr == LAST_ADDR) begin
                    write_ptr <= '0;
                end else begin
                    write_ptr <= write_ptr + 1'b1;
                end
            end

            if (pop) begin
                if (read_ptr == LAST_ADDR) begin
                    read_ptr <= '0;
                end else begin
                    read_ptr <= read_ptr + 1'b1;
                end
            end

            case ({push, pop})
                2'b10: count <= count + 1'b1;
                2'b01: count <= count - 1'b1;
                default: count <= count;
            endcase
        end
    end
endmodule

`default_nettype wire
