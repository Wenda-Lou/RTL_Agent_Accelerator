"""Frozen baseline and Phase 2 simulator metadata."""

from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BASELINE_COMMIT = "6f0c747687567446040885524c32b017dd200eb4"
BASELINE_TAG = "v0.1.0-rtl-baseline"
PHASE2_BRANCH = "phase2-functional-verification"
PHASE2_SIMULATOR = "icarus"

BASELINE_RTL_SHA256 = {
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_frozen_rtl_hashes() -> list[str]:
    errors: list[str] = []
    for relative, expected in BASELINE_RTL_SHA256.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing frozen RTL file: {relative}")
            continue
        actual = sha256_file(path)
        if actual != expected:
            errors.append(
                f"frozen RTL changed: {relative} (expected {expected}, got {actual})"
            )
    return errors


def reproduction_command(
    scenario: str,
    depth: int,
    seed: int | None = None,
    accepted: int | None = None,
) -> str:
    command = (
        "python scripts/run_phase2_tests.py --only "
        f"{scenario} --depth {depth}"
    )
    if seed is not None:
        command += f" --seed {seed}"
    if accepted is not None:
        command += f" --accepted {accepted}"
    return command
