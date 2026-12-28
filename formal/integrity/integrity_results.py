"""Phase 3A.3 integrity task catalog, strict evidence parsers, and summary checks."""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
BASELINE_COMMIT = "6a83821bb287429dec7d2eae924eebcbc4abefb1"
BASELINE_TAG = "v0.2.0-functional-dv"
BASELINE_TAG_OBJECT = "4a4ce95c29c7189c10a89664d78be3bc877f98fd"
PHASE1_TAG = "v0.1.0-rtl-baseline"
PHASE1_TAG_OBJECT = "86de572482104ba4edc400ace473f568332ae4a3"
PHASE1_TARGET = "6f0c747687567446040885524c32b017dd200eb4"
PHASE2_TARGET = "ec04fafbc98006e872ac620d6e71b259bbe251b6"

PHASE1_BASELINE_RTL_SHA256 = {
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
}

DEPTHS = (1, 3, 4)
BMC_BOUND = 32
PROVE_DEPTH = 20
COMB_PROOF_DEPTH = 1
COVER_DEPTH = 50
ASSUMPTIONS = ("A_initial_reset", "A_source_holds_valid", "A_source_holds_data")
FAIRNESS_ASSUMPTIONS = ()
EXPECTED_CUTPOINTS = tuple(
    f"top_integrity_formal/dut.lane_product{i}" for i in range(4)
)

COMB_ASSERTION_IDS = (
    "C_T01_lane_product0_matches_ref",
    "C_T02_lane_product1_matches_ref",
    "C_T03_lane_product2_matches_ref",
    "C_T04_lane_product3_matches_ref",
    "C_T05_sum_comb_matches_reference_sum",
    "C_T06_reference_range",
    "C_T07_reference_extreme_constants",
    "C_T08_reference_dot_matches_lane_sum",
)
FIFO_ASSERTION_IDS = (
    "L01_tracked_head_data",
    "L01_tracked_head_valid",
    "L02_tracked_ahead_lt_count",
    "L03_reset_ends_tracking",
    "S_F01_count_bound",
    "S_F02_no_underflow",
    "S_F03_no_overflow",
    "S_F04_read_pointer_bound",
    "S_F05_write_pointer_bound",
    "S_F06_pointer_count_relation",
    "S_F07_partial_pointers_differ",
    "S_F08_empty_full_pointers_equal",
    "S_F10_tracked_memory_location",
    "S_F11_push_matches_external",
    "S_F12_pop_matches_external",
    "S_F13_ready_equation",
    "S_F14_valid_equation",
    "S_F15_push_only_increments",
    "S_F16_pop_only_decrements",
    "S_F17_simultaneous_holds",
    "S_F18_idle_holds",
    "S_F19_write_ptr_advances",
    "S_F20_write_ptr_holds",
    "S_F21_read_ptr_advances",
    "S_F22_read_ptr_holds",
    "S_F23_reset_clears_control",
)
TRANSPORT_ASSERTION_IDS = (
    "C_T05_sum_comb_matches_reference_sum",
    "E01_transport_output_payload",
    "E02_tracked_ahead_lt_ghost",
    "E03_reset_ends_tracking",
    "S_T01_ghost_conservation",
    "S_T02_ghost_capacity_bound",
    "S_T03_no_output_without_outstanding",
    "S_T04_ghost_next_in_range",
    "S_T05_tracked_fifo_recorded_value",
    "S_T06_tracked_stage2_recorded_value",
    "S_T07_tracked_stage1_recorded_lane0",
    "S_T07_tracked_stage1_recorded_lane1",
    "S_T07_tracked_stage1_recorded_lane2",
    "S_T07_tracked_stage1_recorded_lane3",
    "S_T07_tracked_stage1_valid",
    "S_T08_tracked_within_total_occupancy",
    "S_TF01_fifo_count_bound",
    "S_TF02_fifo_pointer_count_relation",
    "S_TF03_fifo_read_pointer_bound",
    "S_TF04_fifo_write_pointer_bound",
    "S_TF05_fifo_partial_pointers_differ",
    "S_TF06_fifo_empty_full_pointers_equal",
    "S_TF07_fifo_out_data_is_head",
)
FIFO_COVER_IDS = (
    "CV_F01_tracking_started",
    "CV_F02_tracked_delivery_at_head",
    "CV_F03_tracked_ahead_max",
)
TRANSPORT_COVER_IDS = (
    "CV_T01_tracked_delivery_zero_ahead",
    "CV_T02_tracked_at_max_ahead",
    "CV_T03_tracked_delivery_after_max_ahead",
    "CV_T04_tracked_accept_full_fifo_simultaneous_pop",
    "CV_T05_tracked_pushed_at_last_addr",
    "CV_T06_tracked_popped_after_wrap",
    "CV_T07_tracked_two_consecutive_global_stalls",
    "CV_T08_tracked_delivered_after_two_output_stalls",
    "CV_T09_tracked_delivery_65536",
    "CV_T10_tracked_delivery_minus65024",
    "CV_T11_tracking_cancelled_occupied_reset_then_delivery",
)


def _timeouts(kind: str, mode: str, depth: int | None) -> int:
    if kind == "comb":
        return 300
    if kind == "fifo":
        return {"bmc": 120, "prove": 120, "cover": 60}[mode]
    if mode == "bmc":
        return 360 if depth == 1 else 840
    if mode == "prove":
        return 180 if depth == 1 else 240
    return 90


def _build_specs() -> dict[str, dict[str, Any]]:
    specs: dict[str, dict[str, Any]] = {
        "comb": {
            "task": "comb",
            "kind": "comb",
            "mode": "prove",
            "depth": None,
            "data_width": None,
            "sby_file": "formal/integrity/comb_integrity.sby",
            "sby_task": None,
            "suite_name": "default",
            "suite_package": "comb_integrity",
            "module": "comb_integrity_formal",
            "assertion_ids": COMB_ASSERTION_IDS,
            "cover_ids": (),
            "configured_depth": COMB_PROOF_DEPTH,
            "timeout_seconds": 300,
        }
    }
    for depth in DEPTHS:
        for kind in ("fifo", "transport"):
            for mode in ("bmc", "prove", "cover"):
                name = f"{kind}_{mode}_d{depth}"
                sby_task = f"{mode}_d{depth}"
                specs[name] = {
                    "task": name,
                    "kind": kind,
                    "mode": mode,
                    "depth": depth,
                    "data_width": 18,
                    "sby_file": (
                        "formal/integrity/fifo_ordering.sby"
                        if kind == "fifo"
                        else "formal/integrity/top_transport.sby"
                    ),
                    "sby_task": sby_task,
                    "suite_name": sby_task,
                    "suite_package": "fifo_ordering" if kind == "fifo" else "top_transport",
                    "module": "fifo_ordering_formal" if kind == "fifo" else "top_integrity_formal",
                    "assertion_ids": FIFO_ASSERTION_IDS if kind == "fifo" else TRANSPORT_ASSERTION_IDS,
                    "cover_ids": FIFO_COVER_IDS if kind == "fifo" else TRANSPORT_COVER_IDS,
                    "configured_depth": {
                        "bmc": BMC_BOUND,
                        "prove": PROVE_DEPTH,
                        "cover": COVER_DEPTH,
                    }[mode],
                    "timeout_seconds": _timeouts(kind, mode, depth),
                }
    return specs


TASK_SPECS = _build_specs()
TASK_NAMES = tuple(TASK_SPECS)
JOB_TASKS = {
    "comb": ("comb",),
    "d1": tuple(name for name in TASK_NAMES if name.endswith("_d1")),
    "d3": tuple(name for name in TASK_NAMES if name.endswith("_d3")),
    "d4": tuple(name for name in TASK_NAMES if name.endswith("_d4")),
    "all": TASK_NAMES,
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _sha256_text(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _safe_vcd_path(value: Any) -> bool:
    if not _nonempty_str(value):
        return False
    normalized = value.replace("\\", "/")
    return (
        normalized.endswith(".vcd")
        and not normalized.startswith("/")
        and ".." not in normalized.split("/")
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_sby_status(text: str) -> tuple[dict[str, Any], list[str]]:
    """Parse Sby's '<status> <returncode> <total_time>' status file.

    The pinned Sby launcher writes total process time in the third field; it
    is nonzero on POSIX and zero on Windows. Only PASS with return code zero
    and a nonnegative integer elapsed field is valid.
    """
    errors: list[str] = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    detail: dict[str, Any] = {
        "tokens": [],
        "status": None,
        "returncode": None,
        "elapsed_seconds": None,
        "ok": False,
    }
    if len(lines) != 1:
        errors.append(f"sby status must contain exactly one nonempty line, found {len(lines)}")
    tokens = lines[0].split() if lines else []
    detail["tokens"] = tokens
    detail["status"] = tokens[0] if tokens else None
    if detail["status"] != "PASS":
        errors.append(f"sby status is {detail['status']!r}, expected 'PASS'")
    if len(tokens) != 3 or not all(token.isdigit() for token in tokens[1:]):
        errors.append(
            f"sby status must be '<status> <returncode> <elapsed seconds>': {tokens!r}"
        )
    else:
        detail["returncode"] = int(tokens[1])
        detail["elapsed_seconds"] = int(tokens[2])
        if detail["returncode"] != 0:
            errors.append(f"sby status return code is {detail['returncode']}, expected 0")
    detail["ok"] = not errors
    return detail, errors


def parse_logfile(text: str) -> tuple[dict[str, Any], list[str]]:
    """Validate the top-level Sby console log and its single DONE marker."""
    errors: list[str] = []
    done = [line.strip() for line in text.splitlines() if "DONE (" in line]
    if len(done) != 1:
        errors.append(f"sby log must contain exactly one DONE line, found {len(done)}")
    done_pass = len(done) == 1 and done[0].endswith("DONE (PASS, rc=0)")
    if not done_pass:
        errors.append("sby log does not end in DONE (PASS, rc=0)")
    for marker in ("DONE (FAIL", "DONE (TIMEOUT", "DONE (ERROR", "DONE (UNKNOWN", "Assert failed"):
        if marker in text:
            errors.append(f"sby log contains failure/timeout marker {marker!r}")
    return {"done_pass": done_pass, "done_line": done[0] if done else None}, errors


def parse_xml_inventory(
    xml_text: str,
    *,
    expected_mode: str,
    expected_assertions: Iterable[str],
    expected_covers: Iterable[str],
    expected_suite: str,
    expected_module: str,
    expected_package: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Strictly parse pinned Sby JUnit XML, including per-testcase status."""
    errors: list[str] = []
    expected_assertion_set = set(expected_assertions)
    expected_cover_set = set(expected_covers)
    detail: dict[str, Any] = {
        "assertion_ids": [],
        "cover_ids": [],
        "assertion_states": {},
        "cover_states": {},
        "cover_tracefiles": {},
        "status_counts": {"passed": 0, "skipped": 0, "failure": 0, "error": 0},
    }
    if expected_mode not in {"bmc", "prove", "cover"}:
        return detail, [f"unknown expected mode {expected_mode!r}"]
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError as error:
        return detail, [f"malformed sby XML: {error}"]
    if root.tag != "testsuites":
        errors.append(f"sby XML root is {root.tag!r}, expected 'testsuites'")
    suites = list(root.findall("testsuite"))
    if len(suites) != 1:
        return detail, errors + [
            f"sby XML must contain exactly one direct testsuite, found {len(suites)}"
        ]
    suite = suites[0]
    if suite.get("name") != expected_suite:
        errors.append(
            f"sby XML suite name is {suite.get('name')!r}, expected {expected_suite!r}"
        )
    if expected_package is not None and suite.get("package") != expected_package:
        errors.append(
            f"sby XML suite package is {suite.get('package')!r}, expected {expected_package!r}"
        )
    suite_properties = {
        item.get("name"): item.get("value")
        for item in suite.findall("properties/property")
    }
    if suite_properties.get("expect") != "PASS":
        errors.append("sby XML suite property expect is not 'PASS'")
    if suite_properties.get("status") != "PASS":
        errors.append("sby XML suite property status is not 'PASS'")
    if not suite_properties.get("os"):
        errors.append("sby XML suite is missing its os property")

    counts: dict[str, int | None] = {}
    for name in ("tests", "skipped", "errors", "failures"):
        value = suite.get(name)
        if value is None or not value.isdigit():
            errors.append(
                f"sby XML testsuite attribute {name}={value!r} is not a nonnegative integer"
            )
            counts[name] = None
        else:
            counts[name] = int(value)

    status_counts = detail["status_counts"]
    seen: dict[str, str] = {}
    assertion_ids: set[str] = set()
    cover_ids: set[str] = set()
    assertion_states: dict[str, str] = {}
    cover_states: dict[str, str] = {}
    cover_tracefiles: dict[str, str] = {}
    typed_count = 0
    build_count = 0
    for testcase in suite.findall("testcase"):
        kind = testcase.get("type")
        identifier = testcase.get("id")
        children = list(testcase)
        child_tags = [child.tag for child in children]
        if kind is None and identifier is None:
            if (
                testcase.get("name") != "build execution"
                or testcase.get("classname") != expected_suite
                or child_tags
            ):
                errors.append("unexpected untyped sby XML testcase record")
            else:
                build_count += 1
            continue
        typed_count += 1
        if kind not in {"ASSERT", "COVER"} or not identifier:
            errors.append(f"malformed property testcase type={kind!r} id={identifier!r}")
            continue
        normalized = identifier.rsplit(".", 1)[-1]
        if not normalized:
            errors.append("malformed property testcase has an empty normalized id")
            continue
        if normalized in seen:
            errors.append(
                f"duplicate sby XML property record {normalized!r} "
                f"(types/ids {seen[normalized]!r} and {kind!r})"
            )
            continue
        seen[normalized] = kind
        if not testcase.get("name", "").startswith(
            f"Property {kind} in {expected_module} at "
        ):
            errors.append(f"sby XML property {normalized} name/type/module is inconsistent")
        if testcase.get("classname") != expected_suite:
            errors.append(
                f"sby XML property {normalized} classname is {testcase.get('classname')!r}"
            )
        unknown_children = [
            tag for tag in child_tags if tag not in {"skipped", "failure", "error"}
        ]
        if unknown_children:
            errors.append(
                f"sby XML property {normalized} has unknown status children {unknown_children}"
            )
            continue
        if len(children) > 1:
            errors.append(
                f"sby XML property {normalized} has contradictory status children {child_tags}"
            )
            continue
        if not children:
            state = "passed"
        elif child_tags[0] == "skipped":
            state = "skipped"
        else:
            state = child_tags[0]
        attr_status = testcase.get("status")
        if attr_status is not None:
            attr_state = {
                "passed": "passed",
                "skipped": "skipped",
                "failed": "failure",
                "failure": "failure",
                "error": "error",
            }.get(attr_status.lower())
            if attr_state is None or attr_state != state:
                errors.append(
                    f"sby XML property {normalized} status attribute {attr_status!r} "
                    f"contradicts child-derived state {state!r}"
                )
        status_counts[state] += 1
        tracefile = testcase.get("tracefile")
        if tracefile is not None:
            if kind != "COVER" or state != "passed":
                errors.append(
                    f"sby XML property {normalized} has tracefile but is not an executed passing COVER"
                )
            elif not _safe_vcd_path(tracefile):
                errors.append(
                    f"sby XML cover {normalized} has an invalid tracefile path {tracefile!r}"
                )
            else:
                cover_tracefiles[normalized] = tracefile.replace("\\", "/")
        if kind == "ASSERT":
            assertion_ids.add(normalized)
            assertion_states[normalized] = state
        else:
            cover_ids.add(normalized)
            cover_states[normalized] = state

    detail.update(
        {
            "assertion_ids": sorted(assertion_ids),
            "cover_ids": sorted(cover_ids),
            "assertion_states": assertion_states,
            "cover_states": cover_states,
            "cover_tracefiles": cover_tracefiles,
        }
    )
    total_expected = len(expected_assertion_set) + len(expected_cover_set)
    if build_count != 1:
        errors.append(
            f"sby XML must contain exactly one build execution record, found {build_count}"
        )
    if counts["tests"] != total_expected:
        errors.append(
            f"sby XML reports tests={counts['tests']!r}, expected {total_expected} formal objects"
        )
    if typed_count != total_expected:
        errors.append(
            f"sby XML contains {typed_count} typed property records, expected {total_expected}"
        )
    skipped_expected = (
        len(expected_cover_set) if expected_mode in {"bmc", "prove"} else len(expected_assertion_set)
    )
    if counts["skipped"] != skipped_expected:
        errors.append(f"sby XML reports skipped={counts['skipped']!r}, expected {skipped_expected}")
    if counts["skipped"] != status_counts["skipped"]:
        errors.append(
            f"sby XML declared skipped={counts['skipped']!r} disagrees with "
            f"skipped records={status_counts['skipped']}"
        )
    if counts["errors"] != status_counts["error"] or counts["errors"] != 0:
        errors.append(
            f"sby XML errors={counts['errors']!r} disagrees with error records="
            f"{status_counts['error']} or is nonzero"
        )
    if counts["failures"] != status_counts["failure"] or counts["failures"] != 0:
        errors.append(
            f"sby XML failures={counts['failures']!r} disagrees with failure records="
            f"{status_counts['failure']} or is nonzero"
        )
    if status_counts["skipped"] != skipped_expected:
        errors.append(
            f"sby XML contains {status_counts['skipped']} skipped records, expected {skipped_expected}"
        )
    if assertion_ids != expected_assertion_set:
        errors.append(
            f"sby XML assertion inventory differs from expected; missing="
            f"{sorted(expected_assertion_set - assertion_ids)} extra="
            f"{sorted(assertion_ids - expected_assertion_set)}"
        )
    if cover_ids != expected_cover_set:
        errors.append(
            f"sby XML cover inventory differs from expected; missing="
            f"{sorted(expected_cover_set - cover_ids)} extra="
            f"{sorted(cover_ids - expected_cover_set)}"
        )
    for label in expected_assertion_set:
        state = assertion_states.get(label)
        desired = "passed" if expected_mode in {"bmc", "prove"} else "skipped"
        if state is not None and state != desired:
            errors.append(
                f"assertion {label} is {state} in {expected_mode} mode, expected {desired}"
            )
    for label in expected_cover_set:
        state = cover_states.get(label)
        desired = "skipped" if expected_mode in {"bmc", "prove"} else "passed"
        if state is not None and state != desired:
            errors.append(f"cover {label} is {state} in {expected_mode} mode, expected {desired}")
        if expected_mode == "cover" and state == "passed" and label not in cover_tracefiles:
            errors.append(f"required cover {label} has no tracefile attribute")
    if expected_mode != "cover" and cover_tracefiles:
        errors.append("non-cover task carries cover tracefile mappings")
    return detail, errors


def parse_bmc_engine_log(text: str, bound: int) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    steps = sorted(
        {int(value) for value in re.findall(r"Checking assertions in step (\d+)\.\.", text)}
    )
    statuses = [value.lower() for value in re.findall(r"\bStatus:\s*(\w+)", text)]
    success = bool(statuses) and all(value == "passed" for value in statuses)
    if steps != list(range(bound)):
        errors.append(f"BMC assertion steps do not cover 0..{bound - 1}")
    if not statuses or any(value != "passed" for value in statuses):
        errors.append("BMC engine log does not report only passed status")
    for marker in ("Assert failed", "BMC failed", "ERROR", "TIMEOUT", "UNKNOWN"):
        if marker in text:
            errors.append(f"BMC engine log contains failure marker {marker!r}")
    detail = {
        "assertion_steps": steps,
        "status_lines": statuses,
        "success_marker_present": success,
    }
    return detail, errors


def parse_induction_engine_log(
    text: str, prove_depth: int
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    tried = [int(value) for value in re.findall(r"Trying induction in step (\d+)\.\.", text)]
    statuses = [value.lower() for value in re.findall(r"\bStatus:\s*(\w+)", text)]
    success = "Temporal induction successful." in text
    if not tried or any(not (1 <= step <= prove_depth) for step in tried):
        errors.append(f"induction tried steps missing/outside 1..{prove_depth}")
    elif len(tried) != len(set(tried)) or any(
        first <= second for first, second in zip(tried, tried[1:])
    ):
        errors.append("induction tried steps are not strictly descending and unique")
    if not success:
        errors.append("temporal induction success marker is missing")
    if not statuses or any(value != "passed" for value in statuses):
        errors.append("induction engine log does not report only passed status")
    for marker in ("Status: failed", "ERROR", "TIMEOUT", "UNKNOWN"):
        if marker in text:
            errors.append(f"induction engine log contains failure marker {marker!r}")
    detail = {
        "tried_steps": tried,
        "success_step": tried[-1] if success and tried else None,
        "temporal_induction_successful": success,
        "status_lines": statuses,
        "success_marker_present": success,
    }
    return detail, errors


def parse_cover_engine_log(
    text: str,
    module: str,
    expected_labels: Iterable[str],
    cover_depth: int,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    expected = set(expected_labels)
    reached: dict[str, int] = {}
    for match in re.finditer(
        r"Reached cover statement in step (\d+) at ([A-Za-z_][A-Za-z0-9_]*): "
        r"([A-Za-z_][A-Za-z0-9_.]*)\s*$",
        text,
        re.MULTILINE,
    ):
        step = int(match.group(1))
        seen_module, label = match.group(2), match.group(3).rsplit(".", 1)[-1]
        if seen_module != module:
            errors.append(f"cover engine log reports unexpected module {seen_module!r}")
        elif label not in expected:
            errors.append(f"cover engine log reports unexpected goal {label}")
        elif label in reached:
            errors.append(f"cover engine log reports goal {label} more than once")
        elif not (0 <= step < cover_depth):
            errors.append(f"cover engine log reports {label} outside 0..{cover_depth - 1}")
        else:
            reached[label] = step
    statuses = [value.lower() for value in re.findall(r"\bStatus:\s*(\w+)", text)]
    success = bool(statuses) and all(value == "passed" for value in statuses)
    missing = sorted(expected - set(reached))
    if missing:
        errors.append(f"cover engine log is missing reached goals: {missing}")
    if not success:
        errors.append("cover engine log does not report only passed status")
    for marker in ("Assert failed", "Status: failed", "ERROR", "TIMEOUT", "UNKNOWN"):
        if marker in text:
            errors.append(f"cover engine log contains failure marker {marker!r}")
    detail = {
        "reached": reached,
        "status_lines": statuses,
        "success_marker_present": success,
    }
    return detail, errors


def parse_cover_pass_summary(
    text: str, module: str, expected_labels: Iterable[str]
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    errors: list[str] = []
    expected = set(expected_labels)
    records: dict[str, dict[str, Any]] = {}
    current_trace: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        match = re.match(r"cover trace:\s+(.+?\.vcd)\s*$", line)
        if match:
            candidate = match.group(1).replace("\\", "/")
            if not _safe_vcd_path(candidate):
                errors.append(f"invalid cover PASS trace path {candidate!r}")
                current_trace = None
            else:
                current_trace = candidate
            continue
        marker = "reached cover statement "
        if marker not in line:
            continue
        statement = line.split(marker, 1)[1].split(" at ", 1)[0].strip()
        label = statement.rsplit(".", 1)[-1]
        step_match = re.search(r"\bstep\s+(\d+)\b", line)
        if step_match is None or label not in expected:
            errors.append(f"unexpected or unparseable cover record: {line}")
            continue
        if statement != f"{module}.{label}":
            errors.append(f"cover PASS record has unexpected module/name: {statement}")
            continue
        if current_trace is None:
            errors.append(f"cover {label} has no preceding witness trace")
            continue
        if label in records:
            errors.append(f"cover {label} appears in more than one trace record")
            continue
        records[label] = {"step": int(step_match.group(1)), "sby_trace": current_trace}
    for label in sorted(expected - set(records)):
        errors.append(f"cover PASS summary is missing required goal: {label}")
    return records, errors


def _validate_hashed_path(
    root: Path,
    record: dict[str, Any],
    path_field: str,
    sha_field: str,
    prefix: str,
    errors: list[str],
    *,
    verify_files: bool,
) -> None:
    value = record.get(path_field)
    digest = record.get(sha_field)
    if not _nonempty_str(value):
        errors.append(f"{prefix}: {path_field} is missing")
        return
    if not _sha256_text(digest):
        errors.append(f"{prefix}: {sha_field} is missing/invalid")
        return
    if verify_files:
        path = root / value
        if not path.is_file():
            errors.append(f"{prefix}: evidence file is missing: {value}")
        elif sha256_file(path) != digest:
            errors.append(f"{prefix}: evidence hash mismatch: {value}")


def _check_engine_record(
    record: Any, prefix: str, errors: list[str]
) -> dict[str, Any] | None:
    if not isinstance(record, dict):
        errors.append(f"{prefix}: engine evidence missing")
        return None
    if not _nonempty_str(record.get("log_file")):
        errors.append(f"{prefix}: log_file is missing")
    if not _sha256_text(record.get("log_sha256")):
        errors.append(f"{prefix}: log_sha256 is missing/invalid")
    statuses = record.get("status_lines")
    if not isinstance(statuses, list) or not statuses or any(x != "passed" for x in statuses):
        errors.append(f"{prefix}: status lines are missing or not all passed")
    if record.get("success_marker_present") is not True:
        errors.append(f"{prefix}: success_marker_present is not true")
    return record


def validate_instrumentation(report: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(report, dict) or report.get("status") != "PASS":
        return ["instrumentation audit is missing or not PASS"]
    if report.get("errors") != []:
        errors.append("instrumentation audit has errors")
    depths = report.get("depths")
    expected = {
        **{f"fifo_d{depth}": ("fifo", depth) for depth in DEPTHS},
        **{f"top_transport_d{depth}": ("top_transport", depth) for depth in DEPTHS},
    }
    if not isinstance(depths, dict) or set(depths) != set(expected):
        errors.append("instrumentation audit depth set is incomplete or malformed")
        return errors
    for key, (kind, depth) in expected.items():
        detail = depths.get(key)
        if not isinstance(detail, dict) or detail.get("status") != "PASS":
            errors.append(f"instrumentation {key}: status is not PASS")
            continue
        expected_alias_count = 5 if kind == "fifo" else 17
        expected_state_count = 4 if kind == "fifo" else 14
        expected_memory = "dut.memory" if kind == "fifo" else "dut.u_output_fifo.memory"
        for field in (
            "all_aliases_connected",
            "alias_widths_match",
            "alias_drivers_present",
            "auxiliary_history_initialized_zero",
            "formal_only_state_does_not_drive_dut",
            "memory_geometry_ok",
        ):
            if detail.get(field) is not True:
                errors.append(f"instrumentation {key}: {field} is not verified true")
        if detail.get("expected_alias_count") != expected_alias_count:
            errors.append(f"instrumentation {key}: alias count mismatch")
        if len(detail.get("auxiliary_history_init_evidence", {})) != expected_state_count:
            errors.append(f"instrumentation {key}: formal state count mismatch")
        if detail.get("formal_only_state_reached_dut_named_wires") != []:
            errors.append(f"instrumentation {key}: formal-only state reaches a DUT wire")
        if detail.get("errors") != []:
            errors.append(f"instrumentation {key}: detail contains errors")
        memories = detail.get("memories", [])
        if not any(
            isinstance(item, dict)
            and item.get("name") == expected_memory
            and item.get("width") == 18
            and item.get("size") == depth
            for item in memories
        ):
            errors.append(f"instrumentation {key}: memory geometry mismatch")
        if (detail.get("memory_read_cell_count") or 0) < 1:
            errors.append(f"instrumentation {key}: no memory read cell observed")
    return errors


def validate_task(
    task: Any,
    spec: dict[str, Any],
    *,
    root: Path = ROOT,
    verify_files: bool = True,
) -> list[str]:
    name = spec["task"]
    errors: list[str] = []
    if not isinstance(task, dict):
        return [f"{name}: task record is missing"]
    for field in ("task", "kind", "mode", "depth"):
        if task.get(field) != spec[field]:
            errors.append(f"{name}: {field} identity mismatch")
    if task.get("engine") != "smtbmc" or task.get("solver") != "z3":
        errors.append(f"{name}: unexpected engine/solver")
    if task.get("status") != "PASS" or task.get("sby_status") != "PASS":
        errors.append(f"{name}: task/sby status is not PASS")
    if task.get("sby_exit_code") != 0 or isinstance(task.get("sby_exit_code"), bool):
        errors.append(f"{name}: sby exit code is not zero")
    if not _is_number(task.get("runtime_seconds")) or task["runtime_seconds"] < 0:
        errors.append(f"{name}: runtime_seconds is missing/invalid")
    if task.get("configured_timeout_seconds") != spec["timeout_seconds"]:
        errors.append(f"{name}: configured_timeout_seconds mismatch")
    if task.get("errors") != [] or task.get("counterexample_paths") != []:
        errors.append(f"{name}: PASS task has errors/counterexamples")
    for path_field, sha_field in (
        ("log_file", "sby_log_sha256"),
        ("xml_file", "sby_xml_sha256"),
        ("runner_log_file", "runner_log_sha256"),
    ):
        _validate_hashed_path(root, task, path_field, sha_field, name, errors, verify_files=verify_files)
    if not isinstance(task.get("assertion_ids"), list) or set(task["assertion_ids"]) != set(
        spec["assertion_ids"]
    ):
        errors.append(f"{name}: assertion_id inventory mismatch")
    if not isinstance(task.get("cover_ids"), list) or set(task["cover_ids"]) != set(
        spec["cover_ids"]
    ):
        errors.append(f"{name}: cover_id inventory mismatch")
    mode = spec["mode"]
    kind = spec["kind"]
    if mode == "cover":
        if task.get("properties") != {}:
            errors.append(f"{name}: cover task must not carry assertion pass results")
        errors.extend(_validate_cover_task(task, spec, root, verify_files))
    else:
        if task.get("covers") != {}:
            errors.append(f"{name}: non-cover task must not carry cover details")
        expected_pass = {label: "PASS" for label in spec["assertion_ids"]}
        if task.get("properties") != expected_pass:
            errors.append(f"{name}: assertion result map is incomplete or not all PASS")
        errors.extend(_validate_assertion_task(task, spec, root, verify_files))
    if kind == "transport":
        errors.extend(_validate_cutpoint_task(task, name, root, verify_files))
    return errors


def _validate_assertion_task(
    task: dict[str, Any], spec: dict[str, Any], root: Path, verify_files: bool
) -> list[str]:
    errors: list[str] = []
    name = spec["task"]
    mode = spec["mode"]
    evidence = task.get("engine_evidence")
    if not isinstance(evidence, dict):
        return [f"{name}: engine_evidence is missing/malformed"]
    if mode == "bmc":
        if task.get("proof_scope") != "bounded_bmc":
            errors.append(f"{name}: proof_scope must be bounded_bmc")
        if task.get("bound") != BMC_BOUND or not _is_int(task.get("bound")):
            errors.append(f"{name}: BMC bound is not configured 32")
        if task.get("checked_through_step") != BMC_BOUND - 1:
            errors.append(f"{name}: checked_through_step mismatch")
        bmc = _check_engine_record(evidence.get("bmc"), f"{name}: BMC", errors)
        if bmc is not None:
            _validate_hashed_path(root, bmc, "log_file", "log_sha256", f"{name}: BMC", errors, verify_files=verify_files)
            steps = bmc.get("assertion_steps")
            if not isinstance(steps, list) or any(not _is_int(x) for x in steps):
                errors.append(f"{name}: BMC assertion_steps malformed")
            elif steps != list(range(BMC_BOUND)):
                errors.append(f"{name}: BMC assertion steps do not cover 0..31")
        return errors
    expected_scope = "combinational_exhaustive" if spec["kind"] == "comb" else "unbounded_induction"
    if task.get("proof_scope") != expected_scope:
        errors.append(f"{name}: proof_scope must be {expected_scope}")
    if task.get("induction_succeeded") is not True:
        errors.append(f"{name}: induction_succeeded is not true")
    depth = task.get("induction_depth")
    max_depth = COMB_PROOF_DEPTH if spec["kind"] == "comb" else PROVE_DEPTH
    if not _is_int(depth) or not (1 <= depth <= max_depth):
        errors.append(f"{name}: induction_depth is outside 1..{max_depth}")
    if task.get("basecase_depth") != max_depth:
        errors.append(f"{name}: basecase_depth mismatch")
    if task.get("basecase_checked_through_step") != max_depth - 1:
        errors.append(f"{name}: basecase checked-through mismatch")
    base = _check_engine_record(evidence.get("basecase"), f"{name}: basecase", errors)
    induction = _check_engine_record(
        evidence.get("induction"), f"{name}: induction", errors
    )
    if base is not None:
        _validate_hashed_path(root, base, "log_file", "log_sha256", f"{name}: basecase", errors, verify_files=verify_files)
        steps = base.get("assertion_steps")
        if not isinstance(steps, list) or any(not _is_int(x) for x in steps):
            errors.append(f"{name}: basecase assertion_steps malformed")
        elif steps != list(range(max_depth)):
            errors.append(f"{name}: basecase assertion steps do not cover 0..{max_depth - 1}")
    if induction is not None:
        _validate_hashed_path(root, induction, "log_file", "log_sha256", f"{name}: induction", errors, verify_files=verify_files)
        if induction.get("temporal_induction_successful") is not True:
            errors.append(f"{name}: temporal induction success marker missing")
        if induction.get("success_step") != depth:
            errors.append(f"{name}: induction success_step disagrees with induction_depth")
        tried = induction.get("tried_steps")
        if not isinstance(tried, list) or not tried or any(
            not _is_int(step) or not (1 <= step <= max_depth) for step in tried
        ):
            errors.append(f"{name}: induction tried_steps missing/outside configured range")
        elif tried[-1] != depth:
            errors.append(f"{name}: induction depth disagrees with final successful try")
    return errors


def _validate_cover_task(
    task: dict[str, Any], spec: dict[str, Any], root: Path, verify_files: bool
) -> list[str]:
    errors: list[str] = []
    name = spec["task"]
    if task.get("proof_scope") != "reachability":
        errors.append(f"{name}: proof_scope must be reachability")
    covers = task.get("covers")
    expected_labels = spec["cover_ids"]
    if not isinstance(covers, dict) or set(covers) != set(expected_labels):
        return errors + [f"{name}: cover detail inventory does not match expected goals"]
    witness_paths: list[str] = []
    expected_steps: dict[str, int] = {}
    for label in expected_labels:
        detail = covers.get(label)
        if not isinstance(detail, dict):
            errors.append(f"{name}: cover {label} detail malformed")
            continue
        if detail.get("reached") is not True:
            errors.append(f"{name}: cover {label} was not reached")
        step = detail.get("step")
        if not _is_int(step) or not (0 <= step < spec["configured_depth"]):
            errors.append(f"{name}: cover {label} has no valid step")
        else:
            expected_steps[label] = step
        sby_trace = detail.get("sby_trace")
        if not _safe_vcd_path(sby_trace):
            errors.append(f"{name}: cover {label} has no safe Sby VCD trace mapping")
        witness = detail.get("witness")
        if not isinstance(witness, str) or Path(witness).name != f"{label}.vcd":
            errors.append(f"{name}: cover {label} curated witness path is missing/incorrect")
        else:
            witness_paths.append(witness)
        if not _sha256_text(detail.get("witness_sha256")):
            errors.append(f"{name}: cover {label} witness_sha256 missing")
        elif detail.get("solver_trace_sha256") != detail["witness_sha256"]:
            errors.append(f"{name}: cover {label} curated/solver trace hashes differ")
        if not _is_int(detail.get("witness_size_bytes")) or detail["witness_size_bytes"] <= 0:
            errors.append(f"{name}: cover {label} witness size missing")
        if verify_files and isinstance(witness, str):
            path = root / witness
            if not path.is_file():
                errors.append(f"{name}: cover {label} witness file is missing")
            elif sha256_file(path) != detail.get("witness_sha256"):
                errors.append(f"{name}: cover {label} witness hash mismatch")
            elif path.stat().st_size != detail.get("witness_size_bytes"):
                errors.append(f"{name}: cover {label} witness size mismatch")
    if not isinstance(task.get("witness_paths"), list) or set(task["witness_paths"]) != set(witness_paths):
        errors.append(f"{name}: witness_paths does not match cover details")
    if not witness_paths:
        errors.append(f"{name}: witness_paths is empty")
    evidence = task.get("engine_evidence")
    cover_evidence = evidence.get("cover") if isinstance(evidence, dict) else None
    cover_evidence = _check_engine_record(cover_evidence, f"{name}: cover", errors)
    if cover_evidence is not None:
        _validate_hashed_path(root, cover_evidence, "log_file", "log_sha256", f"{name}: cover", errors, verify_files=verify_files)
        if cover_evidence.get("reached") != expected_steps:
            errors.append(f"{name}: cover engine reached map disagrees with recorded steps")
    xml_tracefiles = task.get("xml_cover_tracefiles")
    expected_xml = {
        label: detail.get("sby_trace")
        for label, detail in covers.items()
        if isinstance(detail, dict)
    }
    if xml_tracefiles != expected_xml:
        errors.append(f"{name}: XML cover tracefile inventory disagrees with cover details")
    return errors


def _validate_cutpoint_task(
    task: dict[str, Any], name: str, root: Path, verify_files: bool
) -> list[str]:
    errors: list[str] = []
    check = task.get("cutpoint_check")
    if not isinstance(check, dict):
        return [f"{name}: transport cutpoint/SMT2 check is missing"]
    for field in ("checked", "exact_expected", "smt2_bvmul_free"):
        if check.get(field) is not True:
            errors.append(f"{name}: cutpoint check {field} is not true")
    if check.get("cutpoints") != list(EXPECTED_CUTPOINTS):
        errors.append(f"{name}: cutpoint inventory is not exactly the four expected lane nets")
    if check.get("bvmul_occurrences") != 0:
        errors.append(f"{name}: transport SMT2 contains bvmul")
    if not _nonempty_str(check.get("cutpoints_file")):
        errors.append(f"{name}: curated cutpoints file missing from record")
    elif verify_files:
        path = root / check["cutpoints_file"]
        if not path.is_file() or path.read_text(encoding="utf-8").splitlines() != list(EXPECTED_CUTPOINTS):
            errors.append(f"{name}: curated cutpoints file is missing or differs from expected")
    if not _sha256_text(check.get("smt2_sha256")):
        errors.append(f"{name}: transport SMT2 hash missing/invalid")
    if not _is_int(check.get("smt2_size_bytes")) or check["smt2_size_bytes"] <= 0:
        errors.append(f"{name}: transport SMT2 size missing/invalid")
    return errors


def coverage_from_tasks(tasks: dict[str, Any]) -> dict[str, Any]:
    coverage: dict[str, Any] = {
        "fifo": {"depths": {}, "expected_goals": 0, "reached_goals": 0, "curated_vcds": 0, "curated_bytes": 0},
        "top_transport": {"depths": {}, "expected_goals": 0, "reached_goals": 0, "curated_vcds": 0, "curated_bytes": 0},
    }
    all_hashes: dict[str, list[str]] = {}
    for kind, bucket_name in (("fifo", "fifo"), ("transport", "top_transport")):
        bucket = coverage[bucket_name]
        for depth in DEPTHS:
            name = f"{kind}_cover_d{depth}"
            task = tasks.get(name, {})
            covers = task.get("covers", {}) if isinstance(task, dict) else {}
            expected = FIFO_COVER_IDS if kind == "fifo" else TRANSPORT_COVER_IDS
            reached = sum(
                1 for label in expected
                if isinstance(covers.get(label), dict) and covers[label].get("reached") is True
            )
            hashes = [
                covers[label].get("witness_sha256")
                for label in expected
                if isinstance(covers.get(label), dict)
                and _sha256_text(covers[label].get("witness_sha256"))
            ]
            for digest in hashes:
                all_hashes.setdefault(digest, []).append(name)
            bucket["depths"][str(depth)] = {
                "task": name,
                "expected_goals": len(expected),
                "reached_goals": reached,
                "curated_goal_witnesses": len(hashes),
                "unique_witness_hashes": len(set(hashes)),
                "curated_bytes": sum(
                    covers[label].get("witness_size_bytes", 0) for label in expected
                    if isinstance(covers.get(label), dict)
                    and _is_int(covers[label].get("witness_size_bytes"))
                ),
                "all_reached": task.get("status") == "PASS" and reached == len(expected),
            }
            bucket["expected_goals"] += len(expected)
            bucket["reached_goals"] += reached
            bucket["curated_vcds"] += len(hashes)
            bucket["curated_bytes"] += bucket["depths"][str(depth)]["curated_bytes"]
    coverage["total_expected_goals"] = coverage["fifo"]["expected_goals"] + coverage["top_transport"]["expected_goals"]
    coverage["total_reached_goals"] = coverage["fifo"]["reached_goals"] + coverage["top_transport"]["reached_goals"]
    coverage["total_curated_vcds"] = coverage["fifo"]["curated_vcds"] + coverage["top_transport"]["curated_vcds"]
    coverage["total_curated_bytes"] = coverage["fifo"]["curated_bytes"] + coverage["top_transport"]["curated_bytes"]
    coverage["unique_curated_sha256_count"] = len(all_hashes)
    coverage["curated_copy_policy"] = (
        "One VCD file per cover goal (42 files); solver trace reuse is not deduplicated in curated tree. "
        "witness_sha256 equals solver_trace_sha256 for every goal."
    )
    return coverage


def validate_summary(
    summary: Any, *, root: Path = ROOT, verify_files: bool = True
) -> list[str]:
    """Validate the complete Stage B structured result and its referenced files."""
    errors: list[str] = []
    if not isinstance(summary, dict):
        return ["integrity summary root is not an object"]
    if summary.get("schema") != 1 or isinstance(summary.get("schema"), bool):
        errors.append("integrity summary schema must be integer 1")
    if summary.get("phase") != "3A.3" or summary.get("stage") != "B":
        errors.append("integrity summary phase/stage must be 3A.3/B")
    if summary.get("status") != "PASS" or summary.get("verdict") != "PASS":
        errors.append("integrity summary status/verdict is not PASS")
    if summary.get("full_phase3a3_integrity_pass") is not True:
        errors.append("full_phase3a3_integrity_pass is not true")
    if summary.get("proof_route") != ["comb", "fifo_ordering", "top_transport"]:
        errors.append("proof_route does not identify the approved Strategy C obligations")
    if summary.get("strategy_m_gate") is not False:
        errors.append("Strategy M must not be a blocking gate")
    if summary.get("assumptions") != list(ASSUMPTIONS):
        errors.append("general assumption list differs from the approved Phase 3A.2 set")
    if summary.get("assumption_diff_from_phase3a2") != []:
        errors.append("general-mode assumption diff is not empty")
    if summary.get("fairness_assumptions") != list(FAIRNESS_ASSUMPTIONS):
        errors.append("unexpected fairness/liveness assumption recorded")

    baseline = summary.get("baseline")
    if not isinstance(baseline, dict):
        errors.append("baseline metadata is missing or malformed")
    else:
        if baseline.get("commit") != BASELINE_COMMIT:
            errors.append("baseline commit mismatch")
        if baseline.get("rtl_sha256") != PHASE1_BASELINE_RTL_SHA256:
            errors.append("frozen RTL hash map mismatch")
        if baseline.get("dut_source_sha256") != PHASE1_BASELINE_RTL_SHA256["rtl/dot_product_top.sv"]:
            errors.append("DUT source hash mismatch")
        if baseline.get("baseline_is_ancestor_of_head") is not True:
            errors.append("baseline is not recorded as an ancestor of HEAD")
        if not _is_int(baseline.get("rtl_file_count")) or baseline["rtl_file_count"] != 4:
            errors.append("RTL hash count is not four")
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
        for field, token in (
            ("yosys", "0.72+113"),
            ("sby", "v0.72"),
            ("z3", "4.15.5"),
        ):
            value = tools.get(field)
            if not _nonempty_str(value) or token not in value:
                errors.append(f"tool version field {field} is missing or not pinned ({token})")
        if tools.get("oss_cad_suite") != "2026-12-23":
            errors.append("OSS CAD Suite snapshot is not pinned to 2026-12-23")

    errors.extend(validate_instrumentation(summary.get("instrumentation")))
    tasks = summary.get("tasks")
    if not isinstance(tasks, dict):
        errors.append("tasks is missing or malformed")
        return errors
    if set(tasks) != set(TASK_NAMES):
        errors.append(
            "task matrix differs from the 19 expected tasks; missing="
            f"{sorted(set(TASK_NAMES) - set(tasks))} extra={sorted(set(tasks) - set(TASK_NAMES))}"
        )
    for name in TASK_NAMES:
        task = tasks.get(name)
        if task is None:
            errors.append(f"missing required task {name}")
            continue
        errors.extend(
            validate_task(task, TASK_SPECS[name], root=root, verify_files=verify_files)
        )
    coverage = coverage_from_tasks(tasks)
    if summary.get("coverage_summary") != coverage:
        errors.append("coverage summary disagrees with task cover evidence")
    if coverage["total_expected_goals"] != 42 or coverage["total_reached_goals"] != 42:
        errors.append("cover goal totals are not 42/42")
    if coverage["total_curated_vcds"] != 42:
        errors.append("curated per-goal cover VCD total is not 42")
    if coverage["fifo"]["curated_vcds"] != 9 or coverage["top_transport"]["curated_vcds"] != 33:
        errors.append("curated FIFO/top cover VCD split is not 9/33")
    if summary.get("total_runtime_seconds") != round(
        sum(task.get("runtime_seconds", 0) for task in tasks.values() if isinstance(task, dict)), 3
    ):
        errors.append("total_runtime_seconds does not equal the logged task sum")
    return errors


def validate_curated_manifest(curated_root: Path = ROOT / "reports" / "phase3a" / "integrity") -> list[str]:
    """Check SHA256SUMS.txt covers every curated file except itself."""
    errors: list[str] = []
    manifest = curated_root / "SHA256SUMS.txt"
    if not manifest.is_file():
        return [f"curated SHA256SUMS.txt is missing: {manifest}"]
    listed: dict[str, str] = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            errors.append(f"malformed SHA256SUMS line: {line!r}")
            continue
        if match.group(2) in listed:
            errors.append(f"duplicate SHA256SUMS entry: {match.group(2)}")
        listed[match.group(2)] = match.group(1)
    actual = {
        path.relative_to(curated_root).as_posix(): path
        for path in curated_root.rglob("*")
        if path.is_file() and path != manifest
    }
    if set(listed) != set(actual):
        errors.append(
            "SHA256SUMS coverage differs; missing="
            f"{sorted(set(actual) - set(listed))} extra={sorted(set(listed) - set(actual))}"
        )
    for relative, digest in listed.items():
        path = curated_root / relative
        if path.is_file() and sha256_file(path) != digest:
            errors.append(f"SHA256SUMS hash mismatch: {relative}")
    return errors
