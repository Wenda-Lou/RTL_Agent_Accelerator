# SiliconPilot-V — Phase 3A.3 Stage B integrity report

**Local verdict:** **PASS**, pending independent review and hosted CI.
**State:** uncommitted work on `phase3a3-formal-integrity`, based on
`6a83821bb287429dec7d2eae924eebcbc4abefb1`. No commit, push, tag, PR, RTL
change, or Phase 3A.1/3A.2 gate change was made.

Phase 3A.3 answers the payload question left open by the earlier control and
protocol proofs: **for every accepted output, is its data the exact signed
18-bit dot product of the oldest still-outstanding input accepted in the
current reset epoch, as computed by an independent wide-signed reference?**

The approved Strategy C gate passes **19/19 tasks** with **zero validation
errors**: one standalone combinational equivalence proof, nine FIFO ordering
lemma tasks (BMC, induction, cover at depths 1/3/4), and nine transport proof
tasks (BMC, induction, cover at depths 1/3/4). All **42/42 cover goals** are
reached and curated as 42 per-goal VCD copies.

The approved design and Stage A cost investigation are retained in
[PHASE3A_INTEGRITY_PLAN.md](PHASE3A_INTEGRITY_PLAN.md). Curated evidence is
indexed by [reports/phase3a/integrity/README.md](../reports/phase3a/integrity/README.md)
with machine-readable [results.json](../reports/phase3a/integrity/results.json).

## 1. Scope and result

The DUT is the actual frozen `rtl/sync_fifo.sv`, `rtl/int8_multiply_lanes.sv`,
`rtl/dot_product_add_tree.sv`, and `rtl/dot_product_top.sv`, instantiated at
`DATA_WIDTH=18`, `FIFO_DEPTH=1/3/4`. There is no behavioral replacement or
copied datapath.

What is proved is a **safety** property about outputs that occur. There is no
fairness or eventual-readiness assumption, so the proof does not assert that
every accepted input is eventually emitted. For every transaction that is
delivered, the proof establishes FIFO in-order and exactly-once delivery with
the correct independent arithmetic value. Reset clears tracking and the
independent outstanding counter, so a post-reset output is ordered only
against post-reset acceptances.

The run also passes bound-32 BMC, but unbounded safety claims come only from
the successful k-induction tasks. The standalone combinational proof is
exhaustive over all 64-bit inputs. Covers establish reachability only.

## 2. Approved Strategy C and soundness

### 2.1 Independent reference model

The reference decodes the pin-level vector directly rather than instantiating
or copying the RTL datapath:

```
x_i = in_data[8*i +: 8]
w_i = in_data[32 + 8*i +: 8]
```

Each byte is explicitly sign-extended to a **34-bit signed** value before
multiplication and summation. The exact range is `[-65024, 65536]` and is
asserted for all inputs by `C_T06_reference_range`. The extreme constants used
by the covers are proved by `C_T07_reference_extreme_constants`:

```
ref_dot(0x8080808080808080) =  65536
ref_dot(0x7f7f7f7f80808080) = -65024
```

### 2.2 Composition proof obligations

**Obligation A — standalone combinational proof.**
`formal/integrity/comb_integrity_formal.sv` instantiates the actual lane
multipliers and add tree with unconstrained inputs. It proves `C_T01`–`C_T04`
(each lane equals the independent reference lane), `C_T05` (the actual add
tree equals the independent wide sum of the four product inputs), `C_T06`
(range), `C_T07` (extreme constants), and `C_T08` (`ref_dot` equals the sum of
actual lane outputs). `C_T05` is exercised over **unconstrained signed-16
product inputs**, not only products that happen to come from the lane module.
Four arbitrary signed-16 values always sum within `[-131072, 131068]`, which
fits the signed 18-bit result; the standalone proof checks this tree
equivalence directly.

**Obligation B — FIFO ordering lemma.**
`fifo_ordering_formal.sv` uses arbitrary `f_track_sel` to start tracking one
accepted push, records its 18-bit data and number of older entries after the
same-edge pop, and decrements that position on each later pop until the item
leaves. `L01_tracked_head_valid` and `L01_tracked_head_data` require validity
and exact recorded data when the tracked position reaches the head.
`L02_tracked_ahead_lt_count` keeps its position inside the occupied range and
`L03_reset_ends_tracking` clears the epoch. The asserted location invariant
`S_F10_tracked_memory_location` uses an explicit wrapped address:
`memory[(read_ptr + ahead) mod DEPTH] == data`, with correct subtraction for
the non-power-of-two depth 3. The occupancy and pointer control invariants
`S_F01`–`S_F08`, `S_F11`–`S_F23` are re-proved in this harness, not assumed.

The arbitrary tracker selection is universal: the proof covers any chosen
accepted transaction. Older entries decrement its `ahead` one by one and
younger entries cannot pass it. At zero, the data is at the head and a pop
removes it and clears tracking. Together with proved occupancy conservation,
this is the in-order, exactly-once safety argument for delivered entries.

**Obligation C — cutpoint transport.**
`top_transport.sby` flattens the real top and frees exactly:

```
top_integrity_formal/dut.lane_product0
top_integrity_formal/dut.lane_product1
top_integrity_formal/dut.lane_product2
top_integrity_formal/dut.lane_product3
```

The tracker records those four cut values at an accepted input and asserts,
over all free cut values, that downstream registers and FIFO slots carry
their signed wide sum, that the tracked position maps through FIFO/stage2/
stage1 as expected, and at `ahead==0` a valid output carries the wide sum:
`E01_transport_output_payload`, `S_T05_tracked_fifo_recorded_value`,
`S_T06_tracked_stage2_recorded_value`,
`S_T07_tracked_stage1_recorded_lane0..3`, `S_T07_tracked_stage1_valid`, and
`S_T08_tracked_within_total_occupancy`. The harness also re-asserts ghost
conservation/range (`S_T01`–`S_T04`), the FIFO control relation
(`S_TF01`–`S_TF07`), and `C_T05`.

A cutpoint is a safety over-approximation: adding arbitrary lane values cannot
remove a real behaviour. The transport proof holds for every free lane value.
The standalone comb proof fixes actual lane values to the reference at the
same input. Chaining

```
out_data = wide sum(recorded cut lanes)   (transport)
         = wide sum(ref_lane_i(input))    (comb proof)
         = ref_dot(input)                 (definition/comb C_T08)
```

is the end-to-end payload identity. **Transport alone is conditional and is
not reported as the end-to-end theorem.**

The runner enforces on every transport task that the cutpoint listing is
exactly those four ordered names and that the generated
`model/design_smt2.smt2` has **zero `bvmul` occurrences** (nine transport tasks,
all exact/zero). Thus the proof cannot silently bypass the cutpoint and use
the original multipliers. The test suite also rejects wrong/extra/missing
cutpoints and nonzero `bvmul`.

### 2.3 Assumptions, reset, and initialization

The general assumptions are exactly the Phase 3A.2 set:
`A_initial_reset`, `A_source_holds_valid`, and `A_source_holds_data`.
**Diff from the Phase 3A.2 general set: empty.** There is no timing-mode
assumption, no fairness/liveness assumption, and no assumption on
`f_track_sel`. Every strengthening invariant is asserted and proved.

All formal-only state is zero-initialized: four registers in the FIFO harness
and fourteen in the transport harness. Reset clears trackers and the ghost
counter. Synchronous reset is an epoch boundary: a new tracked item after
reset is counted against the cleared outstanding counter, never against
pre-reset entries. Position invariants are guarded by active `rst_n`; the
reset-clearing assertions cover the next sampled state.

The RTLIL audit checks 5/5 FIFO aliases and 17/17 top transport aliases with
widths and drivers, zero initialization of all formal-only state, no
formal-state reachability to any DUT-owned state/wire, and memory geometry
`width=18`, `size=DEPTH`. It uses the reviewed top-instrumentation parser by
import and leaves the old module unchanged.

## 3. Property and cover inventories

| Target | Assertions | Covers | Key IDs |
| --- | ---: | ---: | --- |
| Comb (`comb`) | 8 | 0 | `C_T01`–`C_T08` |
| FIFO ordering lemma | 26 | 3 | `L01`–`L03`, `S_F01`–`S_F08`, `S_F10`–`S_F23`, `CV_F01`–`CV_F03` |
| Top transport | 23 | 11 | `E01_transport_output_payload`, `E02`, `E03`, `S_T01`–`S_T08`, `S_TF01`–`S_TF07`, `CV_T01`–`CV_T11` |

Exact label lists and per-task results are in
`reports/phase3a/integrity/results.json`. FIFO covers are:
`CV_F01_tracking_started`, `CV_F02_tracked_delivery_at_head`,
`CV_F03_tracked_ahead_max`.

Top transport covers (all without timing assumptions) are:
`CV_T01_tracked_delivery_zero_ahead`,
`CV_T02_tracked_at_max_ahead`,
`CV_T03_tracked_delivery_after_max_ahead`,
`CV_T04_tracked_accept_full_fifo_simultaneous_pop`,
`CV_T05_tracked_pushed_at_last_addr`,
`CV_T06_tracked_popped_after_wrap`,
`CV_T07_tracked_two_consecutive_global_stalls`,
`CV_T08_tracked_delivered_after_two_output_stalls`,
`CV_T09_tracked_delivery_65536`,
`CV_T10_tracked_delivery_minus65024`,
`CV_T11_tracking_cancelled_occupied_reset_then_delivery`.

**Extreme-cover clarification.** In `TRANSPORT_ONLY` mode `CV_T09` and
`CV_T10` establish that the extreme input vectors
`0x8080808080808080` and `0x7f7f7f7f80808080` can be tracked and delivered;
the actual dot-product values `65536` and `-65024` are tied to those vectors
by `C_T07_reference_extreme_constants` in `comb_integrity_formal.sv`, together
with `C_T01`–`C_T05` and `C_T08`. They are not proved by cover mode alone.

## 4. Full local task matrix

Final official local run: `2026-12-28T06:48:47+00:00`, branch `phase3a3-formal-integrity`, HEAD `6a83821bb287429dec7d2eae924eebcbc4abefb1`. Total logged task runtime: **789.918 s**; task-loop wall time: **790.631 s**. Local tool versions: Yosys `Yosys 0.72+113 (git sha1 9e486d9dc, Release, GNU /usr/bin/x86_64-w64-mingw32-g++ 15.2.1)`; `SBY v0.72`; `Z3 version 4.15.5 - 64 bit`; Python `3.12.14`. Curated result validation: `{"errors":[],"ok":true}`. The tracked worktree is intentionally dirty because Stage B is uncommitted.

| Task | Kind | Mode | Depth | Result | Runtime (s) | Evidence scope |
| --- | --- | --- | ---: | --- | ---: | --- |
| `comb` | comb | prove | — | PASS | 0.902 | exhaustive combinational; base step 0; induction step 1 |
| `fifo_bmc_d1` | fifo | bmc | 1 | PASS | 4.702 | bound 32; assertion steps 0..31 |
| `fifo_prove_d1` | fifo | prove | 1 | PASS | 1.244 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `fifo_cover_d1` | fifo | cover | 1 | PASS | 0.535 | 3/3 goals reached |
| `transport_bmc_d1` | transport | bmc | 1 | PASS | 95.410 | bound 32; assertion steps 0..31 |
| `transport_prove_d1` | transport | prove | 1 | PASS | 16.586 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `transport_cover_d1` | transport | cover | 1 | PASS | 0.815 | 11/11 goals reached |
| `fifo_bmc_d3` | fifo | bmc | 3 | PASS | 21.075 | bound 32; assertion steps 0..31 |
| `fifo_prove_d3` | fifo | prove | 3 | PASS | 3.474 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `fifo_cover_d3` | fifo | cover | 3 | PASS | 0.546 | 3/3 goals reached |
| `transport_bmc_d3` | transport | bmc | 3 | PASS | 276.602 | bound 32; assertion steps 0..31 |
| `transport_prove_d3` | transport | prove | 3 | PASS | 44.512 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `transport_cover_d3` | transport | cover | 3 | PASS | 0.995 | 11/11 goals reached |
| `fifo_bmc_d4` | fifo | bmc | 4 | PASS | 21.679 | bound 32; assertion steps 0..31 |
| `fifo_prove_d4` | fifo | prove | 4 | PASS | 3.564 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `fifo_cover_d4` | fifo | cover | 4 | PASS | 0.535 | 3/3 goals reached |
| `transport_bmc_d4` | transport | bmc | 4 | PASS | 251.662 | bound 32; assertion steps 0..31 |
| `transport_prove_d4` | transport | prove | 4 | PASS | 43.835 | base steps 0..19; tries [20, 19, 18]; induction step 18 |
| `transport_cover_d4` | transport | cover | 4 | PASS | 1.245 | 11/11 goals reached |

The `cover` rows are reachability tasks, not safety proofs. `PASS` for all 19
includes the standalone combinational proof, every FIFO ordering proof and
every top transport proof. The two induction families at every depth report
basecase through step 19 and successful temporal induction at step 18; the
comb proof has no clocked state and exhausts its single input step.

## 5. Curated cover witnesses

| Target | Depth | Task | Reached | Curated goal VCDs | Unique SHA-256 | Bytes |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| FIFO ordering | 1 | `fifo_cover_d1` | 3/3 | 3 | 1 | 9870 |
| FIFO ordering | 3 | `fifo_cover_d3` | 3/3 | 3 | 2 | 13808 |
| FIFO ordering | 4 | `fifo_cover_d4` | 3/3 | 3 | 2 | 14689 |
| Top transport | 1 | `transport_cover_d1` | 11/11 | 11 | 8 | 193715 |
| Top transport | 3 | `transport_cover_d3` | 11/11 | 11 | 9 | 232393 |
| Top transport | 4 | `transport_cover_d4` | 11/11 | 11 | 10 | 249322 |
| **Total** | | | **42/42** | **42** | **32** | **713797** |

There are **42 curated VCD copies** (FIFO 9 + top transport 33), totaling
**713,797 bytes**. The raw solver reused same trace files for multiple goals;
the curated tree writes one named copy per goal, not a deduplicated set.
`witness_sha256` equals `solver_trace_sha256` for each mapping and each
curated file's size/hash is checked. Across the 42 copies there are 32 distinct
SHA-256 values (FIFO 1/2/2 unique at d1/3/4; top 8/9/10 unique). This makes
the reuse transparent and the count exactly 42 files.

## 6. Fail-closed runner and validator

`scripts/run_phase3a_integrity_formal.py` supports `--baseline-check`,
`--job comb|d1|d3|d4|all`, and `--validate-only`. It runs only the approved
Strategy C tasks; the Strategy M monolithic `.sby` remains a documented
exploratory probe, not a gate.

`formal/integrity/integrity_results.py` independently validates the task
catalog and evidence. For every one of the 19 tasks it checks:

- exact SBY `status` PASS with return code zero and a nonnegative elapsed-time
  field (Sby writes elapsed process seconds there on POSIX and zero on
  Windows); top-level log has a single `DONE (PASS, rc=0)` and no fail/timeout
  marker;
- exact JUnit XML suite/name/package/property metadata, exactly one build
  record, every expected assertion and cover ID exactly once, normalized
  duplicates rejected, allowed per-testcase state children only, and
  consistent aggregate tests/skipped/errors/failures counts;
- BMC/prove: every expected assertion executed/passed, every cover skipped;
  cover: every expected assertion skipped, every expected cover
  executed/passed with a `tracefile`;
- engine-log assertion-step coverage (BMC 0..31, basecase 0..19 or comb 0),
  induction attempt list/success marker/step, cover reached map and status;
- XML cover trace mapping equals the SBY `PASS` summary mapping and the engine
  reached map, and each copied VCD exists, is nonempty, and matches its
  recorded size and SHA-256;
- transport cutpoint content and zero `bvmul`; plus
  `sby_log_sha256`, `sby_xml_sha256`, and runner-log hashes;
- instrumentation audit result and curated SHA-256 manifest coverage.

Negative unit tests in
`tests/test_phase3a3_integrity_validation.py` are collected by
`python -m pytest` (pytest `testpaths` now includes `tests`). They cover
swapped skipped-assertion/executed-cover records with unchanged aggregate
counts, missing cover trace attrs, mismatched VCD hash, missing cover witness
path, wrong/extra/missing cutpoint, nonzero `bvmul`, timeout/unknown/nonzero
SBY status, missing task, non-PASS task status, contradictory aggregate
counts, failed/errored property records, instrumentation DUT-hit failure, and
tampered manifest hashes. **32 new negative validator tests pass**; the full
local `python -m pytest` summary is **195 passed in 2.07 s**.

The curated log/XML copies are sanitized (`hostname` normalized, workspace
root replaced) after the raw evidence has been parsed and validated. Raw
generated work products, including SMT2 models and temporary copies, remain
under ignored `reports/generated/` and are not committed. The primary
regression commands for this delivery are `python -m pytest`,
`python scripts/check_repository.py`, and
`python scripts/run_phase3a_integrity_formal.py --job all` (followed by
`--validate-only`). **YAML check:** the workflow parsed successfully with PyYAML 6.0.5 as eight jobs; the four existing job blocks are unchanged in the diff and the four appended jobs each use `ubuntu-latest`, `timeout-minutes: 30`, checkout `fetch-depth: 0`, pinned OSS CAD Suite `2026-12-23`, baseline check and their named `--job` command.

## 7. Strategy M exploratory cutoff (not a gate)

Stage A tried the monolithic Strategy M first. Under a 60 s per-task
exploratory cutoff on Z3:

| Depth | M BMC Z3 | M prove Z3 | M cover Z3 |
| ---: | --- | --- | --- |
| 1 | TIMEOUT 60.15 s; last assertion step 4 | TIMEOUT 60.12 s | PASS 1.04 s, 11/11 |
| 3 | TIMEOUT 60.11 s; last step 3 | TIMEOUT 60.13 s | PASS 1.32 s, 11/11 |
| 4 | TIMEOUT 60.17 s; last step 3 | TIMEOUT 60.15 s | PASS 1.42 s, 11/11 |

These timeouts are never PASS. Cover mode only finds witnesses; it does not
prove assertions. A depth-1 BMC bound-8 probe with Bitwuzla also did not
finish within 150 s. Strategy M is retained as `top_integrity.sby` for cost
history only and is not included in `--job all` or CI. All blocking claims
come from the Strategy C 19-task matrix above.

## 8. Sensitivity sanity checks (prototype only)

Temporary copies of the RTL in ignored scratch were mutated; the tracked
`rtl/` files were never edited, and their four SHA-256 values were rechecked
unchanged after the probes.

| Injected fault in scratch copy | New property that failed | CEX step | VCD in review ZIP |
| --- | --- | ---: | --- |
| FIFO head read from `read_ptr+1` | `L01_tracked_head_data` | 3 | `sensitivity/fifo_head_read_next.vcd` |
| zero-extend the weight operands | `C_T01`–`C_T04`, `C_T08` | 0 (combinational) | `sensitivity/w_zero_extend.vcd` |
| swap weight bytes of lanes 0 and 1 | `C_T01`, `C_T02`, `C_T08` | 0 (combinational) | `sensitivity/swap_w_lane_0_1.vcd` |
| stage-1 product registers update during global stall | `S_T07_tracked_stage1_recorded_lane1` | 9 | `sensitivity/stage1_product_stall_update.vcd` |

All four produced counterexamples. This is a sanity check of the new
properties, **not a mutation score**, coverage claim, or Phase 3B benchmark.
The lane faults are intentionally cut away in transport, so they fail the
standalone comb proof; the FIFO and stall faults fail ordering/location
assertions. No counterexample was found on the actual frozen RTL.

## 9. Evidence, archive, and limits

- Curated evidence: `reports/phase3a/integrity/` (tasks' sanitized logs/XML/
  engine logs, results, instrumentation audit, README, per-goal witnesses,
  and `SHA256SUMS.txt` covering every curated file except itself).
- Raw generated work: ignored `reports/generated/phase3a/integrity/`.
- Review archive: `SiliconPilot-V_Phase3A3_Review.zip` at repo root;
  `SHA256SUMS.txt` inside covers every ZIP file except itself. Stage A
  sensitivity VCDs are under a clearly labeled `sensitivity/` folder with no
  mutant RTL copies. The final ZIP contains **224 files**: 218 reviewed delta
  files (including the complete 195-file curated evidence tree), four
  sensitivity VCDs, `REVIEW_MANIFEST.md`, and `SHA256SUMS.txt`. The archive-root
  checksum list has **223 entries**, covering every member except itself.
  The final ZIP byte size and SHA-256 are reported in the review handoff and
  recorded in `reports/generated/phase3a3_review_verification.json` (outside
  the archive, avoiding unsolvable self-hashing).

Limits: the result is local, not hosted-CI executed yet; only FIFO depths
1/3/4 at data width 18 and the synchronous single-clock design are covered;
there is no fairness/liveness guarantee, asynchronous-reset claim, arbitrary
parameter proof, mutation benchmark, AI repair, holdout, or synthesis/PPA
work. The four new CI jobs are prepared at 30-minute backstops and per-task
caps but have not run hosted; no hosted result is claimed here. Existing
Phase 3A.1/3A.2 jobs and harnesses remain untouched.

**Stopping for independent review.** No commit, push, tag, or PR was created.
