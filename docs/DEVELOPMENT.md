# Development guide

**Status:** Phase 2 is approved and frozen as `v0.2.0-functional-dv`.
Phase 3A.1 FIFO formal verification is approved, committed, fast-forward
merged to `main`, and validated by main-branch GitHub Actions Run #11.
Phase 3A.2 top-level formal verification is implemented locally on
`phase3a2-top-formal`. Independent review returned CONDITIONAL PASS; findings
FV-04–FV-06 are corrected and revalidated locally, pending independent
re-review; it is not committed or pushed. Phase 1 RTL remains frozen. The
normative hardware contract is
[SPEC.md](SPEC.md); Phase 2 results are in
[PHASE2_REPORT.md](PHASE2_REPORT.md) and
[PHASE2_REVIEW.md](PHASE2_REVIEW.md); Phase 3A.1 results are in
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md) and review corrections in
[PHASE3A_FIFO_REVIEW.md](PHASE3A_FIFO_REVIEW.md). Phase 3A.2 results are in
[PHASE3A_TOP_REPORT.md](PHASE3A_TOP_REPORT.md) and correction evidence in
[PHASE3A_TOP_REVIEW.md](PHASE3A_TOP_REVIEW.md).

**Last updated:** 2026-12-26

## 1. Environment baseline

The project targets an open-source Linux/WSL-compatible workflow. This host
runs native Windows x64; no WSL distribution was available. The persistent
Phase 1/2 Windows environment lives in ignored `.tools/` and is reproducible
from `toolchain.json`.

| Component | Observed version | Role |
| --- | --- | --- |
| CPython | 3.12.14 | Cocotb, golden model, pytest, runners |
| pytest / cocotb | 9.2.0 / 2.1.0 | Unit/self-tests / cocotb RTL simulation |
| OSS CAD Suite | snapshot `2026-12-23`, Windows x64 | Pinned tools in `.tools/oss-cad-suite` |
| Verilator | 5.055 devel, rev `v5.054-687-gcb98c223d` | Lint/elaboration; **not** cocotb on native Windows |
| Icarus Verilog | 14.0 devel (`s20260301-1708-geb2f75a2a-dirty`) | Cocotb RTL simulator and Phase 1 simulation |
| Yosys | 0.72+113, git `9e486d9dc` | Phase 1 generic synthesis/elaboration check; not PPA |
| SymbiYosys / Yosys-SMTBMC / Z3 | v0.72 / bundled with SBY / 4.15.5 | Phase 0 smoke and Phase 3A.1 FIFO formal verification |
| GNU Make / w64devkit | 4.4.1 / 2.12.1, GCC 16.2.0 | Windows task runner and Verilator host build |
| OpenSTA | Not installed | Phase 5 timing work; D-08 deferred |

The OSS CAD Suite and w64devkit archives are verified against the SHA-256
digests in [toolchain.json](../toolchain.json). The suite contains
development snapshots, not stable release versions. CI requests the same suite
snapshot date.

### Native Windows cocotb simulator decision

Verilator remains the preferred lint/elaboration tool and Phase 1 simulation
cross-check tool, but **native Windows cocotb + Verilator is not supported in
this pinned environment**:

- the suite exposes `verilator_bin.exe` and a Perl wrapper, not the
  `verilator.exe` name looked up by the cocotb runner;
- with a temporary executable shim, the cocotb runner passed Windows
  backslash paths unescaped to GCC and the C++ build failed;
- the installed cocotb 2.1.0 distribution has no `cocotbvpi_verilator.dll` on
  Windows, and the runner uses Unix-only `-Wl,-rpath,...` link flags.

Icarus Verilog 14.0 with cocotb 2.1.0 was verified to load and run tests on
this host. Phase 2 therefore uses **Icarus as the cocotb simulator** and
records the exact blocker in [PHASE1_REVIEW.md](PHASE1_REVIEW.md). No pinned
tool version was changed. Phase 1's SystemVerilog tests remain an independent
Icarus cross-check of the same frozen RTL. A future Linux environment can add
a second cocotb simulator separately; it is not claimed now.

## 2. Setup

### 2.1 Python environment

Use a virtual environment and install the pinned development dependencies. The
project is not an installable Python package.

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

`requirements-dev.txt` contains the complete pinned set used for Phase 0–2.
No dependency was added for Phase 2: the golden model uses the Python standard
library, and cocotb/pytest were already pinned.

### 2.2 Persistent local EDA environment (Windows x64)

From the repository:

```powershell
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe scripts\check_toolchain.py
.\.venv\Scripts\python.exe scripts\run_smoke.py --require all
```

`setup_eda.py` downloads the exact archives in `toolchain.json` (or reuses a
cached archive with a matching SHA-256), verifies byte size and hash before
extraction, extracts into `.tools/oss-cad-suite` and `.tools/w64devkit`, and
checks required entry points. It is idempotent and does not modify global
PATH or system tool installations. `.tools/` is ignored by Git.

`scripts/tool_environment.py` puts the suite's `bin`/`lib` and w64devkit's
`bin` ahead of PATH for subprocesses, sets the suite variables
`YOSYSHQ_ROOT`, `PYTHON_EXECUTABLE`, `SSL_CERT_FILE`, and `VERILATOR_ROOT`
when applicable, and falls back to tools already on PATH when `.tools/` is
absent. The smoke,
toolchain, Phase 1, and Phase 2 runners use this helper.

### 2.3 Linux/WSL and CI

Use the official [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
snapshot dated `2026-12-23`, enter its environment, and confirm `iverilog`,
`vvp`, `verilator`, and `yosys` are on PATH:

```bash
python scripts/check_toolchain.py --require simulation
python scripts/run_phase1_tests.py
python scripts/run_phase2_tests.py --full
```

The Python runners detect tools on PATH when `.tools/` is absent. The Windows
setup script intentionally rejects non-Windows hosts. OpenSTA remains a
separate Phase 5 dependency. In CI the `setup-oss-cad-suite` action and Python
setup action provide these tools.

## 3. Task runner

[Makefile](../Makefile) is the Linux/WSL/CI entry point. On native Windows
without GNU Make, use the Python commands directly.

| Target | Action |
| --- | --- |
| `make help` | List targets. |
| `make setup-eda` | Install/verify the pinned Windows `.tools` environment. |
| `make check` | Repository check, pinned-dependency pytest suite, and Python tool profile. |
| `make repository-check` | Required files, nonempty evidence, and no AI-agent code. |
| `make test` | Pytest: golden model, scoreboard, coverage-semantics, runner-validation, repository/infrastructure, and formal-summary validation tests (137 tests in the corrected Phase 3A.1 revalidation run). |
| `make toolchain` | Discover/report tool/package versions. |
| `make toolchain-python` | Require Python, pytest, and cocotb. |
| `make smoke` / `make smoke-required` | Optional / required trivial EDA probes. |
| `make phase1-check` | Verilator lint, generic Yosys, invalid-parameter checks, SV directed simulations, curated VCDs. |
| `make phase2-smoke` | Unit gates plus a 64-transaction cocotb random smoke at depth 4. |
| `make phase2-check` | Full local revalidation: unit/validation gates, Phase 1, directed, 15,000 random, six random-reset, six black-box-only runs, 73-bin coverage gate. |
| `make phase2-repro` | One cocotb case using `SCENARIO`, `DEPTH`, optional `SEED` (default `random-regression`, depth 4, seed 1103; seed is passed only for random scenarios). |
| `make formal-fifo-bmc` | FIFO bounded model checking, bound 32, at depths 1/3/4, width 18. |
| `make formal-fifo-prove` | FIFO basecase plus temporal k-induction proof at depths 1/3/4, width 18. |
| `make formal-fifo-cover` | FIFO required/audit cover reachability and curated VCD witnesses. |
| `make formal-fifo-check` | Execute all nine FIFO formal tasks and fail-closed result/evidence validation. |

Direct commands:

```bash
python scripts/setup_eda.py                       # Windows x64, optional if tools already on PATH
python scripts/run_smoke.py --require all
python scripts/run_phase1_tests.py
python scripts/run_phase2_tests.py --quick
python scripts/run_phase2_tests.py --full
python scripts/run_phase2_tests.py --only random-regression --depth 4 --seed 5519 --accepted 1000
python scripts/run_phase2_tests.py --only directed-reset --depth 3 --waves
python scripts/run_phase2_tests.py --only blackbox-arithmetic --depth 4
python scripts/run_phase2_tests.py --only blackbox-streaming --depth 4
python scripts/run_phase3a_fifo_formal.py --mode bmc
python scripts/run_phase3a_fifo_formal.py --mode prove
python scripts/run_phase3a_fifo_formal.py --mode cover
python scripts/run_phase3a_fifo_formal.py --mode all
python scripts/run_phase3a_fifo_formal.py --baseline-check
python scripts/check_toolchain.py
```

`make phase2-check` and `--full` run the complete local gate. They do not
commit, push, or invoke hosted CI. `--quick` is only a smoke check and does
not satisfy the acceptance gate. `--only` reproduces one cocotb test at one
configuration; its result goes to ignored generated output. Add `--waves` to
produce an FST waveform from cocotb/Icarus for that single case.

Generated output layout:

- `reports/generated/phase2/full/` — logs, simulator builds, per-case JSON,
  and failure artifacts from the last full run (ignored);
- `reports/generated/phase2/quick/` and `.../single/` — smoke/reproduction
  outputs (ignored);
- `reports/phase2/README.md`, `regression_results.json`, and `coverage.json` —
  curated evidence written by a full run and intended to be reviewed/versioned;
- `reports/generated/phase1/` — Phase 1 logs/build products (ignored);
- `reports/phase1/waveforms/*.vcd` — curated Phase 1 waveforms (tracked);
- `reports/generated/phase3a/fifo/` — raw FIFO sby workdirs, logs/XML,
  instrumentation RTLIL, run logs and per-mode summaries (ignored);
- `reports/phase3a/fifo/results.json` and `witnesses/*.vcd` — curated
  Phase 3A.1 structured results and VCD cover witnesses.

## 4. What each verification layer checks

### 4.1 Phase 1 runner (`scripts/run_phase1_tests.py`)

1. Verilator `--lint-only -Wall --top-module dot_product_top` for FIFO depths
   1, 3, and 4.
2. Yosys hierarchy/proc/opt/synth/check for the generic default depth.
3. Invalid FIFO `DEPTH=0` and `DATA_WIDTH=0` wrappers must fail elaboration.
4. `tb_sync_fifo` at four depth/width configurations.
5. Module-level arithmetic datapath check (75 words; 300 product values).
6. Full top-level directed SystemVerilog tests at FIFO depths 1, 3, and 4.
7. Normal/stalled waveform scenario and curated VCD refresh.

### 4.2 Phase 2 runner (`scripts/run_phase2_tests.py`)

1. **Frozen baseline check:** SHA-256 hashes of all four RTL files must match
   the Phase 1 baseline. Unit tests confirm this too.
2. **Golden-model tests:** `pytest verification/unit/test_golden_model.py`
   (49 tests), including exhaustive 256 x 256 single-lane INT8 arithmetic.
3. **Scoreboard self-tests:** `pytest verification/unit/test_scoreboard.py`
   (10 tests), using synthetic Python streams to prove the scoreboard detects
   wrong, unexpected, missing, reordered, duplicate, reset-accounting, and
   outstanding-overflow failures.
4. **Coverage-semantics tests:** `pytest verification/unit/test_coverage.py`
   (8 tests) directly verify sampled-valid/ready input-event classification
   and symmetric pair-sum extrema.
5. **Runner fail-closed tests:** `pytest verification/infrastructure/test_runner_validation.py`
   (34 tests) validate synthetic JUnit XML/custom JSON identities, counts,
   statuses, metadata, failures/errors/skips, and actual runner integration.
6. **Phase 1 gate:** reruns all 26 Phase 1 checks locally and requires the
   exact check count.
7. **White-box directed cocotb scenarios:** at depths 1, 3, and 4—arithmetic
   (24 named vectors), streaming/backpressure, reset contexts, short reset
   pulse, and performance contract. (15 runs; every run must report
   `harness_mode=whitebox` and positive `whitebox_checks`.)
8. **Constrained random:** every depth × seeds `1103, 2207, 3301, 4409, 5519`
   × 1,000 accepted reset-free transactions = 15,000. (15 runs.)
9. **Random reset:** every depth × seeds `9103, 9209` × 300 accepted with three
   randomized reset episodes; extra, not counted toward 15,000. (6 runs.)
10. **Black-box-only portability:** `blackbox-arithmetic` and
    `blackbox-streaming` at depths 1, 3, and 4 (6 extra runs), using
    `PHASE2_HARNESS_MODE=blackbox`; they must report zero white-box checks and
    are excluded from required coverage.
11. **Coverage gate:** aggregate required bins from the 36 white-box
    acceptance runs; any uncovered required bin fails. Final run hit 73/73.
12. **Fail-closed per-run validation:** every case must pass runner-return,
    JUnit identity/count/status, custom JSON schema/metadata, and XML/JSON
    consistency checks before `PASS`.
13. **Outputs:** runs and coverage JSON are under `reports/generated/phase2/full/`
    and copied as curated `reports/phase2/*.json`; logs and build products stay
    generated-only.

## 5. Cocotb scheduling and verification structure

The executable architecture is documented for learning in
[phase-02-functional-verification.md](learning/phase-02-functional-verification.md).
The critical rules are:

- Drive inputs at `FallingEdge(clk)`; await `ReadOnly()` before sampling the
  upcoming pre-edge handshake. A transfer occurs only when
  `rst_n && valid && ready` at the rising edge.
- After `RisingEdge(clk)`, await `ReadOnly()` before sampling post-edge
  pipeline/FIFO state for white-box invariants.
- Input driver holds `in_valid` and `in_data` until actual acceptance or reset.
  Protocol checker verifies this and output stability under stalls.
- The scoreboard uses actual accepted inputs and actual accepted outputs, not
  driver attempts. Verification-only transaction IDs never enter the RTL.
- `accepted - completed - flushed = outstanding` is checked explicitly; at
  drained end `accepted = completed + flushed`, `outstanding = 0`, and accepted
  outstanding never exceeds `FIFO_DEPTH + 2`.
- Black-box checks use only pins and golden outputs. The explicit
  `blackbox` harness mode never samples internal signals and reports
  `whitebox_checks=0`. The default/acceptance `whitebox` mode uses observed
  internals at post-edge `ReadOnly()` points and reports required checks.
  They are simulation invariants, not formal proofs.
- The runner revalidates runner return path, JUnit XML, custom JSON, expected
  test identity/count, absence of failed/errored/skipped tests, and scenario,
  depth, seed, accepted-target, harness-mode metadata. Missing, malformed,
  contradictory, skipped, or incomplete results produce FAIL.

Failure artifacts are written when a cocotb test raises: baseline commit/tag,
tool versions, scenario, seed, FIFO depth, cycle, last handshake/internal
snapshots, reset history, accepted history, exception category/details, and a
reproduction command. See `verification/cocotb/reporting.py` and the failure
section of the Phase 2 report.

Validation failures also write a `*.validation.json` record with the exact
validation errors and runner/return-path state; a validation failure is never
treated as PASS.

## 6. CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) defines three hosted
jobs:

1. **Repository and Python checks** — Python 3.12, pinned requirements,
   `check_repository.py`, pytest (repository, golden model, self-tests), and
   the Python tool profile.
2. **EDA smoke, Phase 1, and Phase 2 functional checks** — installs the
   date-pinned OSS CAD Suite, Python 3.12, and `requirements-dev.txt`; runs
   trivial EDA probes, `run_phase1_tests.py`, then
   `run_phase2_tests.py --full` (which repeats Phase 1 as an internal gate).
3. **FIFO formal verification (Phase 3A.1)** — installs the date-pinned OSS CAD
   Suite, Python 3.12, and `requirements-dev.txt`; checks out with
   `fetch-depth: 0` while preserving `persist-credentials: false`; runs the
   explicit baseline preflight `python scripts/run_phase3a_fifo_formal.py
   --baseline-check`; then runs
   `python scripts/run_phase3a_fifo_formal.py --mode all` with a 30-minute
   job timeout. Inactive/missing/unknown/contradictory evidence fails closed.
4. **Top-level formal verification (Phase 3A.2)** — the same pinned OSS CAD
   Suite, Python 3.12 and requirements, full-history checkout, and an explicit
   baseline preflight (`python scripts/run_phase3a_top_formal.py
   --baseline-check`). It then runs the complete 15-task top-level matrix
   (`python scripts/run_phase3a_top_formal.py --all`) with a 60-minute job
   timeout and fail-closed structured evidence.

A job-level `timeout-minutes: 30` on the EDA and FIFO formal jobs, and 60 on
the top-level formal job, bound hangs. The FIFO runner has a 650-second
process timeout (sby 600 s per task). The heavier top-level runner uses sby
BMC 1800 s / prove 900 s / cover 600 s, with a 1950-second process timeout,
and kills a timed-out sby process tree. Phase 3A.1 feature-branch Run #10 and
new main-branch Run #11 were observed PASS; Phase 3A.2 is local and has not
been committed or hosted-CI executed. OpenSTA is not installed and no timing
analysis is part of CI.

Local workflow validation (YAML/actionlint) is distinct from a hosted run.
The Phase 3A.1 actionlint result is recorded in
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md); it is not hosted CI execution.
The Phase 3A.2 actionlint result is recorded in
[PHASE3A_TOP_REPORT.md](PHASE3A_TOP_REPORT.md).

## 7. Formatting and naming conventions

Rules are defined in [.editorconfig](../.editorconfig) and
[.gitattributes](../.gitattributes):

- UTF-8 text, LF line endings, final newline, no trailing whitespace except
  Markdown hard breaks;
- two-space indent for Markdown, YAML, TOML, and JSON;
- four-space indent for Python, SystemVerilog, and `.sby` files;
- tabs for Makefile recipes; and
- generated build products and virtual environments stay ignored.

RTL conventions: one module per file; file/module names and signals
`lower_snake_case`; constants `UPPER_SNAKE_CASE`; ANSI-style ports; explicit
signed types and width extensions; registered datapath variables use `_q`
where it helps distinguish state. Do not add a module solely to hide a
one-line equation.

Python: modules/functions/variables `snake_case`; classes `PascalCase`; tests
`test_*.py`; standard library first. The Phase 2 model deliberately contains
no RTL imports or bit-width duplication of the pipeline/adder-tree.

## 8. Evidence rules

Keep these categories separate:

- **Repository hygiene:** required files exist and phases have the expected
  artifacts. Not hardware verification.
- **Tool configuration/smoke:** tools start and solve trivial probes. Not
  accelerator verification.
- **Phase 1 directed bring-up:** SystemVerilog testbench results in
  [PHASE1_REPORT.md](PHASE1_REPORT.md). Not coverage closure.
- **Phase 2 functional verification:** independent golden model, cocotb
  directed/constrained-random results, coverage, performance, and accounting
  in [PHASE2_REPORT.md](PHASE2_REPORT.md) and `reports/phase2/`.
- **Phase 3A.1 FIFO formal verification:** actual-DUT assumptions, F01–F08
  safety proofs, strengthening invariants, covers, VCD witnesses and limits
  in [PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md) and
  `reports/phase3a/fifo/`. Not a top-level proof, data-order proof or mutation
  result.
- **Future top-level formal/mutation/holdout/PPA/timing:** not claimed yet.

Generated scratch output belongs under `reports/generated/` (ignored) or a
temporary directory. Curated reports with commands, versions, seeds, and
assumptions belong in `reports/`. Never present planned or inferred performance
numbers as measured results. Functional coverage is not RTL code coverage.
