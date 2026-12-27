"""Synthetic negative-evidence tests for the Phase 3A.2 top-level formal runner."""

from __future__ import annotations

import importlib.util
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any

import pytest

from formal.top import top_results as formal

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
_RUNNER_SPEC = importlib.util.spec_from_file_location(
    "_phase3a2_top_formal_runner_for_tests", _SCRIPTS / "run_phase3a_top_formal.py"
)
_RUNNER = importlib.util.module_from_spec(_RUNNER_SPEC)
assert _RUNNER_SPEC.loader is not None
_RUNNER_SPEC.loader.exec_module(_RUNNER)


def _task(spec: dict[str, Any]) -> dict[str, Any]:
    task_name = spec["task"]
    mode = spec["mode"]
    depth = spec["depth"]
    kind = spec["kind"]
    task: dict[str, Any] = {
        **spec,
        "engine": "smtbmc",
        "solver": "z3",
        "status": "PASS",
        "sby_status": "PASS",
        "sby_exit_code": 0,
        "runtime_seconds": 1.0,
        "proof_scope": "error",
        "log_file": f"reports/generated/phase3a/top/{task_name}/logfile.txt",
        "xml_file": f"reports/generated/phase3a/top/{task_name}/{task_name}.xml",
        "runner_log_file": f"reports/generated/phase3a/top/runner_logs/{task_name}.log",
        "sby_log_sha256": "a" * 64,
        "sby_xml_sha256": "b" * 64,
        "runner_log_sha256": "c" * 64,
        "assertion_ids": list(
            formal.GENERAL_ASSERTION_LABELS
            if kind == "general"
            else formal.TIMING_ASSERTION_LABELS
        ),
        "cover_ids": list(
            formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
        ),
        "properties": {},
        "strengthening": {},
        "covers": {},
        "engine_evidence": {},
        "counterexample_paths": [],
        "witness_paths": [],
        "errors": [],
    }
    if mode in ("bmc", "prove"):
        prop_ids = (
            formal.GENERAL_PROPERTY_IDS if kind == "general" else formal.ALL_PROPERTY_IDS
        )
        task["properties"] = {key: "PASS" for key in prop_ids}
        task["strengthening"] = {
            key: "PASS" for key in formal.STRENGTHENING_IDS
        }
    if mode == "bmc":
        task["proof_scope"] = "bounded_bmc"
        task["bound"] = formal.BMC_BOUND
        task["checked_through_step"] = formal.BMC_BOUND - 1
        task["engine_evidence"] = {
            "bmc": {
                "log_file": f"reports/generated/phase3a/top/{task_name}/engine_0/logfile.txt",
                "log_sha256": "e" * 64,
                "assertion_steps": list(range(formal.BMC_BOUND)),
                "status_lines": ["passed"],
                "success_marker_present": True,
            }
        }
    elif mode == "prove":
        task["proof_scope"] = "unbounded_induction"
        task["induction_succeeded"] = True
        task["induction_depth"] = 16
        task["basecase_depth"] = formal.PROVE_DEPTH
        task["basecase_checked_through_step"] = formal.PROVE_DEPTH - 1
        task["engine_evidence"] = {
            "basecase": {
                "log_file": (
                    f"reports/generated/phase3a/top/{task_name}/"
                    "engine_0/logfile_basecase.txt"
                ),
                "log_sha256": "f" * 64,
                "assertion_steps": list(range(formal.PROVE_DEPTH)),
                "status_lines": ["passed"],
                "success_marker_present": True,
            },
            "induction": {
                "log_file": (
                    f"reports/generated/phase3a/top/{task_name}/"
                    "engine_0/logfile_induction.txt"
                ),
                "log_sha256": "1" * 64,
                "tried_steps": [20, 19, 18, 17, 16],
                "success_step": 16,
                "temporal_induction_successful": True,
                "status_lines": ["passed"],
                "success_marker_present": True,
            },
        }
    elif mode == "cover":
        labels = (
            formal.GENERAL_COVER_LABELS
            if kind == "general"
            else formal.TIMING_COVER_LABELS
        )
        task["proof_scope"] = "reachability"
        task["covers"] = {
            label: {
                "reached": True,
                "step": 3,
                "sby_trace": f"engine_0/trace_{depth}.vcd",
                "witness": (
                    f"reports/phase3a/top/witnesses/{task_name}/trace_{depth}.vcd"
                ),
                "witness_size_bytes": 1234,
                "witness_sha256": "9" * 64,
            }
            for label in labels
        }
        task["witness_paths"] = [
            f"reports/phase3a/top/witnesses/{task_name}/trace_{depth}.vcd"
        ]
        task["engine_evidence"] = {
            "cover": {
                "log_file": f"reports/generated/phase3a/top/{task_name}/engine_0/logfile.txt",
                "log_sha256": "e" * 64,
                "reached": {label: 3 for label in labels},
                "status_lines": ["passed"],
                "success_marker_present": True,
            }
        }
    return task


def _summary() -> dict[str, Any]:
    tasks = {name: _task(spec) for name, spec in formal.TASK_SPECS.items()}
    alias_places = {
        str(depth): {
            "all_aliases_connected": True,
            "alias_widths_match": True,
            "alias_drivers_present": True,
            "history_guard_initialized_zero": True,
            "auxiliary_history_initialized_zero": True,
            "alias_connections": {
                f"alias_{index}": {"ok": True}
                for index in range(len(formal.INSTRUMENTATION_ALIASES))
            },
        }
        for depth in formal.DEPTHS
    }
    return {
        "schema": 1,
        "phase": "3A.2",
        "status": "PASS",
        "verdict": "PASS",
        "full_phase3a2_formal_pass": True,
        "closure_scope": "full",
        "target_modes": list(formal.ALL_MODES),
        "baseline": {
            "commit": formal.BASELINE_COMMIT,
            "current_head": formal.BASELINE_COMMIT,
            "branch": "phase3a2-top-formal",
            "tracked_worktree_clean": True,
            "tag": formal.BASELINE_TAG,
            "tag_object_sha": formal.BASELINE_TAG_OBJECT,
            "rtl_sha256": dict(formal.PHASE1_BASELINE_RTL_SHA256),
            "dut_source_sha256": formal.PHASE1_BASELINE_RTL_SHA256[
                "rtl/dot_product_top.sv"
            ],
            "formal_harness_sha256": "c" * 64,
            "formal_sby_sha256": "d" * 64,
            "immutable_tags": {
                formal.PHASE1_TAG: {
                    "object_sha": formal.PHASE1_TAG_OBJECT,
                    "target_commit": formal.PHASE1_TARGET,
                    "object_type": "tag",
                },
                formal.BASELINE_TAG: {
                    "object_sha": formal.BASELINE_TAG_OBJECT,
                    "target_commit": formal.PHASE2_TARGET,
                    "object_type": "tag",
                },
            },
        },
        "tools": {
            "yosys": "Yosys synthetic",
            "sby": "SBY synthetic",
            "yosys_smtbmc": "bundled synthetic",
            "z3": "Z3 synthetic",
        },
        "instrumentation": {
            "status": "PASS",
            "all_aliases_connected": True,
            "alias_widths_match": True,
            "alias_drivers_present": True,
            "history_guard_initialized_zero": True,
            "auxiliary_history_initialized_zero": True,
            "formal_only_state_does_not_drive_dut": True,
            "depths": alias_places,
        },
        "configurations": formal.CONFIGURATIONS,
        "property_ids": list(formal.ALL_PROPERTY_IDS),
        "strengthening_ids": list(formal.STRENGTHENING_IDS),
        "cover_ids": list(formal.REQUIRED_COVERS),
        "vacuity_cover_ids": list(formal.VACUITY_COVERS),
        "timing_cover_ids": list(formal.TIMING_COVERS),
        "assumptions": list(formal.ASSUMPTIONS),
        "timing_assumptions": list(formal.TIMING_ASSUMPTIONS),
        "tasks": tasks,
        "vacuity_audit": {
            "status": "PASS",
            "cover_ids": list(formal.VACUITY_COVERS),
            "assumptions": list(formal.ASSUMPTIONS),
            "all_vacuity_covers_reached_at_all_depths": True,
            "timing_cover_ids": list(formal.TIMING_COVERS),
            "timing_assumptions": list(formal.TIMING_ASSUMPTIONS),
            "all_timing_covers_reached_at_all_depths": True,
        },
    }


def test_valid_full_formal_summary_passes() -> None:
    assert formal.validate_formal_summary(_summary()) == []


def test_baseline_and_tag_mismatches_fail() -> None:
    for field, value, needle in (
        ("commit", "0" * 40, "baseline commit"),
        ("tag_object_sha", "0" * 40, "tag object"),
    ):
        summary = _summary()
        summary["baseline"][field] = value
        assert any(needle in error for error in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["baseline"]["rtl_sha256"]["rtl/sync_fifo.sv"] = "0" * 64
    assert any("RTL hash" in error for error in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["baseline"]["immutable_tags"][formal.PHASE1_TAG]["target_commit"] = "0" * 40
    assert any("immutable tag" in error for error in formal.validate_formal_summary(summary))


def test_missing_or_extra_task_and_identity_mismatch_fail() -> None:
    summary = _summary()
    del summary["tasks"]["timing_prove_d3"]
    assert any("missing required task timing_prove_d3" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["extra"] = summary["tasks"]["bmc_d1"]
    assert any("task matrix differs" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["timing_cover_d4"]["timing_mode"] = 0
    assert any("timing_mode identity" in e for e in formal.validate_formal_summary(summary))


@pytest.mark.parametrize("bad_status", ["FAIL", "UNKNOWN", "ERROR", "TIMEOUT"])
def test_non_pass_task_status_fails(bad_status: str) -> None:
    summary = _summary()
    summary["tasks"]["bmc_d4"]["status"] = bad_status
    assert any("task status" in e for e in formal.validate_formal_summary(summary))


def test_truncated_or_gapped_bmc_evidence_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"]["assertion_steps"] = list(
        range(formal.BMC_BOUND - 1)
    )
    assert any("BMC assertion steps" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"]["assertion_steps"] = [
        step for step in range(formal.BMC_BOUND) if step != 17
    ]
    assert any("BMC assertion steps" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["bmc_d3"]["bound"] = 31
    assert any("BMC bound" in e for e in formal.validate_formal_summary(summary))


def test_missing_bmc_success_marker_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d1"]["engine_evidence"]["bmc"]["success_marker_present"] = False
    assert any("success marker" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["bmc_d1"]["engine_evidence"]["bmc"]["status_lines"] = ["failed"]
    assert any("status lines" in e for e in formal.validate_formal_summary(summary))


def test_prove_requires_induction_and_complete_basecase() -> None:
    summary = _summary()
    summary["tasks"]["prove_d3"]["induction_succeeded"] = False
    assert any("induction_succeeded" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["prove_d4"]["induction_depth"] = formal.PROVE_DEPTH + 1
    assert any("induction_depth" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["prove_d4"]["engine_evidence"]["basecase"]["assertion_steps"].pop(11)
    assert any("basecase assertion steps" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["timing_prove_d1"]["engine_evidence"]["induction"][
        "temporal_induction_successful"
    ] = False
    assert any("temporal induction" in e for e in formal.validate_formal_summary(summary))


def test_assertion_inventory_is_kind_specific() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["assertion_ids"].remove("T01_reset_masks_interface")
    assert any("assertion inventory" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["prove_d1"]["assertion_ids"].append(
        "T10_output_handshake_latency_three_cycles"
    )
    assert any("assertion inventory" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["timing_prove_d3"]["assertion_ids"].remove(
        "T10_sustained_initiation_interval_one"
    )
    assert any("assertion inventory" in e for e in formal.validate_formal_summary(summary))


def test_timing_properties_are_not_in_general_task_results() -> None:
    summary = _summary()
    summary["tasks"]["prove_d4"]["properties"]["T10"] = "PASS"
    assert any("property results" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["timing_prove_d4"]["properties"]["T10"]
    assert any("property results" in e for e in formal.validate_formal_summary(summary))


def test_missing_unreached_or_unhashed_cover_fails() -> None:
    summary = _summary()
    del summary["tasks"]["cover_d4"]["covers"]["TC11_full_fifo_empty_stage2_advance"]
    assert any("missing cover" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["cover_d1"]["covers"]["TC07_max_total_outstanding"]["reached"] = False
    assert any("was not reached" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["cover_d3"]["covers"]["TV08_output_stall_threeplus"]["witness_sha256"]
    assert any("witness SHA-256" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["timing_cover_d3"]["covers"]["TT01_first_valid_latency_witness"]
    assert any("missing cover TT01" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["timing_cover_d1"]["cover_ids"].append("TC01_initial_reset_release")
    assert any("cover ID inventory" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["cover_d1"]["covers"]["TC18_later_reset_outstanding_recovery_completion"]["sby_trace"]
    assert any("Sby trace mapping" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["cover_d1"]["engine_evidence"]["cover"]
    assert any("cover: engine evidence" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["cover_d1"]["engine_evidence"]["cover"]["reached"].pop(
        "TC18_later_reset_outstanding_recovery_completion"
    )
    assert any("engine reached map disagrees" in e for e in formal.validate_formal_summary(summary))


def test_instrumentation_width_driver_history_and_noninterference_fail() -> None:
    for top_field in ("alias_widths_match", "alias_drivers_present", "formal_only_state_does_not_drive_dut"):
        summary = _summary()
        summary["instrumentation"][top_field] = False
        assert any(top_field in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["instrumentation"]["depths"]["1"]["auxiliary_history_initialized_zero"] = False
    assert any("auxiliary_history_initialized_zero" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["instrumentation"]["depths"]["3"]["alias_connections"].pop("alias_0")
    assert any("alias count" in e for e in formal.validate_formal_summary(summary))


def test_vacuity_and_timing_assumption_inventory_fails_when_wrong() -> None:
    summary = _summary()
    summary["vacuity_audit"]["all_timing_covers_reached_at_all_depths"] = False
    assert any("all_timing_covers" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["timing_assumptions"] = list(formal.ASSUMPTIONS)
    assert any("timing assumption" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["prove_d1"]["counterexample_paths"] = ["trace.vcd"]
    assert any("counterexample paths" in e for e in formal.validate_formal_summary(summary))


def test_missing_or_malformed_engine_evidence_fails() -> None:
    summary = _summary()
    del summary["tasks"]["bmc_d1"]["engine_evidence"]
    assert any("engine evidence" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    del summary["tasks"]["prove_d1"]["engine_evidence"]["basecase"]["log_sha256"]
    assert any("engine log SHA-256" in e for e in formal.validate_formal_summary(summary))
    summary = _summary()
    summary["tasks"]["prove_d1"]["engine_evidence"]["induction"]["tried_steps"] = [20, 19, 18, 17, 4]
    summary["tasks"]["prove_d1"]["induction_depth"] = 4
    summary["tasks"]["prove_d1"]["engine_evidence"]["induction"]["success_step"] = 4
    assert any("tried_steps" in e for e in formal.validate_formal_summary(summary)) is False
    # A valid attempted-depth list is allowed; the strong check is the final
    # successful step and configured range.
    summary["tasks"]["prove_d1"]["induction_depth"] = 21
    summary["tasks"]["prove_d1"]["engine_evidence"]["induction"]["success_step"] = 21
    assert any("induction_depth" in e for e in formal.validate_formal_summary(summary))


def test_non_object_or_empty_tasks_fails() -> None:
    assert formal.validate_formal_summary(None)
    assert formal.validate_formal_summary([])
    summary = _summary()
    summary["tasks"] = {}
    assert len(formal.validate_formal_summary(summary)) >= len(formal.TASK_NAMES)


def _xml_root(mode: str, kind: str, task_name: str) -> ElementTree.Element:
    """Build a fixture with the exact JUnit-style shape emitted by pinned Sby."""
    assertions = (
        formal.GENERAL_ASSERTION_LABELS
        if kind == "general"
        else formal.TIMING_ASSERTION_LABELS
    )
    covers = (
        formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
    )
    skipped = covers if mode in {"bmc", "prove"} else assertions
    root = ElementTree.Element("testsuites")
    suite = ElementTree.SubElement(
        root,
        "testsuite",
        {
            "timestamp": "2026-12-26T00:00:00",
            "hostname": "fixture-host",
            "package": "top",
            "id": "0",
            "name": task_name,
            "tests": str(len(assertions) + len(covers)),
            "errors": "0",
            "failures": "0",
            "time": "0",
            "skipped": str(len(skipped)),
        },
    )
    properties = ElementTree.SubElement(suite, "properties")
    for name, value in (("os", "Linux"), ("expect", "PASS"), ("status", "PASS")):
        ElementTree.SubElement(properties, "property", {"name": name, "value": value})
    ElementTree.SubElement(
        suite,
        "testcase",
        {"classname": task_name, "name": "build execution", "time": "0"},
    )
    for index, label in enumerate(assertions):
        case = ElementTree.SubElement(
            suite,
            "testcase",
            {
                "classname": task_name,
                "name": f"Property ASSERT in top_formal at top_formal.sv:{index}.1-{index}.2",
                "time": "0",
                "type": "ASSERT",
                "location": f"top_formal.sv:{index}.1-{index}.2",
                "id": label,
            },
        )
        if label in skipped:
            ElementTree.SubElement(case, "skipped")
    for index, label in enumerate(covers):
        attrs = {
            "classname": task_name,
            "name": f"Property COVER in top_formal at top_formal.sv:{index}.1-{index}.2",
            "time": "0",
            "type": "COVER",
            "location": f"top_formal.sv:{index}.1-{index}.2",
            "id": f"g_general_covers.{label}" if kind == "general" else f"g_timing_scenario.{label}",
        }
        if mode == "cover":
            attrs["tracefile"] = "engine_0\\trace0.vcd"
        case = ElementTree.SubElement(suite, "testcase", attrs)
        if label in skipped:
            ElementTree.SubElement(case, "skipped")
    return root


def _xml_file(tmp_path: Path, root: ElementTree.Element, name: str = "top.xml") -> Path:
    path = tmp_path / name
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + ElementTree.tostring(root, encoding="unicode"),
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize(
    ("mode", "kind", "task_name"),
    [
        ("bmc", "general", "bmc_d1"),
        ("prove", "general", "prove_d1"),
        ("cover", "general", "cover_d1"),
        ("prove", "timing", "timing_prove_d1"),
        ("cover", "timing", "timing_cover_d1"),
    ],
)
def test_xml_inventory_accepts_pinned_sby_format(
    tmp_path: Path, mode: str, kind: str, task_name: str
) -> None:
    root = _xml_root(mode, kind, task_name)
    path = _xml_file(tmp_path, root)
    assertion_ids, cover_ids, tracefiles, errors = _RUNNER._parse_xml_inventory(
        path, mode, kind, task_name
    )
    assert errors == []
    assert assertion_ids == set(
        formal.GENERAL_ASSERTION_LABELS if kind == "general" else formal.TIMING_ASSERTION_LABELS
    )
    assert cover_ids == set(
        formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
    )
    assert bool(tracefiles) is (mode == "cover")


def test_xml_parser_rejects_reproduced_skipped_status_swap(tmp_path: Path) -> None:
    """Correct aggregate counts but wrong per-property states must not pass."""
    # bmc/prove: turn one required assertion into skipped and one cover into
    # executed. The suite skipped count stays unchanged, so aggregate-only
    # validation would accept this invalid record.
    root = _xml_root("bmc", "general", "bmc_d1")
    suite = root.find("testsuite")
    assert suite is not None
    assertion = next(
        case
        for case in suite.findall("testcase")
        if case.get("id") == formal.GENERAL_ASSERTION_LABELS[0]
    )
    cover = next(
        case
        for case in suite.findall("testcase")
        if case.get("id") == "g_general_covers." + formal.GENERAL_COVER_LABELS[0]
    )
    ElementTree.SubElement(assertion, "skipped")
    for child in list(cover):
        cover.remove(child)
    cover.set("tracefile", "engine_0\\trace0.vcd")
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root), "bmc", "general", "bmc_d1")[3]
    assert any(formal.GENERAL_ASSERTION_LABELS[0] in e and "is skipped" in e for e in errors)
    assert any(formal.GENERAL_COVER_LABELS[0] in e and "is passed" in e for e in errors)
    assert suite.get("skipped") == str(len(formal.GENERAL_COVER_LABELS))  # aggregate unchanged

    # cover mode: the inverse swap, also preserving the aggregate counts.
    root = _xml_root("cover", "general", "cover_d1")
    suite = root.find("testsuite")
    assert suite is not None
    assertion = next(
        case
        for case in suite.findall("testcase")
        if case.get("id") == formal.GENERAL_ASSERTION_LABELS[0]
    )
    cover = next(
        case
        for case in suite.findall("testcase")
        if case.get("id") == "g_general_covers." + formal.GENERAL_COVER_LABELS[0]
    )
    for child in list(assertion):
        assertion.remove(child)
    for child in list(cover):
        cover.remove(child)
    cover.attrib.pop("tracefile", None)
    ElementTree.SubElement(cover, "skipped")
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root), "cover", "general", "cover_d1")[3]
    assert any(formal.GENERAL_ASSERTION_LABELS[0] in e and "is passed" in e for e in errors)
    assert any(formal.GENERAL_COVER_LABELS[0] in e and "is skipped" in e for e in errors)


def test_xml_parser_rejects_duplicate_failed_errored_and_missing_records(
    tmp_path: Path,
) -> None:
    root = _xml_root("prove", "general", "prove_d1")
    suite = root.find("testsuite")
    assert suite is not None
    case = next(
        c for c in suite.findall("testcase") if c.get("id") == formal.GENERAL_ASSERTION_LABELS[0]
    )
    suite.append(ElementTree.fromstring(ElementTree.tostring(case)))
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root, "dup.xml"), "prove", "general", "prove_d1")[3]
    assert any("duplicate sby XML property record" in e for e in errors)

    for marker in ("failure", "error"):
        root = _xml_root("bmc", "general", "bmc_d1")
        case = next(
            c for c in root.find("testsuite").findall("testcase")
            if c.get("id") == formal.GENERAL_ASSERTION_LABELS[0]
        )
        ElementTree.SubElement(case, marker)
        errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root, f"{marker}.xml"), "bmc", "general", "bmc_d1")[3]
        assert any(formal.GENERAL_ASSERTION_LABELS[0] in e and marker[:4] in e for e in errors)

    root = _xml_root("cover", "timing", "timing_cover_d1")
    suite = root.find("testsuite")
    assert suite is not None
    victim = next(c for c in suite.findall("testcase") if c.get("type") == "COVER")
    suite.remove(victim)
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root, "missing.xml"), "cover", "timing", "timing_cover_d1")[3]
    assert any("cover inventory differs" in e for e in errors)
    assert any("typed property records" in e and "expected 66" in e for e in errors)


def test_xml_parser_rejects_missing_tracefile_and_bad_aggregates(tmp_path: Path) -> None:
    root = _xml_root("cover", "general", "cover_d1")
    suite = root.find("testsuite")
    assert suite is not None
    cover = next(c for c in suite.findall("testcase") if c.get("type") == "COVER")
    cover.attrib.pop("tracefile")
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root), "cover", "general", "cover_d1")[3]
    assert any("no tracefile attribute" in e for e in errors)

    root = _xml_root("bmc", "general", "bmc_d1")
    suite = root.find("testsuite")
    assert suite is not None
    suite.set("skipped", "0")
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root, "agg.xml"), "bmc", "general", "bmc_d1")[3]
    assert any("reports skipped" in e for e in errors)
    assert any("skipped property records" in e for e in errors)

    root = _xml_root("prove", "general", "prove_d1")
    suite = root.find("testsuite")
    assert suite is not None
    status_property = next(
        p for p in suite.findall("properties/property") if p.get("name") == "status"
    )
    status_property.set("value", "FAIL")
    errors = _RUNNER._parse_xml_inventory(_xml_file(tmp_path, root, "status.xml"), "prove", "general", "prove_d1")[3]
    assert any("suite property status" in e for e in errors)


def test_cover_engine_log_crosscheck_parser(tmp_path: Path) -> None:
    labels = formal.GENERAL_COVER_LABELS
    lines = [
        f"##   0:00:00  Reached cover statement in step {index + 1} at top_formal: g_general_covers.{label}"
        for index, label in enumerate(labels)
    ]
    lines += ["##   0:00:00  Status: passed"]
    path = tmp_path / "cover_engine.log"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    evidence, errors = _RUNNER._parse_cover_engine_log(path, "general")
    assert errors == []
    assert evidence["reached"] == {label: index + 1 for index, label in enumerate(labels)}
    assert evidence["success_marker_present"] is True

    path.write_text("\n".join(lines[:-2] + ["##   0:00:00  Status: failed"]) + "\n", encoding="utf-8")
    _, errors = _RUNNER._parse_cover_engine_log(path, "general")
    assert any("does not report only passed status" in e for e in errors)
    path.write_text("\n".join(lines[1:] + ["##   0:00:00  Status: passed"]) + "\n", encoding="utf-8")
    _, errors = _RUNNER._parse_cover_engine_log(path, "general")
    assert any("missing reached goals" in e for e in errors)
