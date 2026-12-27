# Phase 3A.2 report — top-level pipeline and streaming protocol formal verification

**Date:** 2026-12-26

**Local verdict after FV-04–FV-06 corrections: PASS** — pending independent re-review.

**Review revision (v2):** Independent review returned CONDITIONAL PASS. The
three findings FV-04 (missing VCD evidence), FV-05 (cover semantics) and FV-06
(per-property XML status validation) are corrected and revalidated; see
[PHASE3A_TOP_REVIEW.md](PHASE3A_TOP_REVIEW.md). The v1 archive is preserved but
superseded; the corrected archive is `SiliconPilot-V_Phase3A2_Review_v2.zip`.

**Local boundary:** all Phase 3A.2 changes are uncommitted on the local
`phase3a2-top-formal` branch at HEAD
`ce91d8b3015f73ae316fb41414eaef2aca414daa`. No commit, push, merge, tag,
Phase 3A.3, mutation, AI-agent, synthesis, STA, or PPA work was performed.
Production RTL and both existing annotated tags are unchanged.

## 1. Scope and result summary

Phase 3A.2 verifies the actual `rtl/dot_product_top.sv` and its instantiated
`int8_multiply_lanes`, `dot_product_add_tree` and `sync_fifo` at
`FIFO_DEPTH=1`, 3 and 4. The interface remains the real 64-bit input and
signed 18-bit output. No abstract behavioral replacement is used.

| Gate | Actual result |
| --- | --- |
| Frozen baseline / immutable tags | PASS — `ce91d8b…` HEAD/main baseline, both annotated tag objects unchanged, four RTL SHA-256 values match Phase 1 |
| Instrumentation audit | PASS — 23 hierarchical observation aliases at each depth, widths and named drivers checked; eleven formal-only registers zero-initialized including the new `f_later_reset_stage`; zero DUT state hits |
| General BMC (3 tasks) | PASS — bound 32, complete assertion steps 0..31 at depths 1/3/4 |
| General unbounded proofs (3 tasks) | PASS — T01–T09 + TS01–TS12 proved by k-induction; basecase depth 20 through step 19; induction success step 16 after tries 20→16 |
| Conditional timing proofs (3 tasks) | PASS — T01–T10 + TS01–TS12 in timing mode; same basecase/induction configuration |
| General covers (26 goals × 3 depths) | PASS — 78/78 reached; 18 required + 8 audit goals per depth; 58 unique VCD witnesses |
| Timing covers (2 goals × 3 depths) | PASS — 6/6 reached; 2 per depth; 6 unique VCD witnesses |
| Total cover goals | PASS — 84/84 reached with 64 unique VCDs, 1,271,698 bytes |
| Fail-closed summary validation | PASS — 0 errors; expected 59 general / 64 timing assertions and 26 general / 2 timing cover objects per task |
| Full corrected Phase 3A.2 formal scope | PASS — all 15 tasks PASS; 959.629 s measured task-loop wall time (959.160 s sum of logged task times) |

The complete top-level run is in
[reports/phase3a/top/results.json](../reports/phase3a/top/results.json);
human-readable property and assumption inventories are in
[reports/phase3a/top/PROPERTY_INVENTORY.md](../reports/phase3a/top/PROPERTY_INVENTORY.md).

## 2. Approved baseline and immutable references

- **Authorized baseline / current `main` / `origin/main` / local HEAD:**
  `ce91d8b3015f73ae316fb41414eaef2aca414daa`.
- **Local work branch:** `phase3a2-top-formal`.
- **Phase 2 tag:** `v0.2.0-functional-dv`; annotated tag object
  `4a4ce95c29c7189c10a89664d78be3bc877f98fd`; peeled target
  `ec04fafbc98006e872ac620d6e71b259bbe251b6`.
- **Phase 1 tag:** `v0.1.0-rtl-baseline`; annotated tag object
  `86de572482104ba4edc400ace473f568332ae4a3`; peeled target
  `6f0c747687567446040885524c32b017dd200eb4`.
- **Feature branch preserved:** `phase3a-fifo-formal` and
  `origin/phase3a-fifo-formal` remain at the same Phase 3A.1 commit.
- **Hosted CI of record for the baseline:** new main-branch GitHub Actions
  Run #11 (`51904213603`) passed repository/Python, EDA/Phase 1/Phase 2, and
  FIFO formal jobs. Phase 3A.1 feature Run #10 (`51877273086`) also passed.
  Those are baseline evidence, not Phase 3A.2 hosted results; Phase 3A.2 has
  not been committed, pushed, or run on hosted CI.

Before implementation, tracked working-tree and index changes were confirmed
absent and the branch was created from the approved baseline. The final local
tree deliberately contains uncommitted Phase 3A.2 source, documentation and
evidence additions as required for independent review; the tracked baseline
files that changed are documentation, test automation, workflow and Makefile,
not production RTL.

All four frozen RTL SHA-256 values match Phase 1:

| Frozen RTL file | SHA-256 |
| --- | --- |
| `rtl/sync_fifo.sv` | `7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` |
| `rtl/int8_multiply_lanes.sv` | `d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620` |
| `rtl/dot_product_add_tree.sv` | `14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72` |
| `rtl/dot_product_top.sv` | `d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c` |

`git diff --exit-code v0.1.0-rtl-baseline -- rtl` and the corresponding
Phase 2-tag comparison are empty.

## 3. Tools and configuration

Local host, pinned `.tools` environment:

- Yosys `0.72+113` (git `9e486d9dc`, Release, GNU Windows x64 build)
- SymbiYosys `SBY v0.72`
- Yosys-SMTBMC bundled with SBY v0.72 / OSS CAD Suite snapshot 2026-12-23
  (bundled Python script SHA-256
  `c6936cc0ffcfabc9eeef4a7158844e5908d72805f2d988fb5501898f55462692`)
- Z3 `4.15.5 - 64 bit`
- Python 3.12.14 (host `.venv`)

All tasks use `smtbmc z3`. The 15 tasks are:

- general `bmc_d1`, `bmc_d3`, `bmc_d4` (bound 32, complete steps 0..31);
- general `prove_d1`, `prove_d3`, `prove_d4` (basecase depth 20 through
  step 19; k-induction);
- general `cover_d1`, `cover_d3`, `cover_d4` (depth 40);
- conditional `timing_prove_d1`, `timing_prove_d3`, `timing_prove_d4`; and
- conditional `timing_cover_d1`, `timing_cover_d3`, `timing_cover_d4`.

The full command and timeout configuration is in
`formal/top/top.sby`; its SHA-256 and the harness SHA-256 are recorded in
`results.json` under `baseline`.

## 4. Formal environment and assumptions

### 4.1 General safety environment

Only three assumptions are active in general tasks:

| Assumption | Condition | Rationale and consequence |
| --- | --- | --- |
| `A_initial_reset` | `rst_n=0` on the first sampled edge | Defines a synchronous start. Reset timing and duration after that are arbitrary, including repeated/long reset. |
| `A_source_holds_valid` | previous active blocked valid offer stays valid on the next active edge | Standard ready/valid source obligation. A current reset cancels it. |
| `A_source_holds_data` | the same stalled input's data is stable until accepted or reset | Prevents changing an offered payload while stalled. |

All other inputs are unconstrained: subsequent reset timing/duration, 64-bit
input data, input bubbles, downstream `out_ready` including indefinite
stalls, and simultaneous input/output handshakes. There is no eventual
readiness, occupancy, pipeline-progress, fairness, or DUT-correctness
assumption. Every `$past` use is conditional on the zero-initialized
`f_past_valid` guard.

### 4.2 Separate conditional timing tasks

Only `timing_*` tasks (`TIMING_MODE=1`) add:

- `A_timing_reset_free` — reset stays inactive after the initial reset edge;
- `A_timing_continuous_input` — `in_valid` stays high on active edges;
- `A_timing_continuous_output_ready` — `out_ready` stays high on active edges.

These assumptions are not compiled into general T01–T09 tasks. They define
the conditional no-stall, reset-free semantics for T10; the timing cover
tasks show the constrained scenario reaches a first output handshake and a
sustained stream.

## 5. Property matrix and strengthening

The harness has 47 general required assertion labels (T01–T09) plus 12 proved
strengthening labels TS01–TS12, for 59 general assertion objects per task.
The timing tasks add five T10 assertion labels (64 assertion objects). Exact
labels and descriptions are in `PROPERTY_INVENTORY.md`.

| ID | Required property | Target |
| --- | --- | --- |
| **T01** | Reset correctness | Current-cycle `in_ready`/`out_valid` masking is separated from post-sampled-reset clearing of both valid bits and FIFO occupancy. |
| **T02** | Output stability | A stalled valid output keeps valid and data at the next sampled cycle unless reset intervenes. |
| **T03** | Pipeline stall stability | When advance was disabled on an active edge, both valids, all four product registers and `sum_q` hold. |
| **T04** | Pipeline advancement | Enabled edge reflects input handshake, stage-1→stage-2 movement, valid bubble propagation, lane-product register capture and `sum_q` capture of actual `sum_comb`. |
| **T05** | Backpressure correctness | Independent FIFO-ready/advance/input-ready reference equations; full+FIFO replacement; full with empty stage 2; immediate unblock recovery. |
| **T06** | Transaction conservation | Independent external-handshake ghost counter; widened update; reset; conservation with occupancy + stage1/stage2 valids; explicit under/overflow checks. |
| **T07** | Capacity bound | `0 <= ghost <= FIFO_DEPTH+2` (3/5/6), and no output handshake without outstanding work. |
| **T08** | FIFO integration | Actual stage-2/FIFO wiring, push/pop eligibility, all occupancy transition cases, full replacement and stage-2 retention while blocked. |
| **T09** | Reset recovery | Reset clears outstanding count; no output valid before three active post-reset edges; output valid requires outstanding work. |
| **T10** | Conditional latency/throughput | Under timing-only assumptions: first acceptance at release, no valid before age 3, first sampled valid after the two-cycle rise, handshake latency three, sustained II one. |

The ghost counter is formal-only 4-bit state, updated only by external
`in_valid && in_ready` and `out_valid && out_ready`; it never reads DUT
occupancy or internal valids. Its next expression is 5-bit widened and
compared with capacity so no 4-bit modular wraparound can hide an underflow
or overflow. The concrete conservation proof is `ghost == FIFO count +
stage1_valid + stage2_valid`.

`TS01`–`TS12` are asserted and proved, not assumptions. They cover:
`out_valid` reference, FIFO occupancy bound, pointer/count relation, distinct
partial pointers, equal empty/full pointers, head-data equality, write/read
pointer advance/hold cases, and legal pointer ranges. The top-level proof
re-establishes these over the instantiated actual FIFO; no Phase 3A.1 result
is imported as an assumption. The pointer-bound invariants are necessary for
induction at depth 1 because its only legal pointer is zero; the spurious
inductive-state diagnostic is retained separately and is not a DUT
counterexample.

### 5.1 Sampled-edge timing contract

At an active sampled acceptance edge `t0` from the empty state, stage 1
captures the transaction; after `t1` stage 2 holds it; after `t2` the FIFO
push makes `out_valid` rise. The first sampled edge at which `out_valid` is
seen high is `t3`, and with `out_ready=1` that is also the output handshake
edge. Thus handshake latency from `t0` is three cycles and the first valid
presentation rises two cycle intervals after `t0`. T10 states these
edge-indexed facts; `T10_output_handshake_latency_three_cycles` checks the
handshake and `$past(in_fire,3)` in the conditional timing scenario.

## 6. Instrumentation and evidence validation

`read_slang --formal` elaborates the actual RTL. For every depth,
`formal/top/top_instrumentation.py` checks all **23** hierarchical observation
aliases in raw RTLIL:

- exact named buffer connection from intended DUT signal to `obs_*` alias;
- expected/source/alias/buffer widths all agree;
- real source driver exists and only the intended alias drives the alias;
- no unexpected `obs_*` alias; and
- all eleven formal-only state registers (ghost, sampled-history guard,
  cover/recovery auxiliary histories including the new `f_later_reset_stage`) have a zero initialization attribute.

It also computes the forward signal graph from those formal-only Q nets and
confirms it reaches no DUT-named wire and no D-input of the ten DUT-owned
state flops (80 reachable internal formal wires, zero DUT state hits) at all
three depths. Raw instrumentation RTLIL is preserved under
`reports/generated/phase3a/top/instrumentation_d{1,3,4}.il`.

The `results.json` validator is fail-closed. It requires all 15 task names,
expected identities, actual Sby XML assertion/cover inventories, successful
status/exit consistency, complete BMC assertion-step range 0..31, complete
proof basecase 0..19, a valid temporal induction success step with marker,
actual engine log SHA-256 values, source/witness hashes, `sby_trace` mappings,
cover steps and nonempty witness paths. Sby XML is checked per testcase:
BMC/prove assertions must be executed/passed while their covers are skipped;
cover-mode required covers must be executed/passed with tracefiles while
assertions are skipped. Duplicate, conflicting, failed, errored, missing,
extra or wrongly skipped/executed records are rejected against individual
JUnit-style status nodes, not just aggregate counts. Cover engine logs are
cross-checked against PASS-summary steps and XML tracefiles. The 26 top-level
validation pytest cases include the reproduced skipped-assertion/executed-cover
swap and direct XML-parser negative tests; they are in
`verification/infrastructure/test_top_formal_automation.py`.

## 7. Actual solver results

The complete corrected run regenerated every task from the corrected harness;
no task result was carried over from the pre-review run.

| Task | Kind | Mode | Depth | Result | Proof/cover scope | Actual engine evidence | Runtime (s) |
| --- | --- | --- | ---: | --- | --- | --- | ---: |
| `bmc_d1` | general | bmc | 1 | PASS | bounded_bmc | bound 32, assertion steps 0..31 | 100.869 |
| `bmc_d3` | general | bmc | 3 | PASS | bounded_bmc | bound 32, assertion steps 0..31 | 243.091 |
| `bmc_d4` | general | bmc | 4 | PASS | bounded_bmc | bound 32, assertion steps 0..31 | 569.35 |
| `cover_d1` | general | cover | 1 | PASS | reachability | 26/26 goals; 18 unique VCDs | 1.165 |
| `cover_d3` | general | cover | 3 | PASS | reachability | 26/26 goals; 20 unique VCDs | 1.723 |
| `cover_d4` | general | cover | 4 | PASS | reachability | 26/26 goals; 20 unique VCDs | 1.862 |
| `prove_d1` | general | prove | 1 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 6.354 |
| `prove_d3` | general | prove | 3 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 14.428 |
| `prove_d4` | general | prove | 4 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 15.648 |
| `timing_cover_d1` | timing | cover | 1 | PASS | reachability | 2/2 goals; 2 unique VCDs | 0.664 |
| `timing_cover_d3` | timing | cover | 3 | PASS | reachability | 2/2 goals; 2 unique VCDs | 0.671 |
| `timing_cover_d4` | timing | cover | 4 | PASS | reachability | 2/2 goals; 2 unique VCDs | 0.664 |
| `timing_prove_d1` | timing | prove | 1 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 0.806 |
| `timing_prove_d3` | timing | prove | 3 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 1.017 |
| `timing_prove_d4` | timing | prove | 4 | PASS | unbounded_induction | basecase 0..19; induction tries [20, 19, 18, 17, 16], success 16 | 0.848 |

The sum of the 15 logged per-task runtimes is **959.160 s**;
the runner's measured wall time for the task loop is **959.629 s**.
Every BMC task passed through step 31 (bound 32). All three general proof
tasks report basecase through step 19 and successful temporal induction at
step **16**; all three conditional timing proofs passed the same configuration.
Actual engine logs, XML-derived per-property states and SHA-256 values are
recorded in `results.json` and preserved in the generated evidence directory
and review ZIP.

## 8. Coverage and witnesses

The corrected general cover tasks require 18 scenario goals plus eight
assumption-audit goals at each depth: **78 general cover goals** total.
Timing tasks require two additional goals per depth: **6 timing cover goals**,
for **84 goal instances** across the 15-task run.

| Task | Goals reached | Unique VCD witnesses |
| --- | ---: | ---: |
| `cover_d1` | 26/26 | 18 |
| `cover_d3` | 26/26 | 20 |
| `cover_d4` | 26/26 | 20 |
| `timing_cover_d1` | 2/2 | 2 |
| `timing_cover_d3` | 2/2 | 2 |
| `timing_cover_d4` | 2/2 | 2 |
| **Total** | **84/84** | **64 unique (1,271,698 bytes)** |

Every reached label maps to a copied VCD path, byte count, `sby_trace` and
SHA-256 in `results.json`; several labels may share a solver trace. The
witness directory is `reports/phase3a/top/witnesses/<task>/`. Required
scenarios include initial reset release, single transaction completion,
continuous traffic, bubble propagation, both stages occupied, FIFO full,
maximum outstanding, genuine and three-cycle global stall, full simultaneous
push/pop, full+empty-stage-2 advance, immediate recovery, complete drain,
reset during computation/full/stalled output, and both ordinary post-reset
completion and later-reset-with-outstanding recovery completion.

The FV-05 strengthened covers reached at every depth: TC04 at step 3 (all
depths), TC11 at steps 5/7/8, TC17 at step 5 (all), and TC18 at step 7 (all).
TC04 now requires current `rst_n=1`; TC11 requires full FIFO, empty stage 2,
`out_ready=0`, FIFO not ready to accept and advance/in_ready high; TC17 is
retained; TC18 uses the audited 11th formal-only register
`f_later_reset_stage` to witness reset with outstanding work followed by a new
post-reset acceptance and successful completion. The archive verifier reads
every `results.json` witness path back from the final ZIP and compares its
actual size and SHA-256. The audit covers exercise accepted handshakes,
bubbles, output and input backpressure, later resets, simultaneous fire, and a
three-cycle output stall.

## 9. Regression and repository results

| Gate | Actual result |
| --- | --- |
| Python test suite | **163 passed in 3.07 s** (`python -m pytest -q`), including 26 top-level formal automation/XML tests |
| Repository checks | PASS — `python scripts/check_repository.py` exit 0; required FIFO/top-level formal files, tests, documents and evidence present/nonempty |
| Phase 1 directed bring-up | PASS — 26 checks recorded; directed/arithmetic/FIFO/top latency-II/waveforms all pass; waveforms regenerated and historical report evidence restored byte-for-byte afterwards |
| Phase 2 full functional regression | PASS — 49 golden-model + 10 self-test + 8 coverage + 34 runner-validation unit gates; Phase 1 26; all directed/performance/reset; 15,000 random accepted/completed; 73/73 bins; white-box/invariants, black-box portability, accounting and latency/II gates |
| Phase 3A.1 FIFO formal regression | PASS — all nine tasks, verdict PASS, validation errors 0, 35.814 s measured wall time for this corrected replay; curated historical result/witness set kept byte-for-byte at the approved revision |
| Phase 3A.2 corrected top-level formal regression | PASS — official 15-task rerun from corrected harness, verdict PASS, validation errors 0, 959.629 s task-loop wall time |
| Workflow lint | actionlint **1.7.12** on `.github/workflows/ci.yml`: exit 0 |
| Frozen RTL/tag integrity | `git diff --exit-code` against both annotated tag baselines for `rtl/` exits 0; all four hashes match |
| Source hygiene | `git diff --check` exit 0; Python compile checks exit 0; original review ZIP(s) and history remain present and unmodified |

## 10. Failure diagnosis and preserved diagnostic evidence

No final task produced an RTL counterexample. During exploratory
strengthening at depth 1, induction initially failed on
`TS03_fifo_pointer_count_relation` and
`TS05_fifo_empty_or_full_pointers_equal`. The trace was an arbitrary inductive
state with the one-bit read/write pointers equal to `1` and `count=1`; a pop
wrapped the read pointer to `0`, leaving the empty-pointer relation false.
That pointer value is unreachable because depth 1's only legal pointer is
zero. Adding the already-described proved pointer-bound assertions TS11/TS12
made the strengthening set inductive; the final run passes.

The diagnostic is preserved under
`reports/phase3a/top/diagnostics/` with the original induction VCD and engine
log, clearly marked as a property/strengthening issue and not an RTL
counterexample. No RTL was changed, no required assertion removed, no cover
removed and no environment assumption added to hide a failure.

## 11. Known limits

- Only the actual top at `FIFO_DEPTH` 1, 3 and 4 with fixed 18-bit output
  width is proved; arbitrary parameter values are out of scope.
- T04 checks capture from the DUT's actual combinational sources. Arithmetic
  equivalence to an independent mathematical model is out of scope.
- T06/T08 prove transaction accounting and FIFO integration, not payload
  identity or FIFO data ordering. Conservation alone cannot distinguish
  correct A-then-B from swapped B-then-A payload order.
- T10 is conditional on its separately documented timing assumptions and is
  not a general liveness/fairness result. No eventual-readiness assumption is
  made in general tasks.
- BMC is bounded; unbounded safety claims come only from the successful
  k-induction proof tasks.
- Covers establish reachability of named scenarios, not exhaustive coverage.
- The target is the single-clock synchronous design; asynchronous reset,
  multi-clock behavior, formal-only-state→DUT influence (audited),
  Phase 3A.3 data-order proof, mutations, AI repair, holdout, synthesis, STA
  and PPA are not included.
- The local solver versions/runtimes are host-specific pinned evidence.
  Phase 3A.2 is not hosted-CI executed; the dedicated job and Makefile target
  are prepared for the next authorized gate.

## 12. Deliverables and review package

Primary deliverables: `formal/top/{top_formal.sv,top.sby,top_results.py,top_instrumentation.py,README.md}`,
`scripts/run_phase3a_top_formal.py`, `verification/infrastructure/test_top_formal_automation.py`,
`reports/phase3a/top/{results.json,README.md,PROPERTY_INVENTORY.md,witnesses/}`,
`docs/PHASE3A_TOP_REPORT.md`, `docs/PHASE3A_TOP_REVIEW.md`,
`docs/learning/phase-03a-top-formal.md`, the
Makefile target, the dedicated CI job, and updated relevant docs. The
self-contained independent review ZIP is
`SiliconPilot-V_Phase3A2_Review_v2.zip` at the repository root; its manifest,
Git state, file checksums, actual engine logs, raw elaboration RTLIL,
property/assumption inventories and witness mapping are described in its
`REVIEW_MANIFEST.md`. Archive SHA-256 is reported in the handoff and recorded
in `reports/phase3a/top/review_archive_v2.json`.

This report and its evidence stop for independent review. No commit, push,
merge, new tag, Phase 3A.3, mutation benchmark, AI agent, synthesis, STA or PPA
work is part of this delivery.
