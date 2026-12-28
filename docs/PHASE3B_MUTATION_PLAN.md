# Phase 3B Stage A — Mutation Benchmark Design and Detection Matrix (Draft)

**Status:** local Stage A exploratory work on `phase3b-mutation-benchmark`; **no commit, push, PR, CI workflow change, or Phase 3B Stage B runner is authorized yet**. This is a draft for independent review, not a final mutation score.

**Frozen start point:** `2dc1f950c42d9aad678e45a9f6e58f10607776d3` (also `main`, `origin/main` before branching).

**Milestone tag:** annotated `v0.3.0-formal` object `3868f763737e7fcfa24528d8fdc203a3b5fc10a6`, peeled commit `2dc1f950c42d9aad678e45a9f6e58f10607776d3`, identical locally and on `origin`; tagger `Wenda Lou <164382069+Wenda-Lou@users.noreply.github.com>`. The two earlier annotated tags were unchanged.

## 1. Scope, safety, and measurement unit

A mutant is one small, localized, plausible RTL edit that a designer could accidentally write. All edits target `rtl/` in an **ignored per-mutant scratch copy** under `reports/generated/phase3b_stagea/<id>/`. The repository `rtl/`, `formal/`, `reference/`, `verification/`, prior reports/evidence, specifications, and architecture documents were never edited. The four frozen RTL SHA-256 values were checked before and after the probes and were unchanged. No claims here are acceptance results for RTL; the frozen baseline is already accepted at `v0.3.0-formal`.

Supporting artifacts: [machine-readable catalog](../benchmarks/mutants/catalog.json), ten [unified patches](../benchmarks/mutants/patches/), [measured results](../benchmarks/mutants/stagea_results.json), and the [prototype runner](../scripts/run_phase3b_mutations.py). The catalog contains the exact single-occurrence replacement anchors, categories, expected violations, and formal task per mutant. Each patch has one hunk in one RTL file. The prototype copies `rtl/` and `formal/` into scratch, applies the replacement there, and writes raw compile, simulation, formal, and CEX artifacts only under ignored `reports/generated/phase3b_stagea/`.

## 2. Eligibility classification and rules

- **`eligible`** — the mutant compiles/elaborates cleanly and is semantically distinct from golden RTL. Evidence of distinctness here is at least one accepted simulation functional failure or a formal `FAIL_WITH_CEX`.
- **`invalid`** — lint/compile/elaboration fails. It is excluded from every kill-rate denominator; a tool parse error is not a kill.
- **`equivalent`** — excluded from every denominator. Stage A does not attempt a formal equivalence proof. Conservatively, an elaborated mutant with no observed distinguishing failure is labelled `equivalent` for scoring purposes, even though this is an unconfirmed, deliberately conservative label. No equivalent control is included in this ten-mutant cut.

**Compile/elaboration gate:** Yosys `read_slang --top dot_product_top -G FIFO_DEPTH=<d>` followed by `prep -top dot_product_top` for **d=1,3,4** in each mutated scratch tree. The result was **30/30 compile runs PASS** (10 mutants x 3 depths); no mutant was invalid. The first accepted distinguishing failure establishes semantic distinctness (all ten qualified).

## 3. Mutant catalog

| ID | Name / patch | Target module | Category | Bug in plain English | Expected violating rule |
| --- | --- | --- | --- | --- | --- |
| M01 | [weight_zero_extension](../benchmarks/mutants/patches/M01.patch) | `rtl/int8_multiply_lanes.sv` | arithmetic/sign-extension | Zero-extend signed weight operands instead of sign-extending them in the shared lane multiplier. | Independent lane products and numeric output must match ref_lane/ref_dot (C_T01..C_T04, C_T08; scoreboard). |
| M02 | [weight_lanes_0_1_swapped](../benchmarks/mutants/patches/M02.patch) | `rtl/int8_multiply_lanes.sv` | arithmetic/lane-permutation | Swap the decoded weight bytes of lanes 0 and 1. | Lane products equal ref_lane_i (C_T01,C_T02,C_T08; numeric scoreboard). |
| M03 | [lane0_adder_input_zero_extended](../benchmarks/mutants/patches/M03.patch) | `rtl/dot_product_add_tree.sv` | arithmetic/add-tree-width | Zero-extend lane-0 product into the 17-bit pair adder instead of sign-extending it. | Adder tree equals independent wide signed sum for all signed-16 inputs (C_T05; numeric outputs). |
| M04 | [stage1_products_update_during_stall](../benchmarks/mutants/patches/M04.patch) | `rtl/dot_product_top.sv` | pipeline/flow-control | Update the four stage-1 product registers on every active edge, even when the global advance is low; valid bits keep the advance guard. | Stage-1 captured lanes remain stable while tracked under stall (S_T07 recorded lane; numeric scoreboard). |
| M05 | [advance_ignores_fifo_backpressure](../benchmarks/mutants/patches/M05.patch) | `rtl/dot_product_top.sv` | pipeline/flow-control | Hold advance permanently asserted so stage-2 state advances even when stage2_valid is high and the FIFO is not ready. | Top-level safety/accounting/location assertions (top_transport BMC; numeric output mismatch). |
| M06 | [fifo_head_reads_next_entry](../benchmarks/mutants/patches/M06.patch) | `rtl/sync_fifo.sv` | fifo/pointer-addressing | Read the FIFO output from the next address (wrapped) instead of read_ptr. | FIFO tracked-head data (L01_tracked_head_data; numeric scoreboard). |
| M07 | [read_pointer_wrap_off_by_one](../benchmarks/mutants/patches/M07.patch) | `rtl/sync_fifo.sv` | fifo/non-power-of-two-wrap | Use DEPTH-2 as the read-pointer wrap address instead of LAST_ADDR (an off-by-one wrap; evaluated at DEPTH=3). | FIFO ordering/location properties at DEPTH=3 (L/S_F; numeric scoreboard). |
| M08 | [full_simultaneous_push_pop_blocked](../benchmarks/mutants/patches/M08.patch) | `rtl/sync_fifo.sv` | fifo/throughput-handshake | Drop the pop term from in_ready so a full FIFO refuses a replacement write even when a simultaneous pop frees a slot. | Ready equation S02_ready_equation in Phase3A1; directed performance/T05 in Phase3A2; scoreboard if stalls mishandled. |
| M09 | [in_ready_mask_removed_during_reset](../benchmarks/mutants/patches/M09.patch) | `rtl/dot_product_top.sv` | reset/handshake-contract | Remove the combinational rst_n mask from in_ready. | T01_reset_masks_interface in Phase3A2 (in_ready must be low while reset is active). |
| M10 | [stage2_valid_not_cleared_on_reset](../benchmarks/mutants/patches/M10.patch) | `rtl/dot_product_top.sv` | reset/state-clearing | Do not clear stage2_valid in the synchronous reset branch. | T01_post_reset_clears_pipeline_valids in Phase3A2; scoreboard/reset test. |

M01/M02/M03 are arithmetic sign-extension, lane-permutation, and sum-width faults. M04/M05 corrupt the pipeline only under flow-control pressure. M06/M07 are FIFO read-address/wrap faults; M07 is evaluated at non-power-of-two `DEPTH=3`. M08 drops a throughput/handshake term when full and popping. M09/M10 are reset-mask and reset-state-clearing faults. These are not random mutations and are not a population sample.

## 4. Measurement protocol

### 4.1 Simulation — fast representative functional suite

Existing Phase 2 cocotb tests were run against scratch-mutated RTL at depth 4, in this fixed order:

1. `directed-arithmetic`; 2. `directed-streaming`; 3. `directed-reset`; 4. `short-reset-pulse`; 5. `performance`; 6. `random-regression` with `seed=4242`, `accepted_target=64`.

The suite stops at the first failing scenario; reported simulation wall time is time to that first failure and includes build/startup for this single run. Golden baseline: **PASS all six scenarios in 1.925 s** (per scenario: 0.381, 0.311, 0.305, 0.290, 0.298, 0.339 s). This is a representative fast gate, **not** the full Phase 2 acceptance regression; a PASS here is not proof of functional correctness.

Simulation kill credit requires a harness-confirmed functional failure in `arithmetic_mismatch`, `protocol_violation`, `transaction_conservation_failure`, or `coverage_failure`. A timeout, simulator/toolchain error, or `testbench_infrastructure_error` is reported separately and earns no kill credit in this draft. For M10 the failing harness category is `testbench_infrastructure_error`: the missing reset assignment leaves `stage2_valid` as X, and the harness cannot sample a known internal signal. That is a real DUT defect visible as unresolved state and is corroborated by formal, but its simulation result is **not** included in the simulation kill numerator.

### 4.2 Formal — one targeted bounded/exhaustive check per mutant

Each scratch copy keeps the frozen harnesses and runs SymbiYosys/Z3 (OSS CAD Suite 2026-12-23) against only the mutated RTL. Results are `PASS` (no assertion failed in the chosen bounded/unbounded task), `FAIL_WITH_CEX` (failed assertion(s) and a saved trace VCD), `TIMEOUT`, or `ERROR`. Only `FAIL_WITH_CEX` earns formal kill credit; `PASS` is a survivor of that targeted check, not a proof of equivalence. The task/timeouts are fixed in the catalog. Comb checks exhaust the single input step; the other checks are bounded: `top_transport bmc_d4`/`bmc_d3` (bound 32), `fifo_ordering bmc_d4`/`bmc_d3` (bound 32), Phase 3A.1 `fifo bmc_d4` (bound 32), and Phase 3A.2 `top bmc_d1` (bound 32).

## 5. Detection matrix (measured)

| ID | Category | Eligibility | Simulation result / first scenario / wall | Formal task and result | Failed assertion ID(s), CEX step, wall | CEX VCD |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | arithmetic/sign-extension | eligible | FAIL / `directed-arithmetic` / 0.389 s (arithmetic_mismatch; kill credit) | FAIL_WITH_CEX / `integrity/comb_integrity.sby` `default (comb)` / 0.715 s | C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T03_lane_product2_matches_ref; C_T04_lane_product3_matches_ref; C_T08_reference_dot_matches_lane_sum; step 0 (combinational) | [`trace.vcd`](../reports/generated/phase3b_stagea/M01/work/engine_0/trace.vcd) |
| M02 | arithmetic/lane-permutation | eligible | FAIL / `directed-arithmetic` / 0.342 s (arithmetic_mismatch; kill credit) | FAIL_WITH_CEX / `integrity/comb_integrity.sby` `default (comb)` / 0.681 s | C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T08_reference_dot_matches_lane_sum; step 0 (combinational) | [`trace.vcd`](../reports/generated/phase3b_stagea/M02/work/engine_0/trace.vcd) |
| M03 | arithmetic/add-tree-width | eligible | FAIL / `directed-arithmetic` / 0.406 s (arithmetic_mismatch; kill credit) | FAIL_WITH_CEX / `integrity/comb_integrity.sby` `default (comb)` / 0.673 s | C_T05_sum_comb_matches_reference_sum; step 0 (combinational) | [`trace.vcd`](../reports/generated/phase3b_stagea/M03/work/engine_0/trace.vcd) |
| M04 | pipeline/flow-control | eligible | FAIL / `directed-streaming` / 0.717 s (protocol_violation; kill credit) | FAIL_WITH_CEX / `integrity/top_transport.sby` `bmc_d4` / 6.929 s | S_T07_tracked_stage1_recorded_lane1; step 9 | [`trace.vcd`](../reports/generated/phase3b_stagea/M04/work/engine_0/trace.vcd) |
| M05 | pipeline/flow-control | eligible | FAIL / `directed-streaming` / 0.673 s (protocol_violation; kill credit) | FAIL_WITH_CEX / `integrity/top_transport.sby` `bmc_d4` / 4.406 s | S_T04_ghost_next_in_range; step 8 | [`trace.vcd`](../reports/generated/phase3b_stagea/M05/work/engine_0/trace.vcd) |
| M06 | fifo/pointer-addressing | eligible | FAIL / `directed-arithmetic` / 0.380 s (protocol_violation; kill credit) | FAIL_WITH_CEX / `integrity/fifo_ordering.sby` `bmc_d4` / 0.557 s | L01_tracked_head_data; step 3 | [`trace.vcd`](../reports/generated/phase3b_stagea/M06/work/engine_0/trace.vcd) |
| M07 | fifo/non-power-of-two-wrap | eligible | FAIL / `directed-arithmetic` / 0.336 s (arithmetic_mismatch; kill credit) | FAIL_WITH_CEX / `integrity/fifo_ordering.sby` `bmc_d3` / 0.664 s | S_F06_pointer_count_relation; S_F07_partial_pointers_differ; S_F21_read_ptr_advances; step 5 | [`trace.vcd`](../reports/generated/phase3b_stagea/M07/work/engine_0/trace.vcd) |
| M08 | fifo/throughput-handshake | eligible | FAIL / `directed-streaming` / 0.650 s (protocol_violation; kill credit) | FAIL_WITH_CEX / `fifo/fifo.sby` `bmc_d4` / 0.691 s | S02_ready_equation; step 6 | [`trace.vcd`](../reports/generated/phase3b_stagea/M08/work/engine_0/trace.vcd) |
| M09 | reset/handshake-contract | eligible | FAIL / `directed-arithmetic` / 0.324 s (protocol_violation; kill credit) | FAIL_WITH_CEX / `top/top.sby` `bmc_d1` / 0.649 s | T01_reset_masks_interface; step 1 | [`trace.vcd`](../reports/generated/phase3b_stagea/M09/work/engine_0/trace.vcd) |
| M10 | reset/state-clearing | eligible | FAIL / `directed-arithmetic` / 0.324 s (testbench_infrastructure_error; no kill credit) | FAIL_WITH_CEX / `top/top.sby` `bmc_d1` / 0.656 s | T01_post_reset_clears_pipeline_valids; T06_ghost_conservation; step 2 | [`trace.vcd`](../reports/generated/phase3b_stagea/M10/work/engine_0/trace.vcd) |

### 5.1 First simulation mismatch/failure summary

| ID | Scenario | Error category | Observed harness message |
| --- | --- | --- | --- |
| M01 | `directed-arithmetic` | `arithmetic_mismatch` | output mismatch for transaction 3: expected 70, got -2490 |
| M02 | `directed-arithmetic` | `arithmetic_mismatch` | output mismatch for transaction 2: expected 70, got 69 |
| M03 | `directed-arithmetic` | `arithmetic_mismatch` | output mismatch for transaction 4: expected 18, got -65518 |
| M04 | `directed-streaming` | `protocol_violation` | compute-stage product0_q changed while the global pipeline was stalled |
| M05 | `directed-streaming` | `protocol_violation` | post-edge in_ready did not match the advance equation |
| M06 | `directed-arithmetic` | `protocol_violation` | out_data is unresolved while out_valid is asserted |
| M07 | `directed-arithmetic` | `arithmetic_mismatch` | output mismatch for transaction 4: expected 18, got 0 |
| M08 | `directed-streaming` | `protocol_violation` | fifo_in_ready did not match occupancy/pop rule |
| M09 | `directed-arithmetic` | `protocol_violation` | in_ready must be masked low while rst_n is asserted |
| M10 | `directed-arithmetic` | `testbench_infrastructure_error` | could not sample stage2_valid as a resolved 0/1 value: contains X/Z bits: Logic('X') |

Every formal run returned Sby code 2 with a saved trace and at least one named failed assertion: **10/10 `FAIL_WITH_CEX`**, zero `TIMEOUT`, zero `ERROR` and zero `PASS` survivors. M10 additionally violated `T06_ghost_conservation`. The complete raw logs and VCDs are in ignored scratch; paths in the table are the saved VCD paths relative to the repository root.

## 6. Kill-rate definitions and observed values

Let **E** be the set of mutants whose final eligibility is `eligible` after compile/elaboration and semantic-distinctness checks. Invalid mutants and equivalent controls are excluded from every numerator and denominator. Here `|E| = 10`.

- **Simulation kill rate** = `|{m in E : simulation(m) == FAIL and accepted functional kill category}| / |E|`.
- **Formal kill rate** = `|{m in E : formal(m) == FAIL_WITH_CEX}| / |E|`.
- **Combined kill rate** = `|{m in E : sim_killed(m) OR formal_killed(m)}| / |E|`. A timeout/unknown/error is never treated as a kill.

| Protocol | Numerator / denominator | Kill rate | Non-kills |
| --- | ---: | ---: | --- |
| Simulation fast representative suite | 9 / 10 | 90.0% | 1 raw FAIL with `testbench_infrastructure_error` (M10), no PASS, no timeout/tool error |
| Targeted formal checks | 10 / 10 | 100.0% | 0 |
| Combined union | 10 / 10 | 100.0% | 0 |

**Raw simulation outcomes:** 10 FAIL. **Credited simulation kills:** 9 (M01-M09). M10 is a raw simulator FAIL/harness error and is excluded from the numerator under the rule above. **Formal outcomes:** 10 FAIL_WITH_CEX. **Combined:** all 10 are detected by formal and 9 by both credited protocols; M10 is formal-only in the credited matrix. No mutant was missed by both. No mutant is classified `invalid` or `equivalent`.

## 7. Analysis and limitations

- **Caught faster:** In this single sequential run, the simulation representative check had the smaller wall time for every mutant: simulation 0.324–0.717 s versus formal 0.557–6.929 s. Sum of per-mutant walls was 4.541 s for simulation and 16.621 s for formal. These are exploratory local timings including process/build startup and OS caching; they are not a repeated timing study or a CI performance guarantee.
- **Formal-only under the stated credit rule:** M10, because its simulation failure is labelled `testbench_infrastructure_error` and receives no kill credit; formal yields `T01_post_reset_clears_pipeline_valids` (and `T06_ghost_conservation`) at step 2. This is conservative bookkeeping for a genuine unresolved-state defect, not a claim that simulation cannot reveal it.
- **Simulation-only:** none. Every simulation-credited kill also has a formal CEX. **Formal-only:** M10 under the conservative simulation-credit rule. **Survivors, formal timeouts, and formal errors:** none in the chosen checks. This does not establish that the methods find all bugs; it shows only these ten shallow targeted defects are detected.
- **Diagnostic value:** simulation failures are immediate mismatch/invariant messages at the directed scenario level (for example M01 expected 70, got -2490; M03 expected 18, got -65518). Formal supplies exact failed assertion ID, step and trace (M01 at combinational step 0 with five `C_T` failures; M04 at step 9; M05 at step 8; M06 at step 3; M07 at step 5; M08 at step 6; M09 at step 1; M10 at step 2). Several formal kills are strengthening/reference-equation assertions (`S_*`, `T0*`) proven for golden RTL rather than a standalone end-to-end numerical output assertion; they are valid property failures, but the plan records their IDs so reviewers can judge diagnostic strength.
- **Limits of this Stage A:** ten hand-authored, deliberately simple single-edit faults; one fast simulation configuration at depth 4 with one seed and early stop; one targeted formal task per mutant; no equivalent control, no invalid candidate, no randomly generated or deep subtle faults; no repeated randomized regression, no mutation-score confidence interval. The 100% combined rate is an exploratory sanity result, **not** a benchmark-quality kill-rate claim. In particular, the high detectability is expected because each mutant was chosen to map to a known property and the complete compile/formal/simulation matrix was run.

## 8. Proposed Phase 3B Stage B scope (not implemented yet)

1. **Curated benchmark:** keep the catalog as the source of truth with patch SHA-256, base commit, category, expected property family, intended depth/task, and per-task timeout. Validate each patch applies once in a fresh scratch copy; refuse to run if original RTL hashes change before or after. Materialize only under ignored `reports/generated/phase3b/` (next-stage namespace).
2. **Fail-closed runner/validator:** implement a reviewed `scripts/run_phase3b_mutations.py` replacement with structured result schema, deterministic ordering, process-tree timeouts, and raw log/VCD preservation. Validator must reject a kill claim without a real failing assertion/test, count `TIMEOUT`/`ERROR`/`UNKNOWN` separately, enforce `eligible/equivalent/invalid` denominator rules, reject malformed/missing/stale artifacts, verify original hashes and patch anchors, and reject accidental original-tree edits.
3. **Protocol policy:** freeze the fast representative simulation scenario list and seeds, or authorize a full regression with a budget. Formal may use per-task caps (the Stage A checks are bounded); a timeout is a non-kill and must remain visible. Add an equivalent-control mutant only if it is explicitly labelled and excluded from denominators. Expand toward subtler/corner-case faults before treating a kill rate as maturity evidence.
4. **Evidence/archive:** curate a reviewed result summary, manifest, and selected CEX VCDs under a new Phase 3B reports directory only after Stage B review; never overwrite prior Phase 3 evidence. Keep scratch raw runs ignored. Add negative tests for validator classification, evidence hashes, wrong task/CEX mapping, timeout, malformed status, privacy/path checks, and denominator handling.
5. **CI strategy:** keep mutation runs out of the normal required push CI for now. The Stage A baseline + credited probes took only about 23.1 s of summed local wall time, but this is a small fast suite and is not a performance or cross-host budget for the curated benchmark. Propose a separate opt-in `workflow_dispatch` workflow (optionally a separately approved schedule) with a pinned tool snapshot and timeout; it reports a matrix but should not become a required merge gate until stability/cost is demonstrated and reviewed. No CI workflow was changed in Stage A.

## 9. Reproduce and inspect

```powershell
python scripts/run_phase3b_mutations.py --baseline-sim
python scripts/run_phase3b_mutations.py
```

Read [stagea_results.json](../benchmarks/mutants/stagea_results.json) for per-mutant compile logs, scenario records, exact failed assertions, CEX step/path, wall times, eligibility and aggregate rates. It is a Stage A measurement snapshot only; the prototype is intentionally simple and is **not** a reviewed Stage B validator. No file was committed; the working branch remains `phase3b-mutation-benchmark` at `2dc1f950c42d9aad678e45a9f6e58f10607776d3`.

