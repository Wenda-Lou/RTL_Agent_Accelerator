`timescale 1ns / 1ps

module uart_tx #(
    parameter int CLK_HZ = 50_000_000,
    parameter int BAUD   = 115_200
) (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] data_i,
    input  wire       valid_i,
    output wire       ready_o,
    output reg        tx_o
);
    localparam int CLKS_PER_BIT = CLK_HZ / BAUD;

    localparam [1:0] ST_IDLE  = 2'd0;
    localparam [1:0] ST_START = 2'd1;
    localparam [1:0] ST_DATA  = 2'd2;
    localparam [1:0] ST_STOP  = 2'd3;

    reg [1:0]  state_q;
    reg [31:0] cnt_q;
    reg [2:0]  bit_idx_q;
    reg [7:0]  shreg_q;

    assign ready_o = (state_q == ST_IDLE);

    always @(posedge clk) begin
        if (rst) begin
            state_q   <= ST_IDLE;
            cnt_q     <= 32'd0;
            bit_idx_q <= 3'd0;
            shreg_q   <= 8'd0;
            tx_o      <= 1'b1;
        end else begin
            case (state_q)
                ST_IDLE: begin
                    tx_o  <= 1'b1;
                    cnt_q <= 32'd0;
                    if (valid_i) begin
                        shreg_q <= data_i;
                        state_q <= ST_START;
                    end
                end

                ST_START: begin
                    tx_o <= 1'b0;
                    if (cnt_q == CLKS_PER_BIT - 1) begin
                        cnt_q     <= 32'd0;
                        bit_idx_q <= 3'd0;
                        state_q   <= ST_DATA;
                    end else begin
                        cnt_q <= cnt_q + 32'd1;
                    end
                end

                ST_DATA: begin
                    tx_o <= shreg_q[bit_idx_q];
                    if (cnt_q == CLKS_PER_BIT - 1) begin
                        cnt_q <= 32'd0;
                        if (bit_idx_q == 3'd7) begin
                            state_q <= ST_STOP;
                        end else begin
                            bit_idx_q <= bit_idx_q + 3'd1;
                        end
                    end else begin
                        cnt_q <= cnt_q + 32'd1;
                    end
                end

                ST_STOP: begin
                    tx_o <= 1'b1;
                    if (cnt_q == CLKS_PER_BIT - 1) begin
                        cnt_q   <= 32'd0;
                        state_q <= ST_IDLE;
                    end else begin
                        cnt_q <= cnt_q + 32'd1;
                    end
                end

                default: begin
                    state_q <= ST_IDLE;
                    tx_o    <= 1'b1;
                end
            endcase
        end
    end
endmodule
