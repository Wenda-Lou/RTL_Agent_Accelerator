# Phase 6A Stage B — Official LibreLane Dual-PDK Feasibility Report

**Stage B status:** COMPLETE — independent review returned **UNCONDITIONAL PASS** (final Stage B commit `e27736d`, GitHub Actions CI Run [#52868132416](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52868132416) green).
**Decision status:** **D-09 APPROVED and FROZEN as `D-09-A4`**; **D-10 APPROVED and FROZEN as H-03** (owner-approved closure addendum below; the historical Stage B numbers remain unchanged).
**Branch:** Stage B was developed on `phase6a-asic-feasibility` from baseline
`2aa7a0680d2f9969a81b171718a930be9e9934ed` / tag `v1.0.0-mvp`.

> **Phase 6A closure record (owner-approved).** Independent review returned
> UNCONDITIONAL PASS. The owner approved and froze **D-09** as **`D-09-A4`
> ("keep it simple")**: Variant A, pure 8-bit synchronous byte bridge, **no
> BIST**; `ena`-qualified `wr_ready` and `rd_valid`; constant
> `uio_oe = 8'b1111_1100`; X-safe bitwise AND output mask
> (`selected_byte & {8{core_out_valid}}`); and `FIFO_DEPTH = 4`, with the
> measured six-frame serial-host saturation limit documented explicitly.
> **D-10 remained open at Stage B closure**: the Phase 6A recommendations below
> (IHP SG13G2 1x2 primary / SKY130 HD 1x2 backup at 20 ns / 50 MHz) were recorded
> but not frozen at that time. The owner subsequently approved and froze D-10
> as H-03 (see the closure addendum below). Phase 6B proceeds under the frozen
> 24-pin contract; its authoritative specification is added separately by the
> Phase 6B branch.
>
> **D-10 closure addendum (owner-approved).** The owner approved and froze
> **D-10 as H-03**: IHP SG13G2 1x2 as primary, with SKY130 HD 1x2 as an
> un-frozen fallback only (its slow-corner max-slew warnings remain open), at
> `CLOCK_PERIOD=20 ns` (50 MHz), with `PL_RESIZER_HOLD_SLACK_MARGIN=0.3`,
> `GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`, and `PL_TARGET_DENSITY_PCT=60`.
> Validated provenance: H-03 hardening run
> [#53237875009](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53237875009),
> OpenSTA stress-sweep run
> [#53239465924](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53239465924),
> GDS SHA-256
> `0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a`.
> H-03: OpenDP_Util 76.935%, final instance utilization 86.2839%, Setup WS
> +7.031452 ns (`nom_slow_1p08V_125C`), Hold WS +0.324308 ns
> (`nom_fast_1p32V_m40C`), 485 hold buffers, wirelength 111,632 µm, vias 25,359,
> max-slew/cap/fanout 0/0/0, route/Magic DRC 0/0, Netgen LVS PASS, antenna 0.
> Stress cliffs: Setup Fmax 120.760 MHz derived; `ocv_derate_T20ns` Hold PASS
> through ±25% (+0.1665 ns); `clock_uncertainty_T20ns` Hold PASS at 0.50 ns /
> first fail 0.75 ns (linear crossing ≈0.5743 ns); `output_load_T20ns` DRV
> clean through 0.100 pF; `combined_T20ns` moderate PASS / harsh FAIL_HOLD /
> extreme FAIL_HOLD.
> Bracket: **B-02** `0.10/0.05` PASS (80.74% utilization, Hold +0.1198 ns);
> **H-03** `0.30/0.25` PASS (86.28%, Hold +0.3243 ns, selected);
> **H-04** `0.40/0.35` signoff-clean but 87.97% utilization (>87% ceiling);
> **H-01** `0.50/0.45` FAIL (`DPL-0033`, 707 hold buffers).
> This addendum closes D-10 and leaves the historical Stage B numbers in this
> report unchanged.

This report records two real Tiny Tapeout-template, Dockerized LibreLane
hardening runs of the corrected Phase 6A Variant A candidate, one per open
PDK, and makes explicit final recommendations for D-09 and D-10. The curated
record is [reports/asic/phase6a/results.json](../reports/asic/phase6a/results.json);
all numbers below come from the actual downloaded GitHub Actions artifacts and
the official LibreLane metrics/report files. No place-and-route number here
was extrapolated from the Stage A proxy.

## 1. Authorization, baseline, and run provenance

- Stage A review verdict: **CONDITIONAL PASS**, with review corrections
  RV-6A-01 (`ena` gating), RV-6A-02 (Variant B drain hazard), and RV-6A-03
  (sequential/tap-cell scaling bias).
- Baseline/frozen RTL: all four `rtl/*.sv` SHA-256 values are unchanged from
  `2aa7a06`; `main`, the tag, the three existing workflows, and all previously
  protected directories are byte-unchanged. Only the authorized
  `phase6a-asic-feasibility` branch was pushed.
- Stage B workflow commit: `429bf4b50bd9f2d069550e50f79a8ef1841f7d2b`.
- GitHub Actions run: [#52863922116](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52863922116),
  run attempt 1, event `push`, overall conclusion `success`.
- **Budget used: 2 of the <=7 hardening runs** (B-01 and B-02). Both were first
  attempts, both passed at 20 ns, so the pre-approved 40 ns fallback was not
  used. B-03/B-04 (Variant B) were **not run**: B-01 is not fully clean on
  max-slew and the useful Stage B budget was already satisfied; RV-6A-02
  remains unfixed in the Stage A Variant B prototype. No paid PDK/tool/shuttle
  order was made.
- The temporary branch-scoped `push` trigger used to bootstrap the new
  workflow was restored to `on: workflow_dispatch:` only before the final
  Stage B commit. The exact run ID/URL/commit above are the provenance for the
  evidence.

### Official flow and pinned versions

| Item | Recorded value |
| --- | --- |
| Official TT support tools | `TinyTapeout/tt-support-tools` commit `c32fff6af67e5c959a4ffdd608e95bfa8bf3b199` |
| Official templates | SKY `ttsky-verilog-template` `9b7c4c5441c83268b3e53596b471a4e92a3e2ab5`; IHP `ttihp-verilog-template` `3b87b05b738e62103995470f655c4d218d6407fb` |
| Flow reference | Official `TinyTapeout/tt-gds-action` commit `cb8b42247b1281559588339aa31dc0229e10a273` steps mirrored (tt_tool `--create-user-config`, `--harden`; Dockerized LibreLane) |
| LibreLane | `3.1.0` (pip freeze + resolved meta) |
| Container | `ghcr.io/librelane/librelane:3.1.0`, index digest `sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830` (also printed by both run logs) |
| Container toolset | OpenROAD `26.4.post5`, OpenSTA `2026-09-26`, Yosys `0.72`, Magic `8.3.706`, Netgen `1.5.336`, KLayout `0.30.14`, Verilator `5.054`, Icarus `13.0` (GHCR config-blob PATH for the same digest) |
| SKY130A PDK | open_pdks version `18519922fbe66f4bb44388c662ab9bb1daa19f53` |
| IHP SG13G2 PDK | IHP-Open-PDK version `e73adb4045731ddec21634146d536380057f6a26` |
| Clock / tile | `CLOCK_PORT="clk"`, `CLOCK_PERIOD=20` ns (50 MHz), 1x2 tile, default `PL_TARGET_DENSITY_PCT=60` both |
| Staged template inputs | Each run staged the corrected wrapper and the four frozen RTL files (`sha256sum` recorded inside the artifact) |

The run used the official Tiny Tapeout `tt_tool.py`/LibreLane flow, not a custom
OpenROAD script. The runner uploaded the full raw evidence (logs, metrics,
timing reports, DRC/LVS/antenna reports, netlists, GDS, LEF, SPEF, DEF) as
GitHub Actions artifacts. Raw artifacts live only under ignored
`reports/generated/phase6a_stageb/`.

## 2. Mandatory Stage A review corrections

### RV-6A-01 — `ena`-qualified ready/valid (fixed and revalidated)

The tracked candidate is
[asic/phase6a/tt_um_wenda_siliconpilot.sv](../asic/phase6a/tt_um_wenda_siliconpilot.sv),
SHA-256 `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`.
It now implements:

```text
wr_ready = rst_n && ena && !in_buf_valid_q
rd_valid = rst_n && ena && core_out_valid
in_frame_start = wr_ready && (wr_idx_q == 0)
out_byte0 = rd_valid && (rd_idx_q == 0)
core_out_ready = rd_valid && rd_en && (rd_idx_q == 2)
```

Thus `wr_en && wr_ready` and `rd_en && rd_valid` are the exact pin-level
transfer conditions. `uio_oe` remains constant `8'b1111_1100`; `uo_out` keeps
the GLS-safe `selected_byte & {8{core_out_valid}}` mask. While `ena==0`, the
internal core/buffer handoff may still advance, but both exposed handshakes
and the 2-bit read-index advance are suppressed until `ena` returns.

Local revalidation of this exact tracked wrapper (all under ignored
`reports/generated/phase6a_stageb/`) passed with **0 regressions**:

| Check | Corrected Stage B result |
| --- | --- |
| Yosys `read_slang` at D1/D3/D4 | 3/3 PASS, `hierarchy -check`, `check -assert` |
| Verilator `--lint-only -Wall` at D1/D3/D4 | 3/3 PASS, 0 warnings |
| `write_verilog -noattr` + plain `read_verilog` + `iverilog -g2005` | 3/3 PASS; no `fifo_illegal_parameter` reference; `FIFO_DEPTH=0` negative control still fails |
| `$equiv` D1/D3/D4 | 318/318, 377/377, 396/396 `$equiv` cells proven |
| Nangate45 re-map | core cross-checks exact; corrected wrapper D4 = **4,723.000 GE / 235 FF / 2,497 cells** (was 4,716 GE before the gating fix) |
| 212-frame pin-level smoke | **709 checks PASS, 0 FAIL; 212/212 reference-model frame matches**; 200/200 random at seed `20261230` |
| `ena==0` behavior | `wr_ready=0`, `rd_valid=0`, `in_frame_start=0`, `out_byte0=0`; host writes/reads do not change indices/FIFO; after `ena` returns the queued frame reads `24'hFFFF81` |

The old Stage A generated artifacts remain as historical pre-correction
evidence. The six-accepted-frame saturation limit from Stage A remains a
contract finding (serial host reachable maximum at depth 4 is 6, not 7; the
seventh frame is refused and all six accepted frames drain in order).

### RV-6A-03 — proxy bias vs actual target-PDK cell breakdown

The Stage A NAND2-ratio area proxy is a **poor estimator of real target-PDK
area for this design**. This is quantified in §4. The real mapped netlists
confirm **235 sequential FFs on both targets** (the same FF count as the
Nangate45 wrapper map), but the real combinational, buffer/CTS, tap/decap/fill
content and cell area ratios differ materially from a pure NAND2 scaling.
SKY130's sequential cells are `sky130_fd_sc_hd__edfxtp_1` (218) plus
`sky130_fd_sc_hd__dfxtp_1` (17); the review's illustrative `dfrtp_1` does not
appear in this mapped netlist. IHP uses `sg13g2_dfrbpq_1` (235). SKY also
adds 456 tap cells and 2 antenna diodes; IHP uses none. Concrete breakdown is
in §4.2 below.

### RV-6A-02 — Variant B hazard (recorded; not revived)

As recorded in the Stage A plan, the Stage A Variant B `bist_start` predicate
missed the two-cycle window where a normal frame is in `u_core` Stage 1/Stage 2
before `core_out_valid` asserts. Reviving B requires a 2-bit post-handoff
drain counter (or equivalent stage-occupancy tracking) and fresh
simulation/equivalence/area proofs. B-03/B-04 were not run; B remains a
separate, later option and is not the Stage B hardening candidate.

## 3. Measured post-P&R head-to-head

Both runs use Variant A, `FIFO_DEPTH=4`, 1x2 tile, `CLOCK_PERIOD=20 ns`, and
the official-template default density target 60. The full machine record with
per-corner and per-class data is in
[reports/asic/phase6a/results.json](../reports/asic/phase6a/results.json).

| Metric | B-01 SKY130 HD 1x2 | B-02 IHP SG13G2 1x2 |
| --- | ---: | ---: |
| Workflow job / flow result | success | success |
| Die area (µm²) | 36,347.4 | 63,400.6 |
| Core area (µm²) | 34,255.4 | 60,109.3 |
| Routed wirelength (µm) | 56,173 | 100,757 |
| Vias (`route__vias`) | 17,622 | 23,723 |
| Final instance utilisation (`design__instance__utilization`) | **67.4739%** | **80.7419%** |
| Official `OpenDP_Util` (`tt_tool.py --print-stats`) | **67.012%** | **76.935%** |
| Std-cell count excluding fill/decap | 2,872 | 3,712 |
| Std-cell area excluding fill/decap (µm²) | 23,113.4 | 48,533.4 |
| Pure logic area excluding tap/antenna/fill (µm²) | 22,537.8482 | 48,533.4 |
| Final GDS bytes | 4,857,540 | 3,106,142 |
| Final GDS SHA-256 | `8a09e28198ff88d2c28c43bcdb34e85bc39355ec594737787e86f92a7d8ba50c` | `1111bcdc1e5aa361dc3494b96b37a883d0d76e32678dfca0a11a857f1add47e9` |

Both designs close setup and hold at 20 ns. Worst slack below is the minimum
over each flow's full configured corner set:

| Timing/signoff check | B-01 SKY130 HD | B-02 IHP SG13G2 |
| --- | ---: | ---: |
| Official evaluated corners | 9 | 3 |
| Setup WNS / TNS (ns) | 0 / 0 | 0 / 0 |
| Setup worst slack (ns) | **6.0792** (max_ss_100C_1v60) | **7.8911** (nom_slow_1p08V_125C) |
| Hold WNS / TNS (ns) | 0 / 0 | 0 / 0 |
| Hold worst slack (ns) | **0.1144** (min_ff_n40C_1v95) | **0.1198** (nom_fast_1p32V_m40C) |
| Setup / hold violation count | 0 / 0 | 0 / 0 |
| Max-slew violation count (all corners) | **254** (max_ss 254; nom_ss 139; min_ss 35) | **0** |
| Max-cap / max-fanout violations | 0 / 0 | 0 / 0 |
| Unconstrained endpoints | 0 (no findings in all 9 `check_setup` reports) | 0 (no findings in all 3 reports) |
| Unannotated nets | 17 | 9 |
| Magic DRC violations | 0 | 0 |
| Detailed-route DRC errors | 0 | 0 |
| Netgen LVS | PASS — `Circuits match uniquely.` | PASS — `Circuits match uniquely.` |
| Antenna violations (nets / pins) | 0 / 0 | 0 / 0 |
| KLayout DRC | **not run** (`RUN_KLAYOUT_DRC=0` official template) | **not run** (`RUN_KLAYOUT_DRC=0` official template) |

The unconstrained-endpoint count is 0 from the absence of any endpoint
finding lines after `check_setup -verbose -unconstrained_endpoints ...` in
every post-route corner's `checks.rpt`; LibreLane did not emit a separate
numeric metric for this check. The KLayout DRC result must not be read as
"0 violations": the official template intentionally disabled that check
(`RUN_KLAYOUT_DRC=0`), so only Magic DRC was executed. Both flows still ended
with successful GDS generation and Netgen LVS matching uniquely.

### 3.1 All configured post-route corners

WNS and TNS are clamped to zero for passing paths; `WS` is the un-clamped worst
slack. All WNS/TNS entries are 0 across every row; the listed values are the
real per-corner worst slack and max-slew count.

| PDK | Corner | Setup WS (ns) | Hold WS (ns) | Max slew violations |
| --- | --- | ---: | ---: | ---: |
| SKY130 | nom_tt_025C_1v80 | 8.7853 | 0.3352 | 0 |
| SKY130 | nom_ss_100C_1v60 | 6.2074 | 0.9145 | 139 |
| SKY130 | nom_ff_n40C_1v95 | 9.8261 | 0.1158 | 0 |
| SKY130 | min_tt_025C_1v80 | 8.8639 | 0.3334 | 0 |
| SKY130 | min_ss_100C_1v60 | 6.3372 | 0.9120 | 35 |
| SKY130 | min_ff_n40C_1v95 | 9.8757 | 0.1144 | 0 |
| SKY130 | max_tt_025C_1v80 | 8.7134 | 0.3380 | 0 |
| SKY130 | max_ss_100C_1v60 | 6.0792 | 0.9183 | 254 |
| SKY130 | max_ff_n40C_1v95 | 9.7807 | 0.1176 | 0 |
| IHP SG13G2 | nom_fast_1p32V_m40C | 10.1544 | 0.1198 | 0 |
| IHP SG13G2 | nom_slow_1p08V_125C | 7.8911 | 0.6491 | 0 |
| IHP SG13G2 | nom_typ_1p20V_25C | 9.3231 | 0.3111 | 0 |

The reported `timing__clock__fmax` from the flow is 86.4002 MHz (SKY, lowest
corner) and 137.7500 MHz (IHP, lowest corner); these are flow-computed
estimates from the 20 ns-closed timing reports, not a request to raise the
target clock. The conservative 20 ns (50 MHz) target already closes on both.

### 3.2 Signoff note on maximum slew

The official workflow exits success on B-01, but its post-route summary and
`Checker.MaxSlewViolations` warn about maximum-slew violations at the three
slow SKY corners (254 overall, 139 nom_ss, 35 min_ss). This is **not hidden or
rounded away**. It means SKY130 passed setup/hold, Magic DRC, LVS and antenna
at the target but is **not clean on max-slew**; fixing those (e.g. resizing /
transition cleanup and a fresh harden) would be required before calling SKY a
fully clean tapeout choice. IHP reports zero max-slew, max-cap and max-fanout
violations across its configured corners. Both flows also emitted the
nonfatal `GPL-0302 Target density 0.6000 is too low for the available free
area` warning; actual utilisation settled higher than the 60% target.

## 4. RV-6A-03: measured cell breakdown vs the Stage A proxy

### 4.1 Proxy prediction vs real result

Stage A's analytical proxy used Nangate45 GE × target-PDK NAND2 area and
reported 51.68% (SKY130 1x2) and 56.94% (IHP 1x2) for the original Variant A
depth-4 mapping. After RV-6A-01 that local proxy remeasurement is 51.75% /
57.03% (4,723.0 GE). The real flow results are:

| Quantity | SKY130 HD 1x2 | IHP SG13G2 1x2 |
| --- | ---: | ---: |
| Stage A original proxy util | 51.68% | 56.94% |
| RV-6A-01 corrected local proxy util | 51.75% | 57.03% |
| Real `OpenDP_Util` | **67.012%** (+15.332 pp vs original) | **76.935%** (+19.995 pp vs original) |
| Real final instance util | **67.4739%** (+15.7939 pp vs original) | **80.7419%** (+23.8019 pp vs original) |
| Real pure logic area (µm²) | 22,537.8482 | 48,533.4 |
| Corrected proxy projected area (µm²) | 17,728.2528 | 34,277.6448 |
| Real pure logic / corrected proxy | **1.2713×** (+27.13%) | **1.4159×** (+41.59%) |
| Real pure logic NAND2-equivalent GE | 6,004.329 | 6,687.252 |

The rank order (SKY lower utilisation than IHP) happens to agree, but both
proxies underestimated real logic area and utilisation by a wide margin. A
pure NAND2 scaling cannot be used to freeze tile/process choices.

### 4.2 Real target-PDK cell and area breakdown

Cell counts are from the final gate-level netlist (`final/nl/...nl.v`) with
official Tiny Tapeout category mapping; class areas are from official
LibreLane `final/metrics.json` / `metrics.csv`.

| Cell/area class | SKY130 HD 1x2 count | SKY area µm² | IHP SG13G2 1x2 count | IHP area µm² |
| --- | ---: | ---: | ---: | ---: |
| Sequential FFs | 235 | 6,886.6 | 235 | 11,512.4 |
| General combinational | 1,738 | 12,598.3 | 2,503 | 26,236.2 |
| Buffers + clock buffers + inverters (incl. timing/hold repair) | 441 | 3,052.9332 | 974 | 10,784.7924 |
| Tap cells | 456 | 570.547 | 0 | 0 |
| Antenna-diode cells | 2 | 5.0048 | 0 | 0 |
| Fill + decap cells | 2,135 | 11,141.9 | 2,187 | 11,575.9 |
| **All placed instances** | **5,007** | **34,255.4** | **5,899** | **60,109.3** |
| **Pure logic (stdcell minus tap/antenna/fill)** | **2,414** | **22,537.8482** | **3,712** | **48,533.4** |

Additional split from the final netlists:

| Detail | SKY130 HD 1x2 | IHP SG13G2 1x2 |
| --- | ---: | ---: |
| Flip-flop types | `edfxtp_1` 218, `dfxtp_1` 17 | `dfrbpq_1` 235 |
| Buffer subtotal | 441 (incl. 147 buffer, 63 inverter, 201 timing-repair, 29 clock buffer, 1 clock inverter) | 974 (incl. 397 buffer, 96 inverter, 439 timing-repair, 41 clock buffer, 1 clock inverter) |
| Decap / filler split | 1,252 decap / 883 filler | 735 decap / 1,452 filler |
| Tap count | 456 | 0 |
| Official Tiny Tapeout cell-category total | 5,007 | 5,899 |

Stage A's Nangate45 proxy captured **235 FFs** exactly, but it had no
representation of the real target-PDK per-class area weights,
tap/decap/filler load, or buffer/CTS/resizer growth. In particular, SKY130's
456 tap cells + 2,135 fill/decap instances are 51.7% of all placed instances,
and IHP's post-CTS/resizing/netlist has 974 buffer/clock/inverter instances.
That is the scale of the bias behind the 27% / 42% pure-logic-area
underestimate — not a small rounding effect.

## 5. Final recommendations for owner decisions

### D-09 (APPROVED and FROZEN as `D-09-A4`)

**Owner-approved freeze:** **`D-09-A4`**, Variant A, `FIFO_DEPTH=4`, with the §RV-6A-01
ena-qualified 24-pin contract (`uio_oe=8'b1111_1100`; `wr_en` on
`uio_in[0]`, `rd_en` on `uio_in[1]`; byte-first frame protocol; bits 2–7
status definitions exactly as in
[the Stage A plan](PHASE6A_ASIC_PLAN.md) after the corrections). This is the
only variant/configuration hardened end-to-end in Stage B, and it fits both
1x2 targets at 20 ns with clean setup/hold, DRC, LVS and antenna. The owner
explicitly selected "keep it simple": **no Variant B and no BIST** in this
frozen baseline.

Variant B (B-03/B-04) is **not recommended for the first tapeout** on the
evidence available: it was not re-hardened, its Stage A drain hazard
RV-6A-02 remains a required fix, and it adds measured pre-layout area but no
silicon benefit for this baseline. The six-frame serial-host saturation limit
at depth 4 remains a contract truth; do not claim seven simultaneously
accepted frames. If D-09 changes the status-bit equations or revives B, treat
that as a new revision requiring local proofs plus a fresh Stage B run.

### D-10 (Stage B recommendation — subsequently frozen as H-03)

**Phase 6A recommendation (un-frozen):** IHP SG13G2 1x2 as the primary target, with
SKY130 HD 1x2 as backup, at `CLOCK_PERIOD=20 ns` (50 MHz), for Variant A +
`FIFO_DEPTH=4`. The basis is the real Stage B evidence, not the Stage A
proxy. At Stage B closure D-10 was not decided by the D-09 approval and remained open; the owner-approved closure addendum above now freezes it as H-03:

- IHP SG13G2 1x2 closes setup and hold across all three of its official
  corners with worst setup slack +7.8911 ns and worst hold slack +0.1198 ns,
  zero max-slew/cap/fanout violations, zero Magic DRC violations, zero
  detailed-route DRC errors, zero antenna violations, and a uniquely matching
  Netgen LVS with a GDS generated.
- SKY130 HD 1x2 also closes setup/hold at 20 ns with lower final utilisation
  (67.4739% vs 80.7419%), zero Magic/route DRC, unique LVS and zero antenna
  violations. It is a viable backup, but its slow-corner max-slew warnings
  remain; do not promote it to primary without resolving and re-hardening
  them. IHP is also denser (80.7419%) and has only 3 official corners vs
  SKY's 9, so these trade-offs must be visible in the owner decision.
- No 1x1 or 2x2 hardware run is recommended for this baseline. Stage A
  eliminated IHP 1x1 by area (118.26% proxy for A D4); the 1x2 runs fit both
  PDKs. 2x2 is a post-failure escalation only, not an initial spend.
- Keep **20 ns / 50 MHz** as the conservative clock freeze. Both closed at
  20 ns; no 40 ns fallback was used. The flow-reported Fmax values (86.4 MHz
  SKY, 137.75 MHz IHP) are not permission to raise the target without a new
  owner decision and harden/STA run.
- Keep the Stage A budget guards for any further runs: no more than the
  remaining 5 runs of the <=7 cap without new approval, zero paid
  PDK/tool/shuttle orders, no privileged host installs, and no 2x2 escalation
  without sign-off.

## 6. Limitations and non-claims

- These are official Tiny Tapeout template hardening runs of a feasibility
  wrapper, not a full chip top/padframe/package tapeout or foundry signoff.
  No pad/ESD/power-grid/chip-top integration, silicon, package, production
  test, reliability or power/IR-drop claim is made.
- Both are single-run results. SKY has max-slew warnings; IHP is denser.
  Frequency numbers are flow reports at the 20 ns constraint, not claimed
  production Fmax.
- KLayout DRC was not executed because the official template sets
  `RUN_KLAYOUT_DRC=0`; Magic DRC ran (0 violations in both). Unconstrained
  endpoint count is recorded as 0 from no findings in every corner's
  `check_setup` report; LibreLane emitted no separate numeric metric.
- Full raw evidence (including the GDS binaries) is intentionally not
  committed to Git; only the small curated summary, official
  metrics/statistics copies, derived cell-type table, config summary and GDS
  digests are tracked. Exact raw artifact SHA-256 values and the run ID/URL
  are in the curated results.
- EDA/VCS provenance and all raw logs remain in the GitHub Actions artifact
  and the ignored local `reports/generated/phase6a_stageb/` directory.

## 7. Validation and review bundle

The curated evidence is at
[reports/asic/phase6a/README.md](../reports/asic/phase6a/README.md) with
`results.json` and `SHA256SUMS.txt`. Validate it fail-closed with:

```text
python scripts/run_phase6a_feasibility.py --validate-only
```

That command checks the manifest, every curated file, the wrapper/frozen-RTL
hashes, run and PDK provenance, area derivations, all configured timing
corners, evidence `metrics.csv`/`stats.txt`/`cell_types.csv` cross-checks,
signoff claims and GDS digests. The negative tests in
`tests/test_phase6a_feasibility_validation.py` exercise tampered evidence,
unlisted/missing files, wrong clock/process/digest/utilization/signoff values,
runner-path leakage and the restored manual-only workflow.

The Stage B review ZIP is `SiliconPilot-V_Phase6A_StageB_Review.zip` in the
repository root; it contains this report, the Stage A plan corrections, the
curated evidence, the validator/tests/workflow, and key raw JSON/log summaries
and prototypes under the ignored Stage B scratch directory. D-09 is closed
and frozen as `D-09-A4`; D-10 was subsequently approved and frozen as H-03 (closure addendum at the top of this report).

### Stage B exit validation (local, observed)

- `python -m pytest`: **305 passed** (the 289 pre-existing tests plus **16**
  new Phase 6A validator negative tests), exit 0.
- `python scripts/run_phase6a_feasibility.py --validate-only`: **PASS, 0
  errors**, exit 0.
- `python scripts/check_repository.py`: **pass**, exit 0.
- The four frozen `rtl/*.sv` digests and the Stage A protected baseline are
  unchanged; only the explicitly permitted `scripts/check_repository.py`
  extension and the new ASIC/Phase 6A tracked files differ from `2aa7a06`.
  `main`, `origin/main`, and `v1.0.0-mvp` remain at baseline. The temporarily
  push-triggered feasibility workflow is restored to `workflow_dispatch`-only
  and no new hardening run is triggered by the final push.
