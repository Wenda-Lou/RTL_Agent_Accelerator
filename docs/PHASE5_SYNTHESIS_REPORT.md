# Phase 5 Stage B — Nangate45 Synthesis and STA Report

**Status:** Phase 5 Stage B evidence on `phase5-synthesis-sta` pending review from `main`
`4350e20c75944861532c3e1fb113828c2696cbd7` (annotated `v0.4.0-ai-repair`).
**Approval:** D-08 Option A — real pre-layout Nangate45 mapped synthesis and OpenSTA.
**Result:** real mapped area was measured for all eight targets. **OpenSTA did not run natively, so there are no timing, slack, Fmax, critical-path-delay, or power results.** No timing number has been fabricated or inferred from generic logic depth.

## 1. Outcome and honesty boundary

- **Succeeded:** Yosys `read_slang` → `synth` → `dfflibmap -liberty` → `abc -liberty` → `opt` → `stat -liberty -json` → `write_verilog` against the actual pinned Nangate45 Liberty. Area, sequential/combinational cell counts and mapped netlists are real for this pre-layout flow.
- **Blocked:** OpenSTA `sta` is absent on this native Windows host. WSL has no installed distribution, and Docker/Podman/conda are absent. Official OpenSTA release metadata exposes no native Windows binary. No timing job was run.
- **Not claimed:** technology signoff, Fmax, WNS/TNS, a critical timing path, power, P&R, extracted RC, CTS, SI, hold or multi-corner closure. Generic Yosys `ltp` node counts from Stage A are not timing and are not carried into any timing field.
- **Boundaries:** frozen RTL hashes were checked before and after; no RTL, formal, reference, verification, benchmark, agent, spec/architecture, prior evidence, workflow or tag was changed. The project now uses the MIT License (`LICENSE`, Copyright (c) 2026 Wenda Lou). All raw logs/netlists are ignored under `reports/generated/phase5/`; no downloaded tool/library is committed.

## 2. Approved library and tool provenance

| Item | Recorded fact |
| --- | --- |
| Library | `NangateOpenCellLibrary_typical` — Nangate45 typical, `PDKv1.3_v2010_12.Apache.CCL`, research-only, purposely non-manufacturable |
| Upstream | `The-OpenROAD-Project/OpenROAD-flow-scripts`, pinned repository commit `e6d1da77a540ea5a06ab35155dd2dccda34c57bf` |
| Library source | `flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib` at that commit; exact URL and last-change commit `6c6fc7e…` are in [library_provenance.json](../synthesis/library_provenance.json) |
| Liberty size / SHA-256 | **6,692,032 bytes** / **`8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`** |
| Local install | only ignored `.tools/nangate45/`; not committed; license and platform README also downloaded there |
| License | Upstream platform `LICENSE` is **Apache-2.0** (SHA-256 recorded). Its README labels the library Apache.CCL. The Liberty’s legacy Nangate copyright header still asserts proprietary restrictions; this discrepancy is preserved and disclosed for reviewer/legal judgment. |
| Liberty units | time `1ns`; capacitive load `(1,ff)` = **1 fF**; voltage `1V`; leakage power `1nW`; nominal 1.10 V / 25 °C |
| NAND2_X1 area | **0.798 µm²** (the GE divisor); DFF_X1 4.522 µm², INV_X1 0.532 µm² |
| Yosys / ABC | Yosys **0.72+113 (git sha1 9e486d9dc)**; bundled ABC **1.01**, compiled 2026-12-23 |
| OpenSTA | **Not installed.** Official source `parallaxsw/OpenSTA` at master query `f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3`; GPL-3.0 (dual commercial license). No binary assets downloaded. |

The library files are beneath ignored `.tools/nangate45/`; [synthesis/library_provenance.json](../synthesis/library_provenance.json) records source URLs, commit, sizes, SHA-256 hashes, license files and tool status. The failed native-install probe does not establish that OpenSTA cannot work on Linux; it establishes that this Windows host cannot execute it now.

## 3. Real Nangate45 mapped results

Flow per target: `read_slang` → `synth -top` → `dfflibmap -liberty` → `abc -liberty` → `opt` → `stat -liberty -json` → `write_verilog -noattr`. All eight Yosys runs exited 0 and retained mapped netlists. `area_ge = area_um2 / 0.798` is a normalization convention, not foundry signoff.

| Target | Depth | Total mapped cells | Sequential | Combinational | Area µm² | Area GE | Sequential area µm² | Combinational area µm² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dot_product_top` | 1 | 2,055 | 103 | 1,952 | **2,697.506** | **3,380.333333** | 465.766 | 2,231.740 |
| `dot_product_top` | 3 | 2,193 | 146 | 2,047 | **3,059.532** | **3,834.000000** | 660.212 | 2,399.320 |
| `dot_product_top` | 4 | 2,272 | 165 | 2,107 | **3,238.550** | **4,058.333333** | 746.130 | 2,492.420 |
| `int8_multiply_lanes` | n/a | 1,571 | 0 | 1,571 | **1,788.318** | **2,241.000000** | 0.000 | 1,788.318 |
| `dot_product_add_tree` | n/a | 221 | 0 | 221 | **266.798** | **334.333333** | 0.000 | 266.798 |
| `sync_fifo` | 1 | 46 | 19 | 27 | **128.744** | **161.333333** | 85.918 | 42.826 |
| `sync_fifo` | 3 | 189 | 62 | 127 | **485.982** | **609.000000** | 280.364 | 205.618 |
| `sync_fifo` | 4 | 255 | 81 | 174 | **650.902** | **815.666667** | 366.282 | 284.620 |

`int8_multiply_lanes` and `dot_product_add_tree` are parameter-independent, so n/a means not applicable rather than missing. `sync_fifo` uses `DATA_WIDTH=18`. Every `seq + comb = total`; every area is the sum of actual mapped cell count × Liberty cell area. Detailed mapped cell types and digests are in [results.json](../reports/phase5/results.json).

### Interpretation and Stage A comparison

- **Top mapped area rises 20.1% from depth 1 to depth 4:** 2,697.506 → 3,238.550 µm², +541.044 µm². In GE terms: 3,380.333 → 4,058.333, +678 GE.
- **FF count is identical to Stage A generic structure:** 103 / 146 / 165 at depths 1/3/4. Isolated FIFO FFs are 19 / 62 / 81; the fixed non-FIFO pipeline state remains 84 at every depth.
- Mapped combinational cell totals are 1,952 / 2,047 / 2,107. These are library cells after technology mapping, so they are not expected to equal Stage A generic internal gates (1,841 / 1,899 / 1,923 generic cells) or generic total cells (1,944 / 2,045 / 2,088). The right comparison is structural: mapped FF totals equal; generic logic depth is only a gate-graph diagnostic, not delay.
- **Combinational logic dominates the mapped area:** top d4 has 2,492.420 µm² combinational (77.0%) versus 746.130 µm² sequential (23.0%). Isolated `int8_multiply_lanes` is 1,788.318 µm², the add tree 266.798 µm², and d4 FIFO 650.902 µm². These isolated totals do not arithmetically equal top area because top flatten/optimization and top pipeline registers differ; they locate function-level contributors qualitatively.
- Actual mapped cell types include logic cells such as `AND2_X1`, `AOI21_X1`, `NAND2_X1`, `OAI21_X1`, `MUX2_X1`, `XNOR2_X1`, and `XOR2_X1`, and `DFF_X1` for sequential elements. No generic `$…` cell remains in `stat -json`.

## 4. Timing status and D-08 sweep — NOT RUN

The 10.0 ns primary target and approved sweep `10, 8, 6, 5, 4, 3, 2.5, 2, 1.5, 1.0 ns` (and lower if all passed) were **not executed** because no real STA binary exists here. Therefore:

| T (ns) | WNS (ns) | TNS (ns) | Critical path | Fmax |
| ---: | --- | --- | --- | --- |
| 10.0 through sweep | **not measured** | **not measured** | **not measured** | **not measured** |

`reports/phase5/results.json` has `timing.status = UNAVAILABLE_TOOL_MISSING`, empty `sweep`, and null `wns_ns`, `tns_ns`, `fmax_mhz`, critical start/end. This is deliberate fail-closed output. [timing_10ns.txt](../reports/phase5/timing_10ns.txt) is an unavailable notice, not a timing report.

The approved provisional assumptions are implemented in [nangate45.sdc.in](../synthesis/nangate45.sdc.in): ideal 50% `clk` with period T; uncertainty `0.05*T`; input delay `0.20*T` on all non-clock inputs; output delay `0.20*T` on all outputs; input transition `0.05 ns`; output load `0.05 pF` rendered as **50.0 fF** in the Liberty’s 1 fF unit. These are assumed IO conditions, not measured board or foundry environment.

### Native blocker evidence

- No `sta`, `opensta`, or `openroad` executable on PATH or in the pinned OSS CAD Suite; earlier scan also found no local OpenSTA build.
- Official OpenSTA README describes a CMake/Linux/macOS C++20 build requiring SWIG, Bison, Flex, Tcl 8.6+, Eigen, CUDD and zlib; GitHub release API returned no native assets.
- WSL executable exists only as the Windows stub: distro list exit 1, no installed distro. Docker, Podman, conda, mamba and micromamba are absent. The bundled Windows w64devkit lacks the required Tcl/SWIG/Flex/Bison/Eigen/CUDD dependency stack.
- The pinned OpenSTA source archive was downloaded only under ignored `.tools/downloads/` for pin verification and workflow preparation; no native Windows binary was built or installed. No timing number was fabricated, and no Linux execution is claimed yet.

### Required next step for genuine STA

The **opt-in Linux `.github/workflows/synthesis-sta.yml`** is now added in response to user approval: `workflow_dispatch` only, Python 3.12, pinned OSS CAD Suite, SHA-256-verified Nangate45, pinned OpenSTA source built with CMake and cached by commit, full sweep, validation, and artifact upload. It uses [opensta.tcl](../synthesis/opensta.tcl), which reports `report_checks`, `report_wns`, `report_tns`, and `report_worst_slack` (needed because WNS clamps positive slack to zero). The runner records per-target WNS/TNS/actual worst slack, critical start/end/cell-row depth, and bounded Fmax. **The workflow has not yet been dispatched in this task**, so no hosted Linux timing result is claimed. After dispatch/review, update the curated timing fields from the actual artifact. Until then Phase 5 timing closure is open and README/ROADMAP status is partial, not PASS.

## 5. Reproducibility, validation, and non-claims

- Curated evidence: [reports/phase5/README.md](../reports/phase5/README.md), [results.json](../reports/phase5/results.json), [area_breakdown.txt](../reports/phase5/area_breakdown.txt), [timing_10ns.txt](../reports/phase5/timing_10ns.txt), and four-entry [SHA256SUMS.txt](../reports/phase5/SHA256SUMS.txt) covering every curated file except itself.
- Runner: `python scripts/run_phase5_synthesis.py --baseline-check`; `--job all` for mapped runs (records timing unavailable when no STA); `--validate-only` for offline curation validation. The runner validates frozen RTL before/after, library SHA-256, mapped-cell coverage/area arithmetic, GE, timing null-state and manifest integrity.
- Raw mapped logs, rendered scripts, netlists, statistics JSON, and `driver.log` are under ignored `reports/generated/phase5/mapped/`. No raw generated path is linked into curated timing metrics.
- Tests: `tests/test_phase5_synthesis_validation.py` covers mapped stat parsing, Liberty units/NAND2 area, GE arithmetic, OpenSTA slack/WNS/TNS/critical-row parser fixtures, null timing enforcement, missing-tool fail-closed behavior, frozen RTL mismatch and manifest tampering. These fixtures are synthetic parser tests and are not claimed as OpenSTA runs.
- **Non-claims:** pre-layout only. No wires/RC extraction, routing, P&R, clock tree or skew, SI, hold/multi-corner signoff, temperature/voltage variation, dynamic/leakage power, Fmax, slack, throughput or energy numbers. Area/GE is mapped combinational+sequential cell area only. No D-08 signoff closure and no v1.0.0 tag. Project license is MIT (Copyright (c) 2026 Wenda Lou); Nangate/OpenSTA retained their upstream licenses.

**Stage B is prepared for feature-branch review. Hosted timing awaits the separately dispatched Linux workflow; no timing closure or release is claimed.**
