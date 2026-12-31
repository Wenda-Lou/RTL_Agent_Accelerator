"""Negative/fail-closed tests for the Phase 6A Stage B curated evidence validator."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from asic import phase6a_results as vr

ROOT = Path(__file__).resolve().parents[1]
CURATED = ROOT / "reports" / "asic" / "phase6a"


def _copy(tmp_path: Path) -> Path:
    target = tmp_path / "phase6a"
    shutil.copytree(CURATED, target)
    return target


def _rehash(directory: Path) -> None:
    """Regenerate SHA256SUMS so semantic negatives are not masked by hash errors."""
    files = sorted(
        path for path in directory.rglob("*") if path.is_file() and path.name != "SHA256SUMS.txt"
    )
    lines = []
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(directory).as_posix()}\n")
    (directory / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def _mutate_results(directory: Path, mutate) -> None:
    path = directory / "results.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    _rehash(directory)


def test_curated_phase6a_evidence_validates_with_zero_errors() -> None:
    assert vr.validate_curated() == []
    summary = vr.load_json(CURATED / "results.json")
    assert summary["schema"] == 1 and summary["stage"] == "Phase 6A Stage B"
    assert set(summary["targets"]) == {"sky130A", "ihp-sg13g2"}
    assert summary["targets"]["sky130A"]["timing"]["corner_count"] == 9
    assert summary["targets"]["ihp-sg13g2"]["timing"]["corner_count"] == 3
    assert summary["targets"]["sky130A"]["timing"]["overall"]["max_slew_violation_count"] == 254
    assert summary["targets"]["ihp-sg13g2"]["timing"]["overall"]["max_slew_violation_count"] == 0
    assert summary["workflow"]["hardening_runs_used"] == 2


def test_tampered_evidence_byte_is_rejected_by_manifest(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    path = directory / "evidence" / "sky130A" / "metrics.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    errors = vr.validate_curated(directory)
    assert any("SHA256SUMS mismatch" in error for error in errors)


def test_unlisted_curated_file_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    (directory / "unlisted.txt").write_text("not in manifest\n", encoding="utf-8")
    errors = vr.validate_curated(directory)
    assert any("unlisted curated file" in error for error in errors)


def test_missing_manifest_entry_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    manifest = directory / "SHA256SUMS.txt"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    manifest.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    errors = vr.validate_curated(directory)
    assert any("unlisted curated file" in error for error in errors)


def test_duplicate_manifest_entry_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    manifest = directory / "SHA256SUMS.txt"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text + text.splitlines()[0] + "\n", encoding="utf-8")
    errors = vr.validate_curated(directory)
    assert any("SHA256SUMS invalid" in error for error in errors)


def test_utilization_tamper_is_rejected_against_official_metrics(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["sky130A"]["implementation"]["open_dp_util_pct"] += 1.0

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("OpenDP_Util" in error or "stats.txt" in error for error in errors)


def test_area_tamper_is_rejected_against_official_metrics(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["ihp-sg13g2"]["area"]["pure_logic_area_um2"] += 1.0

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("pure logic area" in error for error in errors)


def test_clock_target_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["sky130A"]["clock_period_ns"] = 25.0

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("clock target is not 20 ns" in error for error in errors)


def test_wrong_pdk_commit_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["sky130A"]["provenance"]["pdk_version"] = "0" * 40

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("provenance.pdk_version mismatch" in error for error in errors)


def test_gds_digest_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["ihp-sg13g2"]["signoff"]["gds_sha256"] = "0" * 64

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("GDS SHA-256" in error or "GDS digest" in error for error in errors)


def test_nonzero_drc_claim_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["targets"]["sky130A"]["signoff"]["magic_drc_violation_count"] = 1

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("Magic DRC" in error for error in errors)


def test_missing_target_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        del data["targets"]["ihp-sg13g2"]

    _mutate_results(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("targets must contain exactly" in error for error in errors)


def test_cell_type_count_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    path = directory / "evidence" / "sky130A" / "cell_types.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    first = lines[1].split(",")
    first[1] = str(int(first[1]) + 1)
    lines[1] = ",".join(first)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _rehash(directory)
    errors = vr.validate_curated(directory)
    assert any("cell_types.csv" in error or "cell" in error.lower() for error in errors)


def test_runner_host_path_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    path = directory / "README.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n/home/runner/private\n", encoding="utf-8")
    _rehash(directory)
    errors = vr.validate_curated(directory)
    assert any("runner-host-specific path" in error for error in errors)


def test_stage_b_workflow_is_manual_only_after_restore() -> None:
    text = (ROOT / ".github" / "workflows" / "asic-feasibility.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    on_block = text.split("permissions:", 1)[0].split("on:", 1)[1]
    assert "push:" not in on_block and "pull_request:" not in on_block
    assert "contents: read" in text
    assert "cancel-in-progress: false" in text
    assert "timeout-minutes: 90" in text
    assert "c32fff6af67e5c959a4ffdd608e95bfa8bf3b199" in text
    assert "librelane==${LIBRELANE_VERSION}" in text
    assert "tt/tt_tool.py --harden" in text
    assert "TinyTapeout/tt-support-tools" in text
    assert "permissions: write" not in text


def test_stage_b_report_and_plan_record_all_review_corrections() -> None:
    report = (ROOT / "docs" / "PHASE6A_FEASIBILITY_REPORT.md").read_text(encoding="utf-8")
    plan = (ROOT / "docs" / "PHASE6A_ASIC_PLAN.md").read_text(encoding="utf-8")
    for token in ("RV-6A-01", "RV-6A-02", "RV-6A-03", "67.012", "80.7419", "edfxtp_1", "dfrtp_1"):
        assert token in report
    assert "RV-6A-02" in plan and "2-bit" in plan and "post-handoff" in plan
