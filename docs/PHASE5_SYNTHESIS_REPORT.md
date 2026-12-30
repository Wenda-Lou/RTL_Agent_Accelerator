# Phase 5 Stage B — Final Nangate45 Synthesis and OpenSTA STA Report

**Status:** COMPLETE — final Phase 5 pre-layout evidence for the SiliconPilot-V MVP. The real Linux OpenSTA run [Run #5 (`52833461019`)](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52833461019) succeeded at implementation commit `ad2d44411d73ed9aff224ec153310214278615d6` (four report-redirection lines restored to OpenSTA-native `>` syntax). The Run #5 artifact was curated locally after that run; the MVP release tag is created only after the final docs commit passes main CI.

**Decision:** D-08 Option A approved — Nangate45 typical Liberty and OpenSTA pre-layout STA. **Project license:** MIT (`LICENSE`, Copyright (c) 2026 Wenda Lou).

## 1. Outcome

- **Real mapped synthesis:** all eight targets synthesized with Yosys/ABC against the pinned Nangate45 Liberty. Top areas at `FIFO_DEPTH=1/3/4` are **2,697.506 / 3,059.532 / 3,238.550 µm²** (**3,380.333 / 3,834.000 / 4,058.333 GE**).
- **Real OpenSTA timing:** runtime **3.2.0** (banner `OpenSTA 3.2.0 GITDIR-NOT`), built from the pinned source archive for commit `f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3`. All three top depths pass the **10.0 ns / 100 MHz** target. The measured sweep bracket is **500 MHz ≤ Fmax < 666.667 MHz** (highest passing tested period **2.0 ns = 500 MHz**; first failing tested period **1.5 ns = 666.667 MHz**). No interpolation is claimed.
- **No fabricated numbers:** every WNS/TNS/worst-slack value below is from OpenSTA `report_wns`, `report_tns`, and `report_worst_slack` at the stated period. Timing is complete for the approved sweep; there was no full completion beyond the sweep needed because 1.5 ns already failed.

## 2. Provenance and tool versions

| Item | Recorded value |
| --- | --- |
| Yosys / ABC | Yosys `0.72+113` (git sha1 `9e486d9dc`), bundled ABC 1.01 from OSS CAD Suite `2026-12-23` |
| OpenSTA runtime | `sta -version` → `3.2.0`; startup banner `OpenSTA 3.2.0 GITDIR-NOT` |
| Pinned OpenSTA source | `f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3`; source archive SHA-256 `56d20f68dc527e738c971105210509ac46bc1ad6caf7e605a30656b57d745342` |
| OpenSTA license | GPL-3.0 (dual commercial option in upstream); not redistributed in this repository |
| Nangate45 Liberty | `NangateOpenCellLibrary_typical.lib`, `PDKv1.3_v2010_12.Apache.CCL`; upstream OpenROAD-flow-scripts commit `e6d1da77a540ea5a06ab35155dd2dccda34c57bf`; SHA-256 `8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`; 6,692,032 bytes |
| Liberty license / units | Upstream platform LICENSE Apache-2.0; legacy Nangate proprietary notice remains in Liberty header (both disclosed in provenance). Units 1 ns, capacitance 1 fF; nominal 1.10 V / 25 °C |
| NAND2_X1 area / GE | 0.798 µm²; GE = mapped area / 0.798 µm², a normalization convention |
| Run #5 artifact | 329,365 bytes; SHA-256 `4a73a19c619e152e63f2d7df7741ca193f71bcef093166968478b556ffac7b4d`; 217 files; downloaded only under ignored `reports/generated/phase5_opensta_ci_v5/` |
| Curation | `timing.tool_executable` sanitized from runner home path to `.tools/opensta/bin/sta`. Curated `results.json` records raw artifact Fmax upper bound 1000.0 MHz and the tighter reviewed bound 666.666667 MHz. |

Exact URLs, archive hashes, build dependencies and licenses: [library_provenance.json](../synthesis/library_provenance.json).

## 3. Real Nangate45 mapped area

Flow: `read_slang` → `synth -top` → `dfflibmap -liberty` → `abc -liberty` → `opt` → `stat -liberty -json` → `write_verilog -noattr`. All eight targets exited 0. Counts are actual Nangate45 mapped library cells.

| Target | FIFO_DEPTH | Total cells | Sequential | Combinational | Area µm² | GE | Sequential area µm² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dot_product_top` | 1 | 2055 | 103 | 1952 | **2697.506** | **3380.333** | 465.766 |
| `dot_product_top` | 3 | 2193 | 146 | 2047 | **3059.532** | **3834.000** | 660.212 |
| `dot_product_top` | 4 | 2272 | 165 | 2107 | **3238.550** | **4058.333** | 746.130 |
| `int8_multiply_lanes` | n/a | 1571 | 0 | 1571 | **1788.318** | **2241.000** | 0.000 |
| `dot_product_add_tree` | n/a | 221 | 0 | 221 | **266.798** | **334.333** | 0.000 |
| `sync_fifo` | 1 | 46 | 19 | 27 | **128.744** | **161.333** | 85.918 |
| `sync_fifo` | 3 | 189 | 62 | 127 | **485.982** | **609.000** | 280.364 |
| `sync_fifo` | 4 | 255 | 81 | 174 | **650.902** | **815.667** | 366.282 |

Top area rises 541.044 µm² (+20.1%) from FIFO depth 1 to depth 4. Sequential counts 103/146/165 match the Stage A generic structural count; isolated FIFO counts are 19/62/81 and the remaining fixed pipeline/control state is 84 flip-flops at every depth. At depth 4 combinational area is 2,492.420 µm² (77.0%) versus 746.130 µm² sequential (23.0%). The four multiplier lanes dominate logic: isolated `int8_multiply_lanes` 1,788.318 µm², add tree 266.798 µm², FIFO depth 4 650.902 µm² (isolated areas are indicative, not additive top-level decomposition).

## 4. Real OpenSTA timing sweep

SDC assumptions are provisional and explicitly assumed, not foundry signoff: ideal 50%-duty `clk` at period T; clock uncertainty `0.05*T`; input delay `0.20*T` on all non-clock inputs; output delay `0.20*T` on all outputs; input transition `0.05 ns`; output load `0.05 pF` = 50 fF in the library units. Pre-layout only. `WNS` is `report_wns`, which clamps positive worst slack to zero; `worst slack` is the actual positive/negative margin from `report_worst_slack`. TNS is `report_tns`. Units: ns.

### `dot_product_top` — FIFO_DEPTH=1

| T (ns) | WNS (ns) | TNS (ns) | Worst slack (ns) | Result |
| ---: | ---: | ---: | ---: | --- |
| 10.0 | 0.000000 | 0.000000 | 4.558108 | PASS |
| 8.0 | 0.000000 | 0.000000 | 3.458108 | PASS |
| 6.0 | 0.000000 | 0.000000 | 2.358108 | PASS |
| 5.0 | 0.000000 | 0.000000 | 1.808108 | PASS |
| 4.0 | 0.000000 | 0.000000 | 1.258108 | PASS |
| 3.0 | 0.000000 | 0.000000 | 0.708108 | PASS |
| 2.5 | 0.000000 | 0.000000 | 0.433108 | PASS |
| 2.0 | 0.000000 | 0.000000 | 0.158108 | PASS |
| 1.5 | -0.116892 | -0.116892 | -0.116892 | NEGATIVE_SLACK |
| 1.0 | -0.391892 | -19.962816 | -0.391892 | NEGATIVE_SLACK |

### `dot_product_top` — FIFO_DEPTH=3

| T (ns) | WNS (ns) | TNS (ns) | Worst slack (ns) | Result |
| ---: | ---: | ---: | ---: | --- |
| 10.0 | 0.000000 | 0.000000 | 4.584753 | PASS |
| 8.0 | 0.000000 | 0.000000 | 3.484753 | PASS |
| 6.0 | 0.000000 | 0.000000 | 2.384753 | PASS |
| 5.0 | 0.000000 | 0.000000 | 1.834753 | PASS |
| 4.0 | 0.000000 | 0.000000 | 1.284753 | PASS |
| 3.0 | 0.000000 | 0.000000 | 0.734753 | PASS |
| 2.5 | 0.000000 | 0.000000 | 0.459753 | PASS |
| 2.0 | 0.000000 | 0.000000 | 0.184753 | PASS |
| 1.5 | -0.090247 | -0.090247 | -0.090247 | NEGATIVE_SLACK |
| 1.0 | -0.365247 | -18.836760 | -0.365247 | NEGATIVE_SLACK |

### `dot_product_top` — FIFO_DEPTH=4

| T (ns) | WNS (ns) | TNS (ns) | Worst slack (ns) | Result |
| ---: | ---: | ---: | ---: | --- |
| 10.0 | 0.000000 | 0.000000 | 4.555542 | PASS |
| 8.0 | 0.000000 | 0.000000 | 3.455542 | PASS |
| 6.0 | 0.000000 | 0.000000 | 2.355542 | PASS |
| 5.0 | 0.000000 | 0.000000 | 1.805542 | PASS |
| 4.0 | 0.000000 | 0.000000 | 1.255542 | PASS |
| 3.0 | 0.000000 | 0.000000 | 0.705542 | PASS |
| 2.5 | 0.000000 | 0.000000 | 0.430542 | PASS |
| 2.0 | 0.000000 | 0.000000 | 0.155542 | PASS |
| 1.5 | -0.119458 | -0.119458 | -0.119458 | NEGATIVE_SLACK |
| 1.0 | -0.394458 | -21.467747 | -0.394458 | NEGATIVE_SLACK |

All three top depths meet 10.0 ns. The first failing period is 1.5 ns and both lower periods fail; therefore **500 MHz ≤ Fmax < 666.667 MHz**. The automated raw artifact `fmax_upper_bound_mhz` was 1000.0 MHz because it took the lowest tested failing period (1.0 ns). Curated `results.json` keeps `raw_artifact_fmax_upper_bound_mhz = 1000.0` and corrects `fmax_upper_bound_mhz = 666.666667` (rounded) using the tightest observed failing period. Highest measured passing frequency is 500.0 MHz. No exact interpolated Fmax is claimed.

### Critical path and depth

| Top depth | Critical path (every tested period) | Actual library-cell stages | Runner reported cell-row depth |
| ---: | --- | ---: | ---: |
| 1 | `rst_n` → `in_ready` | 7 | 9 |
| 3 | `rst_n` → `in_ready` | 8 | 10 |
| 4 | `rst_n` → `in_ready` | 8 | 10 |

`report_checks` shows the same worst endpoints at every tested period. Library-cell stages count actual mapped cell rows on that path. The runner `depth` field counts cell-row transitions including the input `(in)` and output `(out)` port rows (7+2=9 for d1; 8+2=10 for d3/d4). The actual 10 ns `report_checks` text for all three depths is [timing_10ns.txt](../reports/phase5/timing_10ns.txt).

## 5. STA engineering insight: the I/O budget sets the slope

Under the provisional SDC, the clock period T has an input delay of `0.20*T` added before the internal path, an output delay of `0.20*T` and clock uncertainty of `0.05*T` subtracted from the capture budget. The two-port equation is:

```text
required time = T - 0.05*T - 0.20*T = 0.75*T
arrival time  = 0.20*T + d_internal
slack         = required - arrival = 0.55*T - d_internal
```

The measured worst slack confirms this **exact 0.55 ns-per-ns slope**: for example d1 worst slack is 4.558108 ns at 10 ns, 3.458108 at 8 ns, 2.358108 at 6 ns, 1.808108 at 5 ns and 0.158108 at 2 ns; each period change scales exactly by 0.55. From the 10 ns values, the internal `rst_n` → `in_ready` combinational delay is **0.941892 / 0.915247 / 0.944458 ns** for d1/d3/d4 — about **0.92–0.94 ns**. The zero-slack crossing implied by this linear budget would be ~1.664–1.717 ns (~582–601 MHz), consistent with the measured 500–666.667 MHz sweep bracket but not a measured point and not reported as Fmax.

At these provisional IO constraints, the **pure combinational input-to-output path `rst_n` → `in_ready`** dominates: the SDC charges 0.45*T to I/O plus uncertainty and leaves only 0.55*T for this logic. `report_checks` reports that worst path; it does not establish the internal register-to-register arithmetic slack. If input/output delays were reduced or the I/O were registered, those internal arithmetic paths would likely become tighter/more limiting and would need a fresh timing run. This is a constraint-budget observation, not evidence that the internal arithmetic paths have positive slack under every other constraint.

## 6. Reproducibility, validation, and limits

- Executed Linux workflow: `.github/workflows/synthesis-sta.yml` via `workflow_dispatch`, Ubuntu runner, Python 3.12, pinned OSS CAD Suite, checksum-verified source archives. The build and full 30-point STA sweep completed in Run #5 (`completed/success`); all workflow steps succeeded.
- Runner: [run_phase5_synthesis.py](../scripts/run_phase5_synthesis.py), templates [opensta.tcl](../synthesis/opensta.tcl), [nangate45.sdc.in](../synthesis/nangate45.sdc.in), [yosys_nangate45.ys.in](../synthesis/yosys_nangate45.ys.in). `--validate-only` validated the curated results after sanitization: **0 errors**.
- Curated evidence: [reports/phase5/README.md](../reports/phase5/README.md), [results.json](../reports/phase5/results.json), [timing_10ns.txt](../reports/phase5/timing_10ns.txt), [area_breakdown.txt](../reports/phase5/area_breakdown.txt), and four-entry [SHA256SUMS.txt](../reports/phase5/SHA256SUMS.txt) covering every curated file except itself.
- Full raw OpenSTA reports/logs, mapped netlists, rendered SDC/TCL and the original artifact are ignored under `reports/generated/phase5_opensta_ci_v5/`; not committed. Curated JSON removed the only runner host path (`timing.tool_executable`); public workflow URL and normalized relative paths are retained.
- **Non-claims:** pre-layout mapped cell area only; no P&R, real extracted RC/wireload, clock tree/CTS skew, SI, hold analysis, multi-corner signoff, temperature/voltage signoff, dynamic or leakage power, energy, or silicon readiness. Standard IC design flow and real library timing improve credibility, but these results remain a research/learning MVP. Final milestone: annotated tag `v1.0.0-mvp` on the final green main commit.
