# Phase 6A — ASIC Feasibility Probe and D-09/D-10 Decision Plan

**Stage A status:** COMPLETE — independent review returned **CONDITIONAL PASS** with mandatory
corrections RV-6A-01, RV-6A-02, and RV-6A-03.  
**Stage B status:** COMPLETE on branch `phase6a-asic-feasibility`; the real post-P&R
evidence and final freeze recommendations are in
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md). B-01 (SKY130 HD 1x2)
and B-02 (IHP SG13G2 1x2) completed; 2 of 7 hardening runs used.  
**Branch:** started at `2aa7a0680d2f9969a81b171718a930be9e9934ed`. Stage A made no commit;
Stage B is authorized to commit and push only to `origin/phase6a-asic-feasibility`.
`main` and tags remain at the frozen baseline.  
**Decision status (closure):** **D-09 is APPROVED and FROZEN as `D-09-A4`**
(Variant A, no BIST, `ena`-qualified ready/valid, X-safe mask,
`FIFO_DEPTH=4`, six-frame serial-host saturation limit recorded). **D-10
remains OPEN**; the IHP SG13G2 1x2 / SKY130 HD 1x2 20 ns recommendations are
un-frozen Phase 6A recommendations. See
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md).

## 0. Stage B review corrections recorded against this Stage A plan

- **RV-6A-01 (`ena` gating):** the Stage A prototype left `wr_ready` and `rd_valid` high while
  `ena==0`. The Stage B candidate
  [`asic/phase6a/tt_um_wenda_siliconpilot.sv`](../asic/phase6a/tt_um_wenda_siliconpilot.sv)
  qualifies them with `ena`: `wr_ready = rst_n && ena && !in_buf_valid_q` and
  `rd_valid = rst_n && ena && core_out_valid`; `in_frame_start` is based on `wr_ready` and
  `out_byte0` on `rd_valid`. Consequently `wr_en && wr_ready` and `rd_en && rd_valid` are
  exact pin-level transfer conditions. The Stage A generated artifacts under
  `reports/generated/phase6a_stagea/` remain historical evidence of the pre-correction
  prototype. The corrected candidate was re-run locally in Stage B (frontend, equivalence,
  Nangate45 area, and 212-frame pin-level smoke); see
  [pin_smoke_results.json](../reports/generated/phase6a_stageb/pin_smoke_results.json) and
  [area_matrix.json](../reports/generated/phase6a_stageb/area_matrix.json).
- **RV-6A-02 (Variant B drain hazard):** Stage A's `bist_start` condition checked
  `!core_out_valid && !in_buf_valid_q && wr_idx_q == 0`, but a normal frame can spend two
  cycles in `u_core` Stage 1/Stage 2 after leaving `in_buf_q` and before `core_out_valid`
  asserts. A command in that window could therefore be misclassified while a normal result
  is still in flight. Reviving Variant B requires a 2-bit post-handoff drain counter (or
  equivalent occupancy tracking) that blocks `bist_start` until the pipeline is empty, plus
  fresh simulation/equivalence/area proofs. Variant B is not the primary Stage B candidate;
  B-03/B-04 may run only if both B-01/B-02 pass cleanly on the first attempt and the <=7-run
  budget permits.
- **RV-6A-03 (proxy limitation):** the Stage A NAND2-ratio utilization percentages are only
  area proxies. They do not capture the target PDK's real sequential/combinational area
  ratio, tap/decap/filler cells, buffers/CTS/resizing, or routing overhead. Stage B records
  the actual target-PDK mapped cell breakdown (including SKY130 HD `edfxtp_1`/`dfxtp_1`
  and 456 tap cells versus IHP SG13G2). The review's illustrative `dfrtp_1` cell did not
  appear in the mapped netlist; the actual reset-less `dfxtp_1` is recorded. The real
  breakdown is compared side-by-side with the 51.68% / 56.94% Stage A proxies in
  [PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md).

## 1. Scope, baseline, and guardrails

This document records an exploratory ASIC feasibility probe for the frozen SiliconPilot-V MVP:
a Tiny Tapeout 24-pin wrapper prototype, local frontend/simulation/area measurements, analytical
utilization projections, and a proposed Stage B plan to get real post-P&R evidence. It is not a
tapeout submission, signoff report, or release.

The authoritative baseline is annotated tag `v1.0.0-mvp` (tag object
`8da76440fb6a336300c2c451faa1caa2f4564c64`) peeled to
`2aa7a0680d2f9969a81b171718a930be9e9934ed` on `main`. The branch started at that commit and
`main`/tags were not changed. Stage A made no commit, push, tag, PR, or workflow edit; the
Stage B conditional review explicitly authorized commits/pushes only to
`origin/phase6a-asic-feasibility` for the opt-in ASIC workflow.

The four frozen RTL files and their SHA-256 values (independently equal to Phase 5's recorded
baseline values) are:

| Frozen RTL | SHA-256 |
| --- | --- |
| `rtl/sync_fifo.sv` | `7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` |
| `rtl/int8_multiply_lanes.sv` | `d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620` |
| `rtl/dot_product_add_tree.sv` | `14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72` |
| `rtl/dot_product_top.sv` | `d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c` |

All scratch sources, logs, exported netlists, simulation output, and JSON probes live only
under the ignored `reports/generated/phase6a_stagea/` directory. The baseline manifest records
SHA-256 for 499 tracked files, 456 protected artifacts (the four RTL files plus all files under
the frozen prefixes), and 40 pre-existing untracked non-ignored files (the four historical
`SiliconPilot-V_Phase*_Review.zip` archives and the local `reports/phase3a/` archive files).
Those historical files were not staged, deleted, or edited. Full details:
[baseline_manifest.json](../reports/generated/phase6a_stagea/json/baseline_manifest.json),
[rtl_sha256_baseline.txt](../reports/generated/phase6a_stagea/rtl_sha256_baseline.txt), and
[rtl_integrity_log.jsonl](../reports/generated/phase6a_stagea/rtl_integrity_log.jsonl).

## 2. Measured host and container ASIC toolchain audit

The audit was read-only: no installs, no network PDK downloads, no workflow changes, and no
system state changes. Exact command transcripts are in
[toolchain_probe.json](../reports/generated/phase6a_stagea/toolchain_probe.json) and
[toolchain_probe.log](../reports/generated/phase6a_stagea/logs/toolchain_probe.log).

The pinned OSS CAD Suite declares version `20261223`, matching `toolchain.json` and
`.tools/oss-cad-suite/VERSION`.

| Tool | Result | Exact version/evidence |
| --- | --- | --- |
| `yosys` | AVAILABLE | `Yosys 0.72+113 (git sha1 9e486d9dc, Release, GNU /usr/bin/x86_64-w64-mingw32-g++ 15.2.1)`; `help read_slang` returns the built-in `read_slang [options] [filename]` command |
| `sby` | AVAILABLE | `SBY v0.72` |
| `z3` | AVAILABLE | `Z3 version 4.15.5 - 64 bit` |
| `iverilog` | AVAILABLE | `Icarus Verilog version 14.0 (devel) (s20260301-1708-geb2f75a2a-dirty)` |
| `vvp` | AVAILABLE | `Icarus Verilog runtime version 14.0 (devel) (s20260301-1708-geb2f75a2a-dirty)` |
| `verilator` | AVAILABLE | `Verilator 5.055 devel rev v5.054-687-gcb98c223d (mod)` |
| `sv2v` | ABSENT | No executable on the pinned-suite PATH and no `sv2v`-named file in the suite `bin`; no download attempted |

Backend, container, and Linux capability:

| Capability | Stage A observation |
| --- | --- |
| WSL2 | `wsl.exe` exists, but `wsl --status` exits **50** and `wsl -l -v` exits **1**, reporting that the Windows Subsystem for Linux is not installed. No usable Linux distro. |
| Docker | CLI absent from PATH and from the checked standard Docker Desktop/chocolatey paths; daemon reachability was therefore **not probed** (not reachable/usable). |
| `nix` | ABSENT |
| `openroad` | ABSENT |
| `librelane` / `openlane` | ABSENT as executables; modules not visible from the host `.venv` |
| `sta` / `opensta` | ABSENT as a native executable. `.tools/opensta-src/OpenSTA-f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3` source exists, but no built native binary. Phase 5's OpenSTA binary was Linux-CI-only. |
| `magic`, `klayout`, `netgen` | ABSENT; `klayout` Python module not visible from the host `.venv` |

**Nangate45 cache:** `.tools/nangate45/NangateOpenCellLibrary_typical.lib` is still present
(6,692,032 bytes), SHA-256
`8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`, matching the Phase 5
value. No network fetch was attempted. This made the measured Nangate45 area probe possible.

**Implication:** the installed Windows suite is sufficient for the frontend, equivalence,
simulation, and Nangate45 mapped-area probes. It cannot run LibreLane/OpenROAD/Magic/KLayout
or real place-and-route. Stage B needs a deliberately authorized Linux path (local WSL2/Docker
install or an opt-in hosted workflow); Stage A did not change the host to obtain one.

## 3. Prototype wrappers and pin contract

Scratch sources:
[Variant A wrapper](../reports/generated/phase6a_stagea/proto/variantA/tt_um_wenda_siliconpilot.sv),
[Variant B wrapper](../reports/generated/phase6a_stagea/proto/variantB/tt_um_wenda_siliconpilot.sv),
[Variant A pin-level TB](../reports/generated/phase6a_stagea/proto/tb_pin_level_variantA.sv), and
[Variant B BIST TB](../reports/generated/phase6a_stagea/proto/tb_bist_variantB.sv).

Both wrappers use the standard Tiny Tapeout top signature:

```systemverilog
module tt_um_wenda_siliconpilot #(parameter int FIFO_DEPTH = 4) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
```

They instantiate the untouched four-module core and add no edits to `rtl/`. Variant A's
candidate 24-pin contract is:

| Signal | Meaning in the Variant A prototype |
| --- | --- |
| `ui_in[7:0]` | Input data byte for the current write beat |
| `uio_in[0]` | `wr_en` host write-byte enable |
| `uio_in[1]` | `rd_en` host read-byte enable |
| `uio_in[7:2]` | Reserved; ignored (Verilator `UNUSEDSIGNAL` is locally waived for these reserved bits only) |
| `uio_oe[7:0]` | Constant `8'b1111_1100` at all times, including active reset |
| `uo_out[7:0]` | Current result byte, AND-masked to zero when `core_out_valid == 0` |
| `uio_out[2]` | `wr_ready = rst_n && ena && !in_buf_valid_q` (RV-6A-01 corrected) |
| `uio_out[3]` | `rd_valid = rst_n && ena && core_out_valid` (RV-6A-01 corrected) |
| `uio_out[4]` | `in_frame_start = wr_ready && (wr_idx_q == 3'd0)` |
| `uio_out[5]` | `out_byte0 = rd_valid && (rd_idx_q == 2'd0)` |
| `uio_out[7:6]` | Diagnostic `{in_buf_valid_q, core_in_ready}` (working Stage A definition) |
| `uio_out[1:0]` | Constant 0; these pins have output enable 0 |

The status definitions at bits 4–7 were implementation choices where the dispatch named the
signals but did not define their equations. **D-09 must explicitly approve or change them
before tapeout.**

**Data format.** A 64-bit frame is written least-significant byte first through `ui_in`:
bytes 0–3 are signed INT8 `x0..x3` (bits 7:0 through 31:24) and bytes 4–7 are signed INT8
`w0..w3` (bits 39:32 through 63:56). The 18-bit signed result is read least-significant byte
first as three bytes. Byte 2 is `{{6{core_out_data[17]}}, core_out_data[17:16]}`, i.e. a
sign-extended int24 MSB byte. The wrapper has a 64-bit registered input holding buffer
`in_buf_q`, a 3-bit write index, a valid bit, and a 2-bit read phase index. `core_in_valid`
and `core_in_data` come directly from those registers; no external pin feeds the multiplier
lanes combinationally. The output path adds no 18-bit data register: it slices
`sync_fifo.out_data` directly.

**Reset and `ena` semantics.** `rst_n` is synchronous active-low. It clears `wr_idx_q`,
`rd_idx_q`, and `in_buf_valid_q`, discarding a partial frame; `in_buf_q` is deliberately not
reset because valid qualifies it. After RV-6A-01, `ena == 0` drives both exposed ready/valid
pins low and suppresses host transfers; `core_out_ready` and `rd_idx_q` advancement also use
`rd_valid`. The internal pipeline and input-buffer handoff can still continue, so an internal
result may wait while the pins stay invalid until `ena` returns. The Stage A testbench text
below describing `wr_ready=1`/`rd_valid=1` while `ena==0` is the historical pre-correction
observation; the corrected Stage B rerun checks the opposite pin behavior.

**GLS X-safety measure.** The source literally uses
`assign uo_out = selected_byte & {8{core_out_valid}};`. Because `sync_fifo` intentionally
does not reset its storage, the unmasked slice can be X while invalid. The bitwise AND with a
known-zero `core_out_valid` resolves to 0 in four-state RTL and in a standard-cell AND gate.
No Nangate45 Verilog cell model is cached, so actual standard-cell gate-level simulation was
not run in Stage A; only RTL four-state simulation was available.

**Variant B BIST.** B keeps the A pin directions and `uio_oe`. While completely idle, the host
issues the command `ena=1, wr_en=1, rd_en=1` for one clock (same two input pins, no extra pin).
The wrapper then drives the core with a 32-bit LFSR (`seed=32'h1A2B_3C4D`,
`mix=32'hA5A5_5A5A`, Galois polynomial `32'h8020_0003`) expanded to 64 bits, for 64
accepted beats with `core_out_ready` forced high. A separate 18-bit rotate/XOR signature
accumulates every drained result. It is readable as three bytes through the normal read pins;
the third read clears the done state and restores the normal bridge. While BIST owns the core,
`wr_ready=0`, `rd_valid=0`; diagnostics become `{bist_done_q, bist_active_q}`. This is a
prototype for area measurement, not a production test or fault-coverage claim.
As recorded in RV-6A-02 above, its Stage A idle predicate missed the two-cycle in-flight core
window and must be fixed with a 2-bit post-handoff drain counter before any revival. Variant B
is not used for the mandatory Stage B B-01/B-02 hardening.

## 4. Measured frontend, equivalence, and functional results

### 4.1 SV-to-Verilog frontend compatibility and equivalence

The complete results are in
[frontend_probe.json](../reports/generated/phase6a_stagea/frontend_probe.json),
[equivalence_probe.json](../reports/generated/phase6a_stagea/equivalence_probe.json), and
`reports/generated/phase6a_stagea/logs/{frontend,equiv}/`.

| Case | `read_slang` (`hierarchy -check`, `check -assert`) | Verilator `--lint-only -Wall` | `write_verilog -noattr` bytes | `$equiv` proof |
| --- | --- | --- | ---: | ---: |
| Variant A, `FIFO_DEPTH=1` | PASS | PASS, 0 warnings | 15,581 | 317 / 317 proven |
| Variant A, `FIFO_DEPTH=3` | PASS | PASS, 0 warnings | 15,785 | 376 / 376 proven |
| Variant A, `FIFO_DEPTH=4` | PASS | PASS, 0 warnings | 15,785 | 395 / 395 proven |
| Variant B, `FIFO_DEPTH=4` | PASS | PASS, 0 warnings | 21,415 | 580 / 580 proven |

For every case, the exported file has exactly one module definition
(`tt_um_wenda_siliconpilot`), contains no `fifo_illegal_parameter` reference, re-reads with
plain `read_verilog` (no `-sv`), and compiles with `iverilog -g2005`. The Yosys re-read logs
contain one benign legacy `parallel_case` comment warning from generated Verilog. The
negative control at `FIFO_DEPTH=0` fails as expected at `read_slang` (exit 1), including
`unknown module 'fifo_illegal_parameter'` and a `value must be positive` error. Thus the
`DEPTH < 1` illegal-parameter branch is genuinely present in source but pruned for valid
depths; it does not leave an unresolved module in downstream pure-Verilog flows.

The equivalence check uses gold = `read_slang` elaboration, gate = exported Verilog read via
plain `read_verilog`, then identical `prep -top` + `memory_map` + `opt` on both sides,
followed by `equiv_make`, `equiv_simple`, `equiv_induct`, and `equiv_status -assert`. This is
an elaboration/export consistency proof only; it is not a proof of the wrapper contract
against an independent specification.

### 4.2 Pin-level functional smoke — Variant A, `FIFO_DEPTH=4`

The scratch testbench drives only `ui_in`, `uio_in`, `ena`, `clk`, and `rst_n`; it observes
the output pins and uses hierarchical observation only for occupancy/advance assertions.
Python generated the stimulus and checked every captured 24-bit frame against
`reference.siliconpilot_ref.model.dot_product_from_word`.

Stage A original run: **702 checks PASS, 0 FAIL; 212 observed frames compared with 0
reference-model mismatches** for the tests actually run. The total includes repeated per-byte
protocol checks. Random seed: `20261230`; 200 of 200 random transactions matched bit-exactly
(`random.Random(20261230).getrandbits(64)`). The Stage B RV-6A-01 corrected rerun produced
**709 checks PASS, 0 FAIL and the same 212/212 frame matches**; the corrected
`ena==0` behavior is described in the last table row. Evidence:
[Stage B pin_smoke_results.json](../reports/generated/phase6a_stageb/pin_smoke_results.json).

| Scenario | Observed result |
| --- | --- |
| Min arithmetic extreme `-65024` | `24'hFF0200`, bytes LSB-first `00, 02, FF`; sign-extension byte 2 is `FF` |
| Max arithmetic extreme `+65536` | `24'h010000`, bytes LSB-first `00, 00, 01`; byte 2 is `01` |
| Mid-frame synchronous reset after 3 of 8 bytes | `wr_idx_q` was 3 before reset; reset cleared it and `in_buf_valid_q`; no ghost output; the following clean 8-byte frame returned `24'hFFFFC4` (`-60`) |
| Busy rejection while `wr_ready == 0` | The injected `0xA5` byte was ignored (`wr_idx_q` stayed 0); following frames A and B returned `24'h000514` (1300) and `24'h000001` (1) in order, with no third result |
| `ena == 0` handshake suppression (RV-6A-01 corrected) | `wr_ready=0`, `in_frame_start=0`, `rd_valid=0`, `out_byte0=0` while `ena==0`; internal `core_out_valid` could be 1 while the pin remained invalid. Host `wr_en`/`rd_en` did not change `wr_idx_q`/`rd_idx_q` or pop the FIFO. After `ena` returned, `wr_ready`/`rd_valid`/`out_byte0` returned high and the queued result read exactly `24'hFFFF81` (`-127`). The Stage A pre-correction run instead saw `wr_ready=1` and `rd_valid=1` with `ena==0`, which is the review defect being fixed. |
| X-safety observation | 0 `uio_oe != 8'hFC` violations and 0 X/Z observations on `uo_out` at every observed falling edge after the first reset edge |

#### Backpressure-saturation finding — important deviation from the Stage A dispatch assumption

The dispatch asked for seven accepted 8-byte frames without `rd_en`, filling
`FIFO_DEPTH=4 + Stage 2 + Stage 1 + in_buf_q`, then draining all seven. **The literal
"7 accepted / 7 drained" shape was not observed and is not host-reachable through this exact
serial pin contract.** The test offered seven frames one at a time: only **6** were accepted;
the seventh offer was refused.

At saturation the measured occupancy was **FIFO=4, Stage 2 valid=1, Stage 1 valid=0,
`in_buf_valid_q=1`**. `wr_ready` was 0 and the core's internal `advance` was 0. All six
accepted frames were then drained in FIFO order and matched the Python model bit-exactly;
there was no seventh accepted frame to drain.

The cause is the serial byte host protocol, not a data-ordering bug. A frame needs eight
successive accepted byte writes; while `in_buf_valid_q` is set, `wr_ready` is 0, so the host
must wait for the core to take the buffer and then spend at least eight more cycles filling
the next one. The core consumes the stages between those slow frame arrivals. When the FIFO
finally fills, the pending frame is taken into Stage 2 and the next serial frame sits in
`in_buf_q`, but Stage 1 has already emptied and is never presented with another complete
frame before the core stalls. The theoretical 7-slot occupancy
(`4 FIFO + 1 Stage 2 + 1 Stage 1 + 1 in_buf`) is therefore not reachable with this bridge's
specified `uio` handshake at `FIFO_DEPTH=4`; the measured host-reachable maximum is 6
in-flight frames. This must be treated as a **specification/test-expectation correction**, not
as a fabricated pass, and it feeds the D-09 FIFO-depth/contract discussion.

The full scenario and per-check evidence:
[pin_smoke_results.json](../reports/generated/phase6a_stagea/pin_smoke_results.json),
[oracle_vectors.json](../reports/generated/phase6a_stagea/sim/oracle_vectors.json),
[tb_result.log](../reports/generated/phase6a_stagea/sim/tb_result.log), and
[tb_stdout.log](../reports/generated/phase6a_stagea/sim/tb_stdout.log).

### 4.3 Supplementary Variant B BIST smoke

This extra check is not part of the required 212-frame Variant A run. It verifies that the
area-measured BIST logic actually runs: 34 checks PASS, 0 FAIL. It observed **64 accepted
input beats in 64 consecutive cycles** (II=1), 67 active cycles in total (64 input + 3 drain
cycles), and `core_in_ready` high on every active cycle. The 18-bit signature read over the
signature bytes was **`18'h0A6D7`** (`24'h00A6D7`, bytes `D7, A6, 00`), equal to an
independent Python reimplementation using the reference-model dot products. After the third
signature byte cleared the done state, a normal bridge transaction returned `24'h000046`
(70). Evidence:
[bist_smoke_results.json](../reports/generated/phase6a_stagea/bist_smoke_results.json),
[tb_bist_result.log](../reports/generated/phase6a_stagea/sim/tb_bist_result.log), and
[tb_bist_stdout.log](../reports/generated/phase6a_stagea/sim/tb_bist_stdout.log).

## 5. Measured cell, flip-flop, and area overhead

All numbers are from actual Yosys `read_slang -> synth -> dfflibmap -> abc -> opt -> stat`
runs against the cached Nangate45 typical Liberty (`NAND2_X1 = 0.798 um^2`; GE = area /
0.798). They are **pre-layout mapped-cell numbers**, not routed area or timing.

| Target | `FIFO_DEPTH` | Total cells | Sequential FFs | Comb cells | Area µm² | GE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core alone | 1 | 2,055 | 103 | 1,952 | 2,697.506 | 3,380.333333 |
| Core alone | 3 | 2,193 | 146 | 2,047 | 3,059.532 | 3,834.000000 |
| Core alone | 4 | 2,272 | 165 | 2,107 | 3,238.550 | 4,058.333333 |
| Core + Variant A | 1 | 2,264 | 173 | 2,091 | 3,255.840 | 4,080.000000 |
| Core + Variant A | 3 | 2,420 | 216 | 2,204 | 3,606.960 | 4,520.000000 |
| Core + Variant A | 4 | 2,484 | 235 | 2,249 | 3,763.368 | 4,716.000000 |
| Core + Variant B (BIST) | 4 | 2,736 | 294 | 2,442 | 4,288.718 | 5,374.333333 |

The three core-only reruns match the frozen Phase 5 values exactly for total/sequential/
combinational cells, area, GE, and cell-type counts (cross-check in
[area_matrix.json](../reports/generated/phase6a_stagea/area_matrix.json)). Measured overhead:

| Comparison | Added cells | Added FFs | Added comb cells | Added area µm² | Added GE | Area increase |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A over core, depth 1 | +209 | +70 | +139 | +558.334 | +699.666667 | +20.698% |
| A over core, depth 3 | +227 | +70 | +157 | +547.428 | +686.000000 | +17.893% |
| A over core, depth 4 | +212 | +70 | +142 | +524.818 | +657.666667 | +16.205% |
| B over A, depth 4 | +252 | +59 | +193 | +525.350 | +658.333333 | +13.960% |
| B over core, depth 4 | +464 | +129 | +335 | +1,050.168 | +1,316.000000 | +32.427% |

The 70 added FFs in Variant A are the 64-bit input buffer, 3-bit write index, valid bit, and
2-bit read index. The extra 59 FFs in Variant B are the 32-bit LFSR, 18-bit signature,
7-bit cycle counter, and two control bits. The full measured matrix and flow are in
[area_matrix.txt](../reports/generated/phase6a_stagea/area_matrix.txt) and
[area_matrix.json](../reports/generated/phase6a_stagea/area_matrix.json).

### 5.1 Analytical Tiny Tapeout utilization projections (pre-P&R only)

These are **estimates, not P&R results**. They use the published open-PDK NAND2 areas and
Tiny Tapeout template geometry:

- **IHP SG13G2:** `sg13g2_nand2_1` = **7.2576 µm²**; site 0.48 × 3.78 µm; default
  LibreLane margins 6/6 site widths left/right and 1/1 site heights top/bottom.
- **SKY130 HD:** `sky130_fd_sc_hd__nand2_1` = **3.7536 µm²**; site 0.46 × 2.72 µm; same
  default margin multipliers.
- Official tile die rectangles: IHP 1x1 202.08 × 154.98 µm and 1x2 202.08 × 313.74 µm;
  SKY130A 1x2 161.00 × 225.76 µm and 2x2 334.88 × 225.76 µm.
- The usable core used here is the die rectangle minus those margins: IHP 1x1
  **28,941.4944 µm²**, IHP 1x2 **60,109.2576 µm²**, SKY130 1x2 **34,255.3536 µm²**,
  SKY130 2x2 **72,564.5952 µm²**. The IHP 1x1 value equals the 196.32 × 147.42 µm row
  extent in the official `tt_block_1x1_pgvdd.def` (409 × 0.48 µm by 39 × 3.78 µm), which
  cross-checks the formula.
- Projected area proxy = measured **Nangate45 GE × target-PDK NAND2 area**. Projected
  utilization = 100 × projected area / usable core area. The default Tiny Tapeout template
  `PL_TARGET_DENSITY_PCT` is 60; exceeding 60 is a planning flag, not a hard capacity limit.

| Target | GE | IHP 1x1 util | IHP 1x2 util | SKY130 1x2 util | SKY130 2x2 util |
| --- | ---: | ---: | ---: | ---: | ---: |
| Core, depth 1 | 3,380.333 | 84.77% | 40.81% | 37.04% | 17.49% |
| Core, depth 3 | 3,834.000 | 96.14% | 46.29% | 42.01% | 19.83% |
| Core, depth 4 | 4,058.333 | **101.77%** | 49.00% | 44.47% | 20.99% |
| Variant A, depth 1 | 4,080.000 | **102.31%** | 49.26% | 44.71% | 21.10% |
| Variant A, depth 3 | 4,520.000 | **113.35%** | 54.57% | 49.53% | 23.38% |
| Variant A, depth 4 | 4,716.000 | **118.26%** | 56.94% | 51.68% | 24.39% |
| Variant B, depth 4 | 5,374.333 | **134.77%** | **64.89%** | 58.89% | 27.80% |

**Interpretation (still pre-P&R):** the IHP 1x1 geometry is not viable for even the
core at depth 4 by this area proxy and is eliminated for Variant A at every tested depth.
Both 1x2 geometries have comfortable proxy headroom for Variant A, depth 4 (IHP 56.94%,
SKY 51.68%) under the default 60% target. Variant B, depth 4 fits SKY130 1x2 at 58.89%
but pushes IHP 1x2 to 64.89%, above the default placement target, so B would increase
placement/timing risk on IHP. SKY130 2x2 is a roomy reserve (27.80% for B), not the initial
choice. Template-sourced numbers are public documentation only; no PDK was downloaded.
Sources and full precision are in
[utilization_estimates.json](../reports/generated/phase6a_stagea/utilization_estimates.json)
and [utilization_estimates.txt](../reports/generated/phase6a_stagea/utilization_estimates.txt);
the sources are listed at the end of the JSON (IHP NAND2 documentation, SkyWater
foundry-provided library documentation, `tt-support-tools` tile sizes/DEF, and Tiny Tapeout
factory-test template configs).

## 6. Proposed Phase 6A Stage B — LibreLane execution architecture

### 6.1 What Stage B must measure

Stage B must replace every Nangate45/analytical proxy with the **official Tiny Tapeout
LibreLane flow** result for the candidate configuration. Minimum evidence per run:

- the exact `tt-support-tools` commit, Tiny Tapeout template, LibreLane version/container
  digest, PDK revision, and resolved configuration (`DIE_AREA`, `FP_DEF_TEMPLATE`,
  `CLOCK_PORT`, `CLOCK_PERIOD`, density target, and margin multipliers);
- synthesized/mapped cell count and cell area before P&R;
- post-P&R `metrics.csv`, final and global-placement utilization (including the reported
  `OpenDP_Util`), die and core area, wire length;
- setup/hold or worst slack and TNS at the chosen clock corner; DRC/LVS/antenna results
  from the official flow; and the GDS artifact path;
- a compact machine-readable JSON summary generated only from those real logs, plus
  fail-closed parsing.

Stage B scratch belongs under ignored `reports/generated/phase6a_stageb/` and/or CI
artifacts. Tracked `asic/` content, a workflow file, or a commit is **not** authorized by
Stage A; Stage B would require separate owner approval.

### 6.2 Two execution paths

| Path | Stage B plan | Stage A readiness |
| --- | --- | --- |
| Local WSL2 + Docker, or Nix | Install WSL2/Ubuntu and Docker (or Nix) with explicit owner approval; clone a pinned `tt-support-tools`; pin LibreLane and the PDK; use `tt_tool.py --pdk ... --create-user-config` then `--harden`, which invokes the official Dockerized LibreLane path. Use the same template config as the selected shuttle. | **Not usable now:** WSL2 is not installed, Docker/nix are absent, and no backend binaries exist. Installation is a system change not authorized in Stage A. |
| Opt-in GitHub workflow `.github/workflows/asic-feasibility.yml` (recommended first Stage B path) | Add only after Stage B approval. Trigger only with `workflow_dispatch`; `permissions: contents: read`; concurrency 1; `timeout-minutes: 90`; pin every action and `tt-support-tools` reference to a commit and record the PDK/LibreLane version. Stage the reviewed prototypes into a scratch official Tiny Tapeout template workspace, run the official `tt-gds-action`/`tt_tool.py --harden` path so LibreLane runs in the official Docker container, and upload logs/metrics/GDS as artifacts. No secrets, no PR triggers, no publish. | **Not created in Stage A.** This is a proposed Stage B change requiring approval. It avoids host installs and gives reviewer-visible reproducible logs. |

The GitHub path is recommended because the current host has no Linux/container backend and
because the official Tiny Tapeout action/flow pins LibreLane and provides the same hardening
path as a shuttle precheck. The local WSL2 path remains useful for iteration after an owner
explicitly authorizes the host installation. In both paths, do not substitute a custom
OpenROAD script for the official flow; the purpose is to measure what Tiny Tapeout would
actually harden.

### 6.3 Proposed Stage B run matrix and budget guardrails

Start from the candidate, not a giant sweep. A proposed capped run set:

| Run | Purpose | Variant / depth | Process / tile | Initial clock |
| --- | --- | --- | --- | ---: |
| B-01 (mandatory primary) | First real fit/timing gate for the recommended candidate | A / 4 | SKY130 HD / 1x2 | 20 ns (50 MHz) |
| B-02 (mandatory alternate) | Same configuration on the backup process | A / 4 | IHP SG13G2 / 1x2 | 20 ns (50 MHz) |
| B-03 (conditional) | Measure real BIST overhead against B-01 | B / 4 | SKY130 HD / 1x2 | 20 ns |
| B-04 (conditional) | Measure real BIST overhead against B-02 | B / 4 | IHP SG13G2 / 1x2 | 20 ns |
| B-05 (optional negative control) | Check the analytical IHP 1x1 elimination | A / 4 | IHP SG13G2 / 1x1 | 20 ns |
| B-06 (only if D4 passes and depth is open) | FIFO-depth marginal cost | A / 3 | primary process / 1x2 | 20 ns |
| B-07 (only if D4 passes and depth is open) | FIFO-depth marginal cost | A / 1 | primary process / 1x2 | 20 ns |

**Budget guards:** at most **7 LibreLane hardening runs** (B-01 to B-07), concurrency 1,
90-minute timeout per run, at most one retry per infrastructure failure, stop after two
consecutive functional failures, and no paid PDK/tool/shuttle order. SKY130 2x2 is a reserve
and requires a new owner decision after 1x2 evidence (it is outside this seven-run cap).
Changing the host via privileged install, adding a workflow in Stage A, adding another PDK,
or exceeding the run cap requires explicit approval. A paid shuttle slot is out of scope for
Stage A and Stage B. If B-01/B-02 do not close at 20 ns, record the actual slack first; if
needed, the single pre-approved fallback clock is 40 ns (25 MHz), and only then consider a
further retry within the cap. Do not start with 100 MHz just because the un-wrapped core's
Nangate45 pre-layout sweep was fast.

**Freeze gate:** D-09/D-10 may be frozen only after at least one official-flow hardening
run on the chosen configuration completes with real post-P&R utilization and timing evidence
(and no unresolved DRC/LVS/antenna failure). If every candidate fails, report the failure and
do not freeze a favorable option. The measured Stage A proxies are decision inputs, not a
substitute for that gate.

## 7. Explicit D-09 and D-10 options and Stage A recommendations

### D-09 — 24-pin contract, Variant A vs B, and `FIFO_DEPTH`

| Option | What is frozen | Measured cost / consequence | Recommendation |
| --- | --- | --- | --- |
| **D-09-A4 (recommended candidate): Variant A + `FIFO_DEPTH=4`** | Pure byte bridge; pin/status definitions in §3; no BIST | 4,716.000 GE total, 235 FF; +657.667 GE over core; SKY130 1x2 proxy 51.68%, IHP 1x2 56.94% | Recommended default for the first tapeout, conditional on Stage B real P&R. It keeps the smallest useful risk and preserves the frozen core's verified depth-4 behavior. |
| D-09-B4: Variant B with II=1 BIST + `FIFO_DEPTH=4` | Adds the idle-command 64-beat LFSR/signature path; B's diagnostics replace the A bits | 5,374.333 GE total, 294 FF; **+658.333 GE / +59 FF / +252 cells over A**; SKY130 1x2 proxy 58.89%, IHP 1x2 64.89% | Not recommended for the baseline first tapeout. Consider only if on-chip bring-up self-test is a must-have and Stage B proves area/timing with B-03/B-04. The BIST is a lightweight signature check, not ATE or fault coverage. |
| D-09-A3 / D-09-A1: Variant A with shallower FIFO | Same pin contract, smaller FIFO | A D3: 4,520.000 GE/216 FF (SKY 49.53%, IHP 54.57%); A D1: 4,080.000 GE/173 FF (SKY 44.71%, IHP 49.26%) | Fallback only if Stage B says D4 cannot close or the owner prioritizes area. D3 is the preferable shrink; D1 removes more output buffering and needs re-verification. |

**D-09 recommendation:** approve the §3 pin/status definitions as the working contract and
take **A + `FIFO_DEPTH=4`** into Stage B as the default candidate. Do not freeze Variant B
for the first shuttle unless bring-up BIST is explicitly required; if chosen, use the
measured +658.333 GE cost and require B-03/B-04 evidence. Do not assume seven frames can be
in flight: the measured serial-host reachable maximum at depth 4 is six
(FIFO 4 + Stage 2 1 + input buffer 1, Stage 1 empty), so the contract and test plan must say
so. If D-09 revises the pin status meanings or the idle BIST command, rerun the wrapper
frontend/smoke checks before freezing.

### D-10 — primary/backup shuttle process, tile geometry, clock, and budget

| Option | Description | Evidence-based assessment | Recommendation |
| --- | --- | --- | --- |
| **D-10-P1 (provisional primary): SKY130 HD / 1x2** | SKY130 HD, 1x2 tile, A/D4 initial, 20 ns | Lowest area-proxy risk: A D4 51.68%, B D4 58.89% — all measured targets below the 60% default density target; the B option still fits the proxy. | Provisional primary for Stage B; mature, roomy, and the better choice if B remains possible. |
| D-10-P2: IHP SG13G2 / 1x2 primary, SKY130 backup | IHP 1x2, A/D4 initial, 20 ns | A D4 proxy 56.94% (fits 60% target); B D4 64.89% (above default 60% target, still below 100%). | Viable alternate if the IHP shuttle schedule/cost is preferable and Stage B confirms. |
| D-10-G: larger 2x2 early | SKY130 2x2 from the start | A D4 24.39%, B D4 27.80%; roughly 2.12× the 1x2 usable core area and more die/tile cost. | Reserve/escalation only if 1x2 real P&R fails; not recommended initially. |
| D-10-F: GF180 fallback | Use GF180MCU-D only if both above paths are unavailable | No GF180 NAND2/tile-area quantitative estimate was collected in Stage A; would need fresh geometry data and the same Stage B flow. | Contingency only; do not rank it on the Stage A numbers. |

**D-10 recommendation:** provisional **SKY130 HD 1x2 primary, IHP SG13G2 1x2 backup**, with
GF180 as an unscored last-resort contingency; no 1x1 geometry. Run B-01 and B-02 (both
20 ns / 50 MHz) before freezing; if the IHP shuttle is demonstrably better on schedule/cost,
the evidence also supports IHP 1x2 primary because Variant A D4 still fits its proxy target.
Do not choose Variant B on IHP 1x2 without real Stage B evidence because its proxy is 64.89%.
The initial clock target is **20 ns (50 MHz)**, matching Tiny Tapeout's template default; a
40 ns (25 MHz) retry is the only pre-approved fallback if 20 ns fails. The Stage B budget
guardrails in §6.3 (≤7 hardening runs, concurrency 1, 90 minutes/run, one infrastructure
retry, no paid orders, no 2x2 escalation without approval) are part of the recommended
D-10 authorization.

## 8. Review artifacts and validation

Key evidence (all under the ignored scratch directory):

| Artifact | What it contains |
| --- | --- |
| [toolchain_probe.json](../reports/generated/phase6a_stagea/toolchain_probe.json) | Machine-readable host/container audit and Liberty cache check |
| [frontend_probe.json](../reports/generated/phase6a_stagea/frontend_probe.json) | `read_slang` and Verilator `-Wall` cases, plus the `FIFO_DEPTH=0` negative control |
| [equivalence_probe.json](../reports/generated/phase6a_stagea/equivalence_probe.json) | Export hashes/bytes, pure-Verilog re-read, `iverilog -g2005` compile, `$equiv` counts |
| [pin_smoke_results.json](../reports/generated/phase6a_stagea/pin_smoke_results.json) | Directed and 200-random pin-level oracle results, including the six-frame saturation finding |
| [bist_smoke_results.json](../reports/generated/phase6a_stagea/bist_smoke_results.json) | Supplementary Variant B II=1 signature/recovery check |
| [area_matrix.json](../reports/generated/phase6a_stagea/area_matrix.json) / [.txt](../reports/generated/phase6a_stagea/area_matrix.txt) | Nangate45 cell/FF/GE measurements, Phase 5 cross-check, overhead deltas |
| [utilization_estimates.json](../reports/generated/phase6a_stagea/utilization_estimates.json) / [.txt](../reports/generated/phase6a_stagea/utilization_estimates.txt) | Pre-P&R cross-library utilization proxies, geometry and sources |
| [rtl_integrity_log.jsonl](../reports/generated/phase6a_stagea/rtl_integrity_log.jsonl) | Before/after SHA-256 records for every Stage A probe |
| [baseline_manifest.json](../reports/generated/phase6a_stagea/json/baseline_manifest.json) | Baseline git identity, protected manifests, untracked historical file hashes |

Raw command logs, Yosys scripts, exported netlists, mapped netlists, and simulation source
outputs are retained under `reports/generated/phase6a_stagea/logs/` and `.../sim/`.
The review bundle includes this document plus the key Stage A JSON/log summaries and wrapper
prototype sources.

### Stage A validation (historical exit record)

This records the Stage A exit state before the authorized Stage B commits. At that time HEAD
was `2aa7a0680d2f9969a81b171718a930be9e9934ed` and no workflow file had changed; Stage B
later commits the reviewed harness only on `phase6a-asic-feasibility` and leaves `main` and
all frozen files untouched. The final Stage B validation is in
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md).

- `python -m pytest` (via the workspace `.venv`): **289 passed**, exit 0 (confirmed by two complete runs; latest timing in the linked log).
- `python scripts/check_repository.py`: **pass**, exit 0 — required RTL, reference model,
  cocotb framework, formal environments, tests, documents, and evidence files are present
  and nonempty; the Phase 3B mutation evidence checks also pass.
- Final frozen-baseline verification: **PASS** (16/16 conditions). All 499 baseline tracked
  files and 456 protected artifacts still match their SHA-256 values; all 40 pre-existing
  untracked non-ignored files still match and are untouched; all 14 before/after RTL
  integrity records (seven probes) match. HEAD remains
  `2aa7a0680d2f9969a81b171718a930be9e9934ed`; both staged and unstaged tracked diffs are
  empty; no workflow file changed. The only new non-ignored paths are this document and the
  new Stage A review ZIP.
- Machine-readable result and logs:
  [final_validation.json](../reports/generated/phase6a_stagea/final_validation.json),
  [pytest.log](../reports/generated/phase6a_stagea/logs/validation/pytest.log), and
  [check_repository.log](../reports/generated/phase6a_stagea/logs/validation/check_repository.log).

### Explicit non-claims

- No place-and-route, extracted RC, CTS, hold/setup signoff, DRC/LVS signoff, power, or
  silicon-readiness claim is made. Utilization percentages are pre-P&R analytical proxies.
- No tapeout order, shuttle submission, official-template repository, or paid PDK/tool was
  created or changed. No PDK was downloaded in Stage A.
- The `$equiv` results prove consistency between SV elaboration and the exported
  Verilog-2005 view, not equivalence to an independent wrapper contract.
- The Variant B BIST signature is a small deterministic bring-up aid; no fault coverage or
  production test claim is made.
- The requested seven-accepted-frame saturation shape was not observed; §4.2 records the
  real six-frame maximum and why. No result in this document has been fabricated or
  back-filled to make that test match the dispatch wording.
