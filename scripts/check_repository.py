#!/usr/bin/env python3
"""Check Phase 0 repository hygiene without running any accelerator tests."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".github/workflows/ci.yml",
    "Makefile",
    "README.md",
    "pyproject.toml",
    "requirements-dev.txt",
    "docs/SPEC.md",
    "docs/ARCHITECTURE.md",
    "docs/ROADMAP.md",
    "docs/DEVELOPMENT.md",
    "docs/PHASE0_REPORT.md",
    "docs/learning/README.md",
    "docs/archive/proposal-v0.md",
    "scripts/run_smoke.py",
)

AREA_READMES = (
    "agent/README.md",
    "benchmarks/README.md",
    "experiments/README.md",
    "formal/README.md",
    "holdout/README.md",
    "reference/README.md",
    "reports/README.md",
    "rtl/README.md",
    "synthesis/README.md",
    "verification/README.md",
)

IGNORED_DIRECTORY_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "venv",
}
IGNORED_RELATIVE_DIRECTORIES = {"reports/generated"}


def _files_in_repository() -> list[Path]:
    files: list[Path] = []
    for directory, dirnames, filenames in os.walk(ROOT):
        current = Path(directory)
        relative = current.relative_to(ROOT).as_posix()
        dirnames[:] = [
            name
            for name in dirnames
            if name not in IGNORED_DIRECTORY_NAMES
            and (
                relative == "."
                or f"{relative}/{name}" not in IGNORED_RELATIVE_DIRECTORIES
            )
        ]
        files.extend(current / name for name in filenames)
    return sorted(files)


def validate() -> list[str]:
    errors: list[str] = []

    for relative in (*REQUIRED_FILES, *AREA_READMES):
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing required file: {relative}")
        elif path.stat().st_size == 0:
            errors.append(f"required file is empty: {relative}")

    for path in _files_in_repository():
        if path.stat().st_size == 0:
            errors.append(f"empty file: {path.relative_to(ROOT).as_posix()}")

    rtl_sources = sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "rtl").rglob("*")
        if path.is_file() and path.suffix in {".v", ".sv", ".svh", ".vh"}
    )
    if rtl_sources:
        errors.append(
            "Phase 0 must not contain accelerator RTL yet: "
            + ", ".join(rtl_sources)
        )

    agent_sources = sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "agent").rglob("*.py")
        if path.is_file()
    )
    if agent_sources:
        errors.append(
            "Phase 0 must not contain AI agent code yet: "
            + ", ".join(agent_sources)
        )

    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("Phase 0 repository checks failed:")
        for error in errors:
            print(f"  - {error}")
        return 1

    print(
        "Phase 0 repository checks passed: layout, nonempty documents, and "
        "no accelerator RTL or agent code."
    )
    print("This is repository hygiene only, not accelerator verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
