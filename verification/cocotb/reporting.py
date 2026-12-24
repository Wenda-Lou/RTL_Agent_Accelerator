"""Structured JSON result and failure artifact helpers."""

from __future__ import annotations

import json
import os
import platform
from pathlib import Path
from typing import Any

import cocotb

from .errors import Phase2Error
from .metadata import BASELINE_COMMIT, BASELINE_TAG, reproduction_command


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def error_category(error: BaseException) -> str:
    if isinstance(error, Phase2Error):
        return error.category
    if isinstance(error, (TimeoutError,)):
        return "timeout"
    if isinstance(error, (ImportError, ModuleNotFoundError, OSError)):
        return "simulator_toolchain_error"
    if isinstance(error, AssertionError):
        return "testbench_infrastructure_error"
    return "testbench_infrastructure_error"


def error_details(error: BaseException) -> dict[str, Any]:
    details = dict(getattr(error, "details", {}) or {})
    details.update(
        {
            "exception_type": type(error).__name__,
            "message": str(error),
        }
    )
    return details


def runtime_versions(simulator_version: str | None = None) -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "cocotb": cocotb.__version__,
        "simulator": os.environ.get("PHASE2_SIMULATOR", "icarus"),
        "simulator_version": simulator_version
        or os.environ.get("PHASE2_SIMULATOR_VERSION", "unknown"),
    }


def failure_record(
    *,
    scenario: str,
    fifo_depth: int,
    seed: int | None,
    accepted_target: int | None,
    error: BaseException,
    harness_state: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema": 1,
        "status": "FAIL",
        "error_category": error_category(error),
        "error": error_details(error),
        "baseline_commit": BASELINE_COMMIT,
        "baseline_tag": BASELINE_TAG,
        "test_name": scenario,
        "fifo_depth": fifo_depth,
        "seed": seed,
        "accepted_target": accepted_target,
        "toolchain": runtime_versions(),
        "reproduction_command": reproduction_command(
            scenario, fifo_depth, seed, accepted_target
        ),
        "failure_context": harness_state,
    }
