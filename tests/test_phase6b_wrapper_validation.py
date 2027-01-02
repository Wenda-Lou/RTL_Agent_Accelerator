"""Negative/fail-closed tests for the Phase 6B curated evidence validator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ElementTree

import pytest

from asic import phase6b_results as vr

ROOT = Path(__file__).resolve().parents[1]
CURATED = ROOT / "reports" / "asic" / "phase6b"


def _copy(tmp_path: Path) -> Path:
    target = tmp_path / "phase6b"
    shutil.copytree(CURATED, target)
    return target


def _rehash(directory: Path) -> None:
    files = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.txt"
    )
    lines = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
        f"{path.relative_to(directory).as_posix()}\n"
        for path in files
    ]
    (directory / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")


def _mutate_json(path: Path, mutate) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _mutate_summary(directory: Path, mutate) -> None:
    _mutate_json(directory / "results.json", mutate)
    _rehash(directory)


def _mutate_evidence(directory: Path, case_file: str, mutate) -> None:
    path = directory / "evidence" / "dv" / case_file
    _mutate_json(path, mutate)
    _rehash(directory)


def test_curated_phase6b_evidence_validates_with_zero_errors() -> None:
    assert vr.validate_curated() == []
    summary = vr.load_json(CURATED / "results.json")
    assert summary["schema"] == 1 and summary["status"] == "PASS"
    assert summary["decision"]["D-09"]["decision"] == "D-09-A4"
    assert summary["decision"]["D-09"]["status"] == "FROZEN"
    assert summary["decision"]["D-10"]["status"] == "OPEN"
    assert summary["decision"]["D-10"]["recommendation_frozen"] is False
    assert summary["contract"]["wrapper"]["sha256"] == vr.WRAPPER_SHA256
    assert summary["contract"]["fifo_depth"] == 4
    assert summary["contract"]["six_frame_saturation_limit"] == 6
    assert summary["contract"]["saturation_shape"] == {
        "FIFO": 4,
        "Stage2": 1,
        "Stage1": 0,
        "in_buf": 1,
        "advance": 0,
    }
    assert summary["dv"]["random"]["seeds"] == [6101, 6203, 6301, 6407]
    assert summary["dv"]["random"]["completed_total"] == 10400
    assert summary["dv"]["totals"]["requirement_met"] is True
    assert summary["dv"]["totals"]["error_counts"] == {
        "arithmetic": 0,
        "ordering": 0,
        "protocol": 0,
        "x_state": 0,
        "simulation": 0,
    }
    assert set(summary["formal"]["tasks"]) == {"bmc", "prove", "cover"}
    assert summary["formal"]["proof_summary"]["unbounded_proof"] == "PASS by k-induction"
    assert len(summary["formal"]["witnesses"]) == 15


def test_tampered_dv_evidence_byte_is_rejected_by_manifest(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    path = directory / "evidence" / "dv" / "arithmetic.json"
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


def test_manifest_listing_itself_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    manifest = directory / "SHA256SUMS.txt"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + ("0" * 64) + "  SHA256SUMS.txt\n",
        encoding="utf-8",
    )
    errors = vr.validate_curated(directory)
    assert any("must not list itself" in error for error in errors)


def test_random_completed_total_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["dv"]["random"]["completed_total"] = 9999

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("completed_total disagrees" in error for error in errors)


def test_random_evidence_completion_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["scoreboard"]["completed"] = 2599
        data["scoreboard"]["accepted"] = 2599
        data["counters"]["frames_completed"] = 2599
        data["counters"]["frames_accepted"] = 2599

    _mutate_evidence(directory, "random-s6101.json", mutate)
    errors = vr.validate_curated(directory)
    assert any(
        "random run did not complete exactly its target" in error for error in errors
    )


def test_random_seed_set_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["dv"]["random"]["seeds"] = [6101, 6203, 6301]

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("four deterministic frozen seeds" in error for error in errors)


def test_six_frame_shape_tamper_in_results_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["contract"]["saturation_shape"]["Stage1"] = 1

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("contract saturation shape mismatch" in error for error in errors)


def test_six_frame_snapshot_tamper_in_evidence_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["test_metrics"]["directed_six_frame_saturation"]["saturation_snapshot"][
            "core_stage1_valid"
        ] = 1

    _mutate_evidence(directory, "six-frame-saturation.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("saturation snapshot core_stage1_valid is not 0" in error for error in errors)


def test_seventh_frame_accept_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["test_metrics"]["directed_six_frame_saturation"][
            "seventh_offer_accepts"
        ] = 1

    _mutate_evidence(directory, "six-frame-saturation.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("seventh offer was accepted" in error for error in errors)


def test_busy_poison_accept_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["test_metrics"]["directed_busy_write_rejection"]["poison_accepts"] = 1

    _mutate_evidence(directory, "busy-write-rejection.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("poison write was accepted" in error for error in errors)


def test_ena_isolation_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["test_metrics"]["directed_ena_isolation"][
            "host_transfers_during_ena_low"
        ] = 1

    _mutate_evidence(directory, "ena-isolation.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("host_transfers_during_ena_low is not 0" in error for error in errors)


def test_arithmetic_sign_extension_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        cases = data["test_metrics"]["directed_arithmetic"]["cases"]
        for case in cases:
            if case["label"] == "minimum_-65024":
                case["read_bytes_hex"] = ["0x00", "0x02", "0x00"]
                break

    _mutate_evidence(directory, "arithmetic.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("minimum_-65024 has wrong read bytes" in error for error in errors)


def test_midframe_aborted_byte_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["test_metrics"]["directed_midframe_reset"]["aborted_bytes_total"] = 27

    _mutate_evidence(directory, "midframe-reset.json", mutate)
    errors = vr.validate_curated(directory)
    assert any("aborted byte total is not 28" in error for error in errors)


def test_formal_status_fail_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    status = directory / "evidence" / "formal" / "tasks" / "prove" / "status.txt"
    status.write_text("FAIL 2 0\n", encoding="utf-8")
    _rehash(directory)
    errors = vr.validate_curated(directory)
    assert any("sby status is 'FAIL'" in error or "status file is not PASS" in error for error in errors)


def test_formal_xml_inventory_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    xml_path = directory / "evidence" / "formal" / "tasks" / "bmc" / "results.xml"
    tree = ElementTree.parse(xml_path)
    root = tree.getroot()
    removed = False
    for suite in root.findall("testsuite"):
        for testcase in list(suite.findall("testcase")):
            if testcase.get("type") == "ASSERT":
                suite.remove(testcase)
                removed = True
                break
        if removed:
            break
    xml_path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + ElementTree.tostring(root, encoding="unicode")
        + "\n",
        encoding="utf-8",
    )
    _rehash(directory)
    errors = vr.validate_curated(directory)
    assert any(
        "formal objects" in error or "typed property records" in error for error in errors
    )


def test_missing_cover_witness_file_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    witness = (
        directory
        / "evidence"
        / "formal"
        / "witnesses"
        / "C12_six_frame_saturation.vcd"
    )
    witness.unlink()
    errors = vr.validate_curated(directory)
    assert any("manifest entry missing on disk" in error for error in errors)
    assert any("C12_six_frame_saturation" in error for error in errors)


def test_witness_hash_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["formal"]["witnesses"]["C01_first_write_byte_accepted"][
            "sha256"
        ] = "0" * 64

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("formal witness C01_first_write_byte_accepted SHA-256 mismatch" in error for error in errors)


def test_d10_frozen_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["decision"]["D-10"]["status"] = "FROZEN"
        data["decision"]["D-10"]["recommendation_frozen"] = True

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("D-10 is not recorded as OPEN" in error for error in errors)


def test_d09_decision_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["decision"]["D-09"]["decision"] = "D-09-B4"

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("D-09 is not recorded as FROZEN D-09-A4" in error for error in errors)


def test_wrapper_sha_contract_tamper_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)

    def mutate(data):
        data["contract"]["wrapper"]["sha256"] = "0" * 64

    _mutate_summary(directory, mutate)
    errors = vr.validate_curated(directory)
    assert any("contract wrapper SHA-256 is not the frozen value" in error for error in errors)


def test_runner_host_path_in_readme_is_rejected(tmp_path: Path) -> None:
    directory = _copy(tmp_path)
    readme = directory / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8") + "\n/home/runner/private\n",
        encoding="utf-8",
    )
    _rehash(directory)
    errors = vr.validate_curated(directory)
    assert any("runner-host-specific path" in error for error in errors)


def test_ci_workflow_runs_phase6b_dv_formal_and_validator() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "phase6b-wrapper:" in text
    assert "name: Wrapper pin-level DV and formal (Phase 6B)" in text
    assert "python scripts/run_phase6b_wrapper_dv.py --full" in text
    assert "python scripts/run_phase6b_wrapper_formal.py" in text
    assert "python -m asic.phase6b_results" in text
