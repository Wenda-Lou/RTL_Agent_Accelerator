"""Synthetic formal-summary validation tests for Phase 3A.1 automation."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from formal.fifo import fifo_results as formal


def _task(mode: str, depth: int) -> dict[str, Any]:
    task: dict[str, Any] = {
        "task": f"{mode}_d{depth}",
        "mode": mode,
        "depth": depth,
        "data_width": 18,
        "engine": "smtbmc",
        "solver": "z3",
        "status": "PASS",
        "sby_status": "PASS",
        "sby_exit_code": 0,
        "runtime_seconds": 1.0,
        "proof_scope": "error",
        "log_file": f"reports/generated/phase3a/fifo/{mode}_d{depth}/logfile.txt",
        "xml_file": f"reports/generated/phase3a/fifo/{mode}_d{depth}/fifo_{mode}_d{depth}.xml",
        "sby_log_sha256": "a" * 64,
        "sby_xml_sha256": "b" * 64,
        "assertion_ids": list(formal.EXPECTED_ASSERTION_LABELS),
        "cover_ids": list(formal.ALL_COVER_LABELS),
        "properties": {},
        "strengthening": {},
        "covers": {},
        "engine_evidence": {},
        "counterexample_paths": [],
        "witness_paths": [],
        "errors": [],
    }
    if mode in ("bmc", "prove"):
        task["properties"] = {key: "PASS" for key in formal.PROPERTY_IDS}
        task["strengthening"] = {key: "PASS" for key in formal.STRENGTHENING_IDS}
    if mode == "bmc":
        task["proof_scope"] = "bounded_bmc"
        task["bound"] = formal.BMC_BOUND
        task["checked_through_step"] = formal.BMC_BOUND - 1
        task["engine_evidence"] = {
            "bmc": {
                "log_file": f"reports/generated/phase3a/fifo/{mode}_d{depth}/engine_0/logfile.txt",
                "log_sha256": "e" * 64,
                "assertion_steps": list(range(formal.BMC_BOUND)),
                "status_lines": ["passed"],
                "success_marker_present": True,
            }
        }
    elif mode == "prove":
        task["proof_scope"] = "unbounded_induction"
        task["induction_succeeded"] = True
        task["induction_depth"] = 18
        task["basecase_depth"] = formal.PROVE_DEPTH
        task["basecase_checked_through_step"] = formal.PROVE_DEPTH - 1
        task["engine_evidence"] = {
            "basecase": {
                "log_file": f"reports/generated/phase3a/fifo/{mode}_d{depth}/engine_0/logfile_basecase.txt",
                "log_sha256": "f" * 64,
                "assertion_steps": list(range(formal.PROVE_DEPTH)),
                "status_lines": ["passed"],
                "success_marker_present": True,
            },
            "induction": {
                "log_file": f"reports/generated/phase3a/fifo/{mode}_d{depth}/engine_0/logfile_induction.txt",
                "log_sha256": "1" * 64,
                "tried_steps": [formal.PROVE_DEPTH, formal.PROVE_DEPTH - 1, 18],
                "success_step": 18,
                "temporal_induction_successful": True,
                "status_lines": ["passed"],
                "success_marker_present": True,
            },
        }
    elif mode == "cover":
        task["proof_scope"] = "reachability"
        task["covers"] = {
            label: {
                "reached": True,
                "step": 3,
                "witness": f"reports/phase3a/fifo/witnesses/depth{depth}_trace0.vcd",
                "witness_size_bytes": 1234,
            }
            for label in formal.ALL_COVER_LABELS
        }
        task["witness_paths"] = [
            f"reports/phase3a/fifo/witnesses/depth{depth}_trace0.vcd"
        ]
    return task


def _summary() -> dict[str, Any]:
    tasks = {
        f"{mode}_d{depth}": _task(mode, depth)
        for mode in formal.MODES
        for depth in formal.DEPTHS
    }
    return {
        "schema": 1,
        "phase": "3A.1",
        "status": "PASS",
        "baseline": {
            "commit": formal.BASELINE_COMMIT,
            "tag": formal.BASELINE_TAG,
            "rtl_sha256": dict(formal.PHASE2_BASELINE_RTL_SHA256),
            "dut_source_sha256": formal.PHASE2_BASELINE_RTL_SHA256["rtl/sync_fifo.sv"],
            "formal_harness_sha256": "c" * 64,
            "formal_sby_sha256": "d" * 64,
        },
        "tools": {
            "yosys": "Yosys synthetic",
            "sby": "SBY extra",
            "yosys_smtbmc": "bundled synthetic",
            "z3": "Z3 synthetic",
        },
        "instrumentation": {
            "status": "PASS",
            "all_checked_signals_connected": True,
            "history_guard_initialized_zero": True,
            "auxiliary_history_initialized_zero": True,
            "depths": {
                str(depth): {
                    "all_aliases_connected": True,
                    "history_guard_initialized_zero": True,
                    "auxiliary_history_initialized_zero": True,
                }
                for depth in formal.DEPTHS
            },
        },
        "configurations": formal.CONFIGURATIONS,
        "property_ids": list(formal.PROPERTY_IDS),
        "strengthening_ids": list(formal.STRENGTHENING_IDS),
        "cover_ids": list(formal.REQUIRED_COVERS),
        "vacuity_cover_ids": list(formal.VACUITY_COVERS),
        "assumptions": list(formal.ASSUMPTIONS),
        "tasks": tasks,
        "vacuity_audit": {
            "status": "PASS",
            "cover_ids": list(formal.VACUITY_COVERS),
            "assumptions": list(formal.ASSUMPTIONS),
        },
    }


def test_valid_full_formal_summary_passes() -> None:
    assert formal.validate_formal_summary(_summary()) == []


def test_partial_bmc_summary_is_valid_for_partial_scope() -> None:
    summary = _summary()
    summary["tasks"] = {
        f"bmc_d{depth}": _task("bmc", depth) for depth in formal.DEPTHS
    }
    summary["vacuity_audit"] = {
        "status": "NOT_RUN",
        "cover_ids": list(formal.VACUITY_COVERS),
        "assumptions": list(formal.ASSUMPTIONS),
    }
    assert formal.validate_formal_summary(summary, ("bmc",)) == []
    assert formal.validate_formal_summary(summary)  # missing prove/cover tasks


def test_baseline_mismatch_fails() -> None:
    summary = _summary()
    summary["baseline"]["commit"] = "0" * 40
    assert any("baseline commit" in error for error in formal.validate_formal_summary(summary))

    summary = _summary()
    summary["baseline"]["rtl_sha256"]["rtl/sync_fifo.sv"] = "0" * 64
    assert any("RTL hash" in error for error in formal.validate_formal_summary(summary))


def test_missing_required_task_fails() -> None:
    summary = _summary()
    del summary["tasks"]["prove_d4"]
    assert any("missing required task prove_d4" in error for error in formal.validate_formal_summary(summary))


@pytest.mark.parametrize("bad_status", ["FAIL", "UNKNOWN", "ERROR", "TIMEOUT"])
def test_non_pass_task_status_fails(bad_status: str) -> None:
    summary = _summary()
    summary["tasks"]["bmc_d3"]["status"] = bad_status
    summary["tasks"]["bmc_d3"]["sby_status"] = bad_status
    errors = formal.validate_formal_summary(summary)
    assert errors
    assert any("task status" in error for error in errors)


def test_contradictory_exit_or_sby_status_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["sby_exit_code"] = 1
    summary["tasks"]["prove_d1"]["sby_status"] = "UNKNOWN"
    errors = formal.validate_formal_summary(summary)
    assert any("sby status" in error for error in errors)
    assert any("exit code" in error for error in errors)


def test_bmc_bound_or_checked_depth_mismatch_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d4"]["bound"] = 10
    assert any("BMC bound" in error for error in formal.validate_formal_summary(summary))

    summary = _summary()
    summary["tasks"]["bmc_d4"]["checked_through_step"] = 30
    assert any("checked_through_step" in error for error in formal.validate_formal_summary(summary))


def test_prove_missing_induction_evidence_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d3"]["induction_depth"] = None
    summary["tasks"]["prove_d3"]["induction_succeeded"] = False
    errors = formal.validate_formal_summary(summary)
    assert any("induction_depth" in error for error in errors)
    assert any("induction_succeeded" in error for error in errors)


def test_missing_assertion_id_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["assertion_ids"].remove("F01_occupancy_bounds")
    assert any("assertion inventory" in error for error in formal.validate_formal_summary(summary))


def test_missing_or_unreached_cover_fails() -> None:
    summary = _summary()
    del summary["tasks"]["cover_d4"]["covers"]["C04_simultaneous_push_pop_full"]
    assert any("missing cover" in error for error in formal.validate_formal_summary(summary))

    summary = _summary()
    summary["tasks"]["cover_d4"]["covers"]["C04_simultaneous_push_pop_full"]["reached"] = False
    assert any("was not reached" in error for error in formal.validate_formal_summary(summary))


def test_missing_or_empty_witness_fails() -> None:
    summary = _summary()
    summary["tasks"]["cover_d3"]["covers"]["C07_extended_output_stall_3plus"]["witness_size_bytes"] = 0
    assert any("witness" in error for error in formal.validate_formal_summary(summary))

    summary = _summary()
    summary["tasks"]["cover_d3"]["covers"]["C07_extended_output_stall_3plus"]["witness"] = ""
    assert any("witness path" in error for error in formal.validate_formal_summary(summary))


def test_missing_tool_or_instrumentation_evidence_fails() -> None:
    summary = _summary()
    del summary["tools"]["z3"]
    assert any("tool version field z3" in error for error in formal.validate_formal_summary(summary))

    summary = _summary()
    summary["instrumentation"]["all_checked_signals_connected"] = False
    assert any("instrumentation" in error or "internal DUT" in error for error in formal.validate_formal_summary(summary))


def test_vacuity_audit_failure_fails_for_cover_scope() -> None:
    summary = _summary()
    summary["vacuity_audit"]["status"] = "FAIL"
    assert any("vacuity" in error for error in formal.validate_formal_summary(summary))


def test_non_object_or_incomplete_summary_fails() -> None:
    assert formal.validate_formal_summary(None)
    assert formal.validate_formal_summary([])
    summary = _summary()
    summary["tasks"] = {}
    errors = formal.validate_formal_summary(summary)
    assert len(errors) >= len(formal.MODES) * len(formal.DEPTHS)


def test_truncated_basecase_evidence_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["engine_evidence"]["basecase"]["assertion_steps"] = list(
        range(formal.PROVE_DEPTH - 1)
    )
    errors = formal.validate_formal_summary(summary)
    assert any("basecase engine assertion steps" in error for error in errors)


def test_missing_intermediate_basecase_step_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["engine_evidence"]["basecase"]["assertion_steps"] = [
        step for step in range(formal.PROVE_DEPTH) if step != 10
    ]
    errors = formal.validate_formal_summary(summary)
    assert any("basecase engine assertion steps" in error for error in errors)


def test_missing_basecase_success_marker_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["engine_evidence"]["basecase"][
        "success_marker_present"
    ] = False
    errors = formal.validate_formal_summary(summary)
    assert any("basecase" in error and "success marker" in error for error in errors)


def test_incorrect_basecase_depth_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d4"]["basecase_depth"] = formal.PROVE_DEPTH - 1
    assert any("basecase_depth" in error for error in formal.validate_formal_summary(summary))

    # Exact prior false-PASS reproduction: basecase checked through step 0.
    summary = _summary()
    summary["tasks"]["prove_d4"]["basecase_checked_through_step"] = 0
    assert any(
        "basecase_checked_through_step" in error
        for error in formal.validate_formal_summary(summary)
    )


def test_truncated_bmc_evidence_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"]["assertion_steps"] = list(
        range(formal.BMC_BOUND - 1)
    )
    errors = formal.validate_formal_summary(summary)
    assert any("BMC engine assertion steps" in error for error in errors)


def test_missing_intermediate_bmc_step_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"]["assertion_steps"] = [
        step for step in range(formal.BMC_BOUND) if step != 10
    ]
    errors = formal.validate_formal_summary(summary)
    assert any("BMC engine assertion steps" in error for error in errors)


def test_missing_bmc_success_marker_fails() -> None:
    summary = _summary()
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"][
        "success_marker_present"
    ] = False
    errors = formal.validate_formal_summary(summary)
    assert any("BMC" in error and "success marker" in error for error in errors)


def test_invalid_induction_step_fails() -> None:
    summary = _summary()
    evidence = summary["tasks"]["prove_d1"]["engine_evidence"]["induction"]
    summary["tasks"]["prove_d1"]["induction_depth"] = formal.PROVE_DEPTH + 1
    evidence["success_step"] = formal.PROVE_DEPTH + 1
    evidence["tried_steps"] = [formal.PROVE_DEPTH, formal.PROVE_DEPTH - 1, formal.PROVE_DEPTH + 1]
    errors = formal.validate_formal_summary(summary)
    assert any("induction_depth" in error for error in errors)
    assert any("tried_steps" in error for error in errors)


def test_missing_induction_success_marker_fails() -> None:
    summary = _summary()
    summary["tasks"]["prove_d1"]["engine_evidence"]["induction"][
        "temporal_induction_successful"
    ] = False
    errors = formal.validate_formal_summary(summary)
    assert any("temporal induction" in error for error in errors)


def test_contradictory_result_metadata_fails() -> None:
    summary = _summary()
    # Keep the task identity intact and contradict its summary status in both
    # the sby status and engine-derived evidence.
    summary["tasks"]["bmc_d3"]["sby_status"] = "FAIL"
    summary["tasks"]["bmc_d3"]["engine_evidence"]["bmc"]["status_lines"] = ["failed"]
    errors = formal.validate_formal_summary(summary)
    assert any("sby status" in error for error in errors)
    assert any("engine log status lines" in error for error in errors)


def test_failed_engine_evidence_paired_with_pass_summary_fails() -> None:
    summary = _summary()
    task = summary["tasks"]["prove_d4"]
    task["engine_evidence"]["basecase"]["status_lines"] = ["failed"]
    task["engine_evidence"]["basecase"]["success_marker_present"] = False
    errors = formal.validate_formal_summary(summary)
    assert any("basecase" in error and "status lines" in error for error in errors)
    assert any("basecase" in error and "success marker" in error for error in errors)


def test_missing_engine_evidence_fails() -> None:
    summary = _summary()
    del summary["tasks"]["bmc_d1"]["engine_evidence"]
    errors = formal.validate_formal_summary(summary)
    assert any("BMC" in error and "engine evidence" in error for error in errors)
