#!/usr/bin/env python3
"""Run Phase 6B pin-level Tiny Tapeout wrapper cocotb DV locally.

The runner builds the promoted wrapper plus the four frozen core RTL files
with Icarus Verilog, runs the directed and seeded-random cocotb testcases, and
writes machine-readable summaries under reports/generated/phase6b/dv/.
It never edits RTL and never launches cloud ASIC hardening.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
for path in (str(ROOT), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from tool_environment import find_tool, tool_environment  # noqa: E402

os.environ.update(tool_environment())

from cocotb_tools.runner import get_runner  # noqa: E402

from asic.phase6b_constants import (  # noqa: E402
    DIRECTED_CASES,
    DV_SEEDS,
    DV_TARGET_PER_SEED,
    FIFO_DEPTH,
    FROZEN_RTL_FILES,
    FROZEN_RTL_SHA256,
    PHASE6B_SCHEMA,
    QUICK_SEED,
    QUICK_TARGET_FRAMES,
    RANDOM_CASE,
    WRAPPER_PROMOTED,
    WRAPPER_SHA256,
    WRAPPER_SIZE_BYTES,
)
from verification.cocotb.metadata import verify_frozen_rtl_hashes  # noqa: E402
from verification.cocotb.reporting import write_json  # noqa: E402

TESTS_DIR = ROOT / "asic" / "verification" / "cocotb" / "tests"
GENERATED_ROOT = ROOT / "reports" / "generated" / "phase6b" / "dv"
SIMULATOR = "icarus"
HDL_TOPLEVEL = "tt_um_wenda_siliconpilot"
RTL_SOURCES = (
    WRAPPER_PROMOTED,
    "rtl/sync_fifo.sv",
    "rtl/int8_multiply_lanes.sv",
    "rtl/dot_product_add_tree.sv",
    "rtl/dot_product_top.sv",
)


@dataclass(frozen=True)
class Case:
    name: str
    module: str
    testcase: str
    scenario: str
    random: bool = False


CASES: dict[str, Case] = {
    "arithmetic": Case(
        "arithmetic",
        "test_wrapper_directed",
        "test_wrapper_arithmetic",
        "wrapper-directed-arithmetic",
    ),
    "midframe-reset": Case(
        "midframe-reset",
        "test_wrapper_directed",
        "test_wrapper_midframe_reset",
        "wrapper-directed-midframe-reset",
    ),
    "busy-write-rejection": Case(
        "busy-write-rejection",
        "test_wrapper_directed",
        "test_wrapper_busy_write_rejection",
        "wrapper-directed-busy-write-rejection",
    ),
    "ena-isolation": Case(
        "ena-isolation",
        "test_wrapper_directed",
        "test_wrapper_ena_isolation",
        "wrapper-directed-ena-isolation",
    ),
    "six-frame-saturation": Case(
        "six-frame-saturation",
        "test_wrapper_directed",
        "test_wrapper_six_frame_saturation",
        "wrapper-directed-six-frame-saturation",
    ),
    RANDOM_CASE: Case(
        RANDOM_CASE,
        "test_wrapper_random",
        "test_wrapper_random",
        "wrapper-random",
        True,
    ),
}


def _sha256(path: Path) -> str:
    import hashlib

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
            errors="replace",
            timeout=15,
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
    return lines[0][:200] if lines else "unknown"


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
        "cocotb": importlib.metadata.version("cocotb"),
        "simulator": SIMULATOR,
        "iverilog": _version_of(find_tool("iverilog"), ["-V"]),
        "iverilog_runtime": _version_of(find_tool("vvp"), ["-V"]),
    }


def _build_runner(base_dir: Path, *, waves: bool) -> tuple[Any, Path, Path]:
    build_dir = base_dir / "build" / (
        f"icarus_wrapper_d{FIFO_DEPTH}" + ("_waves" if waves else "")
    )
    build_dir.mkdir(parents=True, exist_ok=True)
    log_file = base_dir / "logs" / (
        f"build_wrapper_d{FIFO_DEPTH}" + ("_waves" if waves else "") + ".log"
    )
    log_file.parent.mkdir(parents=True, exist_ok=True)
    runner = get_runner(SIMULATOR)
    runner.build(
        sources=[str(ROOT / relative) for relative in RTL_SOURCES],
        hdl_toplevel=HDL_TOPLEVEL,
        build_dir=build_dir,
        parameters={"FIFO_DEPTH": FIFO_DEPTH},
        always=True,
        timescale=("1ns", "1ps"),
        waves=waves,
        log_file=log_file,
    )
    return runner, build_dir, log_file


def _validate_xml(xml_path: Path, testcase_name: str) -> list[str]:
    errors: list[str] = []
    if not xml_path.is_file():
        return [f"cocotb JUnit XML missing: {_relative(xml_path)}"]
    try:
        root = ElementTree.parse(xml_path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        return [f"malformed cocotb JUnit XML: {error}"]
    testcases = list(root.iter("testcase"))
    if not testcases:
        errors.append("cocotb JUnit XML contains no testcase records")
    for testcase in testcases:
        if testcase.get("name") != testcase_name:
            errors.append(
                f"cocotb JUnit testcase name {testcase.get('name')!r} "
                f"does not match {testcase_name!r}"
            )
        if testcase.find("failure") is not None or testcase.find("error") is not None:
            errors.append("cocotb JUnit XML records a failing testcase")
        if testcase.find("skipped") is not None:
            errors.append("cocotb JUnit XML records a skipped testcase")
    return errors


def _validate_payload(
    case: Case, payload: Any, *, seed: int | None, target: int | None
) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["result JSON is missing or not an object"]
    if payload.get("status") != "PASS":
        errors.append(f"result status is {payload.get('status')!r}, expected PASS")
    if payload.get("scenario") != case.scenario:
        errors.append(
            f"result scenario {payload.get('scenario')!r} != {case.scenario!r}"
        )
    if payload.get("fifo_depth") != FIFO_DEPTH:
        errors.append("result FIFO_DEPTH is not 4")
    scoreboard = payload.get("scoreboard")
    if not isinstance(scoreboard, dict):
        errors.append("result scoreboard snapshot is missing")
        scoreboard = {}
    if scoreboard.get("capacity_limit") != 6:
        errors.append("result saturation capacity limit is not six")
    if scoreboard.get("accepted") != scoreboard.get("completed") or scoreboard.get(
        "outstanding"
    ) != 0:
        errors.append("result scoreboard did not drain exactly")
    error_counts = payload.get("error_counts")
    if not isinstance(error_counts, dict):
        errors.append("result error_counts are missing")
    else:
        expected_keys = {"arithmetic", "ordering", "protocol", "x_state", "simulation"}
        if set(error_counts) != expected_keys:
            errors.append("result error_counts keys are not the five required classes")
        if any(value != 0 for value in error_counts.values()):
            errors.append("result reports a non-zero error count")
    counters = payload.get("counters")
    if not isinstance(counters, dict):
        errors.append("result counters are missing")
        counters = {}
    if counters.get("frames_accepted") != scoreboard.get("accepted"):
        errors.append("frame acceptance counters disagree with the scoreboard")
    if counters.get("frames_completed") != scoreboard.get("completed"):
        errors.append("frame completion counters disagree with the scoreboard")
    if case.random:
        if payload.get("seed") != seed:
            errors.append("random result seed mismatch")
        if payload.get("target_frames") != target:
            errors.append("random result target mismatch")
        if scoreboard.get("completed") != target:
            errors.append("random run did not complete the target frame count")
        metrics = payload.get("test_metrics", {}).get("random_regression", {})
        if metrics.get("frames_completed") != target:
            errors.append("random test metrics frame count mismatch")
        if counters.get("read_transfers") != 3 * int(target or -1):
            errors.append("random read transfer count is not three bytes per frame")
        if counters.get("busy_write_attempts", 0) <= 0:
            errors.append("random run never exercised a busy write attempt")
        if counters.get("read_stall_cycles", 0) <= 0:
            errors.append("random run never observed read backpressure")
        if metrics.get("write_bubble_cycles", 0) <= 0:
            errors.append("random run never inserted write bubbles")
    return errors


def _run_case(
    case: Case,
    *,
    base_dir: Path,
    build_runner: Any,
    build_dir: Path,
    seed: int | None,
    target: int | None,
    waves: bool,
) -> dict[str, Any]:
    suffix = case.name + (f"-s{seed}" if case.random and seed is not None else "")
    result_file = base_dir / "results" / f"{suffix}.json"
    failure_file = base_dir / "failures" / f"{suffix}.json"
    xml_file = base_dir / "results" / f"{suffix}.xml"
    log_file = base_dir / "logs" / f"{suffix}.log"
    for stale in (result_file, failure_file, xml_file, log_file):
        stale.parent.mkdir(parents=True, exist_ok=True)
        if stale.exists():
            stale.unlink()

    extra_env = {
        "PHASE6B_FIFO_DEPTH": str(FIFO_DEPTH),
        "PHASE6B_RESULT_FILE": str(result_file),
        "PHASE6B_FAILURE_FILE": str(failure_file),
        "PHASE6B_SIMULATOR": SIMULATOR,
        "PHASE6B_SIMULATOR_VERSION": tool_versions()["iverilog"],
        "PHASE6B_TESTCASE": case.testcase,
    }
    if case.random:
        extra_env["PHASE6B_SEED"] = str(seed)
        extra_env["PHASE6B_TARGET_FRAMES"] = str(target)

    runner_error: BaseException | None = None
    started = time.time()
    try:
        build_runner.test(
            test_module=case.module,
            hdl_toplevel=HDL_TOPLEVEL,
            testcase=case.testcase,
            test_dir=str(TESTS_DIR),
            build_dir=str(build_dir),
            results_xml=str(xml_file),
            log_file=str(log_file),
            extra_env=extra_env,
            seed=seed if case.random and seed is not None else 0,
            waves=waves,
            timescale=("1ns", "1ps"),
        )
    except BaseException as error:  # cocotb runner may raise SystemExit
        runner_error = error
    elapsed = round(time.time() - started, 3)

    payload: Any = None
    if result_file.is_file():
        try:
            payload = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            payload = None
            result_error = f"could not parse result JSON: {error}"
        else:
            result_error = None
    else:
        result_error = "result JSON was not written"

    errors: list[str] = []
    if runner_error is not None:
        errors.append(f"cocotb runner raised {type(runner_error).__name__}: {runner_error}")
    if result_error:
        errors.append(result_error)
    errors.extend(_validate_xml(xml_file, case.testcase))
    errors.extend(_validate_payload(case, payload, seed=seed, target=target))
    status = "PASS" if not errors else "FAIL"

    summary: dict[str, Any] = {
        "case": case.name,
        "module": case.module,
        "testcase": case.testcase,
        "scenario": case.scenario,
        "status": status,
        "seed": seed,
        "target_frames": target,
        "fifo_depth": FIFO_DEPTH,
        "elapsed_seconds": elapsed,
        "result_file": _relative(result_file),
        "results_xml": _relative(xml_file),
        "log_file": _relative(log_file),
        "failure_file": _relative(failure_file) if failure_file.is_file() else None,
        "cycles": payload.get("cycles") if isinstance(payload, dict) else None,
        "scoreboard": payload.get("scoreboard") if isinstance(payload, dict) else None,
        "counters": payload.get("counters") if isinstance(payload, dict) else None,
        "error_counts": payload.get("error_counts") if isinstance(payload, dict) else None,
        "validation_errors": errors,
        "reproduction_command": (
            f"python scripts/run_phase6b_wrapper_dv.py --only {case.name}"
            + (f" --seed {seed} --target {target}" if case.random else "")
        ),
    }
    if errors:
        print(f"FAIL {suffix}: " + "; ".join(errors))
    else:
        completed = summary["scoreboard"].get("completed") if summary["scoreboard"] else None
        print(
            f"PASS {suffix}: {summary['cycles']} cycles, "
            f"{completed} completed frames"
        )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--full", action="store_true", help="all directed + all four random seeds")
    mode.add_argument("--quick", action="store_true", help="all directed + one short random smoke")
    mode.add_argument("--only", choices=tuple(CASES), help="run one case")
    parser.add_argument("--seed", type=int, help="deterministic seed for --only random")
    parser.add_argument("--target", type=int, help="frame target for --only random")
    parser.add_argument("--waves", action="store_true", help="enable optional waveforms")
    args = parser.parse_args()
    if not (args.full or args.quick or args.only):
        parser.print_help()
        return 2
    if args.only is not None:
        if args.only != RANDOM_CASE and (args.seed is not None or args.target is not None):
            parser.error("--seed/--target are only valid with --only random")
        if args.only == RANDOM_CASE and (args.seed is None or args.target is None):
            parser.error("--only random requires --seed and --target")
    if args.only is None and (args.seed is not None or args.target is not None):
        parser.error("--seed/--target require --only random")

    baseline, baseline_errors = collection_baseline()
    if baseline_errors:
        print("Phase 6B DV baseline FAILED:")
        for error in baseline_errors:
            print(f" - {error}")
        return 1

    base_dir = GENERATED_ROOT
    for subdir in ("build", "results", "failures", "logs"):
        (base_dir / subdir).mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()

    cases: list[tuple[Case, int | None, int | None]] = []
    if args.full:
        for name in DIRECTED_CASES:
            cases.append((CASES[name], None, None))
        for seed in DV_SEEDS:
            cases.append((CASES[RANDOM_CASE], seed, DV_TARGET_PER_SEED))
        mode_name = "full"
    elif args.quick:
        for name in DIRECTED_CASES:
            cases.append((CASES[name], None, None))
        cases.append((CASES[RANDOM_CASE], QUICK_SEED, QUICK_TARGET_FRAMES))
        mode_name = "quick"
    else:
        case = CASES[str(args.only)]
        if args.only == RANDOM_CASE:
            cases.append((case, args.seed, args.target))
        else:
            cases.append((case, None, None))
        mode_name = f"only:{args.only}"

    results: list[dict[str, Any]] = []
    try:
        runner, build_dir, _build_log = _build_runner(base_dir, waves=args.waves)
    except BaseException as error:
        print(f"Phase 6B DV simulator build FAILED: {type(error).__name__}: {error}")
        return 1

    for case, seed, target in cases:
        results.append(
            _run_case(
                case,
                base_dir=base_dir,
                build_runner=runner,
                build_dir=build_dir,
                seed=seed,
                target=target,
                waves=args.waves,
            )
        )

    overall = "PASS" if all(result["status"] == "PASS" for result in results) else "FAIL"
    random_completed = sum(
        int(result["scoreboard"]["completed"])
        for result in results
        if result["status"] == "PASS"
        and result["scoreboard"]
        and result["case"] == RANDOM_CASE
    )
    directed_completed = sum(
        int(result["scoreboard"]["completed"])
        for result in results
        if result["status"] == "PASS"
        and result["scoreboard"]
        and result["case"] != RANDOM_CASE
    )
    summary = {
        "schema": PHASE6B_SCHEMA,
        "stage": "Phase 6B wrapper DV",
        "mode": mode_name,
        "status": overall,
        "started_at_utc": started_at,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": tool_versions(),
        "wrapper": baseline["wrapper"],
        "frozen_rtl": baseline["frozen_rtl"],
        "fifo_depth": FIFO_DEPTH,
        "totals": {
            "random_completed_frames": random_completed,
            "directed_completed_frames": directed_completed,
            "all_cases_completed_frames": random_completed + directed_completed,
        },
        "cases": results,
    }
    write_json(base_dir / "summary.json", summary)
    if args.full:
        print(
            f"Phase 6B DV full run {overall}: {len(results)} cases, "
            f"{random_completed} random completed frames across "
            f"{len(DV_SEEDS)} seeds, {directed_completed} directed completions"
        )
    else:
        print(
            f"Phase 6B DV {mode_name} run {overall}: {len(results)} cases, "
            f"{random_completed} random completed frames"
        )
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
