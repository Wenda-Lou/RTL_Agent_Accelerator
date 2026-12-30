# Phase 5 — Synthesis, STA and PPA Plan (Stage A Draft)

**Status:** historical Phase 5 Stage A draft, preserved as the probe record. D-08 Option A (Nangate45 + OpenSTA) was subsequently approved; current Stage B measurements and the remaining timing blocker are in [PHASE5_SYNTHESIS_REPORT.md](PHASE5_SYNTHESIS_REPORT.md). Branch `phase5-synthesis-sta` is from `main` `4350e20c75944861532c3e1fb113828c2696cbd7`; the verified Phase 4 baseline is annotated `v0.4.0-ai-repair`.

## 1. Scope and honesty boundary

This stage determines what the pinned local tools can actually measure and records **generic, unmapped Yosys synthesis structure**. It does not produce technology-mapped area, standard-cell count, area in µm²/GE, delays, slack, Fmax, power, or any real STA result. No Liberty file and no OpenSTA executable were found. No file was downloaded. All probe outputs are under ignored `reports/generated/phase5_stagea/`.

The frozen RTL, FSM/verification sources, benchmarks, agent, specifications, architecture, workflows, prior reports/evidence and all existing tags were not modified. Generic synthesis is not equivalence proof and does not change the already-frozen verification results.

## 2. Toolchain and Liberty probe

| Check | Result |
| --- | --- |
| Yosys | Available in pinned OSS CAD Suite: `Yosys 0.72+113 (git sha1 9e486d9dc, Release, GNU /usr/bin/x86_64-w64-mingw32-g++ 15.2.1)` at `<repo>/.tools/oss-cad-suite/bin/yosys.exe` (path redacted). |
| Yosys commands | `read_slang`, `synth`, `abc` (help documents `-liberty`), `dfflibmap` (help documents `-liberty`), `stat` (supports `-json`), `ltp` (supports `-noff`) all respond successfully to `help`. |
| ABC | Bundled `yosys-abc.exe`, UC Berkeley ABC 1.01 compiled 2026-12-23; it is not a standalone `abc` command on PATH. No technology mapping was attempted because there is no Liberty. |
| OpenSTA | `sta`, `opensta`, and `openroad` are not on PATH and no executable was found in the pinned `.tools` tree or searched standard local program roots. **No real STA is possible in this environment.** |
| Standard-cell Liberty | No Liberty library found. A read-only scan of 55,789 files in `.tools`, `.venv`, generated reports, and standard local program roots found 18 files ending in `.lib`; all 18 are binary tool/cocotb/MSVC libraries, zero have Liberty `library(...)` content. No `.liberty` files were found. |
| Downloads / PDK scrape | None. No family/PDK was installed. |

Help/probe logs: `reports/generated/phase5_stagea/yosys_help_probe.log` and `tool_probe.json`. These are local ignored scratch, not committed evidence.

## 3. Prototype generic synthesis — measured

Command pattern, run for each target against actual frozen RTL:

```text
read_slang --top <module> [-G FIFO_DEPTH=d | -G DEPTH=d -G DATA_WIDTH=18] <rtl files>
synth -top <module>; opt; stat; ltp; ltp -noff
```

All eight runs returned exit 0. Yosys flattened each chosen top for `stat`/`ltp`; these are Yosys internal generic gate-cell counts (`$_AND_`, `$_NAND_`, `$_DFFE_PP_`, etc.), **not library cells or physical area**. `ltp` length is a graph-node count from Yosys, **not time, nanoseconds, gate delays, or clock cycles**.

| Target | Depth | Wires | Wire bits | Public wires | Public bits | Ports | Port bits | Total cells | Sequential cells | Comb. cells |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ('`dot_product_top`', 1) | ('`dot_product_top`', 1) | 1809 | 2414 | 55 | 660 | 8 | 88 | 1944 | 103 | 1841 |
| ('`dot_product_top`', 3) | ('`dot_product_top`', 3) | 1853 | 2498 | 59 | 701 | 8 | 88 | 2045 | 146 | 1899 |
| ('`dot_product_top`', 4) | ('`dot_product_top`', 4) | 1877 | 2542 | 60 | 720 | 8 | 88 | 2088 | 165 | 1923 |
| ('`int8_multiply_lanes`', '— (no depth param)') | ('`int8_multiply_lanes`', '— (no depth param)') | 1539 | 1718 | 13 | 192 | 5 | 128 | 1590 | 0 | 1590 |
| ('`dot_product_add_tree`', '— (no depth param)') | ('`dot_product_add_tree`', '— (no depth param)') | 237 | 378 | 9 | 150 | 5 | 82 | 246 | 0 | 246 |
| ('`sync_fifo`', 1) | ('`sync_fifo`', 1) | 15 | 66 | 12 | 63 | 8 | 42 | 26 | 19 | 7 |
| ('`sync_fifo`', 3) | ('`sync_fifo`', 3) | 57 | 148 | 16 | 104 | 8 | 42 | 125 | 62 | 63 |
| ('`sync_fifo`', 4) | ('`sync_fifo`', 4) | 81 | 192 | 17 | 123 | 8 | 42 | 168 | 81 | 87 |

`int8_multiply_lanes` and `dot_product_add_tree` are parameter-independent modules, so they are run once each rather than pretending depth changes them. `sync_fifo` uses `DATA_WIDTH=18`, `DEPTH=1/3/4`.

### 3.1 Sequential/logic breakdown observations

- **Combinational logic is dominated by the four lane multipliers.** `int8_multiply_lanes` = 1,590 generic cells, versus 246 for the adder tree and 7/63/87 combinational cells for FIFO depths 1/3/4. At depth 4, the synthesized generic top has 1,923 combinational cells: 1,590 lane logic (82.7%), 246 add-tree (12.8%), 87 FIFO combinational (4.5%). At depths 3 and 4 the isolated component combinational counts sum exactly to the top; at depth 1 the top has two fewer combinational cells than the sum, consistent with cross-boundary optimization/constant simplification. These are generic cell counts, not physical breakdown.
- **Sequential count grows with FIFO depth: top totals 103 / 146 / 165** for d1/d3/d4. Isolated FIFO sequential counts are 19 / 62 / 81; top minus FIFO = **84** at every depth, identifying the fixed pipeline/control state versus depth-dependent FIFO storage. Top d1 has 100 `$_DFFE_PP_` + 3 `$_SDFFE_PN0P_`; d3 136+8+2; d4 154+9+2 (enable/set/reset generic FF variants).
- **Total generic cells:** top d1 **1,944**, d3 **2,045**, d4 **2,088**; FF totals **103 / 146 / 165**. No LUT/BRAM/device primitives are involved.
- **Wire counts:** top d1/d3/d4 wires **1,809 / 1,853 / 1,877**, wire bits **2,414 / 2,498 / 2,542**, port bits constant **88** across depths. Per-module wire/port totals are in the table above.

### 3.2 Exact generic cell-type inventory

| Target | Generic Yosys cell types (count) |
| --- | --- |
| `top_d1` | `$_ANDNOT_`×42, `$_AND_`×310, `$_DFFE_PP_`×100, `$_MUX_`×23, `$_NAND_`×773, `$_NOR_`×2, `$_NOT_`×1, `$_ORNOT_`×15, `$_OR_`×65, `$_SDFFE_PN0P_`×3, `$_XNOR_`×116, `$_XOR_`×494 |
| `top_d3` | `$_ANDNOT_`×44, `$_AND_`×310, `$_DFFE_PP_`×136, `$_MUX_`×62, `$_NAND_`×785, `$_NOR_`×4, `$_NOT_`×6, `$_ORNOT_`×18, `$_OR_`×58, `$_SDFFE_PN0P_`×8, `$_SDFF_PN0_`×2, `$_XNOR_`×113, `$_XOR_`×499 |
| `top_d4` | `$_ANDNOT_`×43, `$_AND_`×313, `$_DFFE_PP_`×154, `$_MUX_`×80, `$_NAND_`×786, `$_NOR_`×2, `$_NOT_`×7, `$_ORNOT_`×18, `$_OR_`×59, `$_SDFFE_PN0P_`×9, `$_SDFF_PN0_`×2, `$_XNOR_`×115, `$_XOR_`×500 |
| `int8_multiply_lanes` | `$_ANDNOT_`×39, `$_AND_`×271, `$_MUX_`×20, `$_NAND_`×679, `$_NOR_`×2, `$_NOT_`×9, `$_ORNOT_`×20, `$_OR_`×32, `$_XNOR_`×75, `$_XOR_`×443 |
| `dot_product_add_tree` | `$_ANDNOT_`×2, `$_AND_`×48, `$_MUX_`×1, `$_NAND_`×72, `$_OR_`×33, `$_XNOR_`×39, `$_XOR_`×51 |
| `sync_fifo_d1` | `$_AND_`×4, `$_DFFE_PP_`×18, `$_NOT_`×1, `$_OR_`×1, `$_SDFFE_PN0P_`×1, `$_XOR_`×1 |
| `sync_fifo_d3` | `$_ANDNOT_`×3, `$_AND_`×9, `$_DFFE_PP_`×54, `$_MUX_`×38, `$_NOR_`×2, `$_NOT_`×4, `$_ORNOT_`×1, `$_OR_`×3, `$_SDFFE_PN0P_`×6, `$_SDFF_PN0_`×2, `$_XNOR_`×1, `$_XOR_`×2 |
| `sync_fifo_d4` | `$_ANDNOT_`×2, `$_AND_`×12, `$_DFFE_PP_`×72, `$_MUX_`×56, `$_NAND_`×1, `$_NOT_`×5, `$_ORNOT_`×1, `$_OR_`×5, `$_SDFFE_PN0P_`×7, `$_SDFF_PN0_`×2, `$_XNOR_`×3, `$_XOR_`×2 |

### 3.3 Longest topological path — evidence, not timing

`ltp` without options reported **loop warnings on top and FIFO** because the synthesized netlist still contains sequential feedback; those paths are not a combinational critical path. `ltp -noff` excludes FF cells and produced zero loop warnings. Both are retained so later comparison is not based on a misleading number.

| Target | `ltp` default length / endpoint (loop warnings) | `ltp -noff` FF-cut length / endpoints |
| --- | --- | --- |
| `top_d1` | 54 nodes; `\in_valid` → `\u_output_fifo.memory[0] [17]` (13 loop-warning lines) | 39 nodes; `\product0_q [0]` → `\sum_comb [17]` |
| `top_d3` | 62 nodes; `\in_valid` → `\out_data [17]` (18 loop-warning lines) | 39 nodes; `\product0_q [0]` → `\sum_comb [17]` |
| `top_d4` | 67 nodes; `\in_valid` → `\out_data [17]` (28 loop-warning lines) | 39 nodes; `\product0_q [0]` → `\sum_comb [17]` |
| `int8_multiply_lanes` | 30 nodes; `\in_data [49]` → `\product2 [15]` (0 loop-warning lines) | 30 nodes; `\in_data [49]` → `\product2 [15]` |
| `dot_product_add_tree` | 39 nodes; `\product0 [0]` → `\result [17]` (0 loop-warning lines) | 39 nodes; `\product0 [0]` → `\result [17]` |
| `sync_fifo_d1` | 7 nodes; `\clk` → `\memory[0] [11]` (3 loop-warning lines) | 6 nodes; `\rst_n` → `$abc$162$auto$simple.cc:213:make_patterns_logic$60` |
| `sync_fifo_d3` | 17 nodes; `\clk` → `\out_data [15]` (19 loop-warning lines) | 9 nodes; `\count [1]` → `$abc$406$memory\memory$wren[1][0][0]$y$110` |
| `sync_fifo_d4` | 21 nodes; `\clk` → `\out_data [2]` (17 loop-warning lines) | 11 nodes; `\count [1]` → `$abc$484$memory\memory$wren[0][0][0]$y$104` |

At top depth 1, the raw `ltp` length 54 crosses feedback and is not a valid combinational depth; d3/d4 raw lengths 62/67 include more FIFO-memory/control feedback. The FF-cut path is consistently 39 generic path nodes from `product0_q[0]` to `sum_comb[17]`, which is consistent with the standalone add-tree path of 39. These node counts must never be converted to delay or compared with clock period. **There are no nanoseconds, slack, Fmax, area µm²/GE, or power measurements in this Stage A probe.**

Raw per-run logs and parsed numeric evidence: `reports/generated/phase5_stagea/probe/<run>/yosys.log` and `reports/generated/phase5_stagea/generic_probe_results.json`.

## 4. D-08 proposal history (Option A subsequently approved)

D-08 Option A was approved after this Stage A draft: install and run a real Nangate45 library and OpenSTA for pre-layout mapped metrics. The Stage B report records actual mapped measurements and the native OpenSTA blocker. The following Stage A proposals are preserved as history, not current status:

1. **Technology library.** Pick one approved real Liberty source and pin it by file SHA-256/version. Options: **Nangate45** (classic open academic 45 nm, smallest/fastest to install), **Sky130HD** (open SkyWater 130 nm HD library, larger download and a real open foundry PDK), or **ASAP7** (open predictive 7 nm research library, not production). Alternatively authorize **generic-only** reporting from the current table if installing a PDK is not desired—but then no area or STA/Fmax claims are allowed. I do not recommend silently downloading a large PDK; approval should name the library and where to obtain it. No such file was found locally.
2. **STA tool.** OpenSTA is absent. Install OpenSTA separately with a pinned commit/version (or an approved equivalent open STA binary), or explicitly restrict to generic synthesis. No fake timing substitute will be used. If OpenSTA install is approved, first check it against the chosen `.lib` and report its version.
3. **Clock/period plan.** Proposed default: primary functional target **10.0 ns (100 MHz)**, then sweep `10, 8, 6, 5, 4, 3, 2.5, 2, 1.5, 1.0 ns` and, if all pass, extend below 1 ns until first negative slack; refine around first failure for an approximate Fmax. Report WNS/TNS at each period, not only the best Fmax. The clock is on top `clk`, ideal, 50% duty. Any period target above/below this range is the user decision.
4. **IO/environment assumptions (explicitly assumed, not measured).** Proposed starting SDC at each period T: `set_clock_uncertainty 0.05*T`; `set_input_delay 0.20*T` on every input except clock; `set_output_delay 0.20*T` on every output; `set_input_transition 0.05 ns`; `set_load 0.05 pF` on outputs. Use library units after checking the chosen `.lib`. These are provisional assumptions for approval, not foundry signoff, and should remain fixed for every design/model comparison.
5. **Reported metrics if real library+STA passes are approved:** mapped area µm² and normalized GE (state the normalization), sequential vs combinational library cell counts, critical path startpoint/endpoint/cell depth, WNS/TNS per corner and Fmax from the declared sweep. Keep generic Yosys cells/FF counts/ltp as secondary structural evidence, never label them area or timing.
6. **Explicit non-claims:** pre-layout synthesis only; no place-and-route, real extracted RC, clocks/skew/CTS, signal integrity, hold closure, supply variation, PVT corners beyond chosen `.lib`, or power (dynamic/leakage) unless a validated tool/model supports it. No timing signoff, Fmax guarantee, energy, or silicon readiness. No `area`/`slack`/`Fmax`/power fields may be invented to fill a table.

## 5. Proposed Phase 5 Stage B / MVP release checklist

- Reproducible `scripts/run_phase5_synthesis.py` orchestrating pinned tools, library hashes, subprocess timeouts, original RTL hash before/after, structured logs and fail-closed schema validation.
- `synthesis/` SDC/TCL templates and parameterized flow for `FIFO_DEPTH=1/3/4`; real library file pinned by hash outside tracked large data or via documented approved download; run OpenSTA against mapped netlist only.
- Curated `reports/phase5/` evidence: generic baseline, mapped area/cell statistics only if a real library was used, timing reports/SDC, critical paths, provenance and SHA manifest; keep raw build products under ignored generated directories.
- `docs/PHASE5_SYNTHESIS_REPORT.md` and `docs/learning/phase-05-synthesis-sta.md`, documenting exact versions, corners/assumptions, negative or missing results, and non-claims.
- Update repository checks/tests for new required files without relaxing prior guards; final `python -m pytest` and check_repository pass.
- **License selection (historical):** Stage A listed MIT, Apache-2.0, BSD-3-Clause or a different approved license for later choice. The user subsequently selected the MIT License for Stage B; the Stage A draft itself created no license file.
- Final README/portfolio polish, clean status/known limitations, reproducibility commands, and a proposed final release tag `v1.0.0-mvp` only after review and all gates pass. No release tag is created in this stage.

## 6. Stage A boundaries and reproducibility

- Branch `phase5-synthesis-sta` from `main` `4350e20…`; no commit/push/tag/PR.
- No modification to frozen RTL/verification/prior evidence/agent/workflows.
- All actual runs are under ignored `reports/generated/phase5_stagea/`; this plan is the only new tracked-doc deliverable. No package/tool/library installation and no network request or download were performed.
- To reproduce the generic probe: run Yosys from the pinned local tool resolver with the exact command pattern in §3; raw logs are already present locally in scratch.
