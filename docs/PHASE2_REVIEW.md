# Phase 2 independent review and correction closure

**Date:** 2026-12-23

**Local closure status: PASS after corrections; awaiting human approval.**

This document records the independent-review findings reported for the Phase 2
source archive and the verification-infrastructure corrections made in
response. It reports local revalidation only. The independent reviewer
reported that they executed the golden-model and scoreboard tests (59/59
passed) and did not independently rerun RTL simulations. This closure does not
claim independent reviewer reruns of the corrected RTL regression.

No RTL was changed. The frozen Phase 1 tag `v0.1.0-rtl-baseline` and the four
baseline RTL hashes remain unchanged. No commit, push, merge, or new tag was
created. Phase 3 was not started.

## 1. Independent review findings and dispositions

The review's preliminary verdict was **CONDITIONAL PASS**, pending the
following verification-infrastructure corrections:

| ID | Priority | Finding | Disposition after correction |
| --- | --- | --- | --- |
| DV-01 | P1 | Gap between accepted inputs classified as an input bubble, conflating source bubbles with DUT backpressure | Corrected coverage classification and definitions; 8 coverage tests added; 73/73 corrected required bins hit |
| DV-02 | P2 | Pair-sum maximum coverage checked only products 0 and 1; minimum checked both pairs | Both extremes now check both lane pairs; mirrored directed vector added and exercised at all depths |
| DV-03 | P1 | Runner relied only on custom result JSON | Fail-closed validation of runner return, JUnit XML, custom JSON, identity, counts, status, and metadata; 34 synthetic-artifact/integration tests added |
| DV-04 | P1 | Complete harness unconditionally sampled internal RTL signals | Explicit `whitebox`/`blackbox` harness modes; pin-only representative tests added; full acceptance remains white-box with required invariants |

The old review archive at repository root remains the pre-correction source
snapshot. This review note and the updated reports/results describe the
corrected working tree; no implementation or verification logic was changed
for the archive export itself.

## 2. DV-01 — Corrected input coverage semantics

### Old behavior

`CoverageCollector.observe_cycle` used the cycle distance between successful
input accepts:

```text
gap = current_accept_cycle - previous_accept_cycle
gap == 1 -> continuous_input
gap > 1  -> input_bubble
```

That inferred a source bubble from acceptance distance. A cycle with
`in_valid=1` and `in_ready=0` (DUT backpressure) could follow an accepted
transaction and then another accepted transaction, producing `gap > 1` even
though the source never withdrew `in_valid`. The old `input_bubble` bin could
therefore count DUT backpressure as a source bubble.

### Corrected definitions

All classifications now use the actual pre-edge sampled values of `rst_n`,
`in_valid`, and `in_ready`; reset-edge cycles are excluded and clear the
previous accepted-cycle state.

| Term | Exact non-reset sampled condition | Required bin | Corrected hits (36 white-box acceptance runs) |
| --- | --- | --- | ---: |
| Accepted input transaction | `rst_n=1`, `in_valid=1`, `in_ready=1` | `protocol.blackbox.input_accepted` | 17,103 |
| Source bubble | `rst_n=1`, `in_valid=0` (source does not offer) | `protocol.blackbox.source_bubble` | 21,861 |
| DUT input backpressure | `rst_n=1`, `in_valid=1`, `in_ready=0` | `protocol.blackbox.input_blocked_by_dut` | 5,717 |
| Continuous accepted input traffic | accepted on this cycle and on the immediately preceding non-reset cycle | `protocol.blackbox.continuous_input` | 10,075 |

The implementation now tracks `_previous_cycle_accepted` from sampled
handshakes, rather than remembering the last acceptance cycle and inferring a
gap.

### Coverage-definition changes and justification

| Change | Before | After | Justification |
| --- | --- | --- | --- |
| Remove ambiguous gap-derived bin | `protocol.blackbox.input_bubble` (required; 6,953 hits) | Removed | The name and definition conflated source idle cycles with DUT backpressure and could not represent both correctly |
| Add direct source-bubble bin | — | `protocol.blackbox.source_bubble` (required; 21,861 hits) | Directly observes `in_valid=0`; counts source-idle cycles whether between transactions or during drain, not acceptance gaps |
| Add explicit accepted-input bin | — | `protocol.blackbox.input_accepted` (required; 17,103 hits) | Directly observes the accepted input transaction via `in_valid && in_ready` |
| Clarify continuous-input definition | "Consecutive accepted inputs one cycle apart" | Consecutive accepted cycles using sampled valid/ready; adjacent accepted-cycle state | Same intended condition, now based directly on sampled acceptance on consecutive cycles; 10,075 hits, unchanged |
| Clarify DUT-backpressure definition | "`in_valid=1` and `in_ready=0` observed" | "Sampled `in_valid=1` and `in_ready=0`"; explicitly named DUT input backpressure | Makes the distinction from source bubbles explicit; 5,717 hits, unchanged |

Required bin total changed **72 → 73** because the single ambiguous required
bin was replaced by two explicit required bins. No pre-existing difficulty
or required check was removed merely to obtain PASS: DUT input backpressure
remains required and was already observed, source bubble is now required
independently, and accepted input is now required explicitly. All 73
corrected required bins are hit.

Coverage tests in `verification/unit/test_coverage.py` (8 passed) prove:

- an accepted → backpressured → accepted sequence gives no source bubble and
  no continuous-input hit;
- `in_valid=0` is the source-bubble condition, while
  `in_valid=1 && in_ready=0` is DUT backpressure;
- consecutive accepted cycles trigger continuous input only when adjacent;
- reset clears previous-accepted state;
- black-box coverage mode accepts a missing internal sample;
- white-box coverage mode raises on a missing internal sample rather than
  silently skipping checks;
- symmetric pair-sum maximum/minimum behavior; and
- pair-sum bins are exact, not approximate.

## 3. DV-02 — Pair-sum coverage symmetry

The old maximum-pair-sum check inspected only `products[0] + products[1]`;
the minimum check inspected both pairs. `CoverageCollector.record_input` now
computes both lane-pair sums and accepts a maximum or minimum hit on **either**
pair:

```python
pair_sums = (products[0] + products[1], products[2] + products[3])
if any(value == 32768 for value in pair_sums):
    self._hit("arithmetic.pair_sum_max_32768")
if any(value == -32512 for value in pair_sums):
    self._hit("arithmetic.pair_sum_min_-32512")
```

The bin names stayed the same, but their descriptions now state "either lane
pair (0+1 or 2+3)". Directed vector
`pair_sum_boundaries_swapped` was added with weights `(127, 127, -128, -128)`,
giving pair sums `(-32512, 32768)`; the existing
`pair_sum_boundaries` vector gives `(32768, -32512)`. Both run at depths 1,
3, and 4 (directed arithmetic is now 24 vectors per depth), and the result
file records the actual pair sums and results as `pair_sum_evidence`.

Aggregate hits changed as a direct result: maximum `462 → 465`, minimum
`444 → 447` (three additional depth runs containing both orientations).
`test_coverage.py` additionally proves both pair orientations in synthetic
coverage tests.

## 4. DV-03 — Fail-closed runner validation

New module `verification/cocotb/result_validation.py` defines `ExpectedRun`,
`ArtifactValidation`, and `validate_case_artifacts`. The runner now requires
all of the following before recording PASS:

1. `runner.build()` and `runner.test()` completed without exception and the
   returned results path equals the expected JUnit XML path;
2. the JUnit XML exists and parses; it has a valid testsuite root, exactly the
   expected testsuite/module name and exactly **one** testcase with the
   expected classname/testcase name; the declared tests count is one and the
   actual testcase count is one; failures, errors, skipped counts, and
   failure/error/skipped elements are all zero;
3. the custom result JSON exists, parses as an object, has all required
   fields and schema 1, reports `status == "PASS"`, and matches the expected
   scenario, test module, testcase name, FIFO depth, seed, accepted target,
   harness mode, baseline commit/tag, and whitebox-enabled coverage mode;
4. the JSON reports positive cycles, positive input/output handshakes and
   protocol checks, valid monitor counts, and consistent white-box counts:
   white-box acceptance runs must report `whitebox_checks > 0`; black-box-only
   runs must report zero;
5. the XML and JSON independently report the same expected test identity
   (`test_module`/testcase) and configuration, so a failure in either
   artifact cannot be masked by PASS in the other.

On any failure, the runner records `status: FAIL`, a `validation` object, and
`validation_errors`; it writes a `.validation.json` failure record and does
not aggregate that case's coverage. It never overwrites a missing/failed
artifact with a synthetic PASS. The unit gate also requires a positive
pytest pass count, and the Phase 1 gate requires exactly **26** checks, not
just a zero exit code.

Tests in `verification/infrastructure/test_runner_validation.py` (**34
passed**) use synthetic artifacts and include:

- valid white-box and black-box XML/JSON fixtures pass;
- missing runner return, wrong returned path, missing/malformed JUnit XML,
  missing/malformed custom JSON, wrong XML/JSON identity (module or testcase),
  wrong test count, missing testcase, and nonzero suite counts fail;
- failed, errored, and skipped JUnit tests fail;
- custom status FAIL and mismatched scenario/test-module/testcase/depth/seed/
  accepted-target fail;
- missing required JSON fields (including module/testcase identity),
  white-box run with zero white-box checks, and black-box run with white-box
  checks fail;
- JUnit failure contradicting custom JSON PASS fails; and
- three runner-integration tests show the actual `_run_cocotb_case` path
  accepts validated artifacts and returns FAIL when JUnit XML is missing or
  the runner raises.

Existing acceptance gates were retained; the runner adds white-box,
black-box, validation, and exact-count gates on top. The per-run result
properties now include a `validation` record (ok, errors, executed tests) and
the machine-readable report has `whitebox_invariants_gate` and
`blackbox_mode_gate`.

## 5. DV-04 — Explicit black-box-only harness mode

`CocotbHarness` now takes `mode="whitebox"` (default) or `"blackbox"`, also
set by `PHASE2_HARNESS_MODE`. In black-box mode:

- no `sample_internal()` call is made — stream init, step pre/post snapshots,
  failure state, finalize, and result serialization use external pins and
  harness/scoreboard state only;
- `WhiteBoxInvariants` is not created; protocol checking, scoreboard,
  transaction accounting, and driver checks remain active;
- `CoverageCollector(..., collect_whitebox=False)` records only config,
  arithmetic, and pin-level black-box protocol bins (covering all white-box,
  reset, and cross bins is not attempted); and
- finalization checks externally that `out_valid==0` after draining instead
  of reading internal occupancy.

The full Phase 2 acceptance regression still uses **white-box mode** for all
36 required runs. `run_full` fails if any acceptance run reports a mode other
than whitebox or `whitebox_checks == 0`; the observed minimum is 14
white-box checks per run (45,125 total across the 36 acceptance runs). This
prevents a silent fallback to black-box mode when internals are unavailable.
The harness/coverage code raises `TestbenchInfrastructureError` if white-box
coverage is asked to observe a cycle without an internal sample.

Two representative pin-only tests were added in
`verification/cocotb/tests/test_blackbox.py` and run at depths 1, 3, and 4:

| Scenario | Depth | Accepted | Completed | Flushed | Harness mode | White-box checks |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| blackbox-arithmetic | 1 | 8 | 8 | 0 | blackbox | 0 |
| blackbox-streaming | 1 | 24 | 23 | 1 | blackbox | 0 |
| blackbox-arithmetic | 3 | 8 | 8 | 0 | blackbox | 0 |
| blackbox-streaming | 3 | 26 | 25 | 1 | blackbox | 0 |
| blackbox-arithmetic | 4 | 8 | 8 | 0 | blackbox | 0 |
| blackbox-streaming | 4 | 28 | 27 | 1 | blackbox | 0 |

These six portability runs are recorded separately in
`blackbox_only_runs`; they are **not** counted toward the 15,000 random
requirement or the 73-bin required coverage aggregation. The 36 white-box
acceptance runs continue to supply all required coverage and invariants.

## 6. Coverage delta after DV-01/DV-02

| Group | Before (72 bins) | After (73 bins) |
| --- | ---: | ---: |
| Arithmetic | 31/31 bins, 352,453 hits | 31/31 bins, 352,534 hits |
| Configuration | 3/3, 36 | 3/3, 36 |
| Cross | 12/12, 23,770 | 12/12, 23,776 |
| Black-box protocol | 8/8, 53,044 | 9/9, 85,055 |
| White-box protocol/state | 10/10, 150,307 | 10/10, 150,338 |
| Reset | 8/8, 241 | 8/8, 241 |
| **Total required** | **72/72** | **73/73** |

The additional hits in arithmetic/whitebox/cross groups come from the three
additional directed arithmetic vector executions (one per depth) that also
provide the mirrored pair-sum evidence. The large black-box-protocol delta
comes from the corrected definitions and the two added required bins; all
other black-box bin counts are unchanged. There are no uncovered required
bins after correction.

## 7. Revalidation commands and observed results

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --full
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only blackbox-arithmetic --depth 4
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only blackbox-streaming --depth 4
```

Observed on the corrected tree:

- Python tests: **108 passed** = 49 golden model + 10 scoreboard
  self-tests + 8 coverage-semantics tests + 34 runner-validation tests + 7
  repository/infrastructure tests;
- unit gates inside `--full`: 49 + 10 + 8 + 34 passed;
- Phase 1: **26/26 checks**;
- white-box directed/performance: **15/15 runs** (directed arithmetic now 24
  vectors per depth; streaming, reset, short-pulse, performance passed);
- reset-free constrained random: **15,000 accepted and 15,000 completed**
  (3 depths × 5 seeds × 1,000), no flush, 0 outstanding;
- randomized reset: **6/6 runs**, 1,800 accepted, all completed/flushed
  accounted;
- white-box-only acceptance totals: **17,103 accepted = 17,045 completed +
  58 flushed**, outstanding 0, maximum outstanding 6;
- black-box-only portability: **6/6 runs**, 102 accepted = 99 completed + 3
  flushed, whitebox_checks 0;
- all 42 cocotb runs: **17,205 accepted = 17,144 completed + 61 flushed**,
  outstanding 0;
- all 42 runs have `validation.ok == true`; every acceptance run is white-box
  with positive white-box checks; all six blackbox-only runs are mode
  `blackbox` with zero white-box checks;
- required functional coverage: **73/73**, uncovered list empty;
- performance at depths 1/3/4: first valid after acceptance 2 cycles, output
  handshake 3 cycles, continuous input/output II 1, maximum outstanding
  3/5/6, 10-cycle controlled stalls, immediate release recovery, recovery
  II 1; and
- RTL hashes: all four match the frozen baseline.

The generated runner report records the per-run validation objects, all
white-box and black-box gate booleans, and per-depth random gates. Exact
machine-readable data is in
`reports/phase2/regression_results.json` and `reports/phase2/coverage.json`.

## 8. Changed files in the correction pass

New:

```text
docs/PHASE2_REVIEW.md
verification/cocotb/result_validation.py
verification/cocotb/tests/test_blackbox.py
verification/infrastructure/test_runner_validation.py
verification/unit/test_coverage.py
```

Modified:

```text
Makefile
README.md
docs/ARCHITECTURE.md
docs/DEVELOPMENT.md
docs/PHASE2_REPORT.md
docs/ROADMAP.md
docs/SPEC.md
docs/learning/phase-02-functional-verification.md
reports/phase2/README.md
reports/phase2/coverage.json
reports/phase2/regression_results.json
reports/README.md
scripts/check_repository.py
scripts/run_phase2_tests.py
verification/README.md
verification/cocotb/coverage.py
verification/cocotb/harness.py
verification/cocotb/sampling.py
verification/cocotb/tests/test_directed.py
```

No RTL, tag, Git history, dependency pin, or workflow file was changed after
the review. The updated CI configuration was validated locally (see below);
hosted CI has not run.

## 9. CI, limitations, and final local verdict

- Updated CI YAML (unchanged content during the correction pass) was
  linted locally with `actionlint` 1.7.12 → exit 0. Its `--full` runner path
  now includes the added unit groups, validation gates, and black-box-only
  runs. Hosted CI has not been executed for this uncommitted branch.
- No RTL bug was exposed and no RTL or Phase 1 testbench was changed.
- This remains simulation against the independent golden model, not formal
  proof, RTL code coverage, independent holdout evaluation, AI repair, or
  timing/PPA signoff.
- Native Windows cocotb+Verilator remains blocked; Icarus remains the only
  cocotb simulator, and Verilator remains the lint/elaboration tool.
- Black-box-only runs intentionally do not claim white-box invariants or
  coverage; the white-box acceptance gate remains mandatory for PASS.
- All changes remain local, uncommitted, and unpushed, awaiting human
  approval.

**Final local verdict after corrections: PASS.** The initial CONDITIONAL PASS
conditions DV-01 through DV-04 are addressed locally and revalidated. Final
independent/human approval is still required before any commit, push, or
Phase 3 work.
