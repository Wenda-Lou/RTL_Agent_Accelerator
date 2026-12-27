"""Property catalog and fail-closed validation for Phase 3A.2 top-level formal results."""

from __future__ import annotations

from typing import Any


BASELINE_COMMIT = "ce91d8b3015f73ae316fb41414eaef2aca414daa"
BASELINE_TAG = "v0.2.0-functional-dv"
BASELINE_TAG_OBJECT = "4a4ce95c29c7189c10a89664d78be3bc877f98fd"
PHASE1_TAG = "v0.1.0-rtl-baseline"
PHASE1_TAG_OBJECT = "86de572482104ba4edc400ace473f568332ae4a3"
PHASE1_TARGET = "6f0c747687567446040885524c32b017dd200eb4"
PHASE2_TARGET = "ec04fafbc98006e872ac620d6e71b259bbe251b6"

PHASE1_BASELINE_RTL_SHA256 = {
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
}

CONFIGURATIONS = {
    "D1": {"fifo_depth": 1, "data_width": 18, "capacity": 3},
    "D3": {"fifo_depth": 3, "data_width": 18, "capacity": 5},
    "D4": {"fifo_depth": 4, "data_width": 18, "capacity": 6},
}
DEPTHS = (1, 3, 4)
GENERAL_MODES = ("bmc", "prove", "cover")
TIMING_MODES = ("prove", "cover")
ALL_MODES = ("bmc", "prove", "cover")
BMC_BOUND = 32
PROVE_DEPTH = 20
COVER_DEPTH = 40


def _task_specs() -> dict[str, dict[str, Any]]:
    specs: dict[str, dict[str, Any]] = {}
    for mode in GENERAL_MODES:
        for depth in DEPTHS:
            specs[f"{mode}_d{depth}"] = {
                "task": f"{mode}_d{depth}",
                "kind": "general",
                "mode": mode,
                "depth": depth,
                "data_width": 18,
                "timing_mode": 0,
            }
    for mode in TIMING_MODES:
        for depth in DEPTHS:
            task = f"timing_{mode}_d{depth}"
            specs[task] = {
                "task": task,
                "kind": "timing",
                "mode": mode,
                "depth": depth,
                "data_width": 18,
                "timing_mode": 1,
            }
    return specs


TASK_SPECS = _task_specs()
TASK_NAMES = tuple(TASK_SPECS)

REQUIRED_PROPERTIES = {
    "T01": {
        "description": "Current-cycle reset masking and state clearing after a sampled reset edge",
        "assertions": (
            "T01_reset_masks_interface",
            "T01_post_reset_clears_pipeline_valids",
            "T01_post_reset_clears_fifo_occupancy",
        ),
    },
    "T02": {
        "description": "Output valid/data stability under downstream backpressure, with reset exception",
        "assertions": (
            "T02_out_valid_stable_under_stall",
            "T02_out_data_stable_under_stall",
        ),
    },
    "T03": {
        "description": "Global pipeline stall holds both valid bits and all registered datapath state",
        "assertions": (
            "T03_stage1_valid_holds",
            "T03_stage2_valid_holds",
            "T03_product0_q_holds",
            "T03_product1_q_holds",
            "T03_product2_q_holds",
            "T03_product3_q_holds",
            "T03_sum_q_holds",
        ),
    },
    "T04": {
        "description": "Advancing pipeline state matches accepted inputs, bubbles and combinational source registers",
        "assertions": (
            "T04_stage1_valid_captures_input_handshake",
            "T04_stage2_valid_follows_stage1",
            "T04_stage1_bubble_from_no_input_fire",
            "T04_stage2_bubble_from_empty_stage1",
            "T04_product_registers_capture_lane_products",
            "T04_sum_q_captures_sum_comb",
        ),
    },
    "T05": {
        "description": "Backpressure/global-advance behavior against independent protocol conditions",
        "assertions": (
            "T05_fifo_in_ready_reference",
            "T05_advance_reference",
            "T05_in_ready_reference",
            "T05_full_stage2_no_pop_blocks",
            "T05_full_simultaneous_pop_allows_replacement",
            "T05_full_empty_stage2_advances",
            "T05_immediate_recovery_after_block",
        ),
    },
    "T06": {
        "description": "Ghost outstanding counter uses only external handshakes and equals occupancy plus valid bits",
        "assertions": (
            "T06_ghost_clears_on_reset",
            "T06_ghost_update_matches_external_handshakes",
            "T06_ghost_conservation",
            "T06_ghost_no_underflow",
            "T06_ghost_no_overflow",
            "T06_ghost_next_in_range",
        ),
    },
    "T07": {
        "description": "Capacity bound 0..FIFO_DEPTH+2 and no output acceptance without outstanding work",
        "assertions": (
            "T07_capacity_bound",
            "T07_no_output_fire_without_outstanding",
        ),
    },
    "T08": {
        "description": "Stage-2/FIFO integration, push/pop eligibility, replacement, blocking retention and occupancy transitions",
        "assertions": (
            "T08_fifo_input_valid_wired",
            "T08_fifo_input_data_wired",
            "T08_fifo_output_ports_wired",
            "T08_fifo_push_equals_stage2_transfer",
            "T08_fifo_pop_equals_output_fire",
            "T08_occupancy_push_only_increments",
            "T08_occupancy_pop_only_decrements",
            "T08_occupancy_simultaneous_holds",
            "T08_occupancy_idle_holds",
            "T08_full_fifo_replacement_accepts_stage2",
            "T08_stage2_retained_when_fifo_blocked",
        ),
    },
    "T09": {
        "description": "Reset cancels outstanding work; no stale post-reset output before three active edges",
        "assertions": (
            "T09_reset_cancels_outstanding",
            "T09_no_output_before_three_active_edges",
            "T09_output_valid_requires_outstanding",
        ),
    },
    "T10": {
        "description": "Conditional latency/throughput contract under reset-free continuous input and ready",
        "assertions": (
            "T10_first_input_acceptance_at_release",
            "T10_no_out_valid_before_third_sampled_edge",
            "T10_out_valid_presented_after_two_cycle_rise",
            "T10_output_handshake_latency_three_cycles",
            "T10_sustained_initiation_interval_one",
        ),
    },
}

GENERAL_PROPERTY_IDS = tuple(key for key in REQUIRED_PROPERTIES if key != "T10")
ALL_PROPERTY_IDS = tuple(REQUIRED_PROPERTIES)

STRENGTHENING_PROPERTIES = {
    "TS01": {
        "description": "out_valid agrees with reset-masked nonempty occupancy",
        "assertions": ("TS01_fifo_out_valid_reference",),
    },
    "TS02": {
        "description": "FIFO occupancy stays within 0..FIFO_DEPTH",
        "assertions": ("TS02_fifo_count_bound",),
    },
    "TS03": {
        "description": "write_ptr equals (read_ptr + count) modulo DEPTH",
        "assertions": ("TS03_fifo_pointer_count_relation",),
    },
    "TS04": {
        "description": "Partial occupancy implies distinct FIFO read/write pointers",
        "assertions": ("TS04_fifo_partial_pointers_differ",),
    },
    "TS05": {
        "description": "Empty or full occupancy implies equal FIFO read/write pointers",
        "assertions": ("TS05_fifo_empty_or_full_pointers_equal",),
    },
    "TS06": {
        "description": "FIFO out_data equals memory at the actual read pointer",
        "assertions": ("TS06_fifo_out_data_is_head",),
    },
    "TS07": {
        "description": "FIFO write pointer advances after a reference push",
        "assertions": ("TS07_fifo_write_ptr_advances",),
    },
    "TS08": {
        "description": "FIFO write pointer holds without a reference push",
        "assertions": ("TS08_fifo_write_ptr_holds",),
    },
    "TS09": {
        "description": "FIFO read pointer advances after a reference pop",
        "assertions": ("TS09_fifo_read_ptr_advances",),
    },
    "TS10": {
        "description": "FIFO read pointer holds without a reference pop",
        "assertions": ("TS10_fifo_read_ptr_holds",),
    },
    "TS11": {
        "description": "FIFO read pointer stays within legal addresses (depth 1 is zero)",
        "assertions": ("TS11_fifo_read_pointer_bound",),
    },
    "TS12": {
        "description": "FIFO write pointer stays within legal addresses (depth 1 is zero)",
        "assertions": ("TS12_fifo_write_pointer_bound",),
    },
}
STRENGTHENING_IDS = tuple(STRENGTHENING_PROPERTIES)

ASSUMPTIONS = (
    "A_initial_reset",
    "A_source_holds_valid",
    "A_source_holds_data",
)
TIMING_ASSUMPTIONS = (
    "A_timing_reset_free",
    "A_timing_continuous_input",
    "A_timing_continuous_output_ready",
)

INSTRUMENTATION_ALIASES = {
    "dut.stage1_valid": "obs_stage1_valid",
    "dut.stage2_valid": "obs_stage2_valid",
    "dut.advance": "obs_advance",
    "dut.fifo_in_valid": "obs_fifo_in_valid",
    "dut.fifo_in_ready": "obs_fifo_in_ready",
    "dut.product0_q": "obs_product0_q",
    "dut.product1_q": "obs_product1_q",
    "dut.product2_q": "obs_product2_q",
    "dut.product3_q": "obs_product3_q",
    "dut.lane_product0": "obs_lane_product0",
    "dut.lane_product1": "obs_lane_product1",
    "dut.lane_product2": "obs_lane_product2",
    "dut.lane_product3": "obs_lane_product3",
    "dut.sum_comb": "obs_sum_comb",
    "dut.sum_q": "obs_sum_q",
    "dut.u_output_fifo.count": "obs_fifo_count",
    "dut.u_output_fifo.read_ptr": "obs_fifo_read_ptr",
    "dut.u_output_fifo.write_ptr": "obs_fifo_write_ptr",
    "dut.u_output_fifo.push": "obs_fifo_push",
    "dut.u_output_fifo.pop": "obs_fifo_pop",
    "dut.u_output_fifo.in_data": "obs_fifo_in_data",
    "dut.u_output_fifo.out_valid": "obs_fifo_out_valid",
    "dut.u_output_fifo.out_data": "obs_fifo_out_data",
}

AUX_HISTORY_STATE = (
    "ghost_count",
    "f_past_valid",
    "f_active_seen",
    "f_stream_run",
    "f_global_stall_run",
    "f_out_stall_run",
    "f_post_reset_age",
    "f_post_reset_input",
    "f_saw_max",
    "f_single_stage",
    "f_later_reset_stage",
)


def expected_alias_widths(depth: int) -> dict[str, int]:
    count_width = max(1, depth.bit_length())
    ptr_width = max(1, (depth - 1).bit_length())
    widths = {
        "dut.stage1_valid": 1,
        "dut.stage2_valid": 1,
        "dut.advance": 1,
        "dut.fifo_in_valid": 1,
        "dut.fifo_in_ready": 1,
        "dut.product0_q": 16,
        "dut.product1_q": 16,
        "dut.product2_q": 16,
        "dut.product3_q": 16,
        "dut.lane_product0": 16,
        "dut.lane_product1": 16,
        "dut.lane_product2": 16,
        "dut.lane_product3": 16,
        "dut.sum_comb": 18,
        "dut.sum_q": 18,
        "dut.u_output_fifo.count": count_width,
        "dut.u_output_fifo.read_ptr": ptr_width,
        "dut.u_output_fifo.write_ptr": ptr_width,
        "dut.u_output_fifo.push": 1,
        "dut.u_output_fifo.pop": 1,
        "dut.u_output_fifo.in_data": 18,
        "dut.u_output_fifo.out_valid": 1,
        "dut.u_output_fifo.out_data": 18,
    }
    assert set(widths) == set(INSTRUMENTATION_ALIASES)
    return widths


REQUIRED_COVERS = {
    "TC01_initial_reset_release": "Release from the initial synchronous reset after the first reset edge, with empty control state and no prior active cycle.",
    "TC02_single_transaction_complete": "Exactly one accepted input from an idle single-transaction tracker is followed by an output acceptance, with no second input acceptance in that interval.",
    "TC03_continuous_input_output": "At least three consecutive sampled edges with both input and output acceptance.",
    "TC04_bubble_propagates_to_stage2": "While current rst_n=1, after an advancing active edge with stage1_valid=0, stage2_valid=0 while a new valid is accepted into stage1.",
    "TC05_both_pipeline_stages_occupied": "Both stage1_valid and stage2_valid are high while active.",
    "TC06_fifo_full": "Output FIFO occupancy equals FIFO_DEPTH while active.",
    "TC07_max_total_outstanding": "Ghost outstanding count equals FIFO_DEPTH+2 while active.",
    "TC08_genuine_global_pipeline_stall": "Active full FIFO, valid stage2, no out_ready and global advance disabled.",
    "TC09_three_consecutive_global_stalls": "Global advance is disabled for at least three consecutive active sampled cycles.",
    "TC10_full_fifo_simultaneous_push_pop": "Full FIFO with actual push and pop asserted in the same cycle.",
    "TC11_full_fifo_empty_stage2_advance": "While active: full FIFO, stage2_valid=0, downstream out_ready=0, FIFO unable to accept, and global advance/in_ready asserted.",
    "TC12_immediate_recovery_after_stall": "After an active stalled sample, the next active sample has advance and in_ready high.",
    "TC13_drain_after_maximum_occupancy": "In one reset epoch, reach capacity then later reach ghost_count=0 while active.",
    "TC14_reset_during_active_computation": "Reset sampled with both pipeline valid bits still high.",
    "TC15_reset_during_full_occupancy": "Reset sampled while FIFO occupancy is FIFO_DEPTH.",
    "TC16_reset_while_output_stalled": "Previous sample had valid output and out_ready low; current sample is reset.",
    "TC17_post_reset_transaction_completion": "An output fires after at least one input was accepted since the last sampled reset.",
    "TC18_later_reset_outstanding_recovery_completion": "After a later sampled reset with outstanding transactions, accept a new post-reset transaction and reach a successful output completion without an intervening reset.",
}

VACUITY_COVERS = {
    "TV01_accepted_input": "The assumptions permit an accepted input handshake.",
    "TV02_accepted_output": "The assumptions permit an accepted output handshake.",
    "TV03_input_bubble_with_active_state": "Input bubbles are permitted while pipeline valid state is present.",
    "TV04_output_backpressure": "Downstream out_ready may be low while out_valid is high.",
    "TV05_active_input_backpressure": "Active-cycle input backpressure is reachable: in_valid and !in_ready with !advance.",
    "TV06_later_arbitrary_reset": "A later reset is reachable after at least one active cycle.",
    "TV07_simultaneous_input_output_fire": "Input and output acceptance can occur on the same edge.",
    "TV08_output_stall_threeplus": "out_valid with out_ready low for at least three consecutive active cycles is reachable.",
}

TIMING_COVERS = {
    "TT01_first_valid_latency_witness": "The conditional timing scenario reaches the first sampled output-valid/handshake at post-reset age 3.",
    "TT02_sustained_throughput_witness": "The conditional timing scenario sustains input and output acceptance after the pipeline fills.",
}

GENERAL_COVER_LABELS = tuple(REQUIRED_COVERS) + tuple(VACUITY_COVERS)
TIMING_COVER_LABELS = tuple(TIMING_COVERS)
ALL_COVER_LABELS = GENERAL_COVER_LABELS + TIMING_COVER_LABELS


def _labels(group: dict[str, dict[str, Any]]) -> tuple[str, ...]:
    return tuple(label for item in group.values() for label in item["assertions"])


GENERAL_ASSERTION_LABELS = tuple(
    label
    for prop_id, item in REQUIRED_PROPERTIES.items()
    if prop_id != "T10"
    for label in item["assertions"]
) + _labels(STRENGTHENING_PROPERTIES)
TIMING_ASSERTION_LABELS = (
    tuple(
        label
        for item in REQUIRED_PROPERTIES.values()
        for label in item["assertions"]
    )
    + _labels(STRENGTHENING_PROPERTIES)
)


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


def validate_formal_summary(summary: Any) -> list[str]:
    """Return validation errors; an empty list is required for PASS."""
    errors: list[str] = []
    if not isinstance(summary, dict):
        return ["formal summary root is not an object"]

    if summary.get("schema") != 1 or isinstance(summary.get("schema"), bool):
        errors.append("formal summary schema must be integer 1")
    if summary.get("phase") != "3A.2":
        errors.append("formal summary phase must be '3A.2'")
    if summary.get("status") != "PASS":
        errors.append(f"formal summary status is {summary.get('status')!r}, expected 'PASS'")

    baseline = summary.get("baseline")
    if not isinstance(baseline, dict):
        errors.append("baseline metadata is missing or malformed")
    else:
        if baseline.get("commit") != BASELINE_COMMIT:
            errors.append("baseline commit does not match the approved Phase 3A.1 main baseline")
        if baseline.get("tag") != BASELINE_TAG:
            errors.append("baseline tag does not match the approved Phase 2 freeze")
        if baseline.get("tag_object_sha") != BASELINE_TAG_OBJECT:
            errors.append("baseline tag object field does not match the annotated tag object")
        if baseline.get("rtl_sha256") != PHASE1_BASELINE_RTL_SHA256:
            errors.append("RTL hash map does not match the frozen Phase 1/2 RTL")
        if baseline.get("dut_source_sha256") != PHASE1_BASELINE_RTL_SHA256["rtl/dot_product_top.sv"]:
            errors.append("DUT dot_product_top source hash does not match the baseline")
        for field in ("formal_harness_sha256", "formal_sby_sha256"):
            if not _sha256_text(baseline.get(field)):
                errors.append(f"baseline metadata field {field} is missing/invalid")
        tags = baseline.get("immutable_tags")
        if not isinstance(tags, dict):
            errors.append("immutable tag evidence is missing")
        else:
            for tag_name, expected_object, expected_target in (
                (PHASE1_TAG, PHASE1_TAG_OBJECT, PHASE1_TARGET),
                (BASELINE_TAG, BASELINE_TAG_OBJECT, PHASE2_TARGET),
            ):
                detail = tags.get(tag_name)
                if not isinstance(detail, dict):
                    errors.append(f"immutable tag {tag_name} evidence is missing")
                    continue
                if detail.get("object_sha") != expected_object:
                    errors.append(f"immutable tag {tag_name} object changed")
                if detail.get("target_commit") != expected_target:
                    errors.append(f"immutable tag {tag_name} target changed")
                if detail.get("object_type") != "tag":
                    errors.append(f"immutable tag {tag_name} is not annotated")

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
        for field in (
            "all_aliases_connected",
            "alias_widths_match",
            "alias_drivers_present",
            "history_guard_initialized_zero",
            "auxiliary_history_initialized_zero",
            "formal_only_state_does_not_drive_dut",
        ):
            if instrumentation.get(field) is not True:
                errors.append(f"instrumentation check {field} is not verified true")
        depths = instrumentation.get("depths")
        if not isinstance(depths, dict) or set(depths) != {str(depth) for depth in DEPTHS}:
            errors.append("instrumentation depth evidence is missing or malformed")
        else:
            for depth, detail in depths.items():
                if not isinstance(detail, dict):
                    errors.append(f"instrumentation depth {depth} detail is malformed")
                    continue
                for field in (
                    "all_aliases_connected",
                    "alias_widths_match",
                    "alias_drivers_present",
                    "history_guard_initialized_zero",
                    "auxiliary_history_initialized_zero",
                ):
                    if detail.get(field) is not True:
                        errors.append(f"instrumentation depth {depth} {field} is not verified")
                if len(detail.get("alias_connections", {})) != len(INSTRUMENTATION_ALIASES):
                    errors.append(f"instrumentation depth {depth} alias count mismatch")

    if summary.get("configurations") != CONFIGURATIONS:
        errors.append("configurations do not match the required FIFO_DEPTH 1/3/4 sweep")
    if summary.get("property_ids") != list(ALL_PROPERTY_IDS):
        errors.append("property_ids list does not match T01-T10")
    if summary.get("strengthening_ids") != list(STRENGTHENING_IDS):
        errors.append("strengthening_ids list does not match TS01-TS12")
    if summary.get("cover_ids") != list(REQUIRED_COVERS):
        errors.append("cover_ids list does not match the 17 required covers")
    if summary.get("vacuity_cover_ids") != list(VACUITY_COVERS):
        errors.append("vacuity_cover_ids list does not match audit covers")
    if summary.get("timing_cover_ids") != list(TIMING_COVERS):
        errors.append("timing_cover_ids list does not match conditional covers")
    if summary.get("assumptions") != list(ASSUMPTIONS):
        errors.append("general assumption list does not match the documented environment")
    if summary.get("timing_assumptions") != list(TIMING_ASSUMPTIONS):
        errors.append("timing assumption list does not match the conditional scenario")

    tasks = summary.get("tasks")
    if not isinstance(tasks, dict):
        errors.append("tasks is missing or malformed")
        return errors
    if set(tasks) != set(TASK_NAMES):
        missing = sorted(set(TASK_NAMES) - set(tasks))
        extra = sorted(set(tasks) - set(TASK_NAMES))
        errors.append(f"task matrix differs from the expected 15 tasks; missing={missing} extra={extra}")

    for task_name, spec in TASK_SPECS.items():
        task = tasks.get(task_name)
        if not isinstance(task, dict):
            errors.append(f"missing required task {task_name}")
            continue
        for field in ("task", "kind", "mode", "depth", "data_width", "timing_mode"):
            if task.get(field) != spec[field]:
                errors.append(f"{task_name}: {field} identity mismatch")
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
        for field in ("log_file", "xml_file", "runner_log_file"):
            if not _nonempty_str(task.get(field)):
                errors.append(f"{task_name}: {field} is missing")
        for field in ("sby_log_sha256", "sby_xml_sha256", "runner_log_sha256"):
            if not _sha256_text(task.get(field)):
                errors.append(f"{task_name}: {field} is missing/invalid")
        if task.get("errors") != []:
            errors.append(f"{task_name}: task contains validation errors")
        if task.get("counterexample_paths") != []:
            errors.append(f"{task_name}: PASS task has counterexample paths")

        kind = spec["kind"]
        mode = spec["mode"]
        expected_assertions = (
            GENERAL_ASSERTION_LABELS if kind == "general" else TIMING_ASSERTION_LABELS
        )
        assertions = task.get("assertion_ids")
        if not isinstance(assertions, list) or set(assertions) != set(expected_assertions):
            errors.append(f"{task_name}: assertion inventory differs from expected labels")

        expected_prop_ids = GENERAL_PROPERTY_IDS if kind == "general" else ALL_PROPERTY_IDS
        expected_covers = (
            GENERAL_COVER_LABELS if kind == "general" else TIMING_COVER_LABELS
        )

        if mode in ("bmc", "prove"):
            if task.get("properties") != {key: "PASS" for key in expected_prop_ids}:
                errors.append(f"{task_name}: required property results are incomplete or not PASS")
            if task.get("strengthening") != {key: "PASS" for key in STRENGTHENING_IDS}:
                errors.append(f"{task_name}: TS01-TS12 strengthening results are incomplete or not PASS")
        else:
            if task.get("properties") != {} or task.get("strengthening") != {}:
                errors.append(f"{task_name}: cover task should not carry safety property results")

        scope = task.get("proof_scope")
        if mode == "bmc":
            if scope != "bounded_bmc":
                errors.append(f"{task_name}: BMC proof_scope must be bounded_bmc")
            if not _is_int(task.get("bound")) or task.get("bound") != BMC_BOUND:
                errors.append(f"{task_name}: BMC bound does not match configured {BMC_BOUND}")
            if not _is_int(task.get("checked_through_step")) or task["checked_through_step"] != BMC_BOUND - 1:
                errors.append(f"{task_name}: checked_through_step does not match the stated bound")
            evidence = task.get("engine_evidence")
            bmc_evidence = evidence.get("bmc") if isinstance(evidence, dict) else None
            _check_engine_evidence(f"{task_name}: BMC", bmc_evidence, "/engine_0/logfile.txt", errors)
            steps = bmc_evidence.get("assertion_steps") if isinstance(bmc_evidence, dict) else None
            if steps != list(range(BMC_BOUND)):
                errors.append(f"{task_name}: BMC assertion steps do not cover 0..{BMC_BOUND - 1}")
        elif mode == "prove":
            if scope != "unbounded_induction":
                errors.append(f"{task_name}: prove proof_scope must be unbounded_induction")
            if task.get("induction_succeeded") is not True:
                errors.append(f"{task_name}: induction_succeeded is not true")
            induction_depth = task.get("induction_depth")
            if not _is_int(induction_depth) or not (1 <= induction_depth <= PROVE_DEPTH):
                errors.append(f"{task_name}: induction_depth is outside 1..{PROVE_DEPTH}")
            if task.get("basecase_depth") != PROVE_DEPTH:
                errors.append(f"{task_name}: basecase_depth mismatch")
            if task.get("basecase_checked_through_step") != PROVE_DEPTH - 1:
                errors.append(f"{task_name}: basecase checked-through mismatch")
            evidence = task.get("engine_evidence")
            base = evidence.get("basecase") if isinstance(evidence, dict) else None
            induction = evidence.get("induction") if isinstance(evidence, dict) else None
            _check_engine_evidence(
                f"{task_name}: basecase", base, "/engine_0/logfile_basecase.txt", errors
            )
            _check_engine_evidence(
                f"{task_name}: induction", induction, "/engine_0/logfile_induction.txt", errors
            )
            bsteps = base.get("assertion_steps") if isinstance(base, dict) else None
            if bsteps != list(range(PROVE_DEPTH)):
                errors.append(f"{task_name}: basecase assertion steps do not cover 0..{PROVE_DEPTH - 1}")
            if isinstance(induction, dict):
                if induction.get("temporal_induction_successful") is not True:
                    errors.append(f"{task_name}: temporal induction success marker missing")
                if induction.get("success_step") != induction_depth:
                    errors.append(f"{task_name}: induction success_step disagrees with induction_depth")
                tried = induction.get("tried_steps")
                if (
                    not isinstance(tried, list)
                    or not tried
                    or any(not _is_int(step) or not (1 <= step <= PROVE_DEPTH) for step in tried)
                ):
                    errors.append(f"{task_name}: induction tried_steps missing/outside configured range")
                elif tried[-1] != induction_depth:
                    errors.append(f"{task_name}: induction depth disagrees with final successful try")
        elif mode == "cover":
            if scope != "reachability":
                errors.append(f"{task_name}: cover proof_scope must be reachability")
            covers = task.get("covers")
            if not isinstance(covers, dict):
                errors.append(f"{task_name}: cover details missing/malformed")
            else:
                expected_steps: dict[str, int] = {}
                for label in expected_covers:
                    detail = covers.get(label)
                    if not isinstance(detail, dict):
                        errors.append(f"{task_name}: missing cover {label}")
                        continue
                    if detail.get("reached") is not True:
                        errors.append(f"{task_name}: cover {label} was not reached")
                    if not _is_int(detail.get("step")) or not (0 <= detail["step"] < COVER_DEPTH):
                        errors.append(f"{task_name}: cover {label} has no valid step")
                    if not _nonempty_str(detail.get("witness")):
                        errors.append(f"{task_name}: cover {label} has no witness path")
                    if not _is_int(detail.get("witness_size_bytes")) or detail["witness_size_bytes"] <= 0:
                        errors.append(f"{task_name}: cover {label} witness missing/empty")
                    if not _sha256_text(detail.get("witness_sha256")):
                        errors.append(f"{task_name}: cover {label} witness SHA-256 missing/invalid")
                    sby_trace = detail.get("sby_trace")
                    if not _nonempty_str(sby_trace) or not sby_trace.endswith(".vcd"):
                        errors.append(f"{task_name}: cover {label} has no Sby trace mapping")
                    elif (
                        _nonempty_str(detail.get("witness"))
                        and detail["witness"].rsplit("/", 1)[-1] != sby_trace.rsplit("/", 1)[-1]
                    ):
                        errors.append(f"{task_name}: cover {label} copied witness name disagrees with Sby trace")
                    if _is_int(detail.get("step")):
                        expected_steps[label] = detail["step"]
            if not isinstance(task.get("witness_paths"), list) or not task["witness_paths"]:
                errors.append(f"{task_name}: witness_paths is empty")
            if not isinstance(task.get("cover_ids"), list) or set(task["cover_ids"]) != set(expected_covers):
                errors.append(f"{task_name}: cover ID inventory mismatch")
            evidence = task.get("engine_evidence")
            cover_evidence = evidence.get("cover") if isinstance(evidence, dict) else None
            _check_engine_evidence(
                f"{task_name}: cover", cover_evidence, "/engine_0/logfile.txt", errors
            )
            if isinstance(cover_evidence, dict):
                if cover_evidence.get("reached") != expected_steps:
                    errors.append(f"{task_name}: cover engine reached map disagrees with PASS summary steps")

    vacuity = summary.get("vacuity_audit")
    if not isinstance(vacuity, dict) or vacuity.get("status") != "PASS":
        errors.append("vacuity/overconstraint audit is missing or not PASS")
    else:
        if vacuity.get("cover_ids") != list(VACUITY_COVERS):
            errors.append("vacuity audit cover IDs do not match")
        if vacuity.get("assumptions") != list(ASSUMPTIONS):
            errors.append("vacuity audit assumptions are incomplete")
        if vacuity.get("timing_cover_ids") != list(TIMING_COVERS):
            errors.append("timing cover IDs do not match")
        if vacuity.get("timing_assumptions") != list(TIMING_ASSUMPTIONS):
            errors.append("timing assumptions do not match")
        for field in ("all_vacuity_covers_reached_at_all_depths", "all_timing_covers_reached_at_all_depths"):
            if vacuity.get(field) is not True:
                errors.append(f"vacuity audit {field} is not true")

    if summary.get("full_phase3a2_formal_pass") is not True:
        errors.append("full_phase3a2_formal_pass is not true")
    if summary.get("verdict") != "PASS":
        errors.append("verdict is not PASS")
    return errors
