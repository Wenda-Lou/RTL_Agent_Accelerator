#!/usr/bin/env python3
"""Run the Phase 2 golden, directed, constrained-random, and coverage checks."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
TESTS_DIR = ROOT / "verification" / "cocotb" / "tests"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS_DIR))

from tool_environment import find_tool, tool_environment

os.environ.update(tool_environment())

from cocotb_tools.runner import get_runner

from verification.cocotb.coverage import (
    REQUIRED_BIN_NAMES,
    SPECS,
)
from verification.cocotb.metadata import (
    BASELINE_COMMIT,
    BASELINE_RTL_SHA256,
    BASELINE_TAG,
    PHASE2_SIMULATOR,
    reproduction_command,
    verify_frozen_rtl_hashes,
)
from verification.cocotb.reporting import write_json
from verification.cocotb.result_validation import (
    ExpectedRun,
    validate_case_artifacts,
)

GENERATED_ROOT = ROOT / "reports" / "generated" / "phase2"
CURATED_DIR = ROOT / "reports" / "phase2"
RTL_FILES = tuple(BASELINE_RTL_SHA256)
DEPTHS = (1, 3, 4)
RANDOM_SEEDS = (1103, 2207, 3301, 4409, 5519)
RANDOM_RESET_SEEDS = (9103, 9209)
ACCEPTED_PER_RANDOM_RUN = 1000
ACCEPTED_PER_RANDOM_RESET_RUN = 300
EXPECTED_PHASE1_CHECKS = 26


@dataclass(frozen=True)
class Scenario:
    module: str
    testcase: str
    needs_seed: bool
    default_accepted: int | None
    harness_mode: str = "whitebox"


SCENARIOS: dict[str, Scenario] = {
    "directed-arithmetic": Scenario("test_directed", "test_directed_arithmetic", False, None),
    "directed-streaming": Scenario("test_directed", "test_directed_streaming", False, None),
    "directed-reset": Scenario("test_directed", "test_directed_reset", False, None),
    "short-reset-pulse": Scenario("test_directed", "test_short_reset_pulse", False, None),
    "performance": Scenario("test_directed", "test_performance_contract", False, None),
    "random-regression": Scenario("test_random", "test_random_regression", True, ACCEPTED_PER_RANDOM_RUN),
    "random-reset": Scenario("test_random", "test_random_reset", True, ACCEPTED_PER_RANDOM_RESET_RUN),
    "blackbox-arithmetic": Scenario(
        "test_blackbox", "test_blackbox_arithmetic", False, None, "blackbox"
    ),
    "blackbox-streaming": Scenario(
        "test_blackbox", "test_blackbox_streaming", False, None, "blackbox"
    ),
}

DIRECTED_SCENARIOS = (
    "directed-arithmetic",
    "directed-streaming",
    "directed-reset",
    "short-reset-pulse",
    "performance",
)

BLACKBOX_SCENARIOS = (
    "blackbox-arithmetic",
    "blackbox-streaming",
)

UNIT_GROUPS = (
    ("golden_model", ["verification/unit/test_golden_model.py"], "unit_golden_model.log"),
    (
        "infrastructure_self_tests",
        ["verification/unit/test_scoreboard.py"],
        "unit_infrastructure_self_tests.log",
    ),
    ("coverage_tests", ["verification/unit/test_coverage.py"], "unit_coverage.log"),
    (
        "runner_validation_tests",
        ["verification/infrastructure/test_runner_validation.py"],
        "unit_runner_validation.log",
    ),
)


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


def _tools() -> dict[str, str]:
    return {
        "python": sys.version.split()[0],
        "cocotb": importlib.metadata.version("cocotb"),
        "simulator": PHASE2_SIMULATOR,
        "iverilog": _version_of(find_tool("iverilog"), ["-V"]),
        "verilator": _version_of(find_tool("verilator"), ["--version"]),
        "yosys": _version_of(find_tool("yosys"), ["-V"]),
        "verilator_role": "lint and elaboration only (cocotb+Verilator unsupported natively)",
    }


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _prepare_directory(path: Path) -> Path:
    resolved = path.resolve()
    generated_root = GENERATED_ROOT.resolve()
    if resolved != generated_root and generated_root not in resolved.parents:
        raise RuntimeError(f"refusing to clear non-generated directory: {resolved}")
    if resolved.exists():
        shutil.rmtree(resolved)
    (resolved / "build").mkdir(parents=True)
    (resolved / "results").mkdir(parents=True)
    (resolved / "failures").mkdir(parents=True)
    (resolved / "logs").mkdir(parents=True)
    return resolved


def _run_logged(
    command: list[str], log_path: Path, *, timeout: int = 1200
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        check=False,
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        "$ " + " ".join(command) + "\n\n" + completed.stdout + "\n" + completed.stderr,
        encoding="utf-8",
    )
    return completed


def _run_pytest_group(paths: list[str], log_path: Path) -> dict[str, Any]:
    completed = _run_logged(
        [sys.executable, "-m", "pytest", "-q", *paths], log_path
    )
    match = re.search(r"(\d+) passed", completed.stdout)
    passed = int(match.group(1)) if match else 0
    return {
        "status": "PASS" if completed.returncode == 0 and passed > 0 else "FAIL",
        "exit_code": completed.returncode,
        "passed": passed,
        "command": "python -m pytest -q " + " ".join(paths),
        "log": _relative(log_path),
    }


def _run_unit_gates(base_dir: Path) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for name, paths, log_name in UNIT_GROUPS:
        results[name] = _run_pytest_group(paths, base_dir / "logs" / log_name)
    return results


def _build_runner(
    base_dir: Path,
    depth: int,
    *,
    waves: bool,
    cache: dict[tuple[int, bool], Any],
) -> tuple[Any, Path]:
    key = (depth, waves)
    if key in cache:
        return cache[key], bool(waves)
    build_dir = base_dir / "build" / (
        f"icarus_depth_{depth}" + ("_waves" if waves else "")
    )
    build_dir.mkdir(parents=True, exist_ok=True)
    build_log = base_dir / "logs" / (
        f"build_depth_{depth}" + ("_waves" if waves else "") + ".log"
    )
    runner = get_runner(PHASE2_SIMULATOR)
    runner.build(
        sources=[str(ROOT / relative) for relative in RTL_FILES],
        hdl_toplevel="dot_product_top",
        build_dir=build_dir,
        parameters={"FIFO_DEPTH": depth},
        always=True,
        timescale=("1ns", "1ps"),
        waves=waves,
        log_file=build_log,
    )
    cache[key] = runner
    return runner, bool(waves)


def _run_cocotb_case(
    base_dir: Path,
    build_cache: dict[tuple[int, bool], Any],
    scenario_name: str,
    depth: int,
    *,
    seed: int | None = None,
    accepted: int | None = None,
    waves: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    scenario = SCENARIOS[scenario_name]
    if scenario.needs_seed and seed is None:
        raise ValueError(f"{scenario_name} requires --seed")
    if not scenario.needs_seed and seed is not None:
        raise ValueError(f"{scenario_name} does not take --seed")
    accepted_effective = (
        accepted if accepted is not None else scenario.default_accepted
    )
    suffix = (
        f"{scenario_name}-d{depth}"
        + (f"-s{seed}" if seed is not None else "")
    )
    result_file = base_dir / "results" / f"{suffix}.json"
    failure_file = base_dir / "failures" / f"{suffix}.json"
    validation_file = base_dir / "failures" / f"{suffix}.validation.json"
    log_file = base_dir / "logs" / f"{suffix}.log"
    results_xml = base_dir / "results" / f"{suffix}.xml"
    for stale in (result_file, failure_file, validation_file, results_xml, log_file):
        if stale.exists():
            stale.unlink()

    extra_env = {
        "PHASE2_DEPTH": str(depth),
        "PHASE2_HARNESS_MODE": scenario.harness_mode,
        "PHASE2_TEST_MODULE": scenario.module,
        "PHASE2_TESTCASE": scenario.testcase,
        "PHASE2_RESULT_FILE": str(result_file),
        "PHASE2_FAILURE_FILE": str(failure_file),
        "PHASE2_SIMULATOR": PHASE2_SIMULATOR,
        "PHASE2_SIMULATOR_VERSION": _tools()["iverilog"],
    }
    if seed is not None:
        extra_env["PHASE2_SEED"] = str(seed)
    if accepted_effective is not None:
        extra_env["PHASE2_ACCEPTED_TARGET"] = str(accepted_effective)

    runner_returned_path: Path | None = None
    runner_error: BaseException | None = None
    try:
        runner, _ = _build_runner(base_dir, depth, waves=waves, cache=build_cache)
        returned = runner.test(
            test_module=scenario.module,
            hdl_toplevel="dot_product_top",
            testcase=scenario.testcase,
            test_dir=str(TESTS_DIR),
            build_dir=str(
                base_dir
                / "build"
                / (f"icarus_depth_{depth}" + ("_waves" if waves else ""))
            ),
            results_xml=str(results_xml),
            log_file=str(log_file),
            extra_env=extra_env,
            seed=seed if seed is not None else 0,
            waves=waves,
            timescale=("1ns", "1ps"),
        )
        runner_returned_path = Path(returned).resolve()
    except BaseException as error:  # cocotb runner uses SystemExit for tool errors
        runner_error = error

    expected = ExpectedRun(
        scenario=scenario_name,
        test_module=scenario.module,
        testcase=scenario.testcase,
        fifo_depth=depth,
        seed=seed,
        accepted_target=accepted_effective,
        harness_mode=scenario.harness_mode,
    )
    validation = validate_case_artifacts(
        results_xml,
        result_file,
        expected,
        runner_returned_path=runner_returned_path,
    )
    validation_errors = list(validation.errors)
    if runner_error is not None:
        validation_errors.insert(
            0,
            f"cocotb runner raised {type(runner_error).__name__}: {runner_error}",
        )
    validation_ok = validation.ok and runner_error is None

    payload: dict[str, Any] = {}
    if result_file.is_file():
        try:
            parsed = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            parsed = None
        if isinstance(parsed, dict):
            payload = parsed

    def _dict_field(name: str) -> dict[str, Any] | None:
        value = payload.get(name)
        return value if isinstance(value, dict) else None

    coverage: dict[str, Any] = (
        payload.get("coverage", {}) if validation_ok else {}
    )

    summary: dict[str, Any] = {
        "scenario": scenario_name,
        "fifo_depth": depth,
        "seed": seed,
        "accepted_target": accepted_effective,
        "harness_mode": scenario.harness_mode,
        "status": "PASS" if validation_ok else "FAIL",
        "cycles": payload.get("cycles")
        if isinstance(payload.get("cycles"), int)
        and not isinstance(payload.get("cycles"), bool)
        else None,
        "driver": _dict_field("driver"),
        "accounting": _dict_field("accounting"),
        "scoreboard": _dict_field("scoreboard"),
        "monitors": _dict_field("monitors"),
        "test_metrics": _dict_field("test_metrics") or {},
        "result_file": _relative(result_file),
        "results_xml": _relative(results_xml),
        "log_file": _relative(log_file),
        "runner_returned_path": (
            _relative(runner_returned_path)
            if runner_returned_path is not None
            else None
        ),
        "validation": validation.to_dict(),
        "reproduction_command": reproduction_command(
            scenario_name, depth, seed, accepted_effective
        ),
    }
    if waves:
        build_dir = base_dir / "build" / f"icarus_depth_{depth}_waves"
        waveforms = sorted(
            [*build_dir.glob("*.fst"), *build_dir.glob("*.vcd")]
        )
        if waveforms:
            summary["waveform_file"] = _relative(waveforms[0])
            summary["reproduction_command"] += " --waves"
    if not validation_ok:
        if runner_error is not None:
            error_category = "simulator_toolchain_error"
            error_details_value = {
                "exception_type": type(runner_error).__name__,
                "message": str(runner_error),
            }
        elif isinstance(payload.get("error_category"), str):
            error_category = payload["error_category"]
            error_details_value = payload.get("error", {})
        else:
            error_category = "result_validation_error"
            error_details_value = {}

        validation_failure = {
            "schema": 1,
            "status": "FAIL",
            "error_category": error_category,
            "scenario": scenario_name,
            "fifo_depth": depth,
            "seed": seed,
            "accepted_target": accepted_effective,
            "harness_mode": scenario.harness_mode,
            "validation_errors": validation_errors,
            "runner_returned_path": (
                _relative(runner_returned_path)
                if runner_returned_path is not None
                else None
            ),
            "result_json_present": result_file.is_file(),
            "junit_xml_present": results_xml.is_file(),
            "result_file": _relative(result_file),
            "results_xml": _relative(results_xml),
            "log_file": _relative(log_file),
            "error": error_details_value,
            "baseline_commit": BASELINE_COMMIT,
            "baseline_tag": BASELINE_TAG,
            "reproduction_command": reproduction_command(
                scenario_name, depth, seed, accepted_effective
            ),
        }
        write_json(validation_file, validation_failure)
        summary["validation_file"] = _relative(validation_file)
        summary["validation_errors"] = validation_errors
        summary["error_category"] = error_category
        summary["error"] = error_details_value
        if failure_file.is_file():
            summary["failure_file"] = _relative(failure_file)
            summary["harness_failure_file"] = _relative(failure_file)
        else:
            summary["failure_file"] = _relative(validation_file)
    return summary, coverage


def _aggregate_coverage(
    cases: list[tuple[dict[str, Any], dict[str, Any]]],
) -> tuple[dict[str, Any], dict[str, int]]:
    hits = {spec.name: 0 for spec in SPECS}
    for _, coverage in cases:
        bins = coverage.get("bins", {}) if isinstance(coverage, dict) else {}
        for name, record in bins.items():
            if name in hits:
                hits[name] += int(record.get("hits", 0))
    uncovered = [name for name in REQUIRED_BIN_NAMES if hits[name] == 0]
    bins_report = {
        spec.name: {
            "group": spec.group,
            "description": spec.description,
            "required": spec.required,
            "hits": hits[spec.name],
        }
        for spec in SPECS
    }
    groups: dict[str, dict[str, int]] = {}
    for spec in SPECS:
        group = groups.setdefault(spec.group, {"bins": 0, "hit_bins": 0, "hits": 0})
        group["bins"] += 1
        group["hits"] += hits[spec.name]
        if hits[spec.name] > 0:
            group["hit_bins"] += 1
    coverage_report = {
        "schema": 1,
        "scope": "Functional coverage bins for Phase 2; not RTL code coverage",
        "code_coverage_collected": False,
        "required_bins_total": len(REQUIRED_BIN_NAMES),
        "required_bins_hit": len(REQUIRED_BIN_NAMES) - len(uncovered),
        "uncovered_required_bins": uncovered,
        "groups": groups,
        "bins": bins_report,
    }
    return coverage_report, hits


def _accounting_ok(cases: list[dict[str, Any]]) -> bool:
    for summary in cases:
        accounting = summary.get("accounting")
        if not isinstance(accounting, dict):
            return False
        if summary.get("status") != "PASS":
            return False
        if accounting.get("outstanding") != 0:
            return False
        if accounting.get("accepted") != (
            accounting.get("completed", -1) + accounting.get("flushed", -1)
        ):
            return False
    return True


def _run_phase1_gate(base_dir: Path) -> dict[str, Any]:
    completed = _run_logged(
        [sys.executable, "scripts/run_phase1_tests.py"],
        base_dir / "logs" / "phase1_regression.log",
    )
    match = re.search(r"(\d+) checks recorded", completed.stdout)
    count = int(match.group(1)) if match else 0
    return {
        "status": (
            "PASS"
            if completed.returncode == 0 and count == EXPECTED_PHASE1_CHECKS
            else "FAIL"
        ),
        "exit_code": completed.returncode,
        "checks_passed": count,
        "expected_checks": EXPECTED_PHASE1_CHECKS,
        "command": "python scripts/run_phase1_tests.py",
        "log": _relative(base_dir / "logs" / "phase1_regression.log"),
    }


def _base_report(
    *,
    status: str,
    unit: dict[str, Any],
    phase1: dict[str, Any] | None,
    cases: list[tuple[dict[str, Any], dict[str, Any]]],
    coverage_report: dict[str, Any],
    blackbox_cases: list[tuple[dict[str, Any], dict[str, Any]]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    summaries = [summary for summary, _ in cases]
    random_runs = [s for s in summaries if s["scenario"] == "random-regression"]
    random_reset_runs = [s for s in summaries if s["scenario"] == "random-reset"]
    directed_runs = [
        s for s in summaries if s["scenario"] not in ("random-regression", "random-reset")
    ]
    report = {
        "schema": 1,
        "status": status,
        "verdict": status,
        "scope": "Phase 2 independent functional verification; not formal proof or holdout",
        "baseline": {
            "commit": BASELINE_COMMIT,
            "tag": BASELINE_TAG,
            "rtl_sha256": BASELINE_RTL_SHA256,
        },
        "tools": _tools(),
        "unit_tests": unit,
        "phase1_regression": phase1,
        "directed_runs": directed_runs,
        "random_regression": {
            "fifo_depths": list(DEPTHS),
            "seeds": list(RANDOM_SEEDS),
            "accepted_target_per_run": ACCEPTED_PER_RANDOM_RUN,
            "runs": random_runs,
            "total_accepted": sum(
                int((summary.get("accounting") or {}).get("accepted", 0))
                for summary in random_runs
            ),
            "required_total_accepted": 15_000,
        },
        "random_reset_runs": random_reset_runs,
        "blackbox_only_runs": [summary for summary, _ in (blackbox_cases or [])],
        "coverage_scope": (
            "white-box acceptance runs only; black-box-only portability runs "
            "are recorded separately and excluded from required coverage"
        ),
        "coverage": {
            "report_file": "reports/phase2/coverage.json",
            **{
                key: coverage_report[key]
                for key in (
                    "required_bins_total",
                    "required_bins_hit",
                    "uncovered_required_bins",
                )
            },
        },
        "simulator_policy": {
            "primary_cocotb_simulator": PHASE2_SIMULATOR,
            "verilator_role": "lint and elaboration only on native Windows",
            "blocker": (
                "cocotb 2.1.0 native Windows has no cocotbvpi_verilator.dll, "
                "the runner uses Unix rpath/link flags, and Verilator is not "
                "available as verilator.exe; see docs/PHASE1_REVIEW.md"
            ),
        },
    }
    if extra:
        report.update(extra)
    return report


def _random_gate(cases: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    summaries = [s for s, _ in cases if s["scenario"] == "random-regression"]
    by_depth: dict[str, dict[str, Any]] = {}
    all_good = True
    total = 0
    for depth in DEPTHS:
        runs = [s for s in summaries if s["fifo_depth"] == depth]
        seeds = sorted({int(s["seed"]) for s in runs if s.get("seed") is not None})
        accepted_total = sum(
            int((s.get("accounting") or {}).get("accepted", 0)) for s in runs
        )
        each_ok = (
            len(runs) == len(RANDOM_SEEDS)
            and len(seeds) >= 5
            and all(s.get("status") == "PASS" for s in runs)
            and all(
                int((s.get("accounting") or {}).get("accepted", 0)) >= 1000
                for s in runs
            )
        )
        by_depth[str(depth)] = {
            "runs": len(runs),
            "distinct_seeds": seeds,
            "accepted": accepted_total,
            "target_met": each_ok,
        }
        total += accepted_total
        all_good = all_good and each_ok
    return {
        "meets_target": all_good and total >= 15_000,
        "total_accepted": total,
        "required_total": 15_000,
        "per_depth": by_depth,
    }


def run_full(base_dir: Path) -> int:
    base_dir = _prepare_directory(base_dir)
    frozen_errors = verify_frozen_rtl_hashes()
    if frozen_errors:
        for error in frozen_errors:
            print(f"[FROZEN BASELINE ERROR] {error}", file=sys.stderr)
        return 2

    print("Phase 2 full functional regression")
    print(f"Baseline commit: {BASELINE_COMMIT}")
    print(f"Baseline tag:    {BASELINE_TAG}")
    print(f"Frozen RTL hashes: OK ({len(BASELINE_RTL_SHA256)} files)")
    print()

    unit = _run_unit_gates(base_dir)
    for unit_name, unit_result in unit.items():
        print(
            f"Unit gate {unit_name}: {unit_result['status']} "
            f"({unit_result['passed']} passed)"
        )
    if any(result["status"] != "PASS" for result in unit.values()):
        print("Unit/self-test gate failed; stopping before RTL simulations.", file=sys.stderr)
        return 1

    phase1 = _run_phase1_gate(base_dir)
    print(
        f"Phase 1 regression: {phase1['status']} "
        f"({phase1['checks_passed']} checks)"
    )
    if phase1["status"] != "PASS":
        print("Phase 1 regression gate failed; stopping before Phase 2 simulations.", file=sys.stderr)
        return 1

    cases: list[tuple[dict[str, Any], dict[str, Any]]] = []
    blackbox_cases: list[tuple[dict[str, Any], dict[str, Any]]] = []
    build_cache: dict[tuple[int, bool], Any] = {}

    def execute(
        scenario_name: str,
        depth: int,
        *,
        seed: int | None = None,
        accepted: int | None = None,
        destination: list[tuple[dict[str, Any], dict[str, Any]]] | None = None,
    ) -> None:
        summary, coverage = _run_cocotb_case(
            base_dir,
            build_cache,
            scenario_name,
            depth,
            seed=seed,
            accepted=accepted,
        )
        (cases if destination is None else destination).append((summary, coverage))
        detail = ""
        accounting = summary.get("accounting") or {}
        if accounting:
            detail = (
                f" accepted={accounting.get('accepted')}"
                f" completed={accounting.get('completed')}"
                f" flushed={accounting.get('flushed')}"
            )
        print(
            f"[{summary['status']}] {scenario_name} depth={depth}"
            + (f" seed={seed}" if seed is not None else "")
            + detail
        )

    for depth in DEPTHS:
        for scenario_name in DIRECTED_SCENARIOS:
            execute(scenario_name, depth)

    for depth in DEPTHS:
        for seed in RANDOM_SEEDS:
            execute(
                "random-regression",
                depth,
                seed=seed,
                accepted=ACCEPTED_PER_RANDOM_RUN,
            )

    for depth in DEPTHS:
        for seed in RANDOM_RESET_SEEDS:
            execute(
                "random-reset",
                depth,
                seed=seed,
                accepted=ACCEPTED_PER_RANDOM_RESET_RUN,
            )

    for depth in DEPTHS:
        for scenario_name in BLACKBOX_SCENARIOS:
            execute(scenario_name, depth, destination=blackbox_cases)

    coverage_report, _ = _aggregate_coverage(cases)
    random_gate = _random_gate(cases)
    summaries = [summary for summary, _ in cases]
    blackbox_summaries = [summary for summary, _ in blackbox_cases]
    all_acceptance_cases_pass = all(
        summary["status"] == "PASS" for summary in summaries
    )
    all_blackbox_cases_pass = all(
        summary["status"] == "PASS" for summary in blackbox_summaries
    )
    all_cases_pass = all_acceptance_cases_pass and all_blackbox_cases_pass
    accounting_ok = _accounting_ok(summaries + blackbox_summaries)
    coverage_ok = not coverage_report["uncovered_required_bins"]
    whitebox_ok = len(summaries) == len(DEPTHS) * (
        len(DIRECTED_SCENARIOS) + len(RANDOM_SEEDS) + len(RANDOM_RESET_SEEDS)
    ) and all(
        summary.get("harness_mode") == "whitebox"
        and isinstance(summary.get("monitors"), dict)
        and int(summary["monitors"].get("whitebox_checks", 0)) > 0
        for summary in summaries
    )
    expected_blackbox = {
        (scenario_name, depth)
        for depth in DEPTHS
        for scenario_name in BLACKBOX_SCENARIOS
    }
    actual_blackbox = {
        (summary.get("scenario"), summary.get("fifo_depth"))
        for summary in blackbox_summaries
    }
    blackbox_ok = (
        len(blackbox_cases) == len(expected_blackbox)
        and actual_blackbox == expected_blackbox
        and all(
            summary.get("harness_mode") == "blackbox"
            and isinstance(summary.get("monitors"), dict)
            and summary["monitors"].get("whitebox_checks") == 0
            for summary in blackbox_summaries
        )
        and all_blackbox_cases_pass
    )
    passed = (
        all_cases_pass
        and accounting_ok
        and coverage_ok
        and random_gate["meets_target"]
        and whitebox_ok
        and blackbox_ok
    )
    status = "PASS" if passed else "FAIL"
    report = _base_report(
        status=status,
        unit=unit,
        phase1=phase1,
        cases=cases,
        coverage_report=coverage_report,
        blackbox_cases=blackbox_cases,
        extra={
            "random_regression_gate": random_gate,
            "all_cases_passed": all_cases_pass,
            "acceptance_cases_passed": all_acceptance_cases_pass,
            "blackbox_only_cases_passed": all_blackbox_cases_pass,
            "transaction_accounting_ok": accounting_ok,
            "coverage_gate_passed": coverage_ok,
            "whitebox_invariants_gate": {
                "passed": whitebox_ok,
                "acceptance_runs": len(summaries),
                "expected_acceptance_runs": len(DEPTHS)
                * (len(DIRECTED_SCENARIOS) + len(RANDOM_SEEDS) + len(RANDOM_RESET_SEEDS)),
                "all_acceptance_runs_whitebox": all(
                    summary.get("harness_mode") == "whitebox"
                    for summary in summaries
                ),
                "all_acceptance_runs_have_whitebox_checks": all(
                    isinstance(summary.get("monitors"), dict)
                    and int(summary["monitors"].get("whitebox_checks", 0)) > 0
                    for summary in summaries
                ),
            },
            "blackbox_mode_gate": {
                "passed": blackbox_ok,
                "runs": len(blackbox_cases),
                "expected_runs": len(expected_blackbox),
                "scenarios": list(BLACKBOX_SCENARIOS),
                "depths": list(DEPTHS),
                "all_blackbox_mode": all(
                    summary.get("harness_mode") == "blackbox"
                    for summary in blackbox_summaries
                ),
                "all_zero_whitebox_checks": all(
                    isinstance(summary.get("monitors"), dict)
                    and summary["monitors"].get("whitebox_checks") == 0
                    for summary in blackbox_summaries
                ),
            },
            "review_corrections": ["DV-01", "DV-02", "DV-03", "DV-04"],
            "frozen_rtl_unchanged": True,
        },
    )
    write_json(base_dir / "regression_results.json", report)
    write_json(base_dir / "coverage.json", coverage_report)

    CURATED_DIR.mkdir(parents=True, exist_ok=True)
    write_json(CURATED_DIR / "regression_results.json", report)
    write_json(CURATED_DIR / "coverage.json", coverage_report)
    print()
    print(
        f"Random regression: {random_gate['total_accepted']} accepted "
        f"(required 15000); coverage bins hit "
        f"{coverage_report['required_bins_hit']}/{coverage_report['required_bins_total']}."
    )
    if not passed:
        if not all_cases_pass:
            print("FAIL: one or more cocotb cases did not pass.", file=sys.stderr)
        if not random_gate["meets_target"]:
            print("FAIL: randomized depth/seed/accepted target was not met.", file=sys.stderr)
        if not accounting_ok:
            print("FAIL: transaction accounting did not close for every case.", file=sys.stderr)
        if not coverage_ok:
            print(
                "FAIL: uncovered required bins: "
                + ", ".join(coverage_report["uncovered_required_bins"]),
                file=sys.stderr,
            )
        if not whitebox_ok:
            print(
                "FAIL: white-box acceptance runs did not execute required invariants.",
                file=sys.stderr,
            )
        if not blackbox_ok:
            print(
                "FAIL: black-box-only portability runs did not meet their gate.",
                file=sys.stderr,
            )
        return 1
    print("Phase 2 PASS: frozen baseline, unit/self-tests, Phase 1, directed, random,")
    print("white-box coverage/invariants, black-box portability, accounting, and")
    print("latency/II gates all passed.")
    print("Local Phase 2 acceptance does not imply hosted CI acceptance or full verification.")
    return 0


def run_quick(base_dir: Path) -> int:
    base_dir = _prepare_directory(base_dir)
    frozen_errors = verify_frozen_rtl_hashes()
    if frozen_errors:
        for error in frozen_errors:
            print(f"[FROZEN BASELINE ERROR] {error}", file=sys.stderr)
        return 2

    unit = _run_unit_gates(base_dir)
    for unit_name, unit_result in unit.items():
        print(
            f"Unit gate {unit_name}: {unit_result['status']} "
            f"({unit_result['passed']} passed)"
        )
    if any(result["status"] != "PASS" for result in unit.values()):
        return 1

    summary, _ = _run_cocotb_case(
        base_dir,
        {},
        "random-regression",
        4,
        seed=4242,
        accepted=64,
    )
    print(
        f"[{summary['status']}] quick cocotb smoke: random-regression "
        f"depth=4 seed=4242 accepted={summary.get('accounting', {}).get('accepted')}"
    )
    payload = {
        "schema": 1,
        "status": "PASS" if summary["status"] == "PASS" else "FAIL",
        "kind": "quick-smoke",
        "note": "Quick smoke is not the Phase 2 acceptance regression.",
        "unit_tests": unit,
        "golden_model": unit["golden_model"],
        "infrastructure_self_tests": unit["infrastructure_self_tests"],
        "coverage_tests": unit["coverage_tests"],
        "runner_validation_tests": unit["runner_validation_tests"],
        "run": summary,
    }
    write_json(base_dir / "quick_results.json", payload)
    if summary["status"] != "PASS":
        print(f"Quick smoke failed; see {summary.get('failure_file')}", file=sys.stderr)
        return 1
    print("Phase 2 quick smoke PASS (not the full acceptance regression).")
    return 0


def run_single(
    base_dir: Path,
    scenario_name: str,
    depth: int,
    *,
    seed: int | None,
    accepted: int | None,
    waves: bool,
) -> int:
    base_dir = _prepare_directory(base_dir)
    if depth not in DEPTHS:
        print(f"--depth must be one of {DEPTHS}", file=sys.stderr)
        return 2
    if scenario_name not in SCENARIOS:
        print("scenario must be one of: " + ", ".join(SCENARIOS), file=sys.stderr)
        return 2
    summary, _ = _run_cocotb_case(
        base_dir,
        {},
        scenario_name,
        depth,
        seed=seed,
        accepted=accepted,
        waves=waves,
    )
    write_json(base_dir / "single_result.json", summary)
    print(f"[{summary['status']}] {scenario_name} depth={depth} seed={seed}")
    print("Reproduction: " + summary["reproduction_command"])
    print("Result: " + summary["result_file"])
    if summary.get("waveform_file"):
        print("Waveform: " + summary["waveform_file"])
    if summary["status"] != "PASS":
        print("Failure artifact: " + str(summary.get("failure_file")), file=sys.stderr)
        print(f"Error category: {summary.get('error_category')}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--quick", action="store_true", help="run unit/self-test gate and a small cocotb smoke")
    mode.add_argument("--full", action="store_true", help="run the complete Phase 2 acceptance regression locally")
    mode.add_argument("--only", choices=tuple(SCENARIOS), help="reproduce one cocotb test at one configuration")
    parser.add_argument("--depth", type=int, choices=DEPTHS, help="FIFO depth for --only")
    parser.add_argument("--seed", type=int, help="deterministic seed for --only")
    parser.add_argument("--accepted", type=int, help="accepted transaction target override for --only")
    parser.add_argument("--waves", action="store_true", help="enable optional VCD for --only")
    args = parser.parse_args()

    if args.quick:
        if args.depth is not None or args.seed is not None or args.accepted is not None or args.waves:
            parser.error("--depth/--seed/--accepted/--waves are only valid with --only")
        return run_quick(GENERATED_ROOT / "quick")
    if args.full:
        if args.depth is not None or args.seed is not None or args.accepted is not None or args.waves:
            parser.error("--depth/--seed/--accepted/--waves are only valid with --only")
        return run_full(GENERATED_ROOT / "full")

    if args.depth is None:
        parser.error("--only requires --depth")
    if SCENARIOS[args.only].needs_seed and args.seed is None:
        parser.error(f"--only {args.only} requires --seed")
    if not SCENARIOS[args.only].needs_seed and args.seed is not None:
        parser.error(f"--only {args.only} does not accept --seed")
    return run_single(
        GENERATED_ROOT / "single",
        args.only,
        args.depth,
        seed=args.seed,
        accepted=args.accepted,
        waves=args.waves,
    )


if __name__ == "__main__":
    raise SystemExit(main())
