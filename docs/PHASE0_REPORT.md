# Phase 0 report — repository audit and reinitialization

> **Historical Phase 0 snapshot.** Statements below such as “no accelerator
> RTL exists” describe the repository at the end of Phase 0. Current
> implementation and verification status is in
> [PHASE1_REPORT.md](PHASE1_REPORT.md) and [README.md](../README.md).

**Date:** 2026-12-23

**Baseline commit:** `59f2fd5` on `main` (`origin/main`), working tree clean
before Phase 0 changes.

**Handoff state:** Phase 0 deliverables are complete for human review. No
accelerator RTL, reference model, accelerator verification, formal property,
mutation benchmark, AI agent, synthesis result, or timing result has been
implemented. The changes are staged locally for review; no commit or push was
made.

## 1. Executive summary

The repository was an empty scaffold in practice. Of 59 tracked files, 56
were zero bytes and only the README, the old proposal, and the CI workflow
had content. There was no reusable implementation, executable test, or
meaningful configuration to preserve. The useful material was the clean Git
history, the proposal as historical context, and the CI permission/trigger
basis.

Phase 0 replaced the misleading placeholders with a focused layout, explicit
documents, working Python infrastructure, CI definitions, and trivial
tool-operation probes. The proposed hardware is documented for review but is
deliberately unimplemented. The old proposal is archived and marked
non-authoritative.

Local evidence is limited to:

- repository/document hygiene checks;
- pinned Python dependency and tool-discovery checks;
- trivial Verilator, Icarus Verilog, Yosys, and SymbiYosys probes; and
- static CI workflow validation with `actionlint`.

GitHub Actions was not executed, OpenSTA was not available, and no
accelerator hardware was tested. These facts bound every claim in this
report.

## 2. Repository audit before changes

### 2.1 Git and working-copy state

- Branch: `main`, tracking `origin/main` at `59f2fd5`.
- Remote: `https://github.com/Wenda-Lou/RTL_Agent_Accelerator.git`.
- History: three commits (`97918d9`, `c06c956`, `59f2fd5`).
- Working tree and index: clean; no user edits were overwritten.
- No changes were pushed to the remote.

### 2.2 File inventory and assessment

| Area | Tracked files | Actual pre-Phase-0 contents | Assessment and action |
| --- | ---: | --- | --- |
| Root metadata | 8 | README (11,189 bytes), proposal (22,201 bytes); `.editorconfig`, `.gitignore`, `LICENSE`, `Makefile`, and `pyproject.toml` empty | Audit and rewrite; preserve proposal as archive; no license assumed |
| `.github/workflows/` | 1 | 42-line scaffold-only CI check | Outdated structure assumptions; replaced |
| `benchmarks/` | 3 | all empty | Removed; new scope README |
| `configs/` | 3 | all empty | Removed; there was no approved schema to configure |
| `docs/` | 7 | all empty, with lowercase provisional names | Removed; required docs written, old names superseded intentionally |
| `formal/` | 4 | all empty | Removed; scope README and later real formal work |
| `results/` | 1 | empty | Replaced by `reports/` |
| `rtl/` | 6 | all empty `.sv` files | Removed; no module hierarchy is approved yet |
| `scripts/` | 6 | all empty setup/run stubs | Removed; working Phase 0 automation added |
| `src/` | 12 | all empty Python package stubs | Removed; separate `reference/` and `agent/` areas replace it |
| `tests/` | 9 | all empty, including holdout | Removed; verification and holdout separated |
| **Total** | **59** | **56 zero-byte files; 3 nonempty files** | |

The only substantive authored artifact was the proposal. Its content was
read in full and retained as [archive/proposal-v0.md](archive/proposal-v0.md)
with a supersession banner. The old README's current-status paragraph was
accurate for its time (“repository scaffolding”), but its plan, feature
claims, and roadmap were outdated. The GitHub history remains the source for
the replaced README.

### 2.3 Existing CI

The original workflow:

- used `actions/checkout@v7` and read-only `contents` permission;
- triggered on push, pull request, and manual dispatch;
- required old directories such as `src/siliconpilot`, `tests/unit`,
  `tests/cocotb`, `configs`, and `results`;
- checked only that selected files were nonempty; and
- explicitly stated that RTL simulation, formal verification, and Python
  tests were pending.

It would fail after a legitimate reorganization and did not test executable
behavior. It was replaced with a two-job Phase 0 workflow: repository/Python
checks and trivial EDA smoke checks.

### 2.4 Obsolete or conflicting assumptions

The README and archived proposal conflicted with the restarted brief in
ways that would mislead implementation:

- agent-first, six-week plan and team assignments versus a hardware-first
  phased roadmap targeting March 2027;
- fixed compile-time weights and an INT16-saturated 32-bit output versus the
  proposed full-precision signed 18-bit result;
- AXI-Stream-style naming and `tlast` as though they were settled;
- an assumed two-FIFO module hierarchy and named RTL modules before approval;
- target counts of 20 mutants and other old deadlines; and
- placeholder configs/manifests that looked like data schemas without any
  actual content.

The archived proposal is retained for history only. None of these assumptions
governs the new work unless reintroduced in design review.

### 2.5 Reusable material and missing infrastructure

**Reusable:** Git history; the proposal's concern with verification-grounded
repair, reproducibility, and honest reporting; the original CI's read-only
permission and safe triggers.

**Missing:** real project documentation, dependency declaration, task runner,
toolchain checks, tests, formatting rules, ignore rules, usable CI, and any
implementation or verification evidence.

## 3. Reorganization and final tree

The new layout gives each concern its own area. Only directories with a
current purpose and a nonempty README are tracked; there are no empty
placeholder source modules.

```text
.
├── .editorconfig
├── .gitattributes
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── Makefile
├── README.md
├── pyproject.toml
├── requirements-dev.txt
├── agent/
│   └── README.md
├── benchmarks/
│   └── README.md
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DEVELOPMENT.md
│   ├── PHASE0_REPORT.md
│   ├── ROADMAP.md
│   ├── SPEC.md
│   ├── archive/
│   │   └── proposal-v0.md
│   └── learning/
│       └── README.md
├── experiments/
│   └── README.md
├── formal/
│   └── README.md
├── holdout/
│   └── README.md
├── reference/
│   └── README.md
├── reports/
│   └── README.md
├── rtl/
│   └── README.md
├── scripts/
│   ├── check_repository.py
│   ├── check_toolchain.py
│   └── run_smoke.py
├── synthesis/
│   └── README.md
└── verification/
    ├── README.md
    ├── infrastructure/
    │   └── test_repository.py
    └── smoke/
        ├── formal_probe.sby
        ├── formal_probe.sv
        ├── rtl_probe.sv
        └── tb_probe.sv
```

### 3.1 Created files (25)

- `.gitattributes`, `requirements-dev.txt`
- `agent/README.md`
- `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, `docs/ROADMAP.md`,
  `docs/SPEC.md`, `docs/PHASE0_REPORT.md`, `docs/learning/README.md`
- `experiments/README.md`, `formal/README.md`, `holdout/README.md`,
  `reference/README.md`, `reports/README.md`, `rtl/README.md`,
  `synthesis/README.md`, `verification/README.md`
- `scripts/check_repository.py`, `scripts/check_toolchain.py`,
  `scripts/run_smoke.py`
- `verification/infrastructure/test_repository.py`
- `verification/smoke/formal_probe.sby`, `verification/smoke/formal_probe.sv`,
  `verification/smoke/rtl_probe.sv`, `verification/smoke/tb_probe.sv`

### 3.2 Modified existing paths (7)

- `.editorconfig` — formatting rules.
- `.gitignore` — Python, editor, and generated-artifact rules.
- `.github/workflows/ci.yml` — two Phase 0 jobs.
- `Makefile` — checked-in task runner.
- `README.md` — rewritten for the restarted project and its actual status.
- `benchmarks/README.md` — from empty placeholder to scope description.
- `pyproject.toml` — pytest configuration only; no installable package yet.

### 3.3 Moved and modified (1)

- `proposal.md` → `docs/archive/proposal-v0.md` — retained original text with
  a supersession banner.

### 3.4 Removed paths (51)

All were zero-byte placeholders except the empty `LICENSE`. No meaningful
file was deleted. The removal list is:

```text
LICENSE
benchmarks/fixtures/repair_patch.json
benchmarks/mutations.json
configs/acceptance.json
configs/default.json
configs/experiments.json
docs/agent.md
docs/architecture.md
docs/experiments.md
docs/report.md
docs/setup.md
docs/specification.md
docs/verification.md
formal/fifo.sby
formal/fifo_harness.sv
formal/stream.sby
formal/stream_harness.sv
results/README.md
rtl/compute_array.sv
rtl/fifo.sv
rtl/mac_lane.sv
rtl/pipeline_ctrl.sv
rtl/stream_buffer.sv
rtl/top.sv
scripts/bootstrap.ps1
scripts/bootstrap.sh
scripts/run_benchmark.py
scripts/run_experiments.py
scripts/run_regression.py
scripts/run_synthesis.py
src/siliconpilot/__init__.py
src/siliconpilot/__main__.py
src/siliconpilot/agent.py
src/siliconpilot/cli.py
src/siliconpilot/experiments.py
src/siliconpilot/model.py
src/siliconpilot/mutations.py
src/siliconpilot/patches.py
src/siliconpilot/providers.py
src/siliconpilot/records.py
src/siliconpilot/tools.py
src/siliconpilot/verification.py
tests/cocotb/runner.py
tests/cocotb/test_fifo.py
tests/cocotb/test_top.py
tests/holdout/test_top.py
tests/unit/test_agent.py
tests/unit/test_model.py
tests/unit/test_mutations.py
tests/unit/test_patches.py
tests/unit/test_tools.py
```

`LICENSE` was removed because an empty file is not a license and selecting a
license is a human decision. The README states that no license has been
chosen.

## 4. Toolchain compatibility and smoke evidence

### 4.1 Environment and versions

Audit host: native Windows x64, Git 2.56.0, no WSL distribution, no Python on
the ordinary `PATH`, no EDA tools, and no `make` initially. CPython 3.12.14
was available through a bundled runtime and was used only to create a local
ignored virtual environment. Python 3.12 is the documented baseline; no other
version was evaluated.

Pinned and installed successfully in that environment:

| Python component | Version |
| --- | --- |
| pytest | 9.2.0 |
| cocotb | 2.1.0 |
| transitive pins | `colorama 0.4.6`, `find_libpython 0.5.1`, `iniconfig 2.3.1`, `packaging 26.4`, `pluggy 1.7.0`, `Pygments 2.21.1` |

`cocotb` was imported only. No cocotb RTL test ran because no accelerator RTL
exists in Phase 0.

### 4.2 EDA probe matrix

The EDA tools were extracted temporarily outside the repository from the
official **YosysHQ OSS CAD Suite snapshot 2026-12-23** for Windows x64. They
are not installed system-wide by this work.

| Probe | Observed version | What was executed | Result |
| --- | --- | --- | --- |
| Verilator | 5.055 devel, rev `v5.054-687-gcb98c223d` | Built and ran the trivial 8-bit register testbench | **PASS** |
| Icarus Verilog | 14.0 devel (`s20260301-1708-geb2f75a2a-dirty`) | Compiled with `-g2012` and ran the same trivial testbench with `vvp` | **PASS** |
| Yosys | 0.72+113 (git `9e486d9dc`) | `synth` of the trivial probe plus `check -assert` | **PASS** |
| SymbiYosys | v0.72 with Z3 4.15.5 | Proved the one-property reset probe (`mode prove`, depth 5) | **PASS** |
| OpenSTA | not installed | Not executed | **Not evaluated** |

Commands exercised:

```text
.venv/Scripts/python.exe scripts/check_toolchain.py
.venv/Scripts/python.exe scripts/run_smoke.py --require all
.venv/Scripts/python.exe scripts/run_smoke.py          # with EDA tools absent
.venv/Scripts/python.exe scripts/check_toolchain.py --require python
.venv/Scripts/python.exe -m pytest
```

The default smoke invocation with no EDA tools on `PATH` reported four skips
and “nothing was verified”; the required invocation with the temporary tools
on `PATH` reported all four probes passed.

**Compatibility findings:**

- The native Windows suite lacked `make` and OpenSTA. A temporary GNU Make
  4.4.1 and portable w64devkit GCC 16.2.0 supplied the missing Verilator
  build dependencies.
- The pre-existing MSYS2 GCC 16.2.0 failed to link the Verilator-generated
  probe with undefined `std::__cxx11::basic_string` symbols. The portable
  w64devkit GCC 16.2.0 produced a runnable probe. This is a host
  compiler/toolchain issue, not an accelerator result; Linux/WSL remains the
  recommended workflow.
- The suite's Verilator, Icarus, and Yosys versions are development snapshots.
  CI pins the suite date for repeatability rather than floating to nightly.
- CI's `setup-oss-cad-suite` action does not provide OpenSTA. A separate
  Linux/WSL OpenSTA installation and validation are future Phase 5 work.

### 4.3 CI workflow validation

The CI file was linted with `actionlint` 1.7.12 (no shellcheck integration)
and returned success. The referenced action major tags
(`actions/checkout@v7`, `actions/setup-python@v7`,
`YosysHQ/setup-oss-cad-suite@v4`) were confirmed to exist. The action pins
the suite version `2026-12-23`.

**The workflow has not executed on GitHub Actions.** Its first hosted run is
still an outstanding check. It is intentionally infrastructure-only and
does not include OpenSTA or accelerator tests.

## 5. Outstanding issues and environment limitations

- **Hardware is not started.** No accelerator RTL, functional verification,
  formal proof, mutation benchmark, AI repair experiment, or PPA analysis
  exists.
- **No approved design.** D-01 through D-07 require human decisions; D-08 is
  deferred until a synthesis target and timing assumptions can be chosen.
- **OpenSTA was not evaluated.** The host had no OpenSTA; no timing smoke
  test, library, constraint, or report exists.
- **WSL2 was unavailable.** Linux CI and WSL setup are documented but not
  exercised on this machine. CI has not run remotely.
- **Native Windows EDA setup is less convenient.** It needs a separate GNU
  Make and a compatible host C++ compiler; the host MSYS2 compiler failed
  the Verilator link probe. Prefer WSL/Linux for subsequent phases.
- **Python support is narrow.** Only CPython 3.12 was tested. Dependencies are
  exact pins without hashes; `pyproject.toml` is not yet a package build
  definition.
- **No license.** A license choice remains outstanding before public release.
- **CI is minimal and unexecuted.** Only repository/Python checks and the
  four non-OpenSTA EDA probes are defined.

These limitations do not invalidate the Phase 0 infrastructure results, but
they limit those results to infrastructure only.

## 6. Decisions requiring human approval

Full alternatives and tradeoffs are in [ARCHITECTURE.md](ARCHITECTURE.md).
All decisions remain **pending**.

| ID | Decision to approve | Starting proposal |
| --- | --- | --- |
| D-01 | Operand/weight delivery and beat layout | Four `x` and four `w` INT8 values in one 64-bit beat |
| D-02 | Output width/encoding and sidebands | Signed 18-bit result; no saturation; no `tlast` |
| D-03 | Pipeline staging and latency | Registered products, registered sum; two arithmetic stages |
| D-04 | Backpressure mechanism | Global stall of arithmetic stages plus output FIFO |
| D-05 | FIFO placement and depth | One synchronous output FIFO, depth 4 |
| D-06 | Reset | Active-low synchronous reset that flushes in-flight transactions |
| D-07 | Parameterization | Fixed four lanes; FIFO depth parameter |
| D-08 | Synthesis target and timing assumptions | Defer to Phase 5 |

Also decide whether to select a license.

## 7. Proposed Phase 1 sequence

1. **Review this report and the proposed scope.** Confirm or change D-01
   through D-07; leave D-08 for Phase 5 unless a target is already required.
2. **Record approvals.** Update [SPEC.md](SPEC.md) and
   [ARCHITECTURE.md](ARCHITECTURE.md) with decision status, rationale, reviewer,
   and date. No hardware code before this.
3. **Write an implementation-ready specification.** Exact ports, bit ordering,
   arithmetic widths, cycle-by-cycle ready/valid behavior, pipeline latency,
   stall behavior, FIFO rules, reset sequence, and parameters.
4. **Implement the smallest blocks incrementally.** Start with the approved
   synchronous FIFO and lane arithmetic against small directed bring-up
   checks; then pipeline/stall control; then top-level integration.
5. **Check each increment.** Use lint/elaboration and minimal simulation
   bring-up; keep full independent reference-model verification and
   randomized acceptance for Phase 2.
6. **Measure the target contract.** Demonstrate cycle behavior including
   one-cycle steady-state II without backpressure, latency, and a few stall
   cases, documenting observed rather than assumed behavior.
7. **Review results and lessons before Phase 2.** Record what changed from the
   design, unresolved corners, and the next verification plan.

No RTL development should begin until step 1–2 produce an approved decision
record.
