# Phase 2 report — independent functional verification

**Date:** 2026-12-23

> **Post-review update:** The independent review returned CONDITIONAL PASS
> with findings DV-01–DV-04. Those verification-infrastructure corrections
> were implemented and locally revalidated; see
> [PHASE2_REVIEW.md](PHASE2_REVIEW.md) for the findings, coverage-definition
> changes, correction tests, and actual revalidation evidence. This report
> reflects the corrected results: 73/73 required coverage bins and 42 cocotb
> runs (36 white-box acceptance + 6 black-box-only portability).

## 1. Executive summary and verdict

**Local Phase 2 verdict: PASS.**

Phase 2 establishes an independent pure-Python golden model and a reusable
cocotb functional verification framework around the frozen Phase 1 RTL. The
frozen RTL and its annotated tag were not modified. All required local gates
passed:

- golden-model unit tests: **49/49 passed**;
- scoreboard self-tests: **10/10 passed**; coverage-semantics tests:
  **8/8 passed**; runner-validation tests: **34/34 passed**;
- Phase 1 regression: **26/26 checks passed**;
- directed cocotb scenarios: **15/15 runs passed** at FIFO depths 1, 3, 4;
- black-box-only portability scenarios: **6/6 runs passed** at depths 1, 3,
  4, with no internal signal access;
- reset-free constrained-random regression: **15,000 accepted and 15,000
  completed** transactions (3 depths × 5 seeds × 1,000), plus six extra
  randomized-reset runs;
- transaction accounting: `accepted = completed + flushed` and
  `outstanding = 0` in every run;
- required functional coverage after correction: **73/73 bins hit**, no
  required bin uncovered; and
- behavioral performance contract: first `out_valid` 2 cycles after input
  acceptance, output handshake 3 cycles after input acceptance, continuous
  II = 1; verified at depths 1, 3, and 4.

This is a **local** verdict. The Phase 2 changes are on local branch
`phase2-functional-verification`, uncommitted and unpushed. Hosted CI for the
modified workflow has not run. Phase 2 does not claim formal proof, RTL code
coverage, independent holdout, AI repair, timing closure, or PPA.

## 2. Repository state and baseline integrity

- **Repository:** `Wenda-Lou/RTL_Agent_Accelerator`
- **Branch:** `main` at `6f0c747687567446040885524c32b017dd200eb4` (local and
  `origin/main` verified before branching); working tree clean before changes.
- **Annotated tag:** `v0.1.0-rtl-baseline` at the same commit (tag object
  `86de572482104ba4edc400ace473f568332ae4a3`), untouched.
- **Phase 2 branch:** `phase2-functional-verification`, created locally from
  that baseline.
- **Hosted baseline CI:** run `51458783467`, both jobs success (Phase 1
  baseline observation, not a result for this uncommitted branch).
- **Frozen RTL integrity:** the four RTL files match the baseline SHA-256
  values recorded in [PHASE1_REVIEW.md](PHASE1_REVIEW.md) and checked by the
  Phase 2 runner and pytest. No baseline RTL or Git history was changed.

## 3. Preflight audit findings

[PHASE1_REVIEW.md](PHASE1_REVIEW.md) records:

- R-01 (explicit multiplier extension and synthesis optimization): defer to
  Phase 5; no RTL change.
- R-02 (illegal-parameter guard portability): inspected across Icarus,
  Verilator, and Yosys. All reject zero/negative parameters at elaboration;
  exact errors differ by tool. Valid configurations lint/synthesize. No
  baseline change.
- R-03 (full-FIFO `out_ready -> in_ready` path): analyze in Phase 5 STA; no
  timing claim here. The behavior is exercised in directed/random cases.
- R-04 (data registers update during invalid bubbles): intentional per
  approved advance behavior; future power optimization.
- R-05 (global stall limits some bubble utilization): intentional MVP
  tradeoff.
- R-06 (directed-testbench source audit): completed. No blocking spec mismatch
  or reproducible scheduling race was found in Icarus. Blind spots were
  recorded and covered by Phase 2: independent oracle, first-valid timing,
  input-driver compliance, sub-cycle reset masking, white-box invariants,
  seeded random traffic, functional coverage, structured failure artifacts,
  and scoreboard self-tests.
- R-07 (holdout scope/custody): independent holdout is reserved for the later
  AI repair benchmark; policy is documented in
  [holdout/README.md](../holdout/README.md) and no holdout is claimed.

No specification discrepancy blocked Phase 2.

### Simulator compatibility finding

Native Windows cocotb + Verilator is not supported by the pinned environment:
the cocotb runner expects a `verilator.exe` name not present in the suite;
with a temporary shim, Windows backslash paths passed to GCC unescaped caused
the C++ build to fail; the installed cocotb 2.1.0 package has no
`cocotbvpi_verilator.dll` on Windows and emits Unix-only rpath/link flags.
Icarus Verilog 14.0 with cocotb 2.1.0 was verified and is the supported
Phase 2 cocotb simulator. Verilator remains the lint/elaboration tool and
Phase 1 tests remain the independent SystemVerilog cross-check on the same
RTL. No pinned tool version was changed.

## 4. Implemented verification architecture

### 4.1 Independent golden model

`reference/siliconpilot_ref/model.py` implements pure integer exact arithmetic
with strict input validation:

- signed INT8 encode/decode; signed 18-bit output encode/decode;
- exact 64-bit pack/unpack using the approved lane order;
- four-lane dot product and validation of shapes/ranges/types; and
- no RTL imports, no pipeline/adder-tree reproduction.

The public API is described in [reference/README.md](../reference/README.md).

### 4.2 Cocotb framework components

| Component | File | Responsibility |
| --- | --- | --- |
| Harness | `verification/cocotb/harness.py` | Falling-edge drive, pre-edge `ReadOnly` sample, rising edge, post-edge `ReadOnly` sample; explicit whitebox/blackbox modes; JSON result/failure capture |
| Clock/reset | `clock_reset.py` | Clock start and idle/reset initialization |
| Input driver | `input_driver.py` | Holds valid/data until actual acceptance or reset; tracks attempted/accepted/aborted offers |
| Output-ready controller | `output_ready.py` | Drives `out_ready` independently of transaction data |
| Input/output monitors | `monitors.py` | Observe actual accepted handshakes only |
| Scoreboard | `scoreboard.py` + `accounting.py` | Queue of expected transactions, tx IDs, golden result checks, ordering, latency, explicit conservation ledger |
| Protocol checker | `protocol.py` | Reset masking, input-hold compliance, output stability during stalls |
| White-box invariants | `invariants.py` | Occupancy/pointer bounds, pipeline hold, reset clear, `outstanding = fifo_count + stage1_valid + stage2_valid` |
| Random stimulus | `stimulus.py` | Deterministic seeded phase plans for operands, bubbles, ready patterns, bursts, continuous periods |
| Functional coverage | `coverage.py` | 73 explicit required bins across arithmetic, protocol black-box/white-box, reset, depth cross coverage; direct sampled input-event classification |
| Result validation | `result_validation.py` | Fail-closed checks of runner return path, JUnit XML, custom JSON, identity/counts, configuration metadata, and white-box execution evidence |
| Failure/result reporting | `reporting.py`, `metadata.py` | JSON artifacts, categories, baseline hashes, reproduction command |
| Runner | `scripts/run_phase2_tests.py` | Quick/full/single-case orchestration, unit/Phase 1 gates, coverage aggregation, curated JSON |

Stimulus driving, monitoring, reference calculation, and checking are
separate. The harness now has an explicit `blackbox` mode that never samples
internal signals, while the default/acceptance mode remains `whitebox` with
all required invariants and coverage. White-box invariant/coverage checks are
explicitly separate. No UVM/pyuvm or new dependency was introduced.

### 4.3 Sampling and race avoidance

The harness drives signals after `FallingEdge(clk)`, awaits `ReadOnly()`, and
samples pre-edge values. It then waits `RisingEdge(clk)`, awaits `ReadOnly()`,
and samples post-edge state. Handshake scoring uses pre-edge samples only;
post-edge samples serve invariants. This avoids reading nonblocking-updated
outputs as if they were current-edge handshake values. X/Z data on invalid
output/bubble registers is treated as non-transactional; unresolved data with
a valid bit or handshake control is an error. The detailed explanation and
actual code examples are in
[learning/phase-02-functional-verification.md](learning/phase-02-functional-verification.md).

## 5. Files created and modified

Relative to the frozen baseline, the final Phase 2 working tree contains
new and modified files grouped below. No baseline RTL file (`rtl/*.sv`) is
modified or deleted.

**Created**

```text
docs/PHASE1_REVIEW.md
docs/PHASE2_REPORT.md
docs/PHASE2_REVIEW.md
docs/learning/phase-02-functional-verification.md
reference/__init__.py
reference/siliconpilot_ref/__init__.py
reference/siliconpilot_ref/model.py
reports/phase2/README.md
reports/phase2/coverage.json
reports/phase2/regression_results.json
scripts/run_phase2_tests.py
verification/__init__.py
verification/cocotb/__init__.py
verification/cocotb/accounting.py
verification/cocotb/clock_reset.py
verification/cocotb/coverage.py
verification/cocotb/errors.py
verification/cocotb/harness.py
verification/cocotb/input_driver.py
verification/cocotb/invariants.py
verification/cocotb/metadata.py
verification/cocotb/monitors.py
verification/cocotb/output_ready.py
verification/cocotb/protocol.py
verification/cocotb/reporting.py
verification/cocotb/result_validation.py
verification/cocotb/sampling.py
verification/cocotb/scoreboard.py
verification/cocotb/stimulus.py
verification/cocotb/test_helpers.py
verification/cocotb/tests/test_blackbox.py
verification/cocotb/tests/test_directed.py
verification/cocotb/tests/test_random.py
verification/infrastructure/test_runner_validation.py
verification/unit/test_coverage.py
verification/unit/test_golden_model.py
verification/unit/test_scoreboard.py
```

**Modified**

```text
.github/workflows/ci.yml
Makefile
README.md
docs/ARCHITECTURE.md
docs/DEVELOPMENT.md
docs/PHASE1_REPORT.md
docs/ROADMAP.md
docs/SPEC.md
docs/learning/README.md
holdout/README.md
pyproject.toml
reference/README.md
reports/README.md
scripts/check_repository.py
verification/README.md
verification/infrastructure/test_repository.py
```

No files were removed. Existing Phase 1 directed tests, RTL, curated Phase 1
waveforms, `toolchain.json`, setup scripts, and dependency pins were
preserved. Changes are uncommitted on the local branch.

## 6. Golden-model unit-test results

`pytest -q verification/unit/test_golden_model.py` → **49 passed**.

Coverage includes zero, positive, negative, mixed-sign, lane-ordering and
byte-position cases, signed INT8/INT18 boundaries and full round trips,
maximum `65536`, minimum `-65024`, all nine sign combinations, cancellation,
invalid operand values/types/counts, invalid packed inputs, and an exhaustive
`256 x 256 = 65,536` single-lane INT8 arithmetic sweep through encode, pack,
decode, and dot product.

## 7. Directed cocotb test results

All 15 directed/performance runs passed:

| Scenario | Depth 1 | Depth 3 | Depth 4 | Main checks |
| --- | --- | --- | --- | --- |
| directed-arithmetic (24 vectors) | PASS | PASS | PASS | Named arithmetic boundaries, all signs, lanes, max/min, cancellation, both pair-sum orientations |
| directed-streaming | PASS (40 accepted/completed) | PASS (44/44) | PASS (47/47) | Continuous, bubbles, single-cycle and periodic backpressure, 10-cycle stall, full boundary, fill/drain, wrap, recovery |
| directed-reset | PASS (12 accepted: 5 completed, 7 flushed) | PASS (14: 5, 9) | PASS (15: 5, 10) | Idle, stage1, stage2, FIFO occupied, output stall, full capacity, repeated, post-reset recovery |
| short-reset-pulse | PASS | PASS | PASS | Sub-cycle reset masks pins without flushing state; transaction completes afterward |
| performance | PASS (17 accepted) | PASS (19) | PASS (20) | First valid, handshake latency, continuous II, stall/recovery, max outstanding |

The Phase 1 `tb_sync_fifo`, `tb_arithmetic_datapath`, `tb_dot_product_top`,
and waveform testbenches remain in `verification/directed/` and all 26
Phase 1 checks were rerun successfully as a Phase 2 gate.

Six additional black-box-only portability runs (2 scenarios × 3 depths) also
passed with `harness_mode=blackbox` and `whitebox_checks=0`: the black-box
arithmetic scenario accepted/completed 8 transactions per depth; the
black-box streaming scenario accepted/completed/flushed 24/23/1, 26/25/1,
and 28/27/1 at depths 1, 3, and 4. These are recorded separately in
`blackbox_only_runs` and are excluded from the required white-box coverage
aggregation.

## 8. Random-regression results by depth and seed

Runner command: `python scripts/run_phase2_tests.py --full`.
Seeds for every depth: `1103, 2207, 3301, 4409, 5519`.

| Depth | Seed | Cycles | Accepted | Completed | Flushed | Outstanding | Max outstanding |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1103 | 2821 | 1000 | 1000 | 0 | 0 | 3 |
| 1 | 2207 | 2718 | 1000 | 1000 | 0 | 0 | 3 |
| 1 | 3301 | 2685 | 1000 | 1000 | 0 | 0 | 3 |
| 1 | 4409 | 2642 | 1000 | 1000 | 0 | 0 | 3 |
| 1 | 5519 | 2913 | 1000 | 1000 | 0 | 0 | 3 |
| 3 | 1103 | 2759 | 1000 | 1000 | 0 | 0 | 5 |
| 3 | 2207 | 2527 | 1000 | 1000 | 0 | 0 | 5 |
| 3 | 3301 | 2624 | 1000 | 1000 | 0 | 0 | 5 |
| 3 | 4409 | 2609 | 1000 | 1000 | 0 | 0 | 5 |
| 3 | 5519 | 2636 | 1000 | 1000 | 0 | 0 | 5 |
| 4 | 1103 | 2758 | 1000 | 1000 | 0 | 0 | 6 |
| 4 | 2207 | 2450 | 1000 | 1000 | 0 | 0 | 6 |
| 4 | 3301 | 2552 | 1000 | 1000 | 0 | 0 | 6 |
| 4 | 4409 | 2597 | 1000 | 1000 | 0 | 0 | 6 |
| 4 | 5519 | 2589 | 1000 | 1000 | 0 | 0 | 6 |

Totals: **15,000 accepted, 15,000 completed, 0 flushed, 0 outstanding**;
attempted = accepted = 1,000 per run. The minimum target of 15,000 accepted
is met exactly and excludes all Phase 1 tests.

Each run’s stimulus plan (boundary bias, special-vector probability, all
phase input/ready modes, probabilities, burst ranges, cycle durations) is in
the structured JSON. Extra randomized reset runs:

| Depth | Seed | Accepted | Completed | Flushed | Cycles |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 9103 | 300 | 296 | 4 | 683 |
| 1 | 9209 | 300 | 295 | 5 | 652 |
| 3 | 9103 | 300 | 294 | 6 | 665 |
| 3 | 9209 | 300 | 295 | 5 | 639 |
| 4 | 9103 | 300 | 293 | 7 | 666 |
| 4 | 9209 | 300 | 295 | 5 | 633 |

These six extra runs are excluded from the 15,000 target. The 36 white-box
acceptance runs accounted for 17,103 accepted = 17,045 completed + 58 flushed,
with 0 outstanding. The six additional black-box-only portability runs had 102
accepted = 99 completed + 3 flushed. Across all 42 cocotb runs: 17,205
accepted = 17,144 completed + 61 flushed, with 0 outstanding.

## 9. Transaction accounting

- Driver: attempted = accepted + reset-aborted offers; every run finalized
  with no pending offer.
- Scoreboard: `accepted - completed - flushed = outstanding` checked after
  every update; `outstanding == queue length`.
- End of every run: `accepted = completed + flushed`, `outstanding = 0`;
  non-flushed accepted transactions all completed before finalization.
- Observed maximum outstanding matched `FIFO_DEPTH + 2`: 3, 5, 6 for depths
  1, 3, 4.
- No reset-flushed transaction was counted as completed or missing.
- No reset pulse that missed a rising edge was accounted as a flush.

## 10. Functional coverage results

Definitions: `verification/cocotb/coverage.py`; reports:
[reports/phase2/coverage.json](../reports/phase2/coverage.json) and
[reports/phase2/README.md](../reports/phase2/README.md).

**Required bins hit after DV-01/DV-02 corrections: 73/73. Uncovered required
bins: none.**

| Group | Bins hit | Aggregate hits |
| --- | ---: | ---: |
| Arithmetic operand/result/pair-sum | 31/31 | 352,534 |
| Configuration (depth 1/3/4) | 3/3 | 36 |
| Depth x protocol cross | 12/12 | 23,776 |
| Black-box protocol | 9/9 | 85,055 |
| White-box protocol/state | 10/10 | 150,338 |
| Reset scenarios | 8/8 | 241 |

Hits are actual observations, not inferred from test names. Cross bins cover
each required depth for full simultaneous push/pop, pointer wraparound,
reset-while-stalled, and extended backpressure. **RTL code coverage was not
collected**; no code coverage percentage is claimed. All required bins are
reachable with Icarus internal signal visibility; no required bin was
silently waived.

### Corrected input-event coverage (DV-01)

Input classifications now use the actual sampled pre-edge `in_valid` and
`in_ready` signals on non-reset cycles; acceptance distance is no longer used
to infer a source bubble. The old gap-derived
`protocol.blackbox.input_bubble` bin was replaced by two explicit required
bins. The corrected required-bin observations (white-box acceptance runs):

| Event and exact sampled condition | Coverage bin | Hits |
| --- | --- | ---: |
| Accepted transaction: `in_valid=1`, `in_ready=1` | `protocol.blackbox.input_accepted` | 17,103 |
| Source bubble: `in_valid=0` | `protocol.blackbox.source_bubble` | 21,861 |
| DUT input backpressure: `in_valid=1`, `in_ready=0` | `protocol.blackbox.input_blocked_by_dut` | 5,717 |
| Continuous accepted traffic: accepted on this and immediately preceding non-reset cycle | `protocol.blackbox.continuous_input` | 10,075 |

The required-bin total therefore changed 72 → 73: the ambiguous required bin
was replaced by separate required source-bubble and accepted-input bins,
while the DUT backpressure and continuous-input bins remain required.
`docs/PHASE2_REVIEW.md` records the complete before/after definition table,
justification, and old/new hit counts.

### Symmetric pair-sum coverage (DV-02)

Both maximum and minimum checks now consider both lane pairs (0+1 and 2+3);
previously the maximum checked only pair 0+1. Directed vector
`pair_sum_boundaries_swapped` was added alongside the original boundary
vector, so both orientations run at depths 1, 3, and 4. Aggregate hits are now
maximum 465 and minimum 447. Per-vector actual pair sums are recorded in
`pair_sum_evidence` in each directed-arithmetic result.

The aggregate coverage table above includes only the 36 white-box acceptance
runs. The six black-box-only portability runs are recorded separately and are
not included in the required-bin coverage gate.

## 11. Performance-contract results

Behavioral cycle measurements (not physical timing) from the `performance`
scenario:

| Metric | Depth 1 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: |
| First `out_valid` after input acceptance | 2 cycles | 2 cycles | 2 cycles |
| Handshake latency (input to output acceptance) | 3 cycles | 3 cycles | 3 cycles |
| Continuous input II | 1 cycle | 1 cycle | 1 cycle |
| Continuous output II after warm-up | 1 cycle | 1 cycle | 1 cycle |
| Maximum outstanding | 3 | 5 | 6 |
| Controlled stall duration | 10 cycles | 10 cycles | 10 cycles |
| First output acceptance after release | release edge | release edge | release edge |
| Recovery output II | 1 cycle | 1 cycle | 1 cycle |

Twelve continuous transactions per depth all had 3-cycle latency. No Fmax,
physical timing closure, power, or area is claimed.

## 12. Verification-infrastructure self-test results

`pytest -q verification/unit/test_scoreboard.py` → **10 passed**, using
synthetic Python-side streams only (not RTL mutations):

1. correct ordered stream accepted and completed;
2. incorrect numerical output → `ArithmeticMismatchError`;
3. output with no expected transaction → `UnexpectedOutputError`;
4. outstanding accepted transaction at end → `MissingOutputError` / timeout;
5. reordered distinguishable outputs → mismatch against oldest expected;
6. duplicate distinguishable output → unexpected output;
7. corrupt accounting totals → `AccountingError`;
8. outstanding overflow → `CapacityBoundError`;
9. simultaneous complete+accept did not falsely exceed capacity;
10. reset flush plus post-reset accounting conservation.

Post-review correction tests (all passed):

- `pytest -q verification/unit/test_coverage.py` → **8 passed**: direct
  sampled-valid/ready classification, backpressure not treated as a source
  bubble, reset-cleared previous acceptance, black-box coverage without
  internal samples, white-box coverage rejecting a missing internal sample,
  symmetric pair-sum extrema on both pair positions, and exact-boundary
  behavior;
- `pytest -q verification/infrastructure/test_runner_validation.py` →
  **34 passed**: 31 synthetic JUnit/JSON/identity/count/status/metadata/skip/
  error/failure fail-closed cases plus 3 runner-integration tests proving the
  runner accepts validated artifacts and returns FAIL for missing JUnit XML
  or a runner exception; and
- `pytest` overall → **108 passed** = 49 golden model + 10 scoreboard
  self-tests + 8 coverage tests + 34 runner-validation tests + 7
  repository/infrastructure tests.

## 13. Toolchain and simulator details

| Tool | Version |
| --- | --- |
| CPython | 3.12.14 |
| cocotb | 2.1.0 |
| pytest | 9.2.0 |
| Icarus Verilog (primary cocotb simulator) | 14.0 devel, `s20260301-1708-geb2f75a2a-dirty` |
| Verilator (lint/elaboration) | 5.055 devel, `v5.054-687-gcb98c223d` |
| Yosys (Phase 1 generic synthesis check) | 0.72+113, `9e486d9dc` |
| Persistent tool environment | `.tools/` from pinned OSS CAD Suite `2026-12-23`; w64devkit 2.12.1 |

Pinned tool versions from Phase 0/1 were reused; no new dependency was
introduced. The Python golden model and runner use the standard library.
Native Windows cocotb+Verilator remains blocked for the reasons in section 3;
the substitute Icarus cocotb configuration ran all required tests without
weakening assertions. OpenSTA remains unavailable and D-08 is deferred.

## 14. Exact reproduction commands

From the repository root, with the Python virtual environment and `.tools`
set up:

```powershell
python -m pytest
python scripts/run_phase1_tests.py
python scripts/run_phase2_tests.py --quick
python scripts/run_phase2_tests.py --full
python scripts/run_phase2_tests.py --only directed-arithmetic --depth 4
python scripts/run_phase2_tests.py --only directed-streaming --depth 4
python scripts/run_phase2_tests.py --only directed-reset --depth 4
python scripts/run_phase2_tests.py --only short-reset-pulse --depth 4
python scripts/run_phase2_tests.py --only performance --depth 4
python scripts/run_phase2_tests.py --only random-regression --depth 4 --seed 5519 --accepted 1000
python scripts/run_phase2_tests.py --only random-reset --depth 4 --seed 9103 --accepted 300
python scripts/run_phase2_tests.py --only blackbox-arithmetic --depth 4
python scripts/run_phase2_tests.py --only blackbox-streaming --depth 4
python scripts/run_phase2_tests.py --only performance --depth 4 --waves
```

GNU Make equivalents: `make phase1-check`, `make phase2-smoke`,
`make phase2-check`, and
`make phase2-repro DEPTH=3 SEED=2207 SCENARIO=random-regression`.
`make phase2-repro DEPTH=4 SCENARIO=blackbox-streaming` runs a black-box-only
case; the seed argument is passed only for `random-regression` and
`random-reset`.
Add `--waves` to a single-case run to produce an FST in the generated build
directory. On this Windows host `.\.venv\Scripts\python.exe` is the interpreter;
after a fresh clone run `scripts/setup_eda.py` first.

## 15. Discovered bugs and limitations

**RTL bugs:** none were exposed; no RTL fix was required or made.

- Phase 2 verification is simulation against a golden model, not formal
  proof, exhaustive coverage, or RTL code coverage.
- Native Windows lacked a working cocotb+Verilator integration; Icarus is
  the sole Phase 2 cocotb simulator. Verilator remains lint-only.
- The golden model and tests are public development evidence; no independent
  holdout cases exist or were evaluated. Holdout is reserved for Phase 4 with
  the custody policy in `holdout/README.md`.
- The independent reviewer did not independently rerun RTL simulations.
  Correction revalidation here is local simulation evidence.
- Black-box-only harness runs intentionally collect no white-box invariants
  or white-box/reset/cross coverage; they are portability evidence only. The
  36 white-box acceptance runs remain mandatory for PASS and provide all
  required coverage.
- Identical numerical results can make some black-box duplicate/reordering
  faults externally indistinguishable; distinguishable values are used where
  practical and this limit is documented.
- Formal properties, RTL mutations, AI diagnosis/repair, timing/PPA, and
  independent reviewer simulation remain future work.
- The full result JSON is large (~305 KiB) because it records per-run stimulus
  phases, validation records, and metrics; detailed logs/FSTs remain ignored
  generated artifacts.
- Tools are snapshot versions from the pinned suite, not latest stable
  releases; exact versions are recorded.

## 16. Local and hosted CI status

**Local:**

- `python scripts/run_phase2_tests.py --full` → PASS;
- `pytest` (repository + golden + scoreboard/coverage/runner-validation
  tests) → **108 passed** in the final local tree (49 golden + 10 scoreboard
  + 8 coverage + 34 runner validation + 7 repository/infrastructure);
- `run_phase1_tests.py` → 26/26; and
- workflow YAML linted locally with `actionlint` 1.7.12 → exit 0.

**Hosted:**

- Frozen baseline GitHub Actions run `51458783467` was previously observed
  completed/success for `6f0c747...`.
- The modified Phase 2 workflow has **not** been pushed or hosted-run. No
  hosted CI success is claimed for Phase 2.

## 17. Recommended human review checklist

1. Confirm the local branch and commit/tag/tree policy: Phase 2 changes are
   uncommitted, unpushed, no new tag; baseline RTL hashes match.
2. Review [PHASE1_REVIEW.md](PHASE1_REVIEW.md), especially R-01–R-07 and the
   documented native Windows Verilator/cocotb limitation.
3. Review golden model API/validation and `test_golden_model.py`; confirm no
   RTL implementation coupling.
4. Review harness sampling/phase order, driver hold behavior, scoreboard
   queue/tx-ID design, protocol checks, and white-box invariants.
5. Review [PHASE2_REVIEW.md](PHASE2_REVIEW.md) and confirm that the corrected
   73 coverage-bin definitions and aggregate hit counts are meaningful and
   all required bins are hit.
6. Review random configurations/seeds and per-depth accounting; verify the
   15,000 target excludes Phase 1 and all runs completed or were accounted as
   flushes.
7. Review `reports/phase2/regression_results.json` and `coverage.json` and
   the learning note's actual code examples; verify per-run validation
   records and the white-box/black-box gates.
8. Confirm that review corrections DV-01–DV-04 were applied without RTL
   changes and that the corrected local revalidation passed; decide whether
   to authorize commit/push and then review hosted CI before starting Phase
   3. Do not start formal/mutation/AI work from this Phase 2 report.
