"""Catalog and fail-closed validation for Phase 3A.1 FIFO formal results."""

from __future__ import annotations

from typing import Any


BASELINE_COMMIT = "ec04fafbc98006e872ac620d6e71b259bbe251b6"
BASELINE_TAG = "v0.2.0-functional-dv"
BASELINE_TAG_OBJECT = "4a4ce95c29c7189c10a89664d78be3bc877f98fd"

PHASE2_BASELINE_RTL_SHA256 = {
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
}

CONFIGURATIONS = {
    "A": {"depth": 1, "data_width": 18},
    "B": {"depth": 3, "data_width": 18},
    "C": {"depth": 4, "data_width": 18},
}
DEPTHS = (1, 3, 4)
MODES = ("bmc", "prove", "cover")
BMC_BOUND = 32
BMC_MIN_BOUND = 20
BMC_MAX_BOUND = 40
PROVE_DEPTH = 20
COVER_DEPTH = 40

REQUIRED_PROPERTIES = {
    "F01": {
        "description": "Occupancy bounds: count <= DEPTH after initialization",
        "assertions": ("F01_occupancy_bounds",),
    },
    "F02": {
        "description": "No underflow: an empty FIFO never pops",
        "assertions": ("F02_no_underflow",),
    },
    "F03": {
        "description": "No overflow: a full FIFO never pushes unless it also pops",
        "assertions": ("F03_no_overflow",),
    },
    "F04": {
        "description": "Read pointer stays within legal addresses",
        "assertions": ("F04_read_pointer_bounds",),
    },
    "F05": {
        "description": "Write pointer stays within legal addresses",
        "assertions": ("F05_write_pointer_bounds",),
    },
    "F06": {
        "description": "Next occupancy follows all four external handshake cases; reset has priority",
        "assertions": (
            "F06_push_only_increments",
            "F06_pop_only_decrements",
            "F06_simultaneous_holds",
            "F06_idle_holds",
        ),
    },
    "F07": {
        "description": "Synchronous reset clears occupancy/pointers and handshake masking holds",
        "assertions": (
            "F07_handshakes_masked_in_reset",
            "F07_reset_clears_control",
            "F07_reset_invalidates_output",
        ),
    },
    "F08": {
        "description": "Stalled valid output remains valid and data-stable until acceptance or reset",
        "assertions": (
            "F08_stall_valid_stable",
            "F08_stall_data_stable",
        ),
    },
}

STRENGTHENING_PROPERTIES = {
    "S01": {
        "description": "write_ptr equals (read_ptr + count) modulo DEPTH",
        "assertions": ("S01_pointer_count_relation",),
    },
    "S02": {
        "description": "in_ready agrees with reset masking and the full-plus-pop rule",
        "assertions": ("S02_ready_equation",),
    },
    "S03": {
        "description": "out_valid agrees with reset masking and nonempty occupancy",
        "assertions": ("S03_valid_equation",),
    },
    "S04": {
        "description": "Internal push equals externally observed accepted input",
        "assertions": ("S04_internal_push_matches_external",),
    },
    "S05": {
        "description": "Internal pop equals externally observed accepted output",
        "assertions": ("S05_internal_pop_matches_external",),
    },
    "S06": {
        "description": "Partial occupancy implies distinct read/write pointers",
        "assertions": ("S06_partial_occupancy_pointers_differ",),
    },
    "S07": {
        "description": "Empty or full occupancy implies equal read/write pointers",
        "assertions": ("S07_empty_or_full_pointers_equal",),
    },
    "S08": {
        "description": "Out_data equals the stored word at the actual read pointer",
        "assertions": ("S08_out_data_is_head",),
    },
    "S09": {
        "description": "Write pointer advances (with explicit wrap) after an accepted input",
        "assertions": ("S09_write_ptr_advances",),
    },
    "S10": {
        "description": "Write pointer holds when no input is accepted",
        "assertions": ("S10_write_ptr_holds",),
    },
    "S11": {
        "description": "Read pointer advances (with explicit wrap) after an accepted output",
        "assertions": ("S11_read_ptr_advances",),
    },
    "S12": {
        "description": "Read pointer holds when no output is accepted",
        "assertions": ("S12_read_ptr_holds",),
    },
}

ASSUMPTIONS = (
    "A_initial_reset",
    "A_source_holds_valid",
    "A_source_holds_data",
)

INSTRUMENTATION_ALIASES = {
    "dut.count": "dut_count",
    "dut.read_ptr": "dut_read_ptr",
    "dut.write_ptr": "dut_write_ptr",
    "dut.push": "dut_push",
    "dut.pop": "dut_pop",
}

AUX_HISTORY_STATE = (
    "f_past_valid",
    "f_full_seen",
    "f_stall_run",
    "f_reset_seen",
    "f_post_reset_input",
    "f_active_seen",
    "f_recovery_stage",
)

REQUIRED_COVERS = {
    "C01_fifo_becomes_full": "Reach full FIFO occupancy.",
    "C02_fifo_drains_from_full_to_empty": "Reach empty occupancy after having reached full.",
    "C03_simultaneous_push_pop": "Reach an external input acceptance and output acceptance on one edge.",
    "C04_simultaneous_push_pop_full": "Reach simultaneous accepted input/output while full.",
    "C05_read_pointer_wraparound": "After an active accepted pop at read_ptr == LAST_ADDR, observe post-operation read_ptr == 0; depth 1 is the zero-distance wrap-to-self case.",
    "C06_write_pointer_wraparound": "After an active accepted push at write_ptr == LAST_ADDR, observe post-operation write_ptr == 0; depth 1 is the zero-distance wrap-to-self case.",
    "C07_extended_output_stall_3plus": "Reach out_valid && !out_ready for the third consecutive cycle.",
    "C08_recovery_after_output_stall": "Reach out_valid && out_ready after at least one stalled cycle.",
    "C09_reset_while_fifo_occupied": "Reach rst_n low while count > 0.",
    "C10_successful_post_reset_transaction": "Reach an accepted output after an input accepted following reset.",
    "C11_recovery_after_occupied_reset": "Reach reset while occupied after a pre-reset accepted input, then the released post-reset accepted input and its successful output acceptance without an intervening reset.",
}

VACUITY_COVERS = {
    "V01_accepted_input": "Assumptions permit at least one accepted input.",
    "V02_accepted_output": "Assumptions permit at least one accepted output.",
    "V03_empty_after_traffic": "Assumptions permit an empty FIFO after nonempty occupancy without reset.",
    "V04_output_backpressure": "Assumptions permit downstream backpressure.",
    "V05_input_backpressure": "Reach genuine active-cycle input backpressure: rst_n high, in_valid high, in_ready low, and FIFO occupancy == DEPTH.",
    "V06_later_arbitrary_reset": "Reach a later sampled reset after at least one active non-reset cycle.",
}

ALL_COVER_LABELS = tuple(REQUIRED_COVERS) + tuple(VACUITY_COVERS)
EXPECTED_ASSERTION_LABELS = tuple(
    assertion
    for group in (REQUIRED_PROPERTIES, STRENGTHENING_PROPERTIES)
    for item in group.values()
    for assertion in item["assertions"]
)
PROPERTY_IDS = tuple(REQUIRED_PROPERTIES)
STRENGTHENING_IDS = tuple(STRENGTHENING_PROPERTIES)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256_text(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _check_engine_evidence(
    label: str,
    evidence: Any,
    expected_log_suffix: str,
    errors: list[str],
) -> bool:
    """Validate one actual engine-log record; return False if malformed."""
    if not isinstance(evidence, dict):
        errors.append(f"{label}: engine evidence is missing or malformed")
        return False
    ok = True
    log_file = evidence.get("log_file")
    if not _nonempty_str(log_file) or not log_file.endswith(expected_log_suffix):
        errors.append(f"{label}: wrong or missing engine log path")
        ok = False
    if not _sha256_text(evidence.get("log_sha256")):
        errors.append(f"{label}: engine log SHA-256 is missing/invalid")
        ok = False
    statuses = evidence.get("status_lines")
    if (
        not isinstance(statuses, list)
        or not statuses
        or any(not isinstance(item, str) or item.lower() != "passed" for item in statuses)
    ):
        errors.append(f"{label}: engine log status lines do not explicitly report passed")
        ok = False
    if evidence.get("success_marker_present") is not True:
        errors.append(f"{label}: engine log success marker is missing")
        ok = False
    return ok


def expected_task_names(modes: tuple[str, ...] = MODES) -> tuple[str, ...]:
    return tuple(f"{mode}_d{depth}" for mode in MODES if mode in modes for depth in DEPTHS)


def validate_formal_summary(
    summary: Any, expected_modes: tuple[str, ...] = MODES
) -> list[str]:
    """Return validation errors; an empty list is required for PASS."""
    errors: list[str] = []
    if not isinstance(summary, dict):
        return ["formal summary root is not an object"]

    if summary.get("schema") != 1 or isinstance(summary.get("schema"), bool):
        errors.append("formal summary schema must be integer 1")
    if summary.get("phase") != "3A.1":
        errors.append("formal summary phase must be '3A.1'")
    if summary.get("status") != "PASS":
        errors.append(f"formal summary status is {summary.get('status')!r}, expected 'PASS'")

    baseline = summary.get("baseline")
    if not isinstance(baseline, dict):
        errors.append("baseline metadata is missing or malformed")
    else:
        if baseline.get("commit") != BASELINE_COMMIT:
            errors.append("baseline commit does not match the approved Phase 2 freeze")
        if baseline.get("tag") != BASELINE_TAG:
            errors.append("baseline tag does not match the approved Phase 2 freeze")
        if baseline.get("rtl_sha256") != PHASE2_BASELINE_RTL_SHA256:
            errors.append("baseline RTL hash map does not match the frozen baseline")
        if baseline.get("dut_source_sha256") != PHASE2_BASELINE_RTL_SHA256["rtl/sync_fifo.sv"]:
            errors.append("DUT sync_fifo source hash does not match the baseline")
        for field in ("formal_harness_sha256", "formal_sby_sha256"):
            if not _sha256_text(baseline.get(field)):
                errors.append(f"baseline metadata field {field} is missing/invalid")

    tools = summary.get("tools")
    if not isinstance(tools, dict):
        errors.append("tool metadata is missing or malformed")
    else:
        for field in ("yosys", "sby", "yosys_smtbmc", "z3"):
            if not _nonempty_str(tools.get(field)):
                errors.append(f"tool version field {field} is missing/empty")

    instrumentation = summary.get("instrumentation")
    if not isinstance(instrumentation, dict) or instrumentation.get("status") != "PASS":
        errors.append("harness instrumentation/connectivity evidence is missing or not PASS")
    else:
        if instrumentation.get("all_checked_signals_connected") is not True:
            errors.append("instrumentation did not verify all checked internal DUT signals")
        if instrumentation.get("history_guard_initialized_zero") is not True:
            errors.append("instrumentation did not verify zero-initialized history guard")
        if instrumentation.get("auxiliary_history_initialized_zero") is not True:
            errors.append("instrumentation did not verify zero-initialized auxiliary cover history")
        depths = instrumentation.get("depths")
        if not isinstance(depths, dict) or set(depths) != {str(depth) for depth in DEPTHS}:
            errors.append("instrumentation depth evidence is missing or malformed")
        else:
            for depth, detail in depths.items():
                if not isinstance(detail, dict) or detail.get("auxiliary_history_initialized_zero") is not True:
                    errors.append(f"instrumentation depth {depth} auxiliary history initialization is not verified")

    if summary.get("configurations") != CONFIGURATIONS:
        errors.append("configurations do not match required A/B/C FIFO sweep")
    if summary.get("property_ids") != list(PROPERTY_IDS):
        errors.append("property_ids list does not match F01-F08")
    if summary.get("strengthening_ids") != list(STRENGTHENING_IDS):
        errors.append("strengthening_ids list does not match S01-S12")
    if summary.get("cover_ids") != list(REQUIRED_COVERS):
        errors.append("cover_ids list does not match required covers")
    if summary.get("vacuity_cover_ids") != list(VACUITY_COVERS):
        errors.append("vacuity_cover_ids list does not match audit covers")
    if summary.get("assumptions") != list(ASSUMPTIONS):
        errors.append("assumption list does not match the documented environment")

    tasks = summary.get("tasks")
    if not isinstance(tasks, dict):
        errors.append("tasks is missing or malformed")
        return errors

    expected_modes_set = set(expected_modes)
    if expected_modes_set - set(MODES):
        errors.append(f"unsupported expected mode list: {expected_modes}")

    for mode in MODES:
        if mode not in expected_modes_set:
            continue
        for depth in DEPTHS:
            task_name = f"{mode}_d{depth}"
            task = tasks.get(task_name)
            if not isinstance(task, dict):
                errors.append(f"missing required task {task_name}")
                continue
            if task.get("task") != task_name or task.get("mode") != mode:
                errors.append(f"{task_name}: task/mode identity mismatch")
            if task.get("depth") != depth or task.get("data_width") != 18:
                errors.append(f"{task_name}: depth/data_width mismatch")
            if task.get("engine") != "smtbmc" or task.get("solver") != "z3":
                errors.append(f"{task_name}: unexpected engine/solver")
            if task.get("status") != "PASS":
                errors.append(f"{task_name}: task status is {task.get('status')!r}")
            if task.get("sby_status") != "PASS":
                errors.append(f"{task_name}: sby status is {task.get('sby_status')!r}")
            if task.get("sby_exit_code") != 0 or isinstance(task.get("sby_exit_code"), bool):
                errors.append(f"{task_name}: sby exit code is not zero")
            if not _is_number(task.get("runtime_seconds")) or task["runtime_seconds"] < 0:
                errors.append(f"{task_name}: runtime_seconds is missing/invalid")
            for field in ("log_file", "xml_file"):
                if not _nonempty_str(task.get(field)):
                    errors.append(f"{task_name}: {field} is missing")
            for field in ("sby_log_sha256", "sby_xml_sha256"):
                if not _sha256_text(task.get(field)):
                    errors.append(f"{task_name}: {field} is missing/invalid")
            if task.get("errors") != []:
                errors.append(f"{task_name}: task contains validation errors")
            if task.get("counterexample_paths") != []:
                errors.append(f"{task_name}: PASS task has counterexample paths")

            assertions = task.get("assertion_ids")
            if not isinstance(assertions, list) or set(assertions) != set(EXPECTED_ASSERTION_LABELS):
                errors.append(f"{task_name}: assertion inventory does not match the 26 checked assertions")

            if mode in ("bmc", "prove"):
                expected_properties = {key: "PASS" for key in PROPERTY_IDS}
                expected_strengthening = {key: "PASS" for key in STRENGTHENING_IDS}
                if task.get("properties") != expected_properties:
                    errors.append(f"{task_name}: F01-F08 property results are incomplete or not PASS")
                if task.get("strengthening") != expected_strengthening:
                    errors.append(f"{task_name}: S01-S12 strengthening results are incomplete or not PASS")

            scope = task.get("proof_scope")
            if mode == "bmc":
                if scope != "bounded_bmc":
                    errors.append(f"{task_name}: BMC proof_scope must be bounded_bmc")
                bound = task.get("bound")
                if not _is_int(bound) or bound != BMC_BOUND:
                    errors.append(f"{task_name}: BMC bound does not match configured BMC_BOUND {BMC_BOUND}")
                if not _is_int(task.get("checked_through_step")) or task["checked_through_step"] != BMC_BOUND - 1:
                    errors.append(f"{task_name}: checked_through_step does not match the stated bound")
                engine_evidence = task.get("engine_evidence")
                bmc_evidence = (
                    engine_evidence.get("bmc")
                    if isinstance(engine_evidence, dict)
                    else None
                )
                _check_engine_evidence(
                    f"{task_name}: BMC", bmc_evidence, "/engine_0/logfile.txt", errors
                )
                if not isinstance(bmc_evidence, dict):
                    bmc_steps = None
                else:
                    bmc_steps = bmc_evidence.get("assertion_steps")
                expected_bmc_steps = list(range(BMC_BOUND))
                if bmc_steps != expected_bmc_steps:
                    errors.append(
                        f"{task_name}: BMC engine assertion steps do not cover the complete "
                        f"range 0..{BMC_BOUND - 1}"
                    )
            elif mode == "prove":
                if scope != "unbounded_induction":
                    errors.append(f"{task_name}: prove proof_scope must be unbounded_induction")
                if task.get("induction_succeeded") is not True:
                    errors.append(f"{task_name}: induction_succeeded is not true")
                induction_depth = task.get("induction_depth")
                if not _is_int(induction_depth) or not (1 <= induction_depth <= PROVE_DEPTH):
                    errors.append(
                        f"{task_name}: induction_depth is missing/outside the configured "
                        f"range 1..{PROVE_DEPTH}"
                    )
                if task.get("basecase_depth") != PROVE_DEPTH:
                    errors.append(
                        f"{task_name}: basecase_depth does not match configured PROVE_DEPTH {PROVE_DEPTH}"
                    )
                if task.get("basecase_checked_through_step") != PROVE_DEPTH - 1:
                    errors.append(
                        f"{task_name}: basecase_checked_through_step does not match "
                        f"PROVE_DEPTH - 1 ({PROVE_DEPTH - 1})"
                    )
                engine_evidence = task.get("engine_evidence")
                base_evidence = (
                    engine_evidence.get("basecase")
                    if isinstance(engine_evidence, dict)
                    else None
                )
                induction_evidence = (
                    engine_evidence.get("induction")
                    if isinstance(engine_evidence, dict)
                    else None
                )
                _check_engine_evidence(
                    f"{task_name}: basecase",
                    base_evidence,
                    "/engine_0/logfile_basecase.txt",
                    errors,
                )
                _check_engine_evidence(
                    f"{task_name}: induction",
                    induction_evidence,
                    "/engine_0/logfile_induction.txt",
                    errors,
                )
                base_steps = (
                    base_evidence.get("assertion_steps")
                    if isinstance(base_evidence, dict)
                    else None
                )
                if base_steps != list(range(PROVE_DEPTH)):
                    errors.append(
                        f"{task_name}: basecase engine assertion steps do not cover "
                        f"the complete range 0..{PROVE_DEPTH - 1}"
                    )
                if isinstance(induction_evidence, dict):
                    if induction_evidence.get("temporal_induction_successful") is not True:
                        errors.append(f"{task_name}: temporal induction success marker is missing")
                    if induction_evidence.get("success_step") != induction_depth:
                        errors.append(
                            f"{task_name}: induction evidence success_step disagrees with induction_depth"
                        )
                    tried = induction_evidence.get("tried_steps")
                    tried_in_range = (
                        isinstance(tried, list)
                        and bool(tried)
                        and all(_is_int(step) and 1 <= step <= PROVE_DEPTH for step in tried)
                    )
                    if not tried_in_range:
                        errors.append(
                            f"{task_name}: induction tried_steps is missing or outside "
                            f"the configured range 1..{PROVE_DEPTH}"
                        )
                    elif not tried or tried[-1] != induction_depth:
                        errors.append(
                            f"{task_name}: reported induction depth does not match the final successful try"
                        )
            elif mode == "cover":
                if scope != "reachability":
                    errors.append(f"{task_name}: cover proof_scope must be reachability")
                covers = task.get("covers")
                if not isinstance(covers, dict):
                    errors.append(f"{task_name}: cover details are missing or malformed")
                else:
                    for label in ALL_COVER_LABELS:
                        detail = covers.get(label)
                        if not isinstance(detail, dict):
                            errors.append(f"{task_name}: missing cover {label}")
                            continue
                        if detail.get("reached") is not True:
                            errors.append(f"{task_name}: cover {label} was not reached")
                        if not _is_int(detail.get("step")) or detail["step"] < 0:
                            errors.append(f"{task_name}: cover {label} has no valid step")
                        if not _nonempty_str(detail.get("witness")):
                            errors.append(f"{task_name}: cover {label} has no witness path")
                        if not _is_int(detail.get("witness_size_bytes")) or detail["witness_size_bytes"] <= 0:
                            errors.append(f"{task_name}: cover {label} witness is missing/empty")
                if not isinstance(task.get("witness_paths"), list) or not task["witness_paths"]:
                    errors.append(f"{task_name}: witness_paths is empty")
                if not isinstance(task.get("cover_ids"), list) or set(task["cover_ids"]) != set(ALL_COVER_LABELS):
                    errors.append(f"{task_name}: cover ID inventory does not match required/audit covers")

    if "cover" in expected_modes_set:
        vacuity = summary.get("vacuity_audit")
        if not isinstance(vacuity, dict) or vacuity.get("status") != "PASS":
            errors.append("vacuity/overconstraint audit is missing or not PASS")
        else:
            if vacuity.get("cover_ids") != list(VACUITY_COVERS):
                errors.append("vacuity audit cover IDs do not match")
            if not isinstance(vacuity.get("assumptions"), list) or len(vacuity["assumptions"]) != len(ASSUMPTIONS):
                errors.append("vacuity audit assumptions are incomplete")

    return errors
