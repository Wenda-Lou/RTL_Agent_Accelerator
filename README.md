# SiliconPilot-V

**A hardware-first RTL engineering project and hands-on learning platform.**

SiliconPilot-V is built around a real, synthesizable digital accelerator: a
four-lane signed INT8 streaming dot-product engine. RTL design, computer
architecture, functional and formal verification, synthesis, timing analysis,
and reproducible experiments are the primary work. AI-assisted RTL diagnosis
and repair are a later, secondary differentiator built on that foundation.

> **Current status: Phase 2 — review corrections applied; local revalidation
> PASS, awaiting human approval (2026-12-23).** The independent review
> returned CONDITIONAL PASS with findings DV-01–DV-04. The corrections are
> recorded in [docs/PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md). The Phase 1 RTL
> remains frozen. Phase 2 has a pure-Python golden model, reusable cocotb
> framework, directed and constrained-random regressions, 15,000 accepted
> randomized transactions, six black-box-only portability runs, and 73/73
> corrected required functional coverage bins. Formal verification, mutation
> benchmarks, AI repair, independent holdout, and timing analysis remain
> future work.

The Phase 2 work is on local branch `phase2-functional-verification` and has
not been committed or pushed. Hosted CI has not been run for this modified
workflow.

## Project objective

The project should demonstrate strong conventional hardware engineering:

- synthesizable SystemVerilog and a clear digital microarchitecture;
- signed fixed-point arithmetic and pipelining;
- ready/valid streaming, synchronous FIFO behavior, and backpressure;
- directed, randomized, formal, and independent holdout verification;
- synthesis and static timing analysis with stated assumptions; and
- reproducible engineering experiments, including measured AI repair work.

The target MVP completion date is **March 2027**. The schedule is flexible and
does not override engineering quality.

## Approved and implemented Phase 1 design

D-01 through D-07 were approved by the project owner on 2026-12-23. D-08
(technology-specific synthesis target and timing constraints) remains
deferred to Phase 5.

- 64-bit packed input: four signed `x` bytes in `in_data[31:0]` followed by
  four signed `w` bytes in `in_data[63:32]`, lane `i` at byte `8*i`.
- Four signed INT8 multipliers and a two-stage compute pipeline:
  registered signed 16-bit products, then a balanced adder tree with signed
  17-bit pair sums and a registered signed 18-bit result.
- Signed 18-bit full-precision output; no saturation, truncation, or `tlast`.
- Ready/valid handshakes with global stall of the two compute stages and an
  independent synchronous output FIFO, default depth 4.
- Active-low synchronous reset that flushes all in-flight transactions.
- Fixed four-lane architecture; the reusable FIFO has parameterized data
  width and depth, supporting depth 1 and positive non-power-of-two depths.
- Exact handshake latency of **3 clock cycles**; `out_valid` first appears
  **2 cycles** after input acceptance; the no-backpressure initiation
  interval is **1 cycle**.

Exact ports, packing, timing behavior, and reset/FIFO contracts are in
[SPEC.md](docs/SPEC.md); implementation rationale and module descriptions are
in [ARCHITECTURE.md](docs/ARCHITECTURE.md). Asynchronous FIFOs, multi-clock
CDC, full AXI integration, systolic arrays, and complex multi-agent systems
remain outside the MVP.

## Status at a glance

| Area | Current status | Evidence or next gate |
| --- | --- | --- |
| Repository and documentation | Phases 0–2 documented; Phase 2 review corrections awaiting human approval | [PHASE2_REPORT.md](docs/PHASE2_REPORT.md), [PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md), [PHASE1_REVIEW.md](docs/PHASE1_REVIEW.md) |
| Local EDA environment | Persistent hash-pinned `.tools` environment on this host | [DEVELOPMENT.md](docs/DEVELOPMENT.md), [toolchain.json](toolchain.json) |
| Accelerator RTL | Frozen at baseline; unchanged by Phase 2 | [PHASE2_REPORT.md](docs/PHASE2_REPORT.md) |
| Phase 1 directed verification | 26/26 checks pass | [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Independent golden model | Implemented; 49 unit tests pass | [reference/README.md](reference/README.md) |
| Phase 2 functional verification | **Local PASS after review corrections:** 15,000 randomized accepted/completed transactions, 73/73 corrected coverage bins, directed/performance/reset and 6 black-box-only runs pass | [reports/phase2/README.md](reports/phase2/README.md), [regression_results.json](reports/phase2/regression_results.json), [PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) |
| Formal properties and mutations | Not implemented | Phase 3 |
| AI diagnosis, repair, and independent holdout | Not implemented; holdout policy reserved | Phase 4 |
| Technology-specific synthesis, timing, release | Not performed; generic Yosys check only | Phase 5 |

The Phase 1 directed tests and Phase 2 cocotb tests are public development
evidence, not formal proof, RTL code coverage, independent holdout, or timing
signoff. The Verilator baseline remains the lint/elaboration tool; cocotb RTL
simulation uses Icarus because native Windows cocotb+Verilator is unsupported
in the pinned environment (see [PHASE1_REVIEW.md](docs/PHASE1_REVIEW.md)).

## Repository map

```text
.
├── README.md                  Project overview and current status
├── docs/                      Specification, architecture, roadmap, development guide
│   ├── PHASE0_REPORT.md       Historical Phase 0 audit and review handoff
│   ├── PHASE1_REPORT.md       Phase 1 implementation and directed evidence
│   ├── PHASE1_REVIEW.md       Independent review and preflight audit
│   ├── PHASE2_REPORT.md       Phase 2 implementation, results, and limitations
│   ├── PHASE2_REVIEW.md       Review findings DV-01–DV-04, corrections, revalidation
│   ├── learning/              Worked learning notes, including Phase 2
│   └── archive/               Superseded proposal, retained for history
├── rtl/                       Frozen approved synthesizable RTL
├── reference/                 Independent Python golden model and package
├── verification/              Cocotb framework, unit tests, Phase 1 tests, smoke
├── formal/                    Future formal properties and harnesses
├── synthesis/                 Future synthesis scripts and timing constraints
├── benchmarks/                Future RTL mutation benchmarks
├── holdout/                   Reserved independent holdout policy
├── agent/                     Future AI diagnosis and repair code
├── experiments/               Future reproducible experiment definitions
├── reports/                   Phase 1 and Phase 2 curated evidence plus generated output
├── scripts/                   Setup, environment, RTL validation, runners, checks
├── toolchain.json             Pinned Windows EDA archives and SHA-256 digests
├── .github/workflows/ci.yml   Python checks, EDA smoke, Phase 1 and Phase 2 checks
├── Makefile                   Task runner for Linux, WSL, and CI
├── pyproject.toml             Pytest configuration
└── requirements-dev.txt       Pinned Python development dependencies
```

`.tools/` is the ignored persistent local toolchain directory. No license file
is committed because a license has not been selected.

## Start with these documents

| Document | Purpose |
| --- | --- |
| [docs/SPEC.md](docs/SPEC.md) | Normative approved hardware contract: ports, arithmetic, FIFO/reset rules, latency, II |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Approved microarchitecture, module responsibilities, control signals, rationale |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase 0–5 sequence, evidence required at each gate, and target date |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Pinned toolchain setup, task runner, verification commands, conventions, CI |
| [docs/PHASE1_REVIEW.md](docs/PHASE1_REVIEW.md) | Independent static-review dispositions R-01–R-07 and testbench source audit |
| [docs/PHASE2_REPORT.md](docs/PHASE2_REPORT.md) | Phase 2 verdict, architecture, results, accounting, coverage, limitations, review checklist |
| [docs/PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) | Independent review findings, DV-01–DV-04 correction evidence, coverage delta, final local verdict |
| [docs/learning/phase-02-functional-verification.md](docs/learning/phase-02-functional-verification.md) | Worked explanation of golden model, cocotb scheduling, driver/monitor/scoreboard, coverage, and failure reproduction |
| [reports/phase2/README.md](reports/phase2/README.md) | Phase 2 evidence tables, per-seed results, coverage, performance, and reproduction commands |
| [docs/learning/README.md](docs/learning/README.md) | Learning contract and index of worked notes |

The previous proposal is retained as a **non-authoritative** historical
document at [docs/archive/proposal-v0.md](docs/archive/proposal-v0.md).

## Quick development checks

Linux/WSL with the pinned OSS CAD Suite tools on `PATH`:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
make check
make phase1-check
make phase2-smoke
make phase2-check
```

Windows PowerShell, using the hash-pinned `.tools` environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement requirements-dev.txt
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --quick
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --full
```

`run_phase2_tests.py --quick` runs the unit gates and a short cocotb random
smoke. `--full` runs the acceptance regression: 49 golden-model tests, 10
scoreboard self-tests, 8 coverage-semantics tests, 34 runner-validation tests,
Phase 1 26 checks, 15 white-box directed cocotb runs, 15 reset-free
randomized runs (3 depths × 5 seeds × 1,000 accepted), six extra randomized
reset runs, six black-box-only portability runs, and the corrected 73-bin
coverage gate.

Single-case reproduction, for example:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only random-regression --depth 4 --seed 5519 --accepted 1000
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only directed-reset --depth 3 --waves
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only blackbox-streaming --depth 4
```

Generated logs/build products and failure artifacts stay in ignored
`reports/generated/phase2/`; curated JSON and evidence summaries are in
`reports/phase2/`. `make phase2-repro DEPTH=3 SEED=2207 SCENARIO=random-regression`
is the task-runner single-case form.

## Status language and working rules

Documents distinguish **proposed** requirements, **approved** decisions,
**implemented** functionality, **verified** functionality, and **future**
work. A design is not approved until recorded in the specification or
architecture decision log after human review. Passing a tool probe, lint run,
directed test, or constrained-random regression is not formal proof or full
verification closure.

D-01 through D-07 are approved and implemented in Phase 1. D-08 remains
pending for Phase 5. Phase 2 passed its local functional-verification gate,
addressed review findings DV-01–DV-04 locally, and did not modify the
hardware contract or frozen RTL. Phase 3 must not begin until the Phase 2
report and [PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) are accepted.

## License

A license has not been selected. No open-source license is granted by this
repository yet. License selection is a human decision before public release.
