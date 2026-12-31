# Phase 6A Stage B — Variant A feasibility candidate

## Candidate sources

- [`tt_um_wenda_siliconpilot.sv`](tt_um_wenda_siliconpilot.sv): Variant A,
  pure synchronous 8-bit byte bridge around untouched `dot_product_top`,
  `FIFO_DEPTH=4`.
- [`tt_templates/sky130A/`](tt_templates/sky130A/) and
  [`tt_templates/ihp-sg13g2/`](tt_templates/ihp-sg13g2/): Tiny Tapeout
  `info.yaml` and default `src/config.json` for the two 1x2 targets.

The templates are derived from the official
`TinyTapeout/ttsky-verilog-template` commit
`9b7c4c5441c83268b3e53596b471a4e92a3e2ab5` and
`TinyTapeout/ttihp-verilog-template` commit
`3b87b05b738e62103995470f655c4d218d6407fb`. Both use the official
`CLOCK_PERIOD=20` ns (50 MHz), `CLOCK_PORT="clk"`,
`PL_TARGET_DENSITY_PCT=60`, and 1x2 tile geometry. The workflow stages the
project at the runner workspace root, copies the five RTL sources into `src/`,
and runs the official pinned `tt-support-tools` commit
`c32fff6af67e5c959a4ffdd608e95bfa8bf3b199` through
`tt_tool.py --create-user-config` and `--harden` (Dockerized LibreLane).

## Pin contract after review correction RV-6A-01

`wr_ready = rst_n && ena && !in_buf_valid_q` and
`rd_valid = rst_n && ena && core_out_valid`. Thus a host write transfer is
exactly `wr_en && wr_ready` and a host read transfer is exactly
`rd_en && rd_valid`. `in_frame_start = wr_ready && wr_idx_q==0` and
`out_byte0 = rd_valid && rd_idx_q==0`. `uio_oe` remains constant
`8'b1111_1100`; `uo_out` remains masked by `core_out_valid`.

`ena==0` now makes both exposed ready/valid pins low. The internal core and
input-buffer handoff are not gated by `ena` (as in the Stage A contract):
a result already inside the core may become internally valid while the pins
remain invalid until `ena` returns.

## Review findings recorded for Stage B

- **RV-6A-01** is fixed in the tracked wrapper above and was re-verified by the
  Stage B local frontend, equivalence, Nangate45 area, and 212-frame pin-level
  smoke probes (results under `reports/generated/phase6a_stageb/`).
- **RV-6A-02:** the Stage A Variant B `bist_start` condition did not see a
  normal frame that is still in `u_core` Stage 1/Stage 2 before
  `core_out_valid` asserts. A revived B must add a two-bit post-handoff drain
  counter (or equivalent stage-occupancy tracking) and revalidate. Variant B
  is not the Stage B hardening candidate; only Variant A is advanced here.
- **RV-6A-03:** compare the Stage A NAND2-ratio utilization proxies against
  the real target-PDK mapped sequential/combinational/tap-decap cell
  breakdown from the official flow; this is a report requirement.
- Stage A's corrected-NAND2-overhead remeasurement is **4,723.000 GE / 235 FF**
  at `FIFO_DEPTH=4` (was 4,716.000 GE before the `ena` ready/valid qualifier
  was added). Core cross-check remains exact.

## Stage B result

The official-flow runs B-01 (SKY130 HD 1x2) and B-02 (IHP SG13G2 1x2)
completed at 20 ns, with success conclusions and GDS generation. The detailed
head-to-head, signoff status, cell breakdown, proxy comparison, and final
D-09/D-10 recommendations are in
[`docs/PHASE6A_FEASIBILITY_REPORT.md`](../../docs/PHASE6A_FEASIBILITY_REPORT.md)
and the fail-closed curated record is
[`reports/asic/phase6a/results.json`](../../reports/asic/phase6a/results.json).
