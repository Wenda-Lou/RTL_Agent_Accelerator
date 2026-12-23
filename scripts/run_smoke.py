#!/usr/bin/env python3
"""Run trivial EDA tool probes; these are infrastructure checks only."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "verification" / "smoke"
PROBES = ("verilator", "iverilog", "yosys", "sby")
PASS_TEXT = "SMOKE PASS: rtl_probe register transfer"


def _command_result(
    command: list[str], cwd: Path, *, timeout: int = 180
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _tail(completed: subprocess.CompletedProcess[str], lines: int = 25) -> str:
    text = (completed.stdout + "\n" + completed.stderr).strip()
    if not text:
        return "  (no output)"
    return "\n".join(f"  {line}" for line in text.splitlines()[-lines:])


def _verilator_executable() -> str | None:
    if os.name == "nt":
        return shutil.which("verilator_bin") or shutil.which("verilator")
    return shutil.which("verilator")


def _verilator_environment(executable: str) -> dict[str, str]:
    environment = os.environ.copy()
    if (
        os.name == "nt"
        and Path(executable).stem.lower() == "verilator_bin"
        and "VERILATOR_ROOT" not in environment
    ):
        root = Path(executable).resolve().parent.parent / "share" / "verilator"
        if root.is_dir():
            environment["VERILATOR_ROOT"] = str(root)
    return environment


def smoke_verilator(work: Path) -> tuple[bool, str]:
    executable = _verilator_executable()
    if executable is None:
        return False, "verilator not found"
    object_dir = work / "verilator_obj"
    compile_command = [
        executable,
        "--binary",
        "--timing",
        "--Wno-fatal",
        "--top-module",
        "siliconpilot_tb_probe",
        "-Mdir",
        str(object_dir),
        "-o",
        "Vtb_probe",
        str(work / "rtl_probe.sv"),
        str(work / "tb_probe.sv"),
    ]
    compiled = subprocess.run(
        compile_command,
        cwd=work,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=180,
        check=False,
        env=_verilator_environment(executable),
    )
    if compiled.returncode != 0:
        return False, "compile failed\n" + _tail(compiled)

    binary = object_dir / ("Vtb_probe.exe" if os.name == "nt" else "Vtb_probe")
    if not binary.is_file():
        return False, f"compiled binary not found: {binary.name}"
    simulated = _command_result([str(binary)], work)
    if simulated.returncode != 0 or PASS_TEXT not in simulated.stdout:
        return False, "simulation failed\n" + _tail(simulated)
    return True, "compiled and simulated the register probe"


def smoke_iverilog(work: Path) -> tuple[bool, str]:
    compiler = shutil.which("iverilog")
    runtime = shutil.which("vvp")
    if compiler is None or runtime is None:
        return False, "iverilog and/or vvp not found"
    image = work / "probe.vvp"
    compiled = _command_result(
        [
            compiler,
            "-g2012",
            "-s",
            "siliconpilot_tb_probe",
            "-o",
            str(image),
            str(work / "rtl_probe.sv"),
            str(work / "tb_probe.sv"),
        ],
        work,
    )
    if compiled.returncode != 0:
        return False, "compile failed\n" + _tail(compiled)
    simulated = _command_result([runtime, str(image)], work)
    if simulated.returncode != 0 or PASS_TEXT not in simulated.stdout:
        return False, "simulation failed\n" + _tail(simulated)
    return True, "compiled and simulated the register probe"


def smoke_yosys(work: Path) -> tuple[bool, str]:
    executable = shutil.which("yosys")
    if executable is None:
        return False, "yosys not found"
    completed = _command_result(
        [
            executable,
            "-q",
            "-p",
            "read_verilog -sv rtl_probe.sv; "
            "synth -top siliconpilot_rtl_probe; check -assert",
        ],
        work,
    )
    if completed.returncode != 0:
        return False, "synthesis check failed\n" + _tail(completed)
    return True, "synthesized the register probe and passed check -assert"


def smoke_sby(work: Path) -> tuple[bool, str]:
    executable = shutil.which("sby")
    if executable is None:
        return False, "sby not found"
    completed = _command_result(
        [executable, "-f", "-d", "sby_work", "formal_probe.sby"], work
    )
    if completed.returncode != 0:
        return False, "formal probe failed\n" + _tail(completed)
    return True, "proved the one-property reset probe with SymbiYosys"


IMPLEMENTATIONS = {
    "verilator": smoke_verilator,
    "iverilog": smoke_iverilog,
    "yosys": smoke_yosys,
    "sby": smoke_sby,
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require",
        nargs="+",
        choices=("all", *PROBES),
        default=[],
        metavar="PROBE",
        help="fail if any named probe cannot run",
    )
    args = parser.parse_args()
    required = set(PROBES) if "all" in args.require else set(args.require)

    print("SiliconPilot-V infrastructure smoke tests")
    print("These trivial probes check tool operation, not accelerator RTL.")
    print()

    failures = 0
    missing_required: set[str] = set()
    executed = 0
    with tempfile.TemporaryDirectory(prefix="siliconpilot-smoke-") as temporary:
        work = Path(temporary)
        probe_files = (
            "rtl_probe.sv",
            "tb_probe.sv",
            "formal_probe.sv",
            "formal_probe.sby",
        )
        for name in probe_files:
            shutil.copyfile(SMOKE / name, work / name)

        for name in PROBES:
            try:
                passed, detail = IMPLEMENTATIONS[name](work)
            except (OSError, subprocess.TimeoutExpired) as error:
                passed, detail = False, f"{type(error).__name__}: {error}"

            if not passed and detail.endswith("not found"):
                if name in required:
                    missing_required.add(name)
                    print(f"[MISSING] {name}: required for this run; {detail}")
                else:
                    print(f"[SKIP]    {name}: {detail}")
                continue

            executed += 1
            if passed:
                print(f"[PASS]    {name}: {detail}")
            else:
                failures += 1
                print(f"[FAIL]    {name}: {detail}")

    if missing_required:
        failures += len(missing_required)
    print()
    if failures:
        print(
            f"Smoke result: FAILED ({failures} problem(s)); "
            f"{executed} probe(s) executed."
        )
        return 1
    if executed == 0:
        print(
            "Smoke result: no EDA probes executed (none installed); "
            "nothing was verified."
        )
        return 0
    print(f"Smoke result: PASS ({executed} probe(s) executed).")
    print("This does not constitute verification of SiliconPilot-V hardware.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
