// Phase 6C H-03 post-route gate-level simulation top.
//
// This is a transparent pin-level wrapper around the frozen H-03 netlist.
// It exists so that the SDF annotation call lives at the elaboration root and
// targets the nested DUT instance (required for Icarus 13.0 top-level
// INTERCONNECT handling).  The wrapper re-exposes the exact top-level pins of
// the netlist; there are no power pins in final/nl, so USE_POWER_PINS is
// intentionally not defined.
`timescale 1ns/1ps
`default_nettype none

module h03_gls_top (
    input  wire       clk,
    input  wire       ena,
    input  wire       rst_n,
    input  wire [7:0] ui_in,
    input  wire [7:0] uio_in,
    output wire [7:0] uo_out,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe
);

    tt_um_wenda_siliconpilot dut (
        .clk    (clk),
        .ena    (ena),
        .rst_n  (rst_n),
        .ui_in  (ui_in),
        .uio_in (uio_in),
        .uo_out (uo_out),
        .uio_out(uio_out),
        .uio_oe (uio_oe)
    );

`ifdef H03_TIMING
    initial begin
        $display("H03_GLS_SDF_ANNOTATE_BEGIN");
        $sdf_annotate(`H03_SDF_FILE, dut);
        $fflush();
        $display("H03_GLS_SDF_ANNOTATE_END");
    end
`endif

endmodule

`default_nettype wire
