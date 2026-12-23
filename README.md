# SiliconPilot-V

**A hardware-first RTL engineering project and hands-on learning platform.**

SiliconPilot-V is built around a real, synthesizable digital accelerator: a
four-lane signed INT8 streaming dot-product engine. RTL design, computer
architecture, functional and formal verification, synthesis, timing analysis,
and reproducible experiments are the primary work. AI-assisted RTL diagnosis
and repair are a later, secondary differentiator built on that foundation.

> **Current status: Phase 1 — approved RTL implemented and directed bring-up
> passed (2026-12-23).** The Phase 1 tests cover arithmetic boundaries,
> streaming and stall behavior, FIFO corner cases, reset cases, latency, and
> initiation interval. Full Phase 2 verification, the Python reference model,
> formal properties, mutations, AI repair, and timing analysis are still
> future work.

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
- Exact handshake latency of **3 clock cycles** and initiation interval **1
  cycle** under continuous traffic with no output backpressure.

Exact ports, packing, timing behavior, and reset/FIFO contracts are in
[SPEC.md](docs/SPEC.md); implementation rationale and module descriptions are
in [ARCHITECTURE.md](docs/ARCHITECTURE.md). Asynchronous FIFOs, multi-clock
CDC, full AXI integration, systolic arrays, and complex multi-agent systems
remain outside the MVP.

## Status at a glance

| Area | Current status | Evidence or next gate |
| --- | --- | --- |
| Repository and documentation | Phase 0 complete; Phase 1 docs updated | [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Local EDA environment | Persistent pinned `.tools` environment restored on this host | [DEVELOPMENT.md](docs/DEVELOPMENT.md), [toolchain.json](toolchain.json) |
| Accelerator RTL | Implemented; Verilator lint and generic Yosys synthesis/elaboration pass | `rtl/`, [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Directed accelerator verification | Passed for FIFO/top depths 1, 3, 4; boundary, stall, reset, latency and II checks | `verification/directed/`, [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Reference model and randomized closure | Not implemented | Phase 2 |
| Formal properties and mutations | Not implemented | Phase 3 |
| AI diagnosis and repair | Not implemented | Phase 4 |
| Technology-specific synthesis, timing, experiments, release | Not performed; generic Yosys check only | Phase 5 |

The trivial EDA probes in [verification/smoke](verification/smoke) check tool
operation only. The directed tests in `verification/directed/` are bring-up
checks, not full verification closure or signoff.

## Repository map

```text
.
├── README.md                  Project overview and current status
├── docs/                      Specification, architecture, roadmap, development guide
│   ├── PHASE0_REPORT.md       Historical Phase 0 audit and review handoff
│   ├── PHASE1_REPORT.md       Phase 1 implementation and verification evidence
│   ├── learning/              Learning notes and the per-phase learning contract
│   └── archive/               Superseded proposal, retained for history
├── rtl/                       Four approved synthesizable RTL modules
├── verification/              Directed tests, scoreboard infrastructure, smoke probes
├── reference/                 Future bit-accurate Python reference model
├── formal/                    Future formal properties and harnesses
├── synthesis/                 Future synthesis scripts and timing constraints
├── benchmarks/                Future RTL mutation benchmarks
├── holdout/                   Future independent evaluation tests
├── agent/                     Future AI diagnosis and repair code
├── experiments/               Future reproducible experiment definitions
├── reports/                   Phase 1 evidence and future reports
├── scripts/                   Setup, environment, RTL validation, and repository checks
├── toolchain.json             Pinned Windows EDA archives and SHA-256 digests
├── .github/workflows/ci.yml   Python checks, EDA smoke, and Phase 1 RTL checks
├── Makefile                   Task runner for Linux, WSL, and CI
├── pyproject.toml             Pytest configuration
└── requirements-dev.txt       Pinned Python development dependencies
```

`.tools/` is the ignored persistent local toolchain directory. It is not
committed. No license file is committed because a license has not been
selected.

## Start with these documents

| Document | Purpose |
| --- | --- |
| [docs/SPEC.md](docs/SPEC.md) | Approved hardware contract, exact ports, arithmetic, FIFO/reset rules, latency and II |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Approved microarchitecture, module responsibilities, control signals, and design rationale |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase 0–5 sequence, evidence required at each gate, and target date |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Pinned toolchain setup, task runner, verification commands, conventions, and CI scope |
| [docs/learning/README.md](docs/learning/README.md) | How concepts, tradeoffs, approvals, implementation, and reflection fit together |
| [docs/PHASE1_REPORT.md](docs/PHASE1_REPORT.md) | Phase 1 results, test matrix, latency evidence, waveform references, and remaining limits |
| [reports/phase1/README.md](reports/phase1/README.md) | Curated results and links to waveform files |

The previous proposal is retained as a **non-authoritative** historical
document at [docs/archive/proposal-v0.md](docs/archive/proposal-v0.md).
Where the old plan conflicts with the restarted scope, the archived plan does
not govern.

## Quick development checks

Create a Python 3.12 virtual environment, install the pinned dependencies, and
run the infrastructure and Phase 1 checks.

Linux/WSL with the pinned OSS CAD Suite tools on `PATH`:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
make check
make phase1-check
```

Windows PowerShell, using the hash-pinned `.tools` environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement requirements-dev.txt
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe scripts\check_repository.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
```

`scripts/run_phase1_tests.py` runs Verilator lint, a generic Yosys
synthesis/elaboration check, invalid-parameter checks, FIFO tests at depths
1, 3, and 4 (plus a width-7 parameter check), a module-level arithmetic
datapath check, full top-level directed tests at depths 1, 3, and 4, and both
waveform scenarios. Its results are directed bring-up evidence, not complete
verification.

## Status language and working rules

Documents distinguish **proposed** requirements, **approved** decisions,
**implemented** functionality, **verified** functionality, and **future**
work. A design is not approved until recorded in the specification or
architecture decision log after human review. Passing a tool probe, lint run,
or directed test is not full hardware verification.

D-01 through D-07 are approved and implemented in Phase 1. D-08 remains
pending for Phase 5. Phase 2 should not begin until the Phase 1 results and
next verification plan are reviewed.

## License

A license has not been selected. No open-source license is granted by this
repository yet. License selection is a human decision before public release.
