# SiliconPilot-V

**A hardware-first RTL engineering project and hands-on learning platform.**

SiliconPilot-V is rebuilding around a real, synthesizable digital accelerator:
a four-lane signed INT8 streaming dot-product engine. RTL design, computer
architecture, functional and formal verification, synthesis, timing analysis,
and reproducible experiments are the primary work. AI-assisted RTL diagnosis
and repair are a later, secondary differentiator built on that foundation.

> **Current status: Phase 0 — repository reinitialized for human review
> (2026-12-23).** No accelerator RTL has been implemented. No reference model,
> accelerator test suite, formal property, synthesis result, timing result,
> mutation benchmark, or AI repair result exists yet.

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

## Proposed MVP scope — not yet approved

The initial hardware target is a single-clock streaming accelerator with:

- four pairs of signed INT8 operands and four signed multipliers;
- a full-precision signed 18-bit dot-product result;
- a pipelined datapath targeting one accepted transaction per cycle when
  there is no backpressure;
- ready/valid input and output handshakes;
- synchronous FIFO buffering with correct backpressure and reset behavior; and
- synthesizable SystemVerilog in one clock domain.

Operand delivery, exact port widths, pipeline structure, FIFO placement and
depth, reset polarity, and other microarchitecture choices remain open for
human review. See [SPEC.md](docs/SPEC.md) for proposed requirements and
[ARCHITECTURE.md](docs/ARCHITECTURE.md) for alternatives and decision points.

Asynchronous FIFOs, multi-clock CDC, full AXI integration, systolic arrays,
and complex multi-agent systems are outside the MVP.

## Status at a glance

| Area | Phase 0 status | Evidence or next gate |
| --- | --- | --- |
| Repository and docs | Reorganized and awaiting review | This README and [PHASE0_REPORT.md](docs/PHASE0_REPORT.md) |
| Development infrastructure | Added and smoke-checked; CI defined but not yet executed on GitHub | [DEVELOPMENT.md](docs/DEVELOPMENT.md) |
| Accelerator RTL | Not implemented | Phase 1, after design approval |
| Reference model | Not implemented | Phase 2 |
| Accelerator verification | Not implemented | Phase 2 |
| Formal properties and mutations | Not implemented | Phase 3 |
| AI diagnosis and repair | Not implemented | Phase 4 |
| Synthesis, timing, experiments, release | Not performed | Phase 5 |

The trivial EDA probes in [verification/smoke](verification/smoke) only check
that installed tools work. They are **not** accelerator verification.

## Repository map

```text
.
├── README.md                  Project overview and current status
├── docs/                      Specification, architecture, roadmap, development guide
│   ├── learning/              Learning notes and the per-phase learning contract
│   ├── archive/               Superseded proposal, retained for history
│   └── PHASE0_REPORT.md       Audit, toolchain evidence, and review handoff
├── rtl/                       Future synthesizable accelerator RTL
├── verification/              Future accelerator verification; Phase 0 checks live here
├── reference/                 Future bit-accurate Python reference model
├── formal/                    Future formal properties and harnesses
├── synthesis/                 Future synthesis scripts and timing constraints
├── benchmarks/                Future RTL mutation benchmarks
├── holdout/                   Future independent evaluation tests
├── agent/                     Future AI diagnosis and repair code
├── experiments/               Future reproducible experiment definitions
├── reports/                   Curated and generated evidence; empty of DUT results
├── scripts/                   Repository, toolchain-check, and smoke-test automation
├── .github/workflows/ci.yml   Python checks and EDA tool smoke checks
├── Makefile                   Task runner for Linux, WSL, and CI
├── pyproject.toml             Pytest configuration
└── requirements-dev.txt       Pinned Python development dependencies
```

Each future-work area has a README explaining its scope. There are no empty
placeholder modules pretending to be implementations. No license file is
committed because a license has not been selected.

## Start with these documents

| Document | Purpose |
| --- | --- |
| [docs/SPEC.md](docs/SPEC.md) | Proposed hardware requirements, open decisions, and future acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Hardware concepts, architectural alternatives, and the Phase 1 approval gate |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase 0–5 sequence, evidence required at each gate, and target date |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Tool compatibility, setup, task runner, conventions, and CI scope |
| [docs/learning/README.md](docs/learning/README.md) | How concepts, tradeoffs, approvals, implementation, and reflection fit together |
| [docs/PHASE0_REPORT.md](docs/PHASE0_REPORT.md) | Repository audit, toolchain smoke results, limitations, and review checklist |

The previous proposal is retained as a **non-authoritative** historical
document at [docs/archive/proposal-v0.md](docs/archive/proposal-v0.md).
Where the old plan conflicts with the restarted scope, the archived plan does
not govern.

## Quick development checks

Create a Python 3.12 virtual environment, install the pinned dependencies, and
run the infrastructure checks:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
make check
```

On Windows PowerShell, invoke the virtual-environment interpreter directly if
`make` is unavailable:

```powershell
.\.venv\Scripts\python.exe scripts\check_repository.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\check_toolchain.py --require python
```

If EDA tools are installed and on `PATH`, `make smoke-required` runs the four
trivial Verilator, Icarus Verilog, Yosys, and SymbiYosys probes. The smoke run
requires no accelerator RTL and produces no hardware verification claim.

## Status language and working rules

Documents distinguish **proposed** requirements, **approved** decisions,
**implemented** functionality, **verified** functionality, and **future**
work. A design is not approved until recorded in the specification or
architecture decision log after human review. Passing a tool probe or a
repository test is not hardware verification.

Major microarchitecture decisions are not made silently. Phase 1 starts only
after the decisions listed in [ARCHITECTURE.md](docs/ARCHITECTURE.md) are
reviewed. The project stops at Phase 0 pending that review.

## License

A license has not been selected. No open-source license is granted by this
repository yet. License selection is a human decision before public release.
