#!/usr/bin/env python3
"""Run the Phase 6B Tiny Tapeout wrapper formal tasks with fail-closed evidence.

Runs SymbiYosys tasks ``bmc``, ``prove`` and ``cover`` from
``asic/formal/tt_wrapper.sby`` with the pinned smtbmc/Z3 engine.  Raw Sby
artifacts stay under reports/generated/phase6b/formal/; cover VCD witnesses
are copied byte-exactly to reports/generated/phase6b/formal/witnesses/ for the
curation step.  No cloud ASIC hardening or paid service is used.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
for path in (str(ROOT), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from tool_environment import find_tool, tool_environment  # noqa: E402

os.environ.update(tool_environment())

from asic.phase6b_constants import (  # noqa: E402
    FIFO_DEPTH,
    FORMAL_MODULE,
    FORMAL_SBY_FILE,
    FROZEN_RTL_FILES,
    FROZEN_RTL_SHA256,
    PHASE6B_SCHEMA,
    WRAPPER_PROMOTED,
    WRAPPER_SHA256,
    WRAPPER_SIZE_BYTES,
)
from asic.formal.tt_wrapper_results import (  # noqa: E402
    REQUIRED_ASSERTIONS,
    REQUIRED_COVERS,
    parse_logfile,
    parse_sby_status,
    parse_task_xml,
    validate_parsed_states,
)
from verification.cocotb.metadata import verify_frozen_rtl_hashes  # noqa: E402
from verification.cocotb.reporting import write_json  # noqa: E402

SBY_FILE = FORMAL_SBY_FILE
WORK_ROOT = ROOT / "reports" / "generated" / "phase6b" / "formal"
WITNESS_ROOT = WORK_ROOT / "witnesses"
TASKS = ("bmc", "prove", "cover")
MODE_TIMEOUT_SECONDS = 2100


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _version_of(executable: str | None, arguments: list[str]) -> str:
    if executable is None:
        return "not found"
    try:
        completed = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"unavailable: {error}"
    lines = [
        line.strip()
        for line in (completed.stdout + "\n" + completed.stderr).splitlines()
        if line.strip()
    ]
    return lines[0][:300] if lines else "unknown"


def collection_baseline() -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    actual_rtl = {
        relative: _sha256(ROOT / relative) if (ROOT / relative).is_file() else None
        for relative in FROZEN_RTL_FILES
    }
    for relative, expected in FROZEN_RTL_SHA256.items():
        if actual_rtl.get(relative) != expected:
            errors.append(f"frozen RTL hash mismatch: {relative}")
    wrapper_path = ROOT / WRAPPER_PROMOTED
    wrapper_sha = _sha256(wrapper_path) if wrapper_path.is_file() else None
    wrapper_size = wrapper_path.stat().st_size if wrapper_path.is_file() else None
    if wrapper_sha != WRAPPER_SHA256:
        errors.append("promoted wrapper SHA-256 mismatch")
    if wrapper_size != WRAPPER_SIZE_BYTES:
        errors.append("promoted wrapper size mismatch")
    source_path = ROOT / "asic" / "phase6a" / "tt_um_wenda_siliconpilot.sv"
    source_sha = _sha256(source_path) if source_path.is_file() else None
    if source_sha != WRAPPER_SHA256:
        errors.append("reviewed Phase 6A wrapper source SHA-256 mismatch")
    errors.extend(verify_frozen_rtl_hashes())
    return {
        "wrapper": {
            "source": "asic/phase6a/tt_um_wenda_siliconpilot.sv",
            "source_sha256": source_sha,
            "promoted": WRAPPER_PROMOTED,
            "promoted_sha256": wrapper_sha,
            "size_bytes": wrapper_size,
            "promoted_byte_identical_to_source": source_sha == wrapper_sha,
        },
        "frozen_rtl": actual_rtl,
    }, errors


def tool_versions() -> dict[str, str]:
    return {
        "python": sys.version.split()[0],
        "yosys": _version_of(find_tool("yosys"), ["-V"]),
        "sby": _version_of(find_tool("sby"), ["--version"]),
        "z3": _version_of(find_tool("z3"), ["--version"]),
        "engine": "smtbmc z3 (pinned OSS CAD Suite)",
        "oss_cad_suite": "2026-12-23",
    }


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            text=True,
            check=False,
        )
    else:
        process.kill()


def _run_sby_task(task: str, sby_exe: str) -> dict[str, Any]:
    work_dir = WORK_ROOT / "work" / task
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    logs_dir = WORK_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    console_log = logs_dir / f"{task}_console.log"

    command = [
        sby_exe,
        "-f",
        "-d",
        _relative(work_dir),
        SBY_FILE,
        task,
    ]
    started = time.time()
    timed_out = False
    exit_code: int | None = None
    console_output = ""
    process: subprocess.Popen[str] | None = None
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=os.environ.copy(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            console_output, _ = process.communicate(timeout=MODE_TIMEOUT_SECONDS)
            exit_code = process.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            _terminate_process_tree(process)
            try:
                console_output, _ = process.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                console_output = "Sby process did not terminate after timeout kill"
            exit_code = process.returncode
    except OSError as error:
        console_output = f"could not launch Sby: {error}"
    elapsed = round(time.time() - started, 3)
    console_log.write_text(console_output or "", encoding="utf-8", newline="\n")

    errors: list[str] = []
    if timed_out:
        errors.append(f"Sby task timed out after {MODE_TIMEOUT_SECONDS} seconds")
    if exit_code != 0:
        errors.append(f"Sby exit code is {exit_code}, expected 0")

    def _read(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            errors.append(f"could not read {_relative(path)}: {error}")
            return ""

    status_detail, status_errors = parse_sby_status(_read(work_dir / "status"))
    errors.extend(status_errors)
    log_detail, log_errors = parse_logfile(_read(work_dir / "logfile.txt"))
    errors.extend(log_errors)
    xml_files = sorted(work_dir.glob("*.xml"))
    xml_detail: dict[str, Any] = {}
    xml_sha256: str | None = None
    xml_path: Path | None = None
    if len(xml_files) != 1:
        errors.append(f"expected exactly one Sby XML file, found {len(xml_files)}")
    else:
        xml_path = xml_files[0]
        xml_text = _read(xml_path)
        if xml_text:
            xml_sha256 = _sha256(xml_path)
        xml_detail, xml_errors = parse_task_xml(xml_text, task=task)
        errors.extend(xml_errors)
        errors.extend(validate_parsed_states(task, xml_detail))

    witnesses: list[dict[str, Any]] = []
    if task == "cover" and not errors:
        for label in REQUIRED_COVERS:
            trace_text = xml_detail.get("cover_tracefiles", {}).get(label)
            if not isinstance(trace_text, str) or not trace_text:
                errors.append(f"missing cover witness trace for {label}")
                continue
            trace_relative = trace_text.replace("\\", "/")
            trace_path = (work_dir / trace_relative).resolve()
            try:
                trace_path.relative_to(work_dir.resolve())
            except ValueError:
                errors.append(f"cover trace path escapes the work directory: {trace_text}")
                continue
            if not trace_path.is_file():
                errors.append(f"cover witness file missing: {_relative(trace_path)}")
                continue
            data = trace_path.read_bytes()
            if not data or b"$enddefinitions" not in data:
                errors.append(f"cover witness is not a nonempty VCD: {_relative(trace_path)}")
                continue
            destination = WITNESS_ROOT / f"{label}.vcd"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            witnesses.append(
                {
                    "cover": label,
                    "file": _relative(destination),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "size_bytes": len(data),
                    "solver_tracefile": trace_relative,
                }
            )
        if len(witnesses) != len(REQUIRED_COVERS):
            errors.append(
                f"expected {len(REQUIRED_COVERS)} cover witnesses, copied {len(witnesses)}"
            )

    status = "PASS" if not errors else "FAIL"
    task_summary: dict[str, Any] = {
        "task": task,
        "mode": task,
        "status": status,
        "sby_exit_code": exit_code,
        "timed_out": timed_out,
        "elapsed_seconds": elapsed,
        "sby_status": status_detail,
        "sby_log": log_detail,
        "assertion_ids": xml_detail.get("assertion_ids", []),
        "cover_ids": xml_detail.get("cover_ids", []),
        "assertion_states": xml_detail.get("assertion_states", {}),
        "cover_states": xml_detail.get("cover_states", {}),
        "cover_tracefiles": xml_detail.get("cover_tracefiles", {}),
        "xml_sha256": xml_sha256,
        "raw_artifacts": {
            "config_sby": _relative(work_dir / "config.sby"),
            "status": _relative(work_dir / "status"),
            "logfile": _relative(work_dir / "logfile.txt"),
            "xml": _relative(xml_path) if xml_path is not None else None,
            "console_log": _relative(console_log),
        },
        "witnesses": witnesses,
        "errors": errors,
    }
    print(
        f"{status} {task}: exit={exit_code} elapsed={elapsed}s "
        f"assertions={len(task_summary['assertion_ids'])} "
        f"covers={len(task_summary['cover_ids'])}"
        + (f" witnesses={len(witnesses)}" if task == "cover" else "")
    )
    if errors:
        for error in errors:
            print(f"  - {error}")
    return task_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tasks",
        nargs="+",
        choices=TASKS,
        default=list(TASKS),
        help="Sby tasks to run (default: bmc prove cover)",
    )
    args = parser.parse_args()

    baseline, baseline_errors = collection_baseline()
    if baseline_errors:
        print("Phase 6B formal baseline FAILED:")
        for error in baseline_errors:
            print(f" - {error}")
        return 1
    sby_exe = find_tool("sby")
    if sby_exe is None:
        print("Phase 6B formal FAILED: sby executable not found")
        return 1
    sby_path = ROOT / SBY_FILE
    if not sby_path.is_file():
        print(f"Phase 6B formal FAILED: missing {SBY_FILE}")
        return 1

    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    if WITNESS_ROOT.exists():
        shutil.rmtree(WITNESS_ROOT)
    WITNESS_ROOT.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now(timezone.utc).isoformat()
    tasks: dict[str, Any] = {}
    for task in args.tasks:
        tasks[task] = _run_sby_task(task, sby_exe)
    overall = "PASS" if all(item["status"] == "PASS" for item in tasks.values()) else "FAIL"
    summary = {
        "schema": PHASE6B_SCHEMA,
        "stage": "Phase 6B wrapper formal",
        "status": overall,
        "started_at_utc": started_at,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": tool_versions(),
        "wrapper": baseline["wrapper"],
        "frozen_rtl": baseline["frozen_rtl"],
        "fifo_depth": FIFO_DEPTH,
        "formal_module": FORMAL_MODULE,
        "sby_file": SBY_FILE,
        "sby_file_sha256": _sha256(sby_path),
        "formal_harness": "asic/formal/tt_wrapper_formal.sv",
        "formal_harness_sha256": _sha256(ROOT / "asic" / "formal" / "tt_wrapper_formal.sv"),
        "engine": "smtbmc z3",
        "required_assertions": list(REQUIRED_ASSERTIONS),
        "required_covers": list(REQUIRED_COVERS),
        "tasks": tasks,
        "total_runtime_seconds": round(
            sum(item["elapsed_seconds"] for item in tasks.values()), 3
        ),
        "coverage_summary": {
            "expected_cover_goals": len(REQUIRED_COVERS),
            "reached_cover_goals": len(tasks.get("cover", {}).get("witnesses", [])),
        },
    }
    write_json(WORK_ROOT / "summary.json", summary)
    print(
        f"Phase 6B wrapper formal {overall}: "
        f"{sum(1 for t in tasks.values() if t['status'] == 'PASS')}/{len(tasks)} tasks; "
        f"{summary['coverage_summary']['reached_cover_goals']}/"
        f"{summary['coverage_summary']['expected_cover_goals']} cover goals witnessed"
    )
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
