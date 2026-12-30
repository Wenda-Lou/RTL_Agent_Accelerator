// Phase 6A Stage B candidate Tiny Tapeout 24-pin wrapper — Variant A.
// Corrects Stage A review finding RV-6A-01: wr_ready and rd_valid are now
// qualified by ena, so wr_en && wr_ready and rd_en && rd_valid are the exact
// pin-level byte transfer conditions.
//
// This is an ASIC feasibility prototype, not a tapeout submission or a
// replacement for the frozen MVP RTL. It wraps the untouched dot_product_top.
`default_nettype none

module tt_um_wenda_siliconpilot #(
    parameter int FIFO_DEPTH = 4
) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    // ------------------------------------------------------------------
    // 24-pin contract (Stage B candidate, Variant A)
    //   uio_in[0]    wr_en       host write byte enable
    //   uio_in[1]    rd_en       host read byte enable
    //   uio_in[7:2]  reserved    ignored
    //   uio_oe       constant 8'b1111_1100 (bits 0:1 input, bits 7:2 output)
    //   uio_out[2]   wr_ready    rst_n && ena && !in_buf_valid_q
    //   uio_out[3]   rd_valid    rst_n && ena && core_out_valid
    //   uio_out[4]   in_frame_start  wr_ready && (wr_idx_q == 0)
    //   uio_out[5]   out_byte0   rd_valid && (rd_idx_q == 0)
    //   uio_out[7:6] diag        {in_buf_valid_q, core_in_ready}
    //   uo_out       result byte, AND-masked to zero when core_out_valid == 0
    //   uio_out[1:0] constant 0 (their output enables are always 0)
    //
    // A host byte transfer is exactly wr_en && wr_ready or rd_en && rd_valid.
    // ena==0 therefore presents both ready/valid pins low and cannot transfer.
    //
    // The 64-bit frame is written least-significant byte first:
    //   ui_in bytes 0..3 -> x0..x3 (bits 7:0 .. 31:24)
    //   ui_in bytes 4..7 -> w0..w3 (bits 39:32 .. 63:56)
    // The 18-bit signed result is read least-significant byte first:
    //   rd_idx 0 -> result[7:0], 1 -> result[15:8],
    //   2 -> sign-extended result[17:16] as an 8-bit int24 MSB byte.
    // ------------------------------------------------------------------
    localparam logic [7:0] UIO_OE_VALUE = 8'b1111_1100;

    logic [63:0] in_buf_q;
    logic [2:0]  wr_idx_q;
    logic        in_buf_valid_q;
    logic [1:0]  rd_idx_q;

    logic        wr_en;
    logic        rd_en;
    logic        core_in_ready;
    logic        core_out_valid;
    logic        core_out_ready;
    logic [17:0] core_out_data;
    logic [7:0]  selected_byte;
    logic        wr_ready;
    logic        rd_valid;
    logic        in_frame_start;
    logic        out_byte0;

    assign wr_en = uio_in[0];
    assign rd_en = uio_in[1];

    // Reserved inputs are intentionally not part of the Variant A contract.
    /* verilator lint_off UNUSEDSIGNAL */
    wire [5:0] reserved_uio_in = uio_in[7:2];
    /* verilator lint_on UNUSEDSIGNAL */

    // Output enables never change, including while rst_n is active.
    assign uio_oe = UIO_OE_VALUE;

    // RV-6A-01 corrected ready/valid: both are pin-level transfer qualifiers.
    assign wr_ready = rst_n && ena && !in_buf_valid_q;
    assign rd_valid = rst_n && ena && core_out_valid;
    assign in_frame_start = wr_ready && (wr_idx_q == 3'd0);
    assign out_byte0 = rd_valid && (rd_idx_q == 2'd0);

    // Registered core input: there is no combinational path from ui_in,
    // uio_in, ena, or the write index into int8_multiply_lanes.
    // Per the Stage A contract, the internal pipeline/buffer handoff is not
    // gated by ena; ena gates only the exposed host handshake.
    logic        core_in_valid;
    logic [63:0] core_in_data;
    assign core_in_valid = in_buf_valid_q;
    assign core_in_data  = in_buf_q;

    dot_product_top #(
        .FIFO_DEPTH(FIFO_DEPTH)
    ) u_core (
        .clk      (clk),
        .rst_n    (rst_n),
        .in_valid (core_in_valid),
        .in_ready (core_in_ready),
        .in_data  (core_in_data),
        .out_valid(core_out_valid),
        .out_ready(core_out_ready),
        .out_data (core_out_data)
    );

    // Input holding buffer and write byte index. in_buf_q intentionally has
    // no reset: in_buf_valid_q makes any partial frame invisible after reset.
    always_ff @(posedge clk) begin
        if (!rst_n) begin
            wr_idx_q       <= 3'd0;
            in_buf_valid_q <= 1'b0;
        end else begin
            if (in_buf_valid_q && core_in_ready) begin
                in_buf_valid_q <= 1'b0;
            end

            // Exact host write transfer: wr_en && wr_ready (wr_ready includes
            // rst_n and ena). Busy cycles are rejected without changing state.
            if (wr_en && wr_ready) begin
                case (wr_idx_q)
                    3'd0: in_buf_q[7:0]   <= ui_in;
                    3'd1: in_buf_q[15:8]  <= ui_in;
                    3'd2: in_buf_q[23:16] <= ui_in;
                    3'd3: in_buf_q[31:24] <= ui_in;
                    3'd4: in_buf_q[39:32] <= ui_in;
                    3'd5: in_buf_q[47:40] <= ui_in;
                    3'd6: in_buf_q[55:48] <= ui_in;
                    default: in_buf_q[63:56] <= ui_in;
                endcase

                if (wr_idx_q == 3'd7) begin
                    wr_idx_q       <= 3'd0;
                    in_buf_valid_q <= 1'b1;
                end else begin
                    wr_idx_q <= wr_idx_q + 3'd1;
                end
            end
        end
    end

    // Zero-data-register output byte slice: read sync_fifo's stable
    // core_out_data directly. Only the 2-bit read phase is registered.
    always_comb begin
        case (rd_idx_q)
            2'd0:    selected_byte = core_out_data[7:0];
            2'd1:    selected_byte = core_out_data[15:8];
            2'd2:    selected_byte = {{6{core_out_data[17]}}, core_out_data[17:16]};
            default: selected_byte = 8'h00;
        endcase
    end

    // Deliberate GLS X-safe mask. sync_fifo memory is not reset, so the
    // unmasked slice can be X while core_out_valid is a known 0. Both RTL
    // bitwise AND and a standard-cell AND netlist resolve X & 0 to 0.
    assign uo_out = selected_byte & {8{core_out_valid}};

    // Exact host read transfer: rd_en && rd_valid. Only the third byte of a
    // valid result pops the FIFO. rst_n and ena are already in rd_valid.
    assign core_out_ready = rd_valid && rd_en && (rd_idx_q == 2'd2);

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            rd_idx_q <= 2'd0;
        end else if (rd_valid && rd_en) begin
            if (rd_idx_q == 2'd2) begin
                rd_idx_q <= 2'd0;
            end else begin
                rd_idx_q <= rd_idx_q + 2'd1;
            end
        end
    end

    assign uio_out[0] = 1'b0;
    assign uio_out[1] = 1'b0;
    assign uio_out[2] = wr_ready;
    assign uio_out[3] = rd_valid;
    assign uio_out[4] = in_frame_start;
    assign uio_out[5] = out_byte0;
    assign uio_out[6] = core_in_ready;
    assign uio_out[7] = in_buf_valid_q;

endmodule

`default_nettype wire
