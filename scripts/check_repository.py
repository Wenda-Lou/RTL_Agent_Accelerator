#!/usr/bin/env python3
"""Check SiliconPilot repository hygiene without running accelerator simulations."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE6B_WRAPPER_SHA256 = (
    "3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b"
)

REQUIRED_FILES = (
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".github/workflows/ci.yml",
    ".github/workflows/mutation-benchmark.yml",
    ".github/workflows/synthesis-sta.yml",
    "LICENSE",
    "Makefile",
    "README.md",
    "pyproject.toml",
    "requirements-dev.txt",
    "toolchain.json",
    "docs/SPEC.md",
    "docs/ARCHITECTURE.md",
    "docs/ROADMAP.md",
    "docs/DEVELOPMENT.md",
    "docs/PHASE0_REPORT.md",
    "docs/PHASE1_REPORT.md",
    "docs/PHASE1_REVIEW.md",
    "docs/PHASE2_REPORT.md",
    "docs/PHASE2_REVIEW.md",
    "docs/PHASE3A_FIFO_REPORT.md",
    "docs/PHASE3A_FIFO_REVIEW.md",
    "docs/PHASE3A_TOP_REPORT.md",
    "docs/PHASE3A_TOP_REVIEW.md",
    "docs/PHASE3A_INTEGRITY_PLAN.md",
    "docs/PHASE3A_INTEGRITY_REPORT.md",
    "docs/PHASE3B_MUTATION_PLAN.md",
    "docs/PHASE3B_MUTATION_REPORT.md",
    "docs/PHASE4_REPAIR_PLAN.md",
    "docs/PHASE4_REPAIR_REPORT.md",
    "docs/PHASE5_SYNTHESIS_PLAN.md",
    "docs/PHASE5_SYNTHESIS_REPORT.md",
    "docs/learning/README.md",
    "docs/learning/phase-01-pipeline-and-flow-control.md",
    "docs/learning/phase-02-functional-verification.md",
    "docs/learning/phase-03a-fifo-formal.md",
    "docs/learning/phase-03a-top-formal.md",
    "docs/learning/phase-03a3-integrity.md",
    "docs/learning/phase-03b-mutation-benchmark.md",
    "docs/learning/phase-04-ai-repair.md",
    "docs/learning/phase-05-synthesis-sta.md",
    "docs/archive/proposal-v0.md",
    "reports/phase2/README.md",
    "reports/phase2/regression_results.json",
    "reports/phase2/coverage.json",
    "reports/phase3a/fifo/README.md",
    "reports/phase3a/fifo/results.json",
    "reports/phase3a/top/README.md",
    "reports/phase3a/top/results.json",
    "reports/phase3a/top/PROPERTY_INVENTORY.md",
    "reports/phase3a/integrity/README.md",
    "reports/phase3a/integrity/results.json",
    "reports/phase3a/integrity/instrumentation.json",
    "reports/phase3a/integrity/SHA256SUMS.txt",
    "reports/phase3b/README.md",
    "reports/phase3b/results.json",
    "reports/phase3b/SHA256SUMS.txt",
    "reports/phase4/deepseek_chat/README.md",
    "reports/phase4/deepseek_chat/benchmark_summary.json",
    "reports/phase4/deepseek_chat/SHA256SUMS.txt",
    "reports/phase5/README.md",
    "reports/phase5/results.json",
    "reports/phase5/area_breakdown.txt",
    "reports/phase5/timing_10ns.txt",
    "reports/phase5/SHA256SUMS.txt",
    "reports/phase1/README.md",
    "reports/phase1/waveforms/README.md",
    "reports/phase1/waveforms/normal.vcd",
    "reports/phase1/waveforms/stalled.vcd",
    "rtl/sync_fifo.sv",
    "rtl/int8_multiply_lanes.sv",
    "rtl/dot_product_add_tree.sv",
    "rtl/dot_product_top.sv",
    "scripts/setup_eda.py",
    "scripts/tool_environment.py",
    "scripts/run_phase1_tests.py",
    "scripts/run_phase2_tests.py",
    "scripts/run_phase3a_fifo_formal.py",
    "scripts/run_phase3a_top_formal.py",
    "scripts/run_phase3a_integrity_formal.py",
    "scripts/run_phase3b_mutations.py",
    "scripts/run_phase4_repair.py",
    "scripts/run_phase5_synthesis.py",
    "scripts/run_smoke.py",
    "synthesis/__init__.py",
    "synthesis/library_provenance.json",
    "synthesis/phase5_results.py",
    "synthesis/README.md",
    "synthesis/yosys_nangate45.ys.in",
    "synthesis/nangate45.sdc.in",
    "synthesis/opensta.tcl",
    "reference/__init__.py",
    "reference/siliconpilot_ref/__init__.py",
    "reference/siliconpilot_ref/model.py",
    "formal/fifo/README.md",
    "formal/fifo/fifo.sby",
    "formal/fifo/fifo_formal.sv",
    "formal/fifo/fifo_results.py",
    "formal/top/README.md",
    "formal/top/top.sby",
    "formal/top/top_formal.sv",
    "formal/top/top_results.py",
    "formal/top/top_instrumentation.py",
    "formal/integrity/README.md",
    "formal/integrity/fifo_ordering.sby",
    "formal/integrity/fifo_ordering_formal.sv",
    "formal/integrity/top_integrity.sby",
    "formal/integrity/top_integrity_formal.sv",
    "formal/integrity/top_transport.sby",
    "formal/integrity/comb_integrity.sby",
    "formal/integrity/comb_integrity_formal.sv",
    "formal/integrity/integrity_results.py",
    "formal/integrity/integrity_instrumentation.py",
    "benchmarks/mutants/__init__.py",
    "benchmarks/mutants/catalog.json",
    "benchmarks/mutants/mutation_results.py",
    "benchmarks/mutants/stagea_results.json",
    "tests/test_phase3b_mutation_validation.py",
    "tests/test_phase4_harness.py",
    "tests/test_phase4_deepseek_backend.py",
    "tests/test_phase5_synthesis_validation.py",
    "tests/test_phase3a3_integrity_validation.py",
    "verification/directed/tb_sync_fifo.sv",
    "verification/directed/tb_arithmetic_datapath.sv",
    "verification/directed/tb_dot_product_top.sv",
    "verification/directed/tb_phase1_waveforms.sv",
    "verification/cocotb/__init__.py",
    "verification/cocotb/accounting.py",
    "verification/cocotb/clock_reset.py",
    "verification/cocotb/coverage.py",
    "verification/cocotb/errors.py",
    "verification/cocotb/harness.py",
    "verification/cocotb/input_driver.py",
    "verification/cocotb/invariants.py",
    "verification/cocotb/metadata.py",
    "verification/cocotb/monitors.py",
    "verification/cocotb/output_ready.py",
    "verification/cocotb/protocol.py",
    "verification/cocotb/reporting.py",
    "verification/cocotb/result_validation.py",
    "verification/cocotb/sampling.py",
    "verification/cocotb/scoreboard.py",
    "verification/cocotb/stimulus.py",
    "verification/cocotb/test_helpers.py",
    "verification/cocotb/tests/test_directed.py",
    "verification/cocotb/tests/test_blackbox.py",
    "verification/cocotb/tests/test_random.py",
    "verification/infrastructure/test_repository.py",
    "verification/infrastructure/test_runner_validation.py",
    "verification/infrastructure/test_fifo_formal_automation.py",
    "verification/infrastructure/test_top_formal_automation.py",
    "verification/unit/test_coverage.py",
    "verification/unit/test_golden_model.py",
    "verification/unit/test_scoreboard.py",
    ".github/workflows/asic-feasibility.yml",
    "asic/__init__.py",
    "asic/README.md",
    "asic/phase6a/README.md",
    "asic/phase6a/tt_um_wenda_siliconpilot.sv",
    "asic/phase6a/tt_templates/sky130A/info.yaml",
    "asic/phase6a/tt_templates/sky130A/src/config.json",
    "asic/phase6a/tt_templates/ihp-sg13g2/info.yaml",
    "asic/phase6a/tt_templates/ihp-sg13g2/src/config.json",
    "asic/phase6a_results.py",
    "scripts/run_phase6a_feasibility.py",
    "tests/test_phase6a_feasibility_validation.py",
    "docs/PHASE6A_ASIC_PLAN.md",
    "docs/PHASE6A_FEASIBILITY_REPORT.md",
    "reports/asic/phase6a/README.md",
    "reports/asic/phase6a/results.json",
    "reports/asic/phase6a/SHA256SUMS.txt",
    "reports/asic/phase6a/evidence/sky130A/metrics.csv",
    "reports/asic/phase6a/evidence/sky130A/stats.txt",
    "reports/asic/phase6a/evidence/sky130A/cell_types.csv",
    "reports/asic/phase6a/evidence/sky130A/config_summary.json",
    "reports/asic/phase6a/evidence/sky130A/gds_digest.json",
    "reports/asic/phase6a/evidence/ihp-sg13g2/metrics.csv",
    "reports/asic/phase6a/evidence/ihp-sg13g2/stats.txt",
    "reports/asic/phase6a/evidence/ihp-sg13g2/cell_types.csv",
    "reports/asic/phase6a/evidence/ihp-sg13g2/config_summary.json",
    "reports/asic/phase6a/evidence/ihp-sg13g2/gds_digest.json",
    "docs/ASIC_SPEC.md",
    "docs/PHASE6B_WRAPPER_REPORT.md",
    "asic/rtl/tt_um_wenda_siliconpilot.sv",
    "asic/verification/README.md",
    "asic/verification/__init__.py",
    "asic/verification/cocotb/__init__.py",
    "asic/verification/cocotb/wrapper_harness.py",
    "asic/verification/cocotb/wrapper_scoreboard.py",
    "asic/verification/cocotb/wrapper_helpers.py",
    "asic/verification/cocotb/tests/test_wrapper_directed.py",
    "asic/verification/cocotb/tests/test_wrapper_random.py",
    "asic/formal/README.md",
    "asic/formal/tt_wrapper.sby",
    "asic/formal/tt_wrapper_formal.sv",
    "asic/formal/tt_wrapper_results.py",
    "asic/phase6b_constants.py",
    "asic/phase6b_results.py",
    "scripts/run_phase6b_wrapper_dv.py",
    "scripts/run_phase6b_wrapper_formal.py",
    "scripts/run_phase6b_wrapper.py",
    "tests/test_phase6b_wrapper_validation.py",
    "reports/asic/phase6b/README.md",
    "reports/asic/phase6b/results.json",
    "reports/asic/phase6b/SHA256SUMS.txt",
    "reports/asic/phase6b/evidence/dv/arithmetic.json",
    "reports/asic/phase6b/evidence/dv/midframe-reset.json",
    "reports/asic/phase6b/evidence/dv/busy-write-rejection.json",
    "reports/asic/phase6b/evidence/dv/ena-isolation.json",
    "reports/asic/phase6b/evidence/dv/six-frame-saturation.json",
    "reports/asic/phase6b/evidence/dv/random-s6101.json",
    "reports/asic/phase6b/evidence/dv/random-s6203.json",
    "reports/asic/phase6b/evidence/dv/random-s6301.json",
    "reports/asic/phase6b/evidence/dv/random-s6407.json",
    "reports/asic/phase6b/evidence/formal/tasks/bmc/status.txt",
    "reports/asic/phase6b/evidence/formal/tasks/bmc/config.sby",
    "reports/asic/phase6b/evidence/formal/tasks/bmc/logfile.txt",
    "reports/asic/phase6b/evidence/formal/tasks/bmc/results.xml",
    "reports/asic/phase6b/evidence/formal/tasks/prove/status.txt",
    "reports/asic/phase6b/evidence/formal/tasks/prove/config.sby",
    "reports/asic/phase6b/evidence/formal/tasks/prove/logfile.txt",
    "reports/asic/phase6b/evidence/formal/tasks/prove/results.xml",
    "reports/asic/phase6b/evidence/formal/tasks/cover/status.txt",
    "reports/asic/phase6b/evidence/formal/tasks/cover/config.sby",
    "reports/asic/phase6b/evidence/formal/tasks/cover/logfile.txt",
    "reports/asic/phase6b/evidence/formal/tasks/cover/results.xml",
    "reports/asic/phase6b/evidence/formal/witnesses/C01_first_write_byte_accepted.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C02_frame_buffer_filled.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C03_core_input_handshake.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C04_core_input_stall.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C05_core_result_valid.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C06_read_byte0_handshake.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C07_read_byte1_handshake.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C08_read_byte2_handshake_pops.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C09_ena_low_blocks_pending_result.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C10_busy_write_rejected.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C11_mid_frame_reset_asserted.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C12_six_frame_saturation.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C13_seventh_frame_refused.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C14_reset_after_a_result.vcd",
    "reports/asic/phase6b/evidence/formal/witnesses/C15_recovered_frame_after_reset.vcd",
)

AREA_READMES = (
    "agent/README.md",
    "agent/__init__.py",
    "agent/backends.py",
    "agent/deepseek_backend.py",
    "agent/feedback.py",
    "agent/harness.py",
    "agent/policy.py",
    "benchmarks/README.md",
    "experiments/README.md",
    "formal/README.md",
    "holdout/README.md",
    "holdout/PHASE4_ISOLATION.md",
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
    ".tools",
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

    witnesses = list((ROOT / "reports" / "phase3a" / "fifo" / "witnesses").glob("*.vcd"))
    if not witnesses:
        errors.append("missing curated FIFO formal witness traces")
    top_witnesses = list((ROOT / "reports" / "phase3a" / "top" / "witnesses").rglob("*.vcd"))
    if not top_witnesses:
        errors.append("missing curated top-level formal witness traces")
    integrity_witnesses = list(
        (ROOT / "reports" / "phase3a" / "integrity" / "witnesses").rglob("*.vcd")
    )
    if len(integrity_witnesses) != 42:
        errors.append(
            f"expected 42 curated Phase 3A.3 cover VCD copies, found {len(integrity_witnesses)}"
        )
    mutation_witnesses = list((ROOT / "reports" / "phase3b" / "witnesses").glob("*.vcd"))
    if len(mutation_witnesses) != 10:
        errors.append(
            f"expected 10 curated Phase 3B CEX VCDs, found {len(mutation_witnesses)}"
        )
    mutation_patches = list((ROOT / "benchmarks" / "mutants" / "patches").glob("*.patch"))
    if len(mutation_patches) != 11:
        errors.append(
            f"expected 11 Phase 3B mutant patches (M01-M10 and E01), found {len(mutation_patches)}"
        )
    phase6b_witnesses = list(
        (ROOT / "reports" / "asic" / "phase6b" / "evidence" / "formal" / "witnesses").glob(
            "*.vcd"
        )
    )
    if len(phase6b_witnesses) != 15:
        errors.append(
            "expected 15 curated Phase 6B wrapper cover VCD witnesses, "
            f"found {len(phase6b_witnesses)}"
        )
    phase6b_wrapper = ROOT / "asic" / "rtl" / "tt_um_wenda_siliconpilot.sv"
    phase6a_wrapper = ROOT / "asic" / "phase6a" / "tt_um_wenda_siliconpilot.sv"
    if (
        phase6b_wrapper.is_file()
        and hashlib.sha256(phase6b_wrapper.read_bytes()).hexdigest()
        != PHASE6B_WRAPPER_SHA256
    ):
        errors.append(
            "promoted Phase 6B wrapper does not match the reviewed SHA-256"
        )
    if (
        phase6b_wrapper.is_file()
        and phase6a_wrapper.is_file()
        and phase6b_wrapper.read_bytes() != phase6a_wrapper.read_bytes()
    ):
        errors.append(
            "promoted Phase 6B wrapper is not byte-identical to the reviewed Stage B source"
        )

    allowed_agent_files = {
        "agent/README.md",
        "agent/__init__.py",
        "agent/backends.py",
        "agent/deepseek_backend.py",
        "agent/feedback.py",
        "agent/harness.py",
        "agent/policy.py",
    }
    agent_files = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "agent").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    unexpected_agent_files = sorted(agent_files - allowed_agent_files)
    if unexpected_agent_files:
        errors.append(
            "unexpected files under agent/: " + ", ".join(unexpected_agent_files)
        )

    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("SiliconPilot repository checks failed:")
        for error in errors:
            print(f"  - {error}")
        return 1

    print(
        "SiliconPilot repository checks passed: required RTL, reference model, "
        "cocotb framework, FIFO/top-level/integrity formal environments, tests, "
        "documents, and evidence files are present and nonempty."
    )
    print(
        "Phase 3B mutation-benchmark required definitions, validator, workflow, "
        "curated evidence, and CEX witnesses are also present."
    )
    print(
        "Phase 6B wrapper DV/formal sources, ASIC spec/report, curated evidence, "
        "15 cover witnesses, and the promoted wrapper SHA are present."
    )
    print(
        "This is repository hygiene only; it is not a substitute for "
        "accelerator verification."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
