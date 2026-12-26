# Verification

This area contains the Phase 2 independent functional verification framework.
The approved hardware contract is [SPEC.md](../docs/SPEC.md); the Phase 2
results and limits are in [PHASE2_REPORT.md](../docs/PHASE2_REPORT.md), with
review corrections in [PHASE2_REVIEW.md](../docs/PHASE2_REVIEW.md). The
separate Phase 3A.1 FIFO formal environment and evidence are in
[formal/fifo/](../formal/fifo/README.md) and
[PHASE3A_FIFO_REPORT.md](../docs/PHASE3A_FIFO_REPORT.md), with review
corrections in [PHASE3A_FIFO_REVIEW.md](../docs/PHASE3A_FIFO_REVIEW.md).

## Structure

```text
verification/
├── unit/
│   ├── test_golden_model.py   Independent reference-model tests
│   ├── test_scoreboard.py     Scoreboard failure-detection self-tests
│   └── test_coverage.py       Coverage-semantics and pair-sum-symmetry tests
├── infrastructure/
│   ├── test_repository.py     Required-file/hygiene checks
│   ├── test_runner_validation.py  Synthetic XML/JSON fail-closed tests
│   └── test_fifo_formal_automation.py  Synthetic FIFO formal-summary fail-closed tests
├── cocotb/
│   ├── harness.py             Cycle orchestration and result/failure capture
│   ├── clock_reset.py         Clock/reset setup helpers
│   ├── input_driver.py        Ready/valid input driver
│   ├── output_ready.py        Output-ready controller
│   ├── monitors.py            Input/output transaction monitors
│   ├── scoreboard.py          Queue-based golden-result scoreboard
│   ├── accounting.py          Accepted/completed/flushed/outstanding ledger
│   ├── protocol.py            Black-box ready/valid protocol checker
│   ├── invariants.py          White-box occupancy/pointers/hold/reset checks
│   ├── stimulus.py            Seeded constrained-random traffic plans
│   ├── coverage.py            Explicit functional coverage bins/collector
│   ├── sampling.py            ReadOnly-phase external/internal snapshots
│   ├── errors.py              Failure categories and exceptions
│   ├── reporting.py           JSON result/failure helpers
│   ├── result_validation.py   Fail-closed runner/JUnit/JSON validation
│   ├── metadata.py            Frozen baseline hashes and reproduction text
│   ├── test_helpers.py        Short directed-test helpers
│   └── tests/
│       ├── test_blackbox.py   Pin-only black-box portability scenarios
│       ├── test_directed.py   Arithmetic, streaming, reset, performance
│       └── test_random.py     Constrained-random and random-reset scenarios
├── directed/                  Preserved Phase 1 SystemVerilog source tests
└── smoke/                     Preserved Phase 0 tool-operation probes
```

## How the checks fit together

- **Golden model:** pure Python under `reference/siliconpilot_ref`; independent
  exact integer arithmetic with strict encoding/shape validation.
- **Cocotb driver/monitor separation:** the input driver drives at falling
  edges and holds valid/data until an actual handshake. Monitors only score
  accepted transfers sampled at the pre-edge `ReadOnly` point; the scoreboard
  derives expected results from those actual accepted inputs.
- **Scheduling:** stimulus changes at falling edges; the pre-edge snapshot is
  taken after `ReadOnly` before the rising edge; post-edge state is sampled
  after the next `ReadOnly`. This avoids active-region races and does not rely
  on post-NBA values for the current handshake.
- **Black-box checking:** scoreboard order/data, protocol stability/masking,
  accounting, draining, timeouts, and performance-contract cycles.
- **White-box checking:** cycle-edge occupancy, FIFO count/pointer bounds,
  hold-under-stall, and reset state, kept separate from the black-box
  scoreboard.
- **Coverage:** 73 corrected required functional bins in `coverage.py`;
  arithmetic, black-box protocol, white-box protocol/state, reset, and
  depth-based cross coverage. Input events use sampled `in_valid`/`in_ready`
  (accepted input, source bubble, DUT input backpressure, continuous input);
  pair-sum extrema check both lane pairs. No RTL code coverage is claimed.
- **Black-box-only mode:** `CocotbHarness(mode="blackbox")` /
  `PHASE2_HARNESS_MODE=blackbox` never accesses internal signals, reports
  zero white-box checks, and collects only pin-level coverage. The full
  acceptance regression remains white-box and requires positive white-box
  checks for every acceptance run.
- **Fail-closed runner validation:** each case requires runner-return path,
  valid JUnit XML, valid custom JSON, expected test identity/count, no
  failed/errored/skipped tests, and matching scenario/depth/seed/target/mode
  metadata before PASS.
- **Random:** seeded constrained plans randomize operands (boundary-biased),
  input bubbles, output ready/burst behavior and continuous periods.
- **Formal automation validation:** 29 synthetic tests exercise the separate
  Phase 3A.1 FIFO formal result validator (missing/incomplete/contradictory
  evidence, truncated/partially missing BMC and basecase steps, missing success
  markers, wrong basecase depth, invalid induction step, engine evidence
  contradictions, covers, witnesses, instrumentation and vacuity).
  They are infrastructure tests, not solver evidence; the solver evidence is
  the nine tasks recorded in `reports/phase3a/fifo/results.json`.
- **Failure artifacts:** each failed cocotb test writes structured context
  (including last handshake samples, reset history, accepted history, expected/
  actual where available, tool versions, and a reproduction command) to
  ignored generated output. Voluntary `--waves` produces an FST for a single
  run.

## Commands

From the repository after setting up `.venv` and the pinned `.tools`
environment:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --quick
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --full
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only random-regression --depth 4 --seed 5519
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only directed-arithmetic --depth 4
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only blackbox-streaming --depth 4
```

GNU Make equivalents: `make phase2-smoke`, `make phase2-check`, and
`make phase2-repro DEPTH=3 SEED=2207 SCENARIO=random-regression`.
`make phase1-check` remains the independent SystemVerilog bring-up
regression, and the full Phase 2 runner invokes it as a gate.
Phase 3A.1 formal equivalents are `make formal-fifo-bmc`,
`make formal-fifo-prove`, `make formal-fifo-cover`, and
`make formal-fifo-check`.

## Scope limits

Phase 2 is directed and constrained-random simulation against an independent
Python golden model. It is not formal proof, exhaustive verification, RTL
code coverage, holdout evaluation, or timing/PPA analysis. Independent
holdout remains reserved for later AI repair evaluation; see
[`holdout/README.md`](../holdout/README.md).

Phase 3A.1 adds FIFO-only formal safety/cover evidence for width 18 and
depths 1/3/4. It is not a top-level proof, full FIFO data-order proof,
mutation benchmark, or timing/PPA signoff.
