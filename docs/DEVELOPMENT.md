# Development guide

**Status:** Phase 0 infrastructure for review. No accelerator RTL exists, so
all current checks are repository, Python, or trivial tool-operation checks.

**Last updated:** 2026-12-23

## 1. Environment baseline and compatibility

The project targets an open-source Linux/WSL-compatible workflow. Development
may also use native Windows, but WSL2/Linux is recommended once RTL and cocotb
simulation begin. This audit ran on native Windows; no WSL distribution was
installed, and GitHub Actions was not executed.

| Component | Phase 0 evaluation | Result |
| --- | --- | --- |
| CPython | 3.12.14 on Windows x64; CI configured for 3.12 | Python and pinned test dependencies worked. Other Python versions were not evaluated. |
| pytest | 9.2.0 | Installed, imported, and ran infrastructure tests. |
| cocotb | 2.1.0 | Installed and imported; no accelerator simulation ran. |
| GNU Make | 4.4.1 | Used locally with a portable binary; CI's Ubuntu runner supplies `make`. |
| Verilator | 5.055 devel snapshot | Trivial register probe compiled and simulated after supplying a compatible C++ compiler and Make. |
| Icarus Verilog | 14.0 devel snapshot | Trivial register probe compiled and simulated. |
| Yosys | 0.72+113 snapshot | Synthesized the trivial probe and passed `check -assert`. |
| SymbiYosys | v0.72, Z3 4.15.5 | Proved a one-property reset probe. |
| OpenSTA | Not installed | `sta` was not found; no timing smoke test or constraint was evaluated. |
| GitHub Actions | Workflow defined | Not run in this audit; no hosted result is claimed. |

The EDA smoke tools came from the official **YosysHQ OSS CAD Suite snapshot
dated 2026-12-23** on Windows x64 and a separate portable GNU toolchain for
the host C++ build. That snapshot contains development builds, not a claim of
stable production versions. CI pins the same snapshot date. Re-evaluate and
record versions again before making performance or compatibility claims.

On native Windows, the suite lacked `make` and OpenSTA, and the pre-existing
MSYS2 GCC installation failed to link Verilator's generated C++ probe.
Supplying portable w64devkit GCC 16.2.0 and GNU Make resolved the Verilator
build. Prefer WSL/Linux for hardware work unless this native setup is
deliberately maintained. Exact evidence and limits are in
[PHASE0_REPORT.md](PHASE0_REPORT.md).

## 2. Python setup

Use a virtual environment and install the complete pinned dependency set.
The project is not yet an installable Python package, so do not use an
editable-install command.

Linux/WSL:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
python scripts/check_toolchain.py --require python
make check
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement requirements-dev.txt
.\.venv\Scripts\python.exe scripts\check_toolchain.py --require python
.\.venv\Scripts\python.exe scripts\check_repository.py
.\.venv\Scripts\python.exe -m pytest
```

If `py` is unavailable, invoke a Python 3.12 interpreter directly. The
harness runtime Python used for this audit is not a contributor prerequisite
and should not be hard-coded in project files. Activate the environment for
`make` targets, or set `PYTHON` to the environment's interpreter:
`make check PYTHON=/path/to/.venv/bin/python`.

`requirements-dev.txt` pins direct and transitive packages used during the
audit. It has no hashes. When changing a pin, install into a fresh
environment, run `check_toolchain.py --require python`, rerun `make check`
and the EDA smoke probes, and record the observed versions. Do not add a
framework until a phase needs it.

## 3. Task runner

The [Makefile](../Makefile) is the task entry point for Linux, WSL, and CI.
Native Windows without `make` can run the same Python commands directly.

| Target | What it does | Hardware verification? |
| --- | --- | --- |
| `make help` | Lists Phase 0 targets. | No |
| `make repository-check` | Validates required files, area READMEs, nonempty files, and Phase 0 boundary. | No |
| `make test` | Runs pytest infrastructure tests. | No |
| `make toolchain` | Reports tool/package discovery and versions; missing tools do not fail by default. | No |
| `make toolchain-python` | Requires Python, pytest, and cocotb. | No |
| `make check` | Repository check, pytest, and required Python tooling. | No |
| `make smoke` | Runs whichever of the four EDA probes are installed; missing tools are skipped. | No — tool smoke only |
| `make smoke-required` | Requires all four EDA probes and fails if one is missing or fails. | No — tool smoke only |

`make check` is the normal Phase 0 check. Python tests assert repository
hygiene and tool-discovery behavior; they do not inspect accelerator signals.
`make smoke` can pass with zero probes when no EDA tool is installed. Use
`make smoke-required` when a pass must include tool execution.

Direct equivalents to the four EDA smoke probes, using the active Python:

```bash
python scripts/run_smoke.py
python scripts/run_smoke.py --require all
python scripts/check_toolchain.py
python scripts/check_toolchain.py --json
```

The smoke script uses a temporary directory, executes a trivial 8-bit
register transfer in Verilator and Icarus, synthesizes that probe in Yosys,
and proves one reset property in SymbiYosys with Z3. It never synthesizes or
simulates the planned accelerator. Its source files are in
[verification/smoke](../verification/smoke).

## 4. Installing EDA tools

For repeatable local work, use a Linux/WSL2 environment and the official
[OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) release. The
snapshot evaluated here is dated `2026-12-23`; the CI workflow asks
`YosysHQ/setup-oss-cad-suite@v4` for that exact version. Extract it outside
the repository, enter its environment so its `bin` directory is on `PATH`,
then run:

```bash
python scripts/check_toolchain.py
python scripts/run_smoke.py --require all
```

On Windows, the suite's `environment.ps1` may be blocked by PowerShell's
script execution policy; use its provided environment launcher or adjust
policy for that shell after reviewing it. Native Windows Verilator also needs
a compatible C++ compiler and GNU Make. `scripts/check_toolchain.py` and
`scripts/run_smoke.py` support the suite's `verilator_bin` executable on
Windows and derive `VERILATOR_ROOT` when possible.

The suite did not contain OpenSTA. OpenSTA is a separate dependency for
Phase 5 static timing analysis; install it in Linux/WSL when timing work
starts and verify it with `check_toolchain.py --require synthesis`. No
timing constraints, libraries, or scripts have been created yet because the
technology target is not approved (D-08).

## 5. CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) defines two hosted
jobs:

1. **Repository and Python checks** — checks out the repository, installs
   Python 3.12 and `requirements-dev.txt`, runs the repository-guard script,
   pytest, and the required Python tool profile.
2. **EDA infrastructure smoke** — installs the date-pinned OSS CAD Suite and
   runs the four trivial probes with `--require all`.

Both jobs use read-only repository permissions and do not upload or push
artifacts. The workflow is intentionally minimal: it is not a hardware
regression and does not install OpenSTA. It was syntax-checked and its local
commands were exercised, but it has **not** run on GitHub Actions yet.

## 6. Formatting and naming conventions

Rules are defined in [.editorconfig](../.editorconfig) and
[.gitattributes](../.gitattributes):

- UTF-8 text, LF line endings, final newline, no trailing whitespace except
  where Markdown hard breaks require it;
- two-space indent for Markdown, YAML, TOML, and JSON;
- four-space indent for Python, SystemVerilog, and `.sby` files;
- tabs for Makefile recipes; and
- no generated artifacts or virtual environments in version control.

Planned RTL conventions, to apply once hardware exists: one module per file,
file and module names in `lower_snake_case`, signals in `lower_snake_case`,
constants in `UPPER_SNAKE_CASE`, ANSI-style port declarations, and no
inferred latches or unintended combinational loops. Reset names follow the
approved polarity (`rst_n` only if active-low is approved). Test modules and
test functions use descriptive names that state the behavior checked.

Python: modules, functions, and variables in `snake_case`; classes in
`PascalCase`; tests named `test_*.py`; avoid wildcard imports. No formatting
tool is mandated or installed in Phase 0, so `.editorconfig` and review are
the formatting contract.

## 7. What counts as evidence

Every result must name its scope and command. Keep these categories separate:

- **Repository hygiene:** required documents exist; placeholders and Phase 0
  boundary are enforced. This is not verification.
- **Python tooling:** pinned packages import and the discovery script works.
  This is not hardware verification.
- **EDA infrastructure smoke:** a simulator or prover operates on a trivial
  probe. This is not accelerator verification or synthesis analysis.
- **Accelerator verification:** a future, named test or proof establishes a
  property of the approved accelerator on a stated configuration.

Generated outputs belong under ignored `reports/generated/` or a temporary
directory. Curated reports with commands, versions, seeds, and assumptions
belong in `reports/`; never present planned, inferred, or fabricated numbers
as measured results.
