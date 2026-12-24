# Phase 2 functional verification evidence

**Date:** 2026-12-23

**Local verdict:** **PASS**

**Review-closure update:** Independent review findings DV-01–DV-04 were
corrected and locally revalidated. See
[docs/PHASE2_REVIEW.md](../../docs/PHASE2_REVIEW.md) for the findings,
coverage-definition changes, and correction evidence. This file reflects the
corrected results (73/73 required bins; 42 cocotb runs).

**Baseline:** commit `6f0c747687567446040885524c32b017dd200eb4`, annotated
tag `v0.1.0-rtl-baseline`. The four Phase 1 RTL files match their frozen
SHA-256 values; baseline RTL was not modified.

This is **local** Phase 2 evidence only. It does not imply hosted CI success,
formal proof, RTL code coverage, timing closure, or independent holdout
evaluation.

Machine-readable evidence:

- [regression_results.json](regression_results.json) — complete structured
  run summary, per-run accounting/metrics, random configuration, coverage gate,
  and gate results.
- [coverage.json](coverage.json) — all 73 corrected required functional coverage bins,
  actual hit counts, group summaries, and uncovered-bin list.
- [docs/PHASE2_REPORT.md](../../docs/PHASE2_REPORT.md) — narrative report,
  preflight findings, methods, limitations, and review checklist.
- [docs/PHASE1_REVIEW.md](../../docs/PHASE1_REVIEW.md) — independent review
  dispositions and audited directed-test blind spots.
- [docs/PHASE2_REVIEW.md](../../docs/PHASE2_REVIEW.md) — review findings
  DV-01–DV-04, corrections, coverage delta, and local revalidation.

## Reproduce

```powershell
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --full
```

Equivalent task-runner command where GNU Make is available:

```bash
make phase2-check
```

The full runner executes the golden-model, scoreboard, coverage-semantics and
runner-validation tests, Phase 1 regression, all directed cocotb scenarios,
the full random matrix, the six black-box-only portability runs, and the
coverage/counting/validation gates. Detailed logs and build products go to
ignored `reports/generated/phase2/full/`.

## Gate summary

| Gate | Observed result |
| --- | --- |
| Frozen baseline RTL hashes | PASS — 4/4 unchanged |
| Golden-model unit tests | PASS — 49 passed |
| Scoreboard infrastructure self-tests | PASS — 10 passed |
| Coverage-semantics tests | PASS — 8 passed |
| Runner fail-closed validation tests | PASS — 34 passed |
| Phase 1 directed regression | PASS — 26/26 checks |
| White-box directed cocotb scenarios | PASS — 15/15 runs |
| Constrained-random scenarios | PASS — 15/15 runs |
| Randomized reset scenarios (extra, excluded from 15,000 target) | PASS — 6/6 runs |
| Black-box-only portability scenarios (extra, excluded from required coverage) | PASS — 6/6 runs |
| Random accepted transactions | **15,000** (3 depths × 5 seeds × 1,000) |
| Transaction accounting | PASS — accepted = completed + flushed, outstanding 0 in every case |
| Required functional coverage (white-box acceptance runs only) | **73/73 bins hit**, none uncovered |
| Performance contract | PASS at depths 1, 3, 4 |
| Overall local verdict | **PASS** |

The 36 white-box acceptance runs accepted 17,103 transactions, completed
17,045, flushed 58, and left 0 outstanding. Six additional black-box-only
portability runs accepted 102 = 99 completed + 3 flushed. Across all 42
cocotb runs: 17,205 accepted = 17,144 completed + 61 flushed, 0 outstanding.
The 15,000 minimum count includes only the reset-free `random-regression`
runs.

## Directed cocotb runs

| Scenario | Depth 1 | Depth 3 | Depth 4 |
| --- | --- | --- | --- |
| `directed-arithmetic` (24 vectors) | PASS | PASS | PASS |
| `directed-streaming` (accepted/completed) | 40/40 | 44/44 | 47/47 |
| `directed-reset` (accepted/completed/flushed) | 12/5/7 | 14/5/9 | 15/5/10 |
| `short-reset-pulse` (accepted/completed) | 1/1 | 1/1 | 1/1 |
| `performance` (accepted/completed) | 17/17 | 19/19 | 20/20 |

Every run ended with outstanding = 0 and was checked by the black-box
protocol checker, scoreboard, transaction accountant, and white-box cycle
invariants.

### Black-box-only portability runs

These representative runs used `PHASE2_HARNESS_MODE=blackbox` and had
`whitebox_checks=0`; they did not access RTL internal signals. They are
recorded in `blackbox_only_runs` and excluded from the required coverage
aggregation.

| Scenario | Depth | Accepted | Completed | Flushed |
| --- | ---: | ---: | ---: | ---: |
| blackbox-arithmetic | 1 | 8 | 8 | 0 |
| blackbox-streaming | 1 | 24 | 23 | 1 |
| blackbox-arithmetic | 3 | 8 | 8 | 0 |
| blackbox-streaming | 3 | 26 | 25 | 1 |
| blackbox-arithmetic | 4 | 8 | 8 | 0 |
| blackbox-streaming | 4 | 28 | 27 | 1 |

## Constrained-random regression

Seeds: `1103, 2207, 3301, 4409, 5519` at every depth. Every run accepted
exactly 1,000 inputs; all 1,000 completed. Attempted = accepted = 1,000 and
flushed = 0 for every run.

| FIFO depth | Seed | Cycles | Accepted | Completed | Flushed | Outstanding | Max outstanding |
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

### Extra randomized reset runs

Each run used three randomized reset episodes and targeted 300 accepted
transactions. Reset timing was randomized by seed and deferred until
outstanding work existed, so all three episodes in every run flushed active
transactions.

| Depth | Seed | Cycles | Accepted | Completed | Flushed | Outstanding | Reset (cycle: flushed) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 9103 | 683 | 300 | 296 | 4 | 0 | 42:1, 72:1, 133:2 |
| 1 | 9209 | 652 | 300 | 295 | 5 | 0 | 33:1, 84:1, 120:3 |
| 3 | 9103 | 665 | 300 | 294 | 6 | 0 | 42:1, 72:1, 133:4 |
| 3 | 9209 | 639 | 300 | 295 | 5 | 0 | 33:1, 84:1, 120:3 |
| 4 | 9103 | 666 | 300 | 293 | 7 | 0 | 42:1, 72:1, 133:5 |
| 4 | 9209 | 633 | 300 | 295 | 5 | 0 | 33:1, 84:1, 120:3 |

## Functional coverage

Definitions were fixed in `verification/cocotb/coverage.py` before the final
regression, then corrected under DV-01/DV-02. **73/73 required bins were hit;
no required bin was left uncovered.** Counts below are actual aggregated
observation counts from the 36 white-box acceptance runs, not percentages
fabricated from test intent.

| Group | Bins hit | Aggregate hits |
| --- | ---: | ---: |
| Arithmetic inputs and results | 31/31 | 352,534 |
| Configuration (depth 1/3/4) | 3/3 | 36 |
| Cross coverage | 12/12 | 23,776 |
| Black-box protocol | 9/9 | 85,055 |
| White-box protocol/state | 10/10 | 150,338 |
| Reset scenarios | 8/8 | 241 |

Per-bin counts and descriptions are in [coverage.json](coverage.json).
RTL code coverage was **not collected**; these are functional coverage bins,
not a line/branch/toggle coverage percentage.

Corrected sampled input-event bins (all required):

- `protocol.blackbox.input_accepted` — `in_valid=1` and `in_ready=1`: 17,103.
- `protocol.blackbox.source_bubble` — `in_valid=0` on a non-reset cycle:
  21,861. Replaces the old gap-derived `input_bubble` bin.
- `protocol.blackbox.input_blocked_by_dut` — DUT backpressure from
  `in_valid=1` and `in_ready=0`: 5,717.
- `protocol.blackbox.continuous_input` — accepts on consecutive non-reset
  cycles: 10,075.

Pair-sum maximum/minimum bins now consider either lane pair (0+1 or 2+3);
their corrected aggregate hits are 465 and 447. Both pair orientations are
served by the original and swapped directed boundary vectors at every depth.
The old/new definition delta and full justification are in
[docs/PHASE2_REVIEW.md](../../docs/PHASE2_REVIEW.md).

## Performance contract

Behavioral cycle results (not physical timing):

| Metric | Depth 1 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: |
| Input acceptance to first `out_valid` | 2 cycles | 2 cycles | 2 cycles |
| Input acceptance to output acceptance | 3 cycles | 3 cycles | 3 cycles |
| Continuous input II | 1 cycle | 1 cycle | 1 cycle |
| Continuous output II (after warm-up) | 1 cycle | 1 cycle | 1 cycle |
| Maximum outstanding | 3 | 5 | 6 |
| Controlled stall duration | 10 cycles | 10 cycles | 10 cycles |
| Recovery: first output accept | release edge | release edge | release edge |
| Recovery output II | 1 cycle | 1 cycle | 1 cycle |

The continuous checks covered 12 transactions at each depth, all with
3-cycle latency. The testbench observed `out_valid` high after the
acceptance cycle + 2, and accepted the output at acceptance cycle + 3.

## Simulator and toolchain

- Icarus Verilog 14.0 devel (`s20260301-1708-geb2f75a2a-dirty`) — cocotb RTL
  simulator for every Phase 2 run.
- cocotb 2.1.0, CPython 3.12.14.
- Verilator 5.055 devel — lint/elaboration only. Native Windows cocotb +
  Verilator is blocked (no `cocotbvpi_verilator.dll`, Unix-only runner link
  flags, no `verilator.exe`); see [PHASE1_REVIEW.md](../../docs/PHASE1_REVIEW.md).
- Yosys 0.72+113 — Phase 1 generic synthesis/elaboration check.

All tools came from the pinned `.tools` environment. No new dependency was
added; the golden model and runner use the standard library plus the
already-pinned cocotb/pytest.
