#!/usr/bin/env python3
"""Report tool and Python package availability without installing anything."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ToolResult:
    name: str
    available: bool
    version: str | None
    location: str | None


EXECUTABLES = {
    "git": ("git", "--version"),
    "make": ("make", "--version"),
    "verilator": ("verilator", "--version"),
    "iverilog": ("iverilog", "-V"),
    "yosys": ("yosys", "-V"),
    "sby": ("sby", "--version"),
    "sta": ("sta", "-version"),
}
PACKAGES = {
    "pytest": "pytest",
    "cocotb": "cocotb",
}
PROFILES = {
    "python": ("python", "pytest", "cocotb"),
    "simulation": ("python", "pytest", "cocotb", "verilator", "iverilog"),
    "formal": ("python", "yosys", "sby"),
    "synthesis": ("python", "yosys", "sta"),
    "all": (
        "python",
        "git",
        "make",
        "pytest",
        "cocotb",
        "verilator",
        "iverilog",
        "yosys",
        "sby",
        "sta",
    ),
}


def _find_executable(name: str) -> str | None:
    if name == "verilator" and os.name == "nt":
        # Native Windows snapshots ship a Perl wrapper plus this executable.
        return shutil.which("verilator_bin") or shutil.which("verilator")
    return shutil.which(name)


def _version_from_command(command: tuple[str, ...]) -> str | None:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in (completed.stdout + "\n" + completed.stderr).splitlines():
        if line.strip():
            return line.strip()[:160]
    return None


def collect() -> list[ToolResult]:
    results: list[ToolResult] = []

    python_version = sys.version.split()[0]
    results.append(ToolResult("python", True, python_version, sys.executable))

    for name, version_args in EXECUTABLES.items():
        location = _find_executable(name)
        if location is None:
            results.append(ToolResult(name, False, None, None))
            continue
        command = (location, *version_args[1:])
        results.append(
            ToolResult(name, True, _version_from_command(command), location)
        )

    for name, distribution in PACKAGES.items():
        try:
            version = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            results.append(ToolResult(name, False, None, None))
        else:
            results.append(ToolResult(name, True, version, "installed in this Python"))

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require",
        nargs="+",
        choices=sorted(PROFILES),
        default=[],
        metavar="PROFILE",
        help="fail if any tool in these profiles is unavailable",
    )
    parser.add_argument(
        "--json", action="store_true", help="emit machine-readable output"
    )
    args = parser.parse_args()

    results = collect()
    by_name = {result.name: result for result in results}
    required = {
        name for profile in args.require for name in PROFILES[profile]
    }
    missing = sorted(name for name in required if not by_name[name].available)

    if args.json:
        print(
            json.dumps(
                {
                    "tools": [asdict(result) for result in results],
                    "required": sorted(required),
                    "missing": missing,
                },
                indent=2,
            )
        )
    else:
        print("Tool availability (discovery only; no accelerator verification):")
        for result in results:
            state = "available" if result.available else "missing"
            version = result.version or "-"
            print(f"  {result.name:<10} {state:<9} {version}")

    if missing:
        print("Required tools missing: " + ", ".join(missing), file=sys.stderr)
        return 1
    if required:
        print(f"Required profiles satisfied: {', '.join(args.require)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
