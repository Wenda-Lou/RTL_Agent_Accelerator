# Development guide

**Status:** Phase 1 RTL and directed bring-up are implemented and validated.
The authoritative hardware behavior is [SPEC.md](SPEC.md); recorded results
are in [PHASE1_REPORT.md](PHASE1_REPORT.md).

**Last updated:** 2026-12-23

## 1. Environment baseline

The project targets an open-source Linux/WSL-compatible workflow. This host
runs native Windows x64; no WSL distribution or GitHub Actions run was
available. The persistent Phase 1 Windows environment lives in the ignored
`.tools/` directory and is reproducible from `toolchain.json`.

| Component | Phase 1 observed version | Current use |
| --- | --- | --- |
| CPython | 3.12.14 | Test runner, repository checks, pytest infrastructure |
| pytest / cocotb | 9.2.0 / 2.1.0 | Repository tests / future cocotb work; Phase 1 RTL tests are SystemVerilog |
| OSS CAD Suite | snapshot `2026-12-23`, Windows x64 | Pinned EDA environment in `.tools/oss-cad-suite` |
| Verilator | 5.055 devel, rev `v5.054-687-gcb98c223d` | `--lint-only -Wall` at FIFO depths 1, 3, and 4 |
| Icarus Verilog | 14.0 devel (`s20260301-1708-geb2f75a2a-dirty`) | Directed compile and simulation with `vvp` |
| Yosys | 0.72+113, git `9e486d9dc` | Generic synthesis/elaboration check, not PPA signoff |
| SymbiYosys / Z3 | v0.72 / 4.15.5 | Phase 0 smoke only; no accelerator properties yet |
| GNU Make / w64devkit | GNU Make 4.4.1, w64devkit 2.12.1, GCC 16.2.0 | Native Windows Verilator host build and task runner |
| OpenSTA | Not installed | Phase 5 timing work; D-08 is deferred |

The OSS CAD Suite and w64devkit archives are verified against the SHA-256
digests in [toolchain.json](../toolchain.json). The suite contains
development snapshots, not stable release versions. CI requests the same
suite snapshot date. `scripts/run_phase1_tests.py` records observed tool
versions on every run; a mismatch should be noticed and resolved, not ignored.

Native Windows note: the OSS suite does not include GNU Make or OpenSTA, and
the pre-existing MSYS2 GCC failed to link a Verilator C++ build during Phase
0. The pinned w64devkit compiler and Make resolved that. The host setup is
therefore persisted as two pinned components rather than relying on whatever
compiler is on PATH.

## 2. Setup

### 2.1 Python environment

Use a virtual environment and install the pinned development dependencies.
The project is not an installable Python package yet.

Linux/WSL:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement requirements-dev.txt
```

### 2.2 Persistent local EDA environment (Windows x64)

From the repository, run:

```powershell
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe scripts\check_toolchain.py
.\.venv\Scripts\python.exe scripts\run_smoke.py --require all
```

`setup_eda.py`:

1. downloads the exact archives named in `toolchain.json` (or reuses a cached
   archive whose SHA-256 still matches);
2. checks byte size and SHA-256 before extraction;
3. extracts into `.tools/oss-cad-suite` and `.tools/w64devkit`; and
4. verifies required entry points, without modifying system `PATH` or global
   tool installations.

It is idempotent: existing valid installations are left in place. To rebuild,
remove the specific component directory under `.tools/` and rerun. Without
`--keep-archives`, downloaded archives are removed after extraction so they do
not accumulate. `.tools/` is ignored by Git.

`scripts/tool_environment.py` puts the suite's `bin`/`lib` and w64devkit's
`bin` first on the subprocess `PATH`, sets the suite variables
`YOSYSHQ_ROOT`, `PYTHON_EXECUTABLE`, `SSL_CERT_FILE`, and `VERILATOR_ROOT`
when applicable, and falls back to ordinary `PATH` tools when `.tools/` is
absent. The existing smoke and toolchain scripts use this helper, so
`python scripts/run_smoke.py --require all` and
`python scripts/run_phase1_tests.py` need no manual shell activation on this
host.

### 2.3 Linux/WSL and CI

Use the official [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
snapshot dated `2026-12-23`, enter its environment so `verilator`, `iverilog`,
`vvp`, `yosys`, and `sby` are on `PATH`, then run:

```bash
python scripts/check_toolchain.py --require simulation
python scripts/run_phase1_tests.py
```

The Python runner detects tools on `PATH` when `.tools/` is not present. The
Windows setup script intentionally rejects non-Windows hosts rather than
silently installing a different layout. OpenSTA remains a separate Phase 5
dependency; it is not required for Phase 1 directed checks.

## 3. Task runner

[Makefile](../Makefile) is the Linux/WSL/CI entry point. On native Windows
without GNU Make, use the Python commands directly.

| Target | Action |
| --- | --- |
| `make help` | List available targets. |
| `make setup-eda` | Install/verify the pinned Windows `.tools` environment. |
| `make check` | Repository check, pytest infrastructure tests, and Python tool profile. |
| `make repository-check` | Required Phase 1 files, nonempty evidence, and no AI agent code. |
| `make test` | Pytest infrastructure tests only (not RTL simulations). |
| `make toolchain` | Discover/report tool versions; missing tools do not fail by default. |
| `make toolchain-python` | Require Python, pytest, and cocotb. |
| `make smoke` | Run whichever trivial EDA probes are available. |
| `make smoke-required` | Require all four Phase 0 EDA probes. |
| `make phase1-check` | Run lint, generic Yosys check, invalid-parameter checks, FIFO/top directed simulations, and waveform capture. |

`make check` is the fast repository/Python gate. `make phase1-check` is the
Phase 1 RTL gate and may take longer. It runs only directed bring-up, not the
future randomized cocotb closure.

Direct commands:

```bash
python scripts/setup_eda.py          # Windows x64, optional if tools already on PATH
python scripts/run_smoke.py --require all
python scripts/run_phase1_tests.py
python scripts/check_toolchain.py
```

`run_phase1_tests.py` writes per-check logs, `.vvp` build products, and a
`summary.json` under ignored `reports/generated/phase1/`. It writes curated
VCDs to `reports/phase1/waveforms/`, which are intentionally tracked.

## 4. What the Phase 1 runner checks

1. **Verilator lint:** `--lint-only -Wall --top-module dot_product_top` with
   `FIFO_DEPTH` 1, 3, and 4.
2. **Generic synthesis/elaboration:** Yosys reads the four RTL files, checks
   hierarchy, runs `proc`/`opt`/`check -assert`, runs `synth`, and checks the
   result again. This proves generic synthesizability at the tool level only;
   it is not a PPA or timing result.
3. **Invalid parameters:** FIFO `DEPTH=0` and `DATA_WIDTH=0` wrappers must fail
   elaboration and mention the named illegal-parameter guard.
4. **FIFO directed simulations:** Icarus runs `tb_sync_fifo` at
   `(depth, width)` = `(1,18)`, `(3,18)`, `(4,18)`, and `(3,7)`. The
   scoreboard checks occupancy-driven ready/valid, full push/pop,
   simultaneous full push/pop, empty-pop rejection, pointer wrap, stall
   stability, reset discard, and transaction conservation.
5. **Arithmetic datapath module check:** `tb_arithmetic_datapath` directly
   checks all four 16-bit product values and the 18-bit adder-tree result over
   75 directed/structured words (300 products).
6. **Top-level directed simulations:** `tb_dot_product_top` runs at FIFO
   depths 1, 3, and 4. It checks zero and mixed-sign arithmetic, all-`-128`
   maximum (`65536`) and all-`-128`×`127` minimum (`-65024`) vectors,
   continuous traffic, input bubbles, full-FIFO stall and release, fill/drain,
   idle/active/stalled reset cases, transaction conservation, latency, and
   initiation interval.
7. **Waveforms:** `tb_phase1_waveforms` is compiled and run in normal and
   `STALLED_WAVE` modes for depth 4, producing `normal.vcd` and `stalled.vcd`.

Read [PHASE1_REPORT.md](PHASE1_REPORT.md) for the measured outcomes and
[reports/phase1/README.md](../reports/phase1/README.md) for the evidence map.

## 5. CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) defines two jobs:

1. **Repository and Python checks** — Python 3.12, pinned test dependencies,
   `check_repository.py`, pytest, and the required Python tool profile.
2. **EDA infrastructure smoke and Phase 1 RTL checks** — installs the
   date-pinned OSS CAD Suite, runs the trivial EDA probes, then runs
   `scripts/run_phase1_tests.py` (lint, generic synthesis, invalid-parameter
   checks, directed simulations, and waveform generation).

Both use read-only repository permissions. The RTL job does not install
OpenSTA. A hosted result is not claimed here; the workflow was modified after
the last push, so its next run still needs to be observed.

## 6. Formatting and naming conventions

Rules are defined in [.editorconfig](../.editorconfig) and
[.gitattributes](../.gitattributes):

- UTF-8 text, LF line endings, final newline, no trailing whitespace except
  Markdown hard breaks;
- two-space indent for Markdown, YAML, TOML, and JSON;
- four-space indent for Python, SystemVerilog, and `.sby` files;
- tabs for Makefile recipes; and
- generated build products and virtual environments stay ignored.

RTL conventions: one module per file; file/module names `lower_snake_case`;
signals `lower_snake_case`; constants `UPPER_SNAKE_CASE`; ANSI-style ports;
explicit signed types and width extensions at arithmetic boundaries;
registered datapath variables use a `_q` suffix where it helps distinguish
state from combinational signals. Do not add a module solely to hide a
one-line equation; keep control logic where its contract is visible.

Python: modules/functions/variables `snake_case`; classes `PascalCase`; tests
`test_*.py`; standard library first. No formatting tool is mandated.

## 7. Evidence rules

Keep these categories separate:

- **Repository hygiene:** required files exist and Phases 0/1 have the expected
  artifacts. This is not hardware verification.
- **Tool configuration/smoke:** tools start and solve trivial probes. This is
  not accelerator verification.
- **Phase 1 directed bring-up:** the testbenches check listed scenarios and
  produce the results in [PHASE1_REPORT.md](PHASE1_REPORT.md). This is
  evidence for those scenarios, not coverage closure.
- **Phase 2 closure and later:** independent reference model, randomized
  accepted-transaction thresholds, formal proofs, mutations, holdout, PPA and
  timing remain future work as described in [ROADMAP.md](ROADMAP.md).

Generated scratch output belongs under `reports/generated/` (ignored) or a
temporary directory. Curated reports with commands, versions, transaction
sizes/counts, seeds, and assumptions belong in `reports/`. Never present
planned or inferred performance numbers as measured results.
