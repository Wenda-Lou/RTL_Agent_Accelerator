"""Negative tests for the fail-closed Phase 3B mutation evidence validator."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from benchmarks.mutants import mutation_results as mr

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def summary() -> dict:
    return mr.load_json(ROOT / "reports" / "phase3b" / "results.json")


def errors(summary: dict) -> list[str]:
    return mr.validate_summary(summary, ROOT)


def test_repository_stage_b_evidence_is_valid() -> None:
    summary, problems = mr.load_and_validate(ROOT)
    assert summary is not None
    assert problems == []
    assert summary["aggregates"]["simulation"]["numerator"] == 9
    assert summary["aggregates"]["formal"]["numerator"] == 10
    assert summary["aggregates"]["combined"]["numerator"] == 10
    assert summary["mutants"]["E01"]["classification"] == "equivalent"


def test_catalog_has_ten_eligible_and_one_equivalent_control() -> None:
    catalog = mr.load_json(ROOT / "benchmarks" / "mutants" / "catalog.json")
    assert mr.validate_catalog(catalog, ROOT) == []
    classes = [item["classification"] for item in catalog["mutants"]]
    assert classes.count("eligible") == 10
    assert classes.count("equivalent") == 1
    assert catalog["mutants"][-1]["id"] == "E01"


def test_kill_claim_without_named_assertion_is_rejected(summary: dict) -> None:
    summary["mutants"]["M01"]["formal"]["failed_assertions"] = []
    problems = errors(summary)
    assert any("requires at least one named failed assertion" in p for p in problems)
    assert any("formal kill credit contradicts" in p for p in problems)


def test_kill_claim_without_vcd_is_rejected(summary: dict) -> None:
    summary["mutants"]["M01"]["formal"]["cex_vcd"] = None
    problems = errors(summary)
    assert any("CEX VCD path is missing" in p for p in problems)
    assert any("formal kill credit contradicts" in p for p in problems)


def test_kill_claim_with_mismatched_vcd_hash_is_rejected(summary: dict) -> None:
    summary["mutants"]["M01"]["formal"]["cex_vcd_sha256"] = "0" * 64
    problems = errors(summary)
    assert any("M01: CEX VCD SHA-256 mismatch" in p for p in problems)


def test_kill_claim_with_wrong_vcd_size_is_rejected(summary: dict) -> None:
    summary["mutants"]["M04"]["formal"]["cex_vcd_size"] += 1
    assert any("M04: CEX VCD size mismatch" in p for p in errors(summary))


@pytest.mark.parametrize("status", ["TIMEOUT", "ERROR", "UNKNOWN"])
def test_non_cex_formal_status_cannot_earn_kill_credit(summary: dict, status: str) -> None:
    summary["mutants"]["M02"]["formal"]["status"] = status
    problems = errors(summary)
    assert any("non-CEX formal result must not carry assertion/step evidence" in p for p in problems)
    assert any("M02: formal kill credit contradicts" in p for p in problems)


def test_testbench_infrastructure_error_cannot_earn_sim_kill_credit(summary: dict) -> None:
    assert summary["mutants"]["M10"]["simulation"]["failure_category"] == "testbench_infrastructure_error"
    summary["mutants"]["M10"]["simulation"]["kill_credit"] = True
    summary["aggregates"]["simulation"]["numerator"] = 10
    summary["aggregates"]["simulation"]["rate_percent"] = 100.0
    problems = errors(summary)
    assert any("M10: simulation kill credit contradicts" in p for p in problems)
    assert any("simulation: numerator/denominator contradiction" in p for p in problems)


def test_timeout_simulation_cannot_earn_kill_credit(summary: dict) -> None:
    summary["mutants"]["M01"]["simulation"]["status"] = "TIMEOUT"
    problems = errors(summary)
    assert any("non-FAIL simulation must not carry mismatch evidence" in p for p in problems)
    assert any("M01: simulation kill credit contradicts" in p for p in problems)


def test_simulation_fail_without_real_mismatch_message_is_rejected(summary: dict) -> None:
    summary["mutants"]["M01"]["simulation"]["first_failure"]["message"] = ""
    problems = errors(summary)
    assert any("simulation FAIL requires a real failing test/mismatch message" in p for p in problems)
    assert any("M01: simulation kill credit contradicts" in p for p in problems)


def test_equivalent_control_in_denominator_is_rejected(summary: dict) -> None:
    e = summary["mutants"]["E01"]
    e["included_in_kill_rate_denominator"] = True
    summary["aggregates"]["eligible_ids"].append("E01")
    summary["aggregates"]["excluded_ids"].remove("E01")
    summary["aggregates"]["simulation"]["denominator"] = 11
    summary["aggregates"]["formal"]["denominator"] = 11
    summary["aggregates"]["combined"]["denominator"] = 11
    problems = errors(summary)
    assert any("E01: denominator inclusion contradicts classification" in p for p in problems)
    assert any("aggregate eligible_ids contradicts catalog classification" in p for p in problems)


def test_invalid_mutant_cannot_earn_or_contribute_kill_credit(
    summary: dict, tmp_path: Path
) -> None:
    root = _copy_curated_tree(tmp_path)
    catalog_path = root / "benchmarks" / "mutants" / "catalog.json"
    catalog = mr.load_json(catalog_path)
    catalog["mutants"][0]["classification"] = "invalid"
    catalog_path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary["catalog"]["sha256"] = mr.sha256_file(catalog_path)
    e = summary["mutants"]["M01"]
    e["classification"] = "invalid"
    problems = mr.validate_summary(summary, root)
    assert any("invalid mutant must record compile failure" in p for p in problems)
    assert any("M01: simulation kill credit contradicts" in p for p in problems)
    assert any("M01: formal kill credit contradicts" in p for p in problems)
    assert any("M01: denominator inclusion contradicts classification" in p for p in problems)


@pytest.mark.parametrize(
    ("path", "old", "new", "message"),
    [
        (("simulation",), "rate_percent", 91.0, "simulation: kill-rate arithmetic contradiction"),
        (("formal",), "numerator", 9, "formal: numerator/denominator contradiction"),
        (("combined",), "denominator", 11, "combined: numerator/denominator contradiction"),
        (("combined",), "killed_ids", ["M01"], "combined: killed_ids contradict recomputed eligible kill credit"),
    ],
)
def test_contradictory_aggregate_numbers_are_rejected(
    summary: dict, path: tuple[str, ...], old: object, new: object, message: str
) -> None:
    target = summary["aggregates"]
    for key in path:
        target = target[key]
    assert target[old] != new
    target[old] = new
    assert any(message in p for p in errors(summary))


def test_tampered_frozen_rtl_baseline_record_is_rejected(summary: dict) -> None:
    summary["baseline"]["frozen_rtl_sha256"]["rtl/sync_fifo.sv"] = "0" * 64
    problems = errors(summary)
    assert any("baseline frozen RTL hash record differs" in p for p in problems)


def test_mutant_with_unverified_rtl_hash_is_rejected(summary: dict) -> None:
    summary["mutants"]["M03"]["original_rtl_unchanged_after"] = False
    assert any("M03: frozen-RTL before/after check was not PASS" in p for p in errors(summary))


def test_catalog_patch_hash_mismatch_is_rejected() -> None:
    catalog = mr.load_json(ROOT / "benchmarks" / "mutants" / "catalog.json")
    catalog["mutants"][0]["patch_sha256"] = "0" * 64
    assert any("patch SHA-256 does not match catalog" in p for p in mr.validate_catalog(catalog, ROOT))


def test_patch_anchor_must_match_exactly_once() -> None:
    catalog = mr.load_json(ROOT / "benchmarks" / "mutants" / "catalog.json")
    target = catalog["mutants"][0]
    target["old"] = "an anchor that does not occur anywhere in the frozen file\n"
    target["anchor_sha256"] = hashlib.sha256(target["old"].encode()).hexdigest()
    assert any("patch anchor matches 0 times" in p for p in mr.validate_catalog(catalog, ROOT))


def _copy_curated_tree(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "rtl", tmp_path / "rtl")
    shutil.copytree(ROOT / "benchmarks" / "mutants", tmp_path / "benchmarks" / "mutants")
    shutil.copytree(ROOT / "reports" / "phase3b", tmp_path / "reports" / "phase3b")
    return tmp_path


def test_tampered_manifest_digest_is_rejected(summary: dict, tmp_path: Path) -> None:
    root = _copy_curated_tree(tmp_path)
    manifest = root / "reports" / "phase3b" / "SHA256SUMS.txt"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    digest, rel = lines[0].split("  ", 1)
    lines[0] = "0" * 64 + "  " + rel
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    problems = mr.validate_summary(summary, root)
    assert any("manifest SHA-256 mismatch" in p for p in problems)


def test_manifest_missing_a_curated_file_is_rejected(summary: dict, tmp_path: Path) -> None:
    root = _copy_curated_tree(tmp_path)
    manifest = root / "reports" / "phase3b" / "SHA256SUMS.txt"
    manifest.write_text("\n".join(manifest.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8", newline="\n")
    problems = mr.validate_summary(summary, root)
    assert any("manifest coverage differs from curated files" in p for p in problems)
    assert any("evidence manifest entry count contradiction" in p for p in problems)


def test_curated_vcd_tamper_is_detected(summary: dict, tmp_path: Path) -> None:
    root = _copy_curated_tree(tmp_path)
    path = root / "reports" / "phase3b" / "witnesses" / "M04.vcd"
    path.write_bytes(path.read_bytes() + b"\n")
    problems = mr.validate_summary(summary, root)
    assert any("M04: CEX VCD size mismatch" in p for p in problems)
    assert any("M04: CEX VCD SHA-256 mismatch" in p for p in problems)


def test_empty_curated_vcd_is_rejected(summary: dict, tmp_path: Path) -> None:
    root = _copy_curated_tree(tmp_path)
    path = root / "reports" / "phase3b" / "witnesses" / "M01.vcd"
    path.write_bytes(b"")
    # Make the declared metadata match the tampered file so the structural /
    # nonempty rule, not just a stale hash, is exercised.
    e = summary["mutants"]["M01"]["formal"]
    e["cex_vcd_size"] = 0
    e["cex_vcd_sha256"] = hashlib.sha256(b"").hexdigest()
    problems = mr.validate_summary(summary, root)
    assert any("M01: curated CEX VCD is empty" in p for p in problems)
    assert any("M01: CEX VCD lacks a VCD header" in p for p in problems)


def test_malformed_assertion_id_is_rejected(summary: dict) -> None:
    summary["mutants"]["M01"]["formal"]["failed_assertions"] = ["not a valid assertion name!"]
    assert any("malformed or nameless assertion id" in p for p in errors(summary))


def test_frozen_rtl_helper_detects_byte_tamper_in_temporary_root(
    summary: dict, tmp_path: Path
) -> None:
    root = _copy_curated_tree(tmp_path)
    target = root / "rtl" / "sync_fifo.sv"
    target.write_bytes(target.read_bytes() + b"\n// tamper\n")
    problems = mr.validate_summary(summary, root)
    assert any("frozen RTL changed: rtl/sync_fifo.sv" in p for p in problems)


def test_extra_unreferenced_witness_is_rejected(summary: dict, tmp_path: Path) -> None:
    root = _copy_curated_tree(tmp_path)
    extra = root / "reports" / "phase3b" / "witnesses" / "M99.vcd"
    extra.write_bytes((root / "reports" / "phase3b" / "witnesses" / "M01.vcd").read_bytes())
    problems = mr.validate_summary(summary, root)
    assert any("curated witness set does not equal referenced formal CEX ids" in p for p in problems)
    assert any("manifest coverage differs from curated files" in p for p in problems)


def test_results_json_is_not_modified_by_validation(summary: dict) -> None:
    original = (ROOT / "reports" / "phase3b" / "results.json").read_bytes()
    mr.validate_summary(summary, ROOT)
    assert (ROOT / "reports" / "phase3b" / "results.json").read_bytes() == original
