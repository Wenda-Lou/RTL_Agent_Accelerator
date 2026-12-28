"""Fail-closed negative tests for the Phase 3A.3 integrity validator."""

from __future__ import annotations

import copy
import json
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any

import pytest

from formal.integrity import integrity_results as formal

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "reports" / "phase3a" / "integrity" / "results.json"


@pytest.fixture(scope="module")
def good_summary() -> dict[str, Any]:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


def _xml(
    assertions: dict[str, str],
    covers: dict[str, str],
    *,
    mode: str,
    tracefiles: dict[str, str] | None = None,
    tests_override: int | None = None,
    skipped_override: int | None = None,
    failures_override: int | None = None,
) -> str:
    """Build the same JUnit-shaped XML expected from pinned SBY."""
    tracefiles = tracefiles or {}
    root = ElementTree.Element("testsuites")
    suite = ElementTree.SubElement(
        root,
        "testsuite",
        {
            "name": "task",
            "package": "pkg",
            "tests": str(tests_override if tests_override is not None else len(assertions) + len(covers)),
            "skipped": str(
                skipped_override
                if skipped_override is not None
                else sum(value == "skipped" for value in (*assertions.values(), *covers.values()))
            ),
            "errors": "0",
            "failures": str(failures_override or 0),
        },
    )
    properties = ElementTree.SubElement(suite, "properties")
    for name, value in (("expect", "PASS"), ("status", "PASS"), ("os", "linux")):
        ElementTree.SubElement(properties, "property", {"name": name, "value": value})
    ElementTree.SubElement(
        suite, "testcase", {"name": "build execution", "classname": "task"}
    )
    for kind, states in (("ASSERT", assertions), ("COVER", covers)):
        for label, state in states.items():
            attrs = {
                "type": kind,
                "id": label,
                "name": f"Property {kind} in integrity_mod at integrity_mod.sv:1.1-1.2",
                "classname": "task",
            }
            if kind == "COVER" and state == "passed" and label in tracefiles:
                attrs["tracefile"] = tracefiles[label]
            tc = ElementTree.SubElement(suite, "testcase", attrs)
            if state != "passed":
                ElementTree.SubElement(tc, state)
    return ElementTree.tostring(root, encoding="unicode")


def _parse(xml: str, *, mode: str = "bmc") -> list[str]:
    _detail, errors = formal.parse_xml_inventory(
        xml,
        expected_mode=mode,
        expected_assertions=("A1",),
        expected_covers=("C1",),
        expected_suite="task",
        expected_module="integrity_mod",
        expected_package="pkg",
    )
    return errors


def test_valid_synthetic_xml_is_accepted() -> None:
    assert _parse(_xml({"A1": "passed"}, {"C1": "skipped"}, mode="bmc")) == []
    assert (
        _parse(
            _xml(
                {"A1": "skipped"},
                {"C1": "passed"},
                mode="cover",
                tracefiles={"C1": "engine_0/trace0.vcd"},
            ),
            mode="cover",
        )
        == []
    )


def test_cover_mode_rejects_assertion_passed_and_cover_skipped_with_same_counts() -> None:
    xml = _xml({"A1": "passed"}, {"C1": "skipped"}, mode="cover")
    errors = _parse(xml, mode="cover")
    assert any("assertion A1 is passed in cover mode" in error for error in errors)
    assert any("cover C1 is skipped in cover mode" in error for error in errors)


def test_bmc_mode_rejects_skipped_assertion_and_cover_passed_with_same_counts() -> None:
    xml = _xml(
        {"A1": "skipped"},
        {"C1": "passed"},
        mode="bmc",
        tracefiles={"C1": "engine_0/trace0.vcd"},
    )
    errors = _parse(xml, mode="bmc")
    assert any("assertion A1 is skipped in bmc mode" in error for error in errors)
    assert any("cover C1 is passed in bmc mode" in error for error in errors)


def test_cover_passed_without_tracefile_is_rejected() -> None:
    errors = _parse(
        _xml({"A1": "skipped"}, {"C1": "passed"}, mode="cover"), mode="cover"
    )
    assert any("required cover C1 has no tracefile attribute" in error for error in errors)


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"tests_override": 9}, "reports tests=9"),
        ({"skipped_override": 0}, "reports skipped=0"),
        ({"failures_override": 1}, "failures=1"),
    ],
)
def test_contradictory_or_inconsistent_aggregate_counts_are_rejected(
    override: dict[str, int], expected: str
) -> None:
    errors = _parse(
        _xml({"A1": "passed"}, {"C1": "skipped"}, mode="bmc", **override)
    )
    assert any(expected in error for error in errors)


def test_failed_or_errored_property_is_rejected() -> None:
    errors = _parse(_xml({"A1": "failure"}, {"C1": "skipped"}, mode="bmc"))
    assert any("assertion A1 is failure in bmc mode" in error for error in errors)
    errors = _parse(_xml({"A1": "error"}, {"C1": "skipped"}, mode="bmc"))
    assert any("assertion A1 is error in bmc mode" in error for error in errors)


@pytest.mark.parametrize(
    "text",
    [
        "TIMEOUT\n",
        "UNKNOWN\n",
        "FAIL 0 0\n",
        "PASS 1 0\n",
        "PASS 0 -1\n",
        "PASS 0\n",
        "PASS 0 nope\n",
        "PASS 0 7 9\n",
    ],
)
def test_timeout_unknown_or_nonzero_sby_status_is_rejected(text: str) -> None:
    detail, errors = formal.parse_sby_status(text)
    assert errors
    assert detail["ok"] is False


@pytest.mark.parametrize("elapsed", ["0", "7", "45"])
def test_valid_sby_pass_accepts_platform_elapsed_time_field(elapsed: str) -> None:
    detail, errors = formal.parse_sby_status(f"PASS 0 {elapsed}\n")
    assert errors == []
    assert detail["ok"] is True
    assert detail["status"] == "PASS"
    assert detail["returncode"] == 0
    assert detail["elapsed_seconds"] == int(elapsed)


def test_complete_real_stage_b_summary_validates(good_summary: dict[str, Any]) -> None:
    assert good_summary["tasks"] and len(good_summary["tasks"]) == 19
    assert formal.validate_summary(good_summary) == []
    assert formal.validate_curated_manifest(ROOT / "reports" / "phase3a" / "integrity") == []


def test_missing_task_is_rejected(good_summary: dict[str, Any]) -> None:
    broken = copy.deepcopy(good_summary)
    del broken["tasks"]["fifo_prove_d3"]
    errors = formal.validate_summary(broken)
    assert any("task matrix differs" in error and "fifo_prove_d3" in error for error in errors)


@pytest.mark.parametrize("status", ["TIMEOUT", "UNKNOWN", "FAIL"])
def test_nonpass_task_status_is_rejected(good_summary: dict[str, Any], status: str) -> None:
    broken = copy.deepcopy(good_summary)
    broken["tasks"]["transport_bmc_d4"]["status"] = status
    broken["tasks"]["transport_bmc_d4"]["sby_status"] = status
    assert any("task/sby status is not PASS" in error for error in formal.validate_summary(broken))


def test_mismatched_vcd_hash_is_rejected(good_summary: dict[str, Any]) -> None:
    broken = copy.deepcopy(good_summary)
    broken["tasks"]["transport_cover_d3"]["covers"]["CV_T01_tracked_delivery_zero_ahead"][
        "witness_sha256"
    ] = "0" * 64
    errors = formal.validate_summary(broken)
    assert any("witness hash mismatch" in error for error in errors)


def test_missing_cover_witness_path_is_rejected(good_summary: dict[str, Any]) -> None:
    broken = copy.deepcopy(good_summary)
    broken["tasks"]["fifo_cover_d1"]["covers"]["CV_F01_tracking_started"]["witness"] = ""
    errors = formal.validate_summary(broken)
    assert any("curated witness path is missing/incorrect" in error for error in errors)


@pytest.mark.parametrize(
    "replacement",
    [
        ["top_integrity_formal/dut.lane_product0"],
        [
            "top_integrity_formal/dut.lane_product0",
            "top_integrity_formal/dut.lane_product1",
            "top_integrity_formal/dut.lane_product2",
            "top_integrity_formal/dut.lane_product3",
            "top_integrity_formal/dut.lane_product4",
        ],
        [
            "top_integrity_formal/dut.lane_product0",
            "top_integrity_formal/dut.lane_product1",
            "top_integrity_formal/dut.lane_product2",
            "top_integrity_formal/dut.lane_other",
        ],
    ],
)
def test_wrong_extra_or_missing_cutpoint_is_rejected(
    good_summary: dict[str, Any], replacement: list[str]
) -> None:
    broken = copy.deepcopy(good_summary)
    broken["tasks"]["transport_prove_d1"]["cutpoint_check"]["cutpoints"] = replacement
    errors = formal.validate_summary(broken)
    assert any("cutpoint inventory is not exactly" in error for error in errors)


def test_nonzero_bvmul_count_is_rejected(good_summary: dict[str, Any]) -> None:
    broken = copy.deepcopy(good_summary)
    broken["tasks"]["transport_prove_d4"]["cutpoint_check"]["bvmul_occurrences"] = 1
    broken["tasks"]["transport_prove_d4"]["cutpoint_check"]["smt2_bvmul_free"] = False
    errors = formal.validate_summary(broken)
    assert any("bvmul" in error for error in errors)


def test_instrumentation_dut_hit_is_rejected(good_summary: dict[str, Any]) -> None:
    broken = copy.deepcopy(good_summary)
    detail = broken["instrumentation"]["depths"]["top_transport_d1"]
    detail["formal_only_state_does_not_drive_dut"] = False
    detail["formal_only_state_reached_dut_named_wires"] = ["dut.stage1_valid"]
    errors = formal.validate_summary(broken)
    assert any("formal-only state" in error and "DUT" in error for error in errors)


def test_manifest_detects_hash_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "curated"
    root.mkdir()
    payload = root / "payload.txt"
    payload.write_text("original", encoding="utf-8")
    import scripts.run_phase3a_integrity_formal as runner

    assert runner.write_manifest(root) == 1
    assert formal.validate_curated_manifest(root) == []
    payload.write_text("tampered", encoding="utf-8")
    assert any("hash mismatch" in error for error in formal.validate_curated_manifest(root))
