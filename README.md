# SiliconPilot-V

**A hardware-first RTL engineering project and hands-on learning platform.**

SiliconPilot-V is built around a real, synthesizable digital accelerator: a
four-lane signed INT8 streaming dot-product engine. RTL design, computer
architecture, functional and formal verification, synthesis, timing analysis,
and reproducible experiments are the primary work. AI-assisted RTL diagnosis
and repair are a later, secondary differentiator built on that foundation.

> **Current status: Phase 2 is approved and frozen as
> `v0.2.0-functional-dv`. Phase 3A.1 is approved, committed as
> `ce91d8b3015f73ae316fb41414eaef2aca414daa`, fast-forward merged to `main`,
> and validated by its new main-branch GitHub Actions Run #11 (2026-12-26).**
> The Phase 1 RTL remains frozen and unchanged. Phase 3A.1 adds a FIFO-only
> formal environment for
> the actual `rtl/sync_fifo.sv`: F01–F08 safety properties and strengthening
> invariants were proven for depths 1, 3, and 4 at data width 18; all 17 cover
> labels (51 configuration-specific goals) were reached. The environment also
> has 40 preserved VCD witnesses, 29 formal-automation tests, and a fail-closed
> structured result validator. Phase 3A.1 itself does not prove top-level
> behavior or full FIFO data ordering; the separate Phase 3A.2 local work now
> addresses top-level safety and conditional timing. Mutations, AI repair,
> independent holdout, and synthesis/timing analysis remain future work.

Phase 3A.1's feature branch `phase3a-fifo-formal` is preserved at the same
commit as `main`. Its feature-branch CI Run #10 and new main-branch Run #11
both passed all three jobs. Phase 3A.2 top-level formal work is locally
validated on branch `phase3a2-top-formal`. Independent review returned
CONDITIONAL PASS; findings FV-04–FV-06 are corrected and revalidated in the
corrected v2 evidence set, which awaits independent re-review. It is not
committed, pushed, or merged. See
[PHASE3A_TOP_REPORT.md](docs/PHASE3A_TOP_REPORT.md) and
[PHASE3A_TOP_REVIEW.md](docs/PHASE3A_TOP_REVIEW.md).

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
| Repository and documentation | Phases 0–2 finalized; Phase 3A.1 approved, merged, and hosted-CI validated | [PHASE3A_FIFO_REVIEW.md](docs/PHASE3A_FIFO_REVIEW.md), [PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md), [PHASE2_REPORT.md](docs/PHASE2_REPORT.md) |
| Local EDA environment | Persistent hash-pinned `.tools` environment on this host | [DEVELOPMENT.md](docs/DEVELOPMENT.md), [toolchain.json](toolchain.json) |
| Accelerator RTL | Frozen at baseline; unchanged by Phases 2 and 3A.1 | [PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md) |
| Phase 1 directed verification | 26/26 checks pass | [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Independent golden model | Implemented; 49 unit tests pass | [reference/README.md](reference/README.md) |
| Phase 2 functional verification | **Approved and frozen:** local PASS with 15,000 randomized accepted/completed transactions, 73/73 corrected coverage bins, directed/performance/reset and 6 black-box-only runs pass | [reports/phase2/README.md](reports/phase2/README.md), [regression_results.json](reports/phase2/regression_results.json), [PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) |
| Phase 3A.1 FIFO formal verification | **Approved, merged, and main CI Run #11 PASS:** F01–F08 plus S01–S12 proven at depths 1/3/4 (width 18); all 51 cover goals reached; 40 VCD witnesses | [PHASE3A_FIFO_REVIEW.md](docs/PHASE3A_FIFO_REVIEW.md), [PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md), [results.json](reports/phase3a/fifo/results.json) |
| Phase 3A.2 top-level formal verification | **Local PASS after FV-04–FV-06 corrections, pending independent re-review:** T01–T10 and TS01–TS12 at `FIFO_DEPTH` 1/3/4, including separate conditional timing tasks; 84/84 cover goals reached; fail-closed evidence | [PHASE3A_TOP_REPORT.md](docs/PHASE3A_TOP_REPORT.md), [PHASE3A_TOP_REVIEW.md](docs/PHASE3A_TOP_REVIEW.md), [results.json](reports/phase3a/top/results.json), [review ZIP v2](SiliconPilot-V_Phase3A2_Review_v2.zip) |
| Mutations, Phase 3A.3 data ordering, and later Phase 3 work | Not implemented; requires separate authorization | Later Phase 3 |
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
│   ├── PHASE3A_FIFO_REPORT.md FIFO formal environment, proof/cover results and limits
│   ├── PHASE3A_FIFO_REVIEW.md Review FV-01–FV-03 disposition and corrected revalidation
│   ├── PHASE3A_TOP_REPORT.md  Top-level T01–T10/TS01–TS12, timing, evidence and limits
│   ├── PHASE3A_TOP_REVIEW.md  Conditional-PASS findings FV-04–FV-06 and corrected revalidation
│   ├── learning/              Worked learning notes, including Phases 3A.1/3A.2
│   └── archive/               Superseded proposal, retained for history
├── rtl/                       Frozen approved synthesizable RTL
├── reference/                 Independent Python golden model and package
├── verification/              Cocotb framework, unit tests, Phase 1 tests, smoke
├── formal/fifo/               Phase 3A.1 FIFO formal wrapper, sby tasks, docs
├── formal/top/                Phase 3A.2 actual-top safety/timing harness and automation
├── synthesis/                 Future synthesis scripts and timing constraints
├── benchmarks/                Future RTL mutation benchmarks
├── holdout/                   Reserved independent holdout policy
├── agent/                     Future AI diagnosis and repair code
├── experiments/               Future reproducible experiment definitions
├── reports/                   Phase 1, Phase 2, Phase 3A.1 and local Phase 3A.2 evidence
├── scripts/                   Setup, environment, RTL validation, runners, checks
├── toolchain.json             Pinned Windows EDA archives and SHA-256 digests
├── .github/workflows/ci.yml   Python checks, EDA smoke, Phase 1/2, FIFO formal and top-level formal jobs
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
| [docs/PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md) | Phase 3A.1 FIFO formal verdict, assumptions, F01–F08/S01–S12 proof results, covers, witnesses, validation and limits |
| [docs/PHASE3A_FIFO_REVIEW.md](docs/PHASE3A_FIFO_REVIEW.md) | Phase 3A.1 review findings FV-01–FV-03, correction details, and corrected local revalidation results |
| [docs/PHASE3A_TOP_REPORT.md](docs/PHASE3A_TOP_REPORT.md) | Phase 3A.2 local actual-top formal report: property matrix, proofs, covers, regressions, evidence and limitations |
| [docs/PHASE3A_TOP_REVIEW.md](docs/PHASE3A_TOP_REVIEW.md) | Phase 3A.2 independent review corrections: FV-04 witness completeness, FV-05 cover semantics, FV-06 per-property XML validation and revalidation |
| [docs/learning/phase-02-functional-verification.md](docs/learning/phase-02-functional-verification.md) | Worked explanation of golden model, cocotb scheduling, driver/monitor/scoreboard, coverage, and failure reproduction |
| [docs/learning/phase-03a-fifo-formal.md](docs/learning/phase-03a-fifo-formal.md) | Worked explanation of assertions/assumptions/covers, BMC, k-induction, strengthening invariants, vacuity and solver limits |
| [docs/learning/phase-03a-top-formal.md](docs/learning/phase-03a-top-formal.md) | Ghost accounting, why it is not data ordering, stalls/recovery, conditional timing, sampled edges, induction and counterexample reading |
| [reports/phase2/README.md](reports/phase2/README.md) | Phase 2 evidence tables, per-seed results, coverage, performance, and reproduction commands |
| [reports/phase3a/fifo/README.md](reports/phase3a/fifo/README.md) | Phase 3A.1 formal task table, runtime, cover steps, witness index and reproduced commands |
| [reports/phase3a/top/README.md](reports/phase3a/top/README.md) | Phase 3A.2 formal task table, runtime, cover/witness index, evidence validation and reproduction |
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
make formal-fifo-check
make formal-top-check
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
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
.\.venv\Scripts\python.exe scripts\run_phase3a_top_formal.py --all
```

`run_phase2_tests.py --quick` runs the unit gates and a short cocotb random
smoke. `--full` runs the acceptance regression: 49 golden-model tests, 10
scoreboard self-tests, 8 coverage-semantics tests, 34 runner-validation tests,
Phase 1 26 checks, 15 white-box directed cocotb runs, 15 reset-free
randomized runs (3 depths × 5 seeds × 1,000 accepted), six extra randomized
reset runs, six black-box-only portability runs, and the corrected 73-bin
coverage gate.

`run_phase3a_fifo_formal.py --mode {bmc,prove,cover,all}` runs the FIFO
formal task matrix through `sby` and emits structured, fail-closed evidence;
`all` is the Phase 3A.1 formal closure command. Its 29 synthetic validation
tests also run as part of `python -m pytest`.

`run_phase3a_top_formal.py --all` is the Phase 3A.2 top-level closure command;
`--baseline-check` verifies the approved baseline and immutable tag evidence.
Its automated validation tests run as part of `python -m pytest`.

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
addressed review findings DV-01–DV-04 locally, is approved and frozen as
`v0.2.0-functional-dv`, and did not modify the hardware contract or frozen
RTL. Phase 3A.1 is an approved, merged FIFO-only formal subset with successful
hosted feature and main-branch CI. Phase 3A.2 top-level formal work is local
and its FV-04–FV-06 correction set is pending independent re-review; mutations,
AI repair, holdout, and timing/PPA remain not started.

## License

A license has not been selected. No open-source license is granted by this
repository yet. License selection is a human decision before public release.
