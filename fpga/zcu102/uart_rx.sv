`timescale 1ns / 1ps

module uart_rx #(
    parameter int CLK_HZ = 50_000_000,
    parameter int BAUD   = 115_200
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       rx_i,
    output reg  [7:0] data_o,
    output reg        valid_o
);
    localparam int CLKS_PER_BIT = CLK_HZ / BAUD;
    localparam int HALF_BIT     = CLKS_PER_BIT / 2;

    localparam [1:0] ST_IDLE  = 2'd0;
    localparam [1:0] ST_START = 2'd1;
    localparam [1:0] ST_DATA  = 2'd2;
    localparam [1:0] ST_STOP  = 2'd3;

    reg [1:0]  rx_sync;
    reg [1:0]  state_q;
    reg [31:0] cnt_q;
    reg [2:0]  bit_idx_q;
    reg [7:0]  shreg_q;

    // 2-FF synchronizer for asynchronous external UART RX pin.
    always @(posedge clk) begin
        if (rst) begin
            rx_sync <= 2'b11;
        end else begin
            rx_sync <= {rx_sync[0], rx_i};
        end
    end

    wire rx_s = rx_sync[1];

    always @(posedge clk) begin
        if (rst) begin
            state_q   <= ST_IDLE;
            cnt_q     <= 32'd0;
            bit_idx_q <= 3'd0;
            shreg_q   <= 8'd0;
            data_o    <= 8'd0;
            valid_o   <= 1'b0;
        end else begin
            valid_o <= 1'b0;
            case (state_q)
                ST_IDLE: begin
                    cnt_q <= 32'd0;
                    if (!rx_s) begin
                        state_q <= ST_START;
                    end
                end

                ST_START: begin
                    if (cnt_q == HALF_BIT - 1) begin
                        if (!rx_s) begin
                            cnt_q     <= 32'd0;
                            bit_idx_q <= 3'd0;
                            state_q   <= ST_DATA;
                        end else begin
                            state_q <= ST_IDLE;
                        end
                    end else begin
                        cnt_q <= cnt_q + 32'd1;
                    end
                end

                ST_DATA: begin
                    if (cnt_q == CLKS_PER_BIT - 1) begin
                        cnt_q              <= 32'd0;
                        shreg_q[bit_idx_q] <= rx_s;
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
                    if (cnt_q == CLKS_PER_BIT - 1) begin
                        cnt_q   <= 32'd0;
                        state_q <= ST_IDLE;
                        if (rx_s) begin
                            data_o  <= shreg_q;
                            valid_o <= 1'b1;
                        end
                    end else begin
                        cnt_q <= cnt_q + 32'd1;
                    end
                end

                default: state_q <= ST_IDLE;
            endcase
        end
    end
endmodule
