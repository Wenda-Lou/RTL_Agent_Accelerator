#!/usr/bin/env python3
"""Run Phase 3A.2 top-level pipeline/streaming formal tasks with fail-closed evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tool_environment import find_tool, tool_environment

os.environ.update(tool_environment())

from formal.top import top_results as formal
from formal.top import top_instrumentation

GENERATED_ROOT = ROOT / "reports" / "generated" / "phase3a" / "top"
CURATED_ROOT = ROOT / "reports" / "phase3a" / "top"
WITNESS_ROOT = CURATED_ROOT / "witnesses"
SBY_FILE = "formal/top/top.sby"
TASK_TIMEOUT_SECONDS = 1950.0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout.strip()


def _command_text(executable: str, arguments: list[str]) -> str:
    if not executable:
        return "not found"
    completed = subprocess.run(
        [executable, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
        env=os.environ.copy(),
    )
    lines = [line.strip() for line in (completed.stdout + "\n" + completed.stderr).splitlines() if line.strip()]
    return lines[0][:300] if lines else "unknown"


def collect_tools() -> dict[str, str]:
    yosys = find_tool("yosys")
    sby = find_tool("sby")
    yosys_smtbmc = find_tool("yosys-smtbmc")
    z3 = find_tool("z3")
    for name, path in (
        ("yosys", yosys),
        ("sby", sby),
        ("yosys-smtbmc", yosys_smtbmc),
        ("z3", z3),
    ):
        if path is None:
            raise RuntimeError(f"required formal tool is not available: {name}")

    smtbmc_script = Path(yosys_smtbmc).with_name("yosys-smtbmc-script.py")
    if smtbmc_script.is_file():
        smtbmc_version = (
            "unversioned Python script bundled with SBY v0.72 / OSS CAD Suite "
            f"snapshot 2026-12-23 (sha256 {_sha256(smtbmc_script)})"
        )
    else:
        smtbmc_version = "bundled with SBY v0.72 / OSS CAD Suite snapshot 2026-12-23"

    return {
        "python": sys.version.split()[0],
        "yosys": _command_text(yosys, ["-V"]),
        "sby": _command_text(sby, ["--version"]),
        "yosys_smtbmc": smtbmc_version,
        "z3": _command_text(z3, ["--version"]),
        "oss_cad_suite": "2026-12-23",
        "platform": sys.platform,
        "project_root_name": ROOT.name,
    }


def collect_baseline() -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    actual_rtl = {relative: _sha256(ROOT / relative) for relative in formal.PHASE1_BASELINE_RTL_SHA256}
    for relative, expected in formal.PHASE1_BASELINE_RTL_SHA256.items():
        if actual_rtl[relative] != expected:
            errors.append(f"frozen RTL hash mismatch: {relative}")
    try:
        tracked_status = _git("status", "--porcelain", "--untracked-files=no")
        tracked_clean = not tracked_status
    except RuntimeError as error:
        errors.append(str(error))
        tracked_clean = False
    try:
        tag_target = _git("rev-parse", formal.BASELINE_TAG + "^{}")
        if tag_target != formal.PHASE2_TARGET:
            errors.append(f"Phase 2 tag target mismatch: {tag_target}")
        tag_object = _git("rev-parse", formal.BASELINE_TAG)
        if tag_object != formal.BASELINE_TAG_OBJECT:
            errors.append(f"Phase 2 tag object mismatch: {tag_object}")
        tag_type = _git("cat-file", "-t", formal.BASELINE_TAG)
        if tag_type != "tag":
            errors.append(f"Phase 2 baseline must be an annotated tag, got type {tag_type}")
        phase1_target = _git("rev-parse", formal.PHASE1_TAG + "^{}")
        phase1_object = _git("rev-parse", formal.PHASE1_TAG)
        phase1_type = _git("cat-file", "-t", formal.PHASE1_TAG)
        if phase1_target != formal.PHASE1_TARGET:
            errors.append(f"Phase 1 tag target mismatch: {phase1_target}")
        if phase1_object != formal.PHASE1_TAG_OBJECT:
            errors.append(f"Phase 1 tag object mismatch: {phase1_object}")
        if phase1_type != "tag":
            errors.append(f"Phase 1 baseline must be an annotated tag, got type {phase1_type}")
        current_head = _git("rev-parse", "HEAD")
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        try:
            _git("merge-base", "--is-ancestor", formal.BASELINE_COMMIT, current_head)
            baseline_is_ancestor = True
        except RuntimeError:
            baseline_is_ancestor = False
            errors.append("the authorized Phase 3A.1 commit is not an ancestor of HEAD")
    except RuntimeError as error:
        errors.append(str(error))
        current_head = "unavailable"
        branch = "unavailable"
        baseline_is_ancestor = False
        tag_target = "unavailable"
        tag_object = "unavailable"
        tag_type = "unavailable"
        phase1_target = "unavailable"
        phase1_object = "unavailable"
        phase1_type = "unavailable"
    baseline = {
        "commit": formal.BASELINE_COMMIT,
        "current_head": current_head,
        "branch": branch,
        "baseline_is_ancestor_of_head": baseline_is_ancestor,
        "tracked_worktree_clean": tracked_clean,
        "tag": formal.BASELINE_TAG,
        "tag_object_sha": formal.BASELINE_TAG_OBJECT,
        "tag_target_commit": formal.PHASE2_TARGET,
        "observed_tag_object_sha": tag_object,
        "observed_tag_target_commit": tag_target,
        "tag_object_type": tag_type,
        "rtl_sha256": actual_rtl,
        "dut_source": "rtl/dot_product_top.sv",
        "dut_source_sha256": actual_rtl["rtl/dot_product_top.sv"],
        "formal_harness_sha256": _sha256(ROOT / "formal" / "top" / "top_formal.sv"),
        "formal_sby_sha256": _sha256(ROOT / SBY_FILE),
        "immutable_tags": {
            formal.PHASE1_TAG: {
                "object_sha": phase1_object,
                "target_commit": phase1_target,
                "object_type": phase1_type,
            },
            formal.BASELINE_TAG: {
                "object_sha": tag_object,
                "target_commit": tag_target,
                "object_type": tag_type,
            },
        },
    }
    return baseline, errors


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _status_token(task_dir: Path) -> str | None:
    text = _read_text(task_dir / "status")
    if text is None:
        return None
    lines = text.strip().splitlines()
    return lines[0].split()[0] if lines else None


def _error_record(
    spec: dict[str, Any],
    runtime: float,
    exit_code: int | None,
    status: str,
    message: str,
    task_dir: Path,
) -> dict[str, Any]:
    return {
        "task": spec["task"],
        "kind": spec["kind"],
        "mode": spec["mode"],
        "depth": spec["depth"],
        "data_width": spec["data_width"],
        "timing_mode": spec["timing_mode"],
        "engine": "smtbmc",
        "solver": "z3",
        "status": status,
        "sby_status": status,
        "sby_exit_code": exit_code,
        "runtime_seconds": round(runtime, 3),
        "proof_scope": "error",
        "log_file": _relative(task_dir / "logfile.txt"),
        "xml_file": "",
        "sby_log_sha256": "",
        "sby_xml_sha256": "",
        "runner_log_file": "",
        "runner_log_sha256": "",
        "assertion_ids": [],
        "cover_ids": [],
        "properties": {},
        "strengthening": {},
        "engine_evidence": {},
        "counterexample_paths": [],
        "witness_paths": [],
        "errors": [message],
    }


def _copy_witness(
    source: Path,
    task_name: str,
    witness_root: Path,
    copied: dict[Path, dict[str, Any]],
) -> dict[str, Any] | None:
    if source in copied:
        return copied[source]
    if not source.is_file() or source.stat().st_size == 0:
        return None
    target = witness_root / task_name / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    detail = {
        "witness": _relative(target),
        "witness_size_bytes": target.stat().st_size,
        "witness_sha256": _sha256(target),
    }
    copied[source] = detail
    return detail


def _parse_cover_details(
    task_dir: Path,
    task_name: str,
    kind: str,
    witness_root: Path,
    copied: dict[Path, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    errors: list[str] = []
    covers: dict[str, dict[str, Any]] = {}
    summary = _read_text(task_dir / "PASS")
    if summary is None:
        return covers, errors, ["sby cover PASS summary is missing"]
    expected_labels = (
        formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
    )

    current_trace: str | None = None
    for raw_line in summary.splitlines():
        line = raw_line.strip()
        match = re.match(r"cover trace:\s+(.+?\.vcd)\s*$", line)
        if match:
            current_trace = match.group(1)
            continue
        marker = "reached cover statement "
        if marker not in line:
            continue
        statement = line.split(marker, 1)[1].split(" at ", 1)[0].strip()
        label = statement.rsplit(".", 1)[-1]
        step_match = re.search(r"\bstep\s+(\d+)\b", line)
        if step_match is None or label not in expected_labels:
            if step_match is not None:
                errors.append(f"unexpected or unparseable cover record: {line}")
            continue
        if current_trace is None:
            errors.append(f"cover {label} has no preceding witness trace")
            continue
        if label in covers:
            errors.append(f"cover {label} appears in more than one trace record")
            continue
        source = (task_dir / current_trace.replace("\\", "/")).resolve()
        if task_dir.resolve() not in source.parents:
            errors.append(f"cover {label} witness path escapes task workdir")
            continue
        copied_detail = _copy_witness(source, task_name, witness_root, copied)
        if copied_detail is None:
            errors.append(f"cover {label} witness is missing/empty: {current_trace}")
            continue
        covers[label] = {
            "reached": True,
            "step": int(step_match.group(1)),
            "sby_trace": current_trace.replace("\\", "/"),
            **copied_detail,
        }

    for label in expected_labels:
        if label not in covers:
            errors.append(f"required cover not reported as reached: {label}")
            covers[label] = {
                "reached": False,
                "step": None,
                "sby_trace": None,
                "witness": None,
                "witness_size_bytes": 0,
                "witness_sha256": "",
            }
    return covers, errors, []


def _parse_cover_engine_log(
    engine_log_path: Path,
    kind: str,
) -> tuple[dict[str, Any], list[str]]:
    """Parse actual cover reach statements and status from the engine log."""
    errors: list[str] = []
    expected_labels = set(
        formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
    )
    log_text = _read_text(engine_log_path)
    if log_text is None:
        return {}, ["cover engine logfile is missing"]
    reached: dict[str, int] = {}
    for line in log_text.splitlines():
        match = re.search(
            r"Reached cover statement in step (\d+) at top_formal: (\S+)\s*$",
            line,
        )
        if match is None:
            continue
        step = int(match.group(1))
        label = match.group(2).rsplit(".", 1)[-1]
        if label not in expected_labels:
            errors.append(f"cover engine log reports unexpected goal {label}")
        elif label in reached:
            errors.append(f"cover engine log reports goal {label} more than once")
        else:
            reached[label] = step
    status_lines = [
        match.group(1).lower()
        for match in re.finditer(r"\bStatus:\s*(\w+)", log_text)
    ]
    success_marker = "passed" in status_lines
    missing = sorted(expected_labels - set(reached))
    if missing:
        errors.append(f"cover engine log is missing reached goals: {missing}")
    if not status_lines or any(item != "passed" for item in status_lines):
        errors.append("cover engine log does not report only passed status")
    if not success_marker:
        errors.append("cover engine log is missing the explicit success marker")
    evidence = {
        "log_file": _relative(engine_log_path),
        "log_sha256": _sha256(engine_log_path),
        "reached": reached,
        "status_lines": status_lines,
        "success_marker_present": success_marker,
    }
    return evidence, errors


def _parse_xml_inventory(
    xml_path: Path,
    expected_mode: str,
    kind: str,
    expected_task: str | None = None,
) -> tuple[set[str], set[str], dict[str, str], list[str]]:
    """Parse the pinned Sby JUnit XML, including each testcase's actual status.

    Pinned SBY represents a skipped property with a ``<skipped/>`` child and
    an executed passing property with no status child. Executed COVER records
    also carry a ``tracefile`` attribute. The aggregate ``tests``/``skipped``
    counters and the per-property mode rules are both checked here.
    """
    errors: list[str] = []
    assertion_ids: set[str] = set()
    cover_ids: set[str] = set()
    cover_tracefiles: dict[str, str] = {}
    assertion_states: dict[str, str] = {}
    cover_states: dict[str, str] = {}
    expected_assertions = (
        formal.GENERAL_ASSERTION_LABELS if kind == "general" else formal.TIMING_ASSERTION_LABELS
    )
    expected_covers = (
        formal.GENERAL_COVER_LABELS if kind == "general" else formal.TIMING_COVER_LABELS
    )
    expected_assertion_set = set(expected_assertions)
    expected_cover_set = set(expected_covers)
    if expected_mode not in {"bmc", "prove", "cover"}:
        return assertion_ids, cover_ids, cover_tracefiles, [f"unknown expected mode {expected_mode!r}"]
    try:
        root = ElementTree.parse(xml_path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        return (
            assertion_ids,
            cover_ids,
            cover_tracefiles,
            [f"malformed sby XML: {type(error).__name__}: {error}"],
        )
    if root.tag != "testsuites":
        errors.append(f"sby XML root is {root.tag!r}, expected 'testsuites'")
    suites = list(root.findall("testsuite"))
    if len(suites) != 1:
        return assertion_ids, cover_ids, cover_tracefiles, errors + [
            f"sby XML must contain exactly one direct testsuite, found {len(suites)}"
        ]
    suite = suites[0]
    if expected_task is not None and suite.get("name") != expected_task:
        errors.append(
            f"sby XML suite name is {suite.get('name')!r}, expected {expected_task!r}"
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

    def _suite_count(name: str) -> int | None:
        value = suite.get(name)
        if value is None or not value.isdigit():
            errors.append(f"sby XML testsuite attribute {name}={value!r} is not a nonnegative integer")
            return None
        return int(value)

    declared_tests = _suite_count("tests")
    declared_skipped = _suite_count("skipped")
    declared_errors = _suite_count("errors")
    declared_failures = _suite_count("failures")

    typed_count = 0
    build_execution_count = 0
    status_counts = {"passed": 0, "skipped": 0, "failure": 0, "error": 0}
    seen_normalized: dict[str, str] = {}

    for testcase in suite.findall("testcase"):
        kind_name = testcase.get("type")
        identifier = testcase.get("id")
        children = list(testcase)
        child_tags = [child.tag for child in children]
        if kind_name is None and identifier is None:
            if (
                testcase.get("name") != "build execution"
                or testcase.get("classname") != expected_task
                or child_tags
            ):
                errors.append("unexpected untyped sby XML testcase record")
            else:
                build_execution_count += 1
            continue
        typed_count += 1
        if kind_name not in {"ASSERT", "COVER"} or not identifier:
            errors.append(
                f"malformed property testcase type={kind_name!r} id={identifier!r}"
            )
            continue
        normalized = identifier.rsplit(".", 1)[-1]
        if not normalized:
            errors.append("malformed property testcase has an empty normalized id")
            continue
        if normalized in seen_normalized:
            errors.append(
                f"duplicate sby XML property record {normalized!r} "
                f"(types/ids {seen_normalized[normalized]!r} and {kind_name!r})"
            )
            continue
        seen_normalized[normalized] = kind_name
        name = testcase.get("name", "")
        if not name.startswith(f"Property {kind_name} in top_formal at "):
            errors.append(
                f"sby XML property {normalized} name/type format is inconsistent"
            )
        if expected_task is not None and testcase.get("classname") != expected_task:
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
            if kind_name != "COVER" or state != "passed":
                errors.append(
                    f"sby XML property {normalized} has a tracefile but is not an executed passing COVER"
                )
            else:
                normalized_trace = tracefile.replace("\\", "/")
                if (
                    not normalized_trace
                    or normalized_trace.startswith("/")
                    or ".." in normalized_trace.split("/")
                    or not normalized_trace.endswith(".vcd")
                ):
                    errors.append(
                        f"sby XML cover {normalized} has an invalid tracefile path {tracefile!r}"
                    )
                else:
                    cover_tracefiles[normalized] = normalized_trace
        if kind_name == "ASSERT":
            assertion_ids.add(normalized)
            assertion_states[normalized] = state
        else:
            cover_ids.add(normalized)
            cover_states[normalized] = state

    if build_execution_count != 1:
        errors.append(
            f"sby XML must contain exactly one build execution record, found {build_execution_count}"
        )
    total_expected = len(expected_assertions) + len(expected_covers)
    if declared_tests != total_expected:
        errors.append(
            f"sby XML reports tests={declared_tests!r}, expected {total_expected} formal objects"
        )
    if typed_count != total_expected:
        errors.append(
            f"sby XML contains {typed_count} typed property records, expected {total_expected}"
        )
    skipped_expected = (
        len(expected_covers)
        if expected_mode in {"bmc", "prove"}
        else len(expected_assertions)
    )
    if declared_skipped != skipped_expected:
        errors.append(
            f"sby XML reports skipped={declared_skipped!r}, expected {skipped_expected}"
        )
    if declared_skipped != status_counts["skipped"]:
        errors.append(
            f"sby XML declared skipped={declared_skipped!r} disagrees with "
            f"skipped property records={status_counts['skipped']}"
        )
    if declared_errors != status_counts["error"] or declared_errors != 0:
        errors.append(
            f"sby XML errors={declared_errors!r} disagrees with error records={status_counts['error']} or is nonzero"
        )
    if declared_failures != status_counts["failure"] or declared_failures != 0:
        errors.append(
            f"sby XML failures={declared_failures!r} disagrees with failure records={status_counts['failure']} or is nonzero"
        )
    if status_counts["skipped"] != skipped_expected:
        errors.append(
            f"sby XML contains {status_counts['skipped']} skipped property records, expected {skipped_expected}"
        )

    if assertion_ids != expected_assertion_set:
        errors.append(
            f"sby XML assertion inventory differs from the {len(expected_assertions)} expected assertions"
        )
        errors.append(
            f"sby XML assertion inventory missing={sorted(expected_assertion_set - assertion_ids)} "
            f"extra={sorted(assertion_ids - expected_assertion_set)}"
        )
    if cover_ids != expected_cover_set:
        errors.append(
            f"sby XML cover inventory differs from the {len(expected_covers)} expected covers"
        )
        errors.append(
            f"sby XML cover inventory missing={sorted(expected_cover_set - cover_ids)} "
            f"extra={sorted(cover_ids - expected_cover_set)}"
        )
    for label in expected_assertions:
        state = assertion_states.get(label)
        desired = "passed" if expected_mode in {"bmc", "prove"} else "skipped"
        if state is not None and state != desired:
            if expected_mode in {"bmc", "prove"}:
                errors.append(
                    f"required assertion {label} is {state} in {expected_mode} mode, expected executed/passed"
                )
            else:
                errors.append(
                    f"assertion {label} is {state} in cover mode; required assertions must be skipped"
                )
    for label in expected_covers:
        state = cover_states.get(label)
        desired = "skipped" if expected_mode in {"bmc", "prove"} else "passed"
        if state is not None and state != desired:
            if expected_mode in {"bmc", "prove"}:
                errors.append(
                    f"cover {label} is {state} in {expected_mode} mode, expected skipped"
                )
            else:
                errors.append(
                    f"required cover {label} is {state} in cover mode, expected executed/passed"
                )
        if expected_mode == "cover" and state == "passed" and label not in cover_tracefiles:
            errors.append(f"required cover {label} has no tracefile attribute")
    if expected_mode == "cover":
        for label, trace in cover_tracefiles.items():
            if label not in expected_cover_set:
                errors.append(f"unexpected executed cover trace mapping for {label}")
    return assertion_ids, cover_ids, cover_tracefiles, errors


def _parse_sby_task(
    spec: dict[str, Any],
    task_dir: Path,
    runtime: float,
    exit_code: int,
    witness_root: Path,
    copied_witnesses: dict[Path, dict[str, Any]],
) -> dict[str, Any]:
    task_name = spec["task"]
    mode = spec["mode"]
    depth = spec["depth"]
    kind = spec["kind"]
    errors: list[str] = []
    sby_status = _status_token(task_dir)
    if sby_status is None:
        return _error_record(spec, runtime, exit_code, "ERROR", "sby status file is missing", task_dir)
    if sby_status not in {"PASS", "FAIL", "UNKNOWN", "ERROR"}:
        errors.append(f"unrecognized sby status {sby_status!r}")
    final_status = sby_status if sby_status in {"PASS", "FAIL", "UNKNOWN", "ERROR"} else "ERROR"
    if exit_code != 0 and final_status == "PASS":
        final_status = "ERROR"
        errors.append(f"sby exited with {exit_code} despite status PASS")

    log_path = task_dir / "logfile.txt"
    log_text = _read_text(log_path)
    if log_text is None:
        final_status = "ERROR"
        errors.append("sby logfile.txt is missing")
        log_text = ""
    log_hash = _sha256(log_path) if log_path.is_file() else ""
    done_matches = re.findall(r"DONE \(([A-Z]+), rc=(-?\d+)\)", log_text)
    done_status = done_matches[-1][0] if done_matches else None
    done_rc = int(done_matches[-1][1]) if done_matches else None
    if done_status != sby_status:
        errors.append(f"sby DONE status {done_status!r} contradicts status file {sby_status!r}")
        if final_status == "PASS":
            final_status = "ERROR"
    if done_rc not in (None, exit_code):
        errors.append(f"sby DONE rc {done_rc!r} contradicts process exit code {exit_code}")
        if final_status == "PASS":
            final_status = "ERROR"
    if sby_status == "PASS" and (exit_code != 0 or done_status != "PASS"):
        final_status = "ERROR"

    xml_files = sorted(task_dir.glob("*.xml"))
    xml_path = xml_files[0] if len(xml_files) == 1 else None
    if xml_path is None:
        errors.append(f"expected exactly one sby XML file, found {len(xml_files)}")
        final_status = "ERROR"
    assertion_ids: set[str] = set()
    cover_ids: set[str] = set()
    cover_tracefiles: dict[str, str] = {}
    cover_engine_evidence: dict[str, Any] | None = None
    xml_hash = ""
    if xml_path is not None:
        xml_hash = _sha256(xml_path)
        assertion_ids, cover_ids, cover_tracefiles, xml_errors = _parse_xml_inventory(
            xml_path, mode, kind, task_name
        )
        errors.extend(xml_errors)
        if xml_errors and final_status == "PASS":
            final_status = "ERROR"

    covers: dict[str, dict[str, Any]] = {}
    witness_paths: list[str] = []
    properties: dict[str, str] = {}
    strengthening: dict[str, str] = {}

    if mode == "cover" and final_status == "PASS":
        covers, cover_errors, fatal = _parse_cover_details(
            task_dir, task_name, kind, witness_root, copied_witnesses
        )
        errors.extend(cover_errors)
        cover_engine_evidence, cover_engine_errors = _parse_cover_engine_log(
            task_dir / "engine_0" / "logfile.txt", kind
        )
        errors.extend(cover_engine_errors)
        crosscheck_errors_before = len(errors)
        for label, detail in covers.items():
            if detail.get("reached") is not True:
                continue
            logged_step = (
                cover_engine_evidence.get("reached", {}).get(label)
                if isinstance(cover_engine_evidence, dict)
                else None
            )
            if detail.get("step") != logged_step:
                errors.append(
                    f"cover {label} PASS-summary step {detail.get('step')!r} "
                    f"disagrees with engine log step {logged_step!r}"
                )
            xml_trace = cover_tracefiles.get(label)
            if detail.get("sby_trace") != xml_trace:
                errors.append(
                    f"cover {label} PASS-summary witness {detail.get('sby_trace')!r} "
                    f"disagrees with XML tracefile {xml_trace!r}"
                )
        if fatal:
            errors.extend(fatal)
            final_status = "ERROR"
        elif cover_errors:
            final_status = "ERROR"
        if cover_engine_errors or len(errors) > crosscheck_errors_before:
            final_status = "ERROR"
        witness_paths = sorted(
            {detail["witness"] for detail in covers.values() if detail.get("witness")}
        )

    if mode in ("bmc", "prove") and final_status == "PASS":
        expected_prop_ids = (
            formal.GENERAL_PROPERTY_IDS if kind == "general" else formal.ALL_PROPERTY_IDS
        )
        properties = {key: "PASS" for key in expected_prop_ids}
        strengthening = {key: "PASS" for key in formal.STRENGTHENING_IDS}

    record: dict[str, Any] = {
        "task": task_name,
        "kind": kind,
        "mode": mode,
        "depth": depth,
        "data_width": spec["data_width"],
        "timing_mode": spec["timing_mode"],
        "engine": "smtbmc",
        "solver": "z3",
        "status": final_status,
        "sby_status": sby_status,
        "sby_exit_code": exit_code,
        "runtime_seconds": round(runtime, 3),
        "proof_scope": "error",
        "log_file": _relative(log_path),
        "xml_file": _relative(xml_path) if xml_path is not None else "",
        "sby_log_sha256": log_hash,
        "sby_xml_sha256": xml_hash,
        "runner_log_file": "",
        "runner_log_sha256": "",
        "assertion_ids": sorted(assertion_ids),
        "cover_ids": sorted(cover_ids),
        "properties": properties,
        "strengthening": strengthening,
        "covers": covers,
        "engine_evidence": {},
        "counterexample_paths": [],
        "witness_paths": witness_paths,
        "errors": errors,
    }

    if final_status == "PASS" and mode == "bmc":
        record["proof_scope"] = "bounded_bmc"
        record["bound"] = formal.BMC_BOUND
        engine_log_path = task_dir / "engine_0" / "logfile.txt"
        engine_log = _read_text(engine_log_path)
        if engine_log is None:
            record["checked_through_step"] = None
            record["errors"].append("BMC engine logfile.txt is missing")
            record["status"] = "ERROR"
        else:
            steps = [
                int(item)
                for item in re.findall(r"Checking assertions in step (\d+)\.\.", engine_log)
            ]
            status_lines = [
                match.group(1).lower()
                for match in re.finditer(r"\bStatus:\s*(\w+)", engine_log)
            ]
            success_marker = "passed" in status_lines
            record["checked_through_step"] = max(steps) if steps else None
            record["engine_evidence"]["bmc"] = {
                "log_file": _relative(engine_log_path),
                "log_sha256": _sha256(engine_log_path),
                "assertion_steps": steps,
                "status_lines": status_lines,
                "success_marker_present": success_marker,
            }
            if steps != list(range(formal.BMC_BOUND)):
                record["errors"].append(
                    f"BMC engine assertion steps do not cover the complete range "
                    f"0..{formal.BMC_BOUND - 1}"
                )
                record["status"] = "ERROR"
            if not status_lines or any(item != "passed" for item in status_lines):
                record["errors"].append("BMC engine log does not report only passed status")
                record["status"] = "ERROR"
            if not success_marker:
                record["errors"].append("BMC engine log is missing the explicit success marker")
                record["status"] = "ERROR"
    elif final_status == "PASS" and mode == "prove":
        record["proof_scope"] = "unbounded_induction"
        if "successful proof by k-induction." not in log_text:
            record["errors"].append("missing successful k-induction summary")
            record["status"] = "ERROR"
        record["basecase_depth"] = formal.PROVE_DEPTH
        base_log_path = task_dir / "engine_0" / "logfile_basecase.txt"
        induction_log_path = task_dir / "engine_0" / "logfile_induction.txt"
        base_log = _read_text(base_log_path)
        induction_log = _read_text(induction_log_path)
        if base_log is None:
            record["basecase_checked_through_step"] = None
            record["errors"].append("basecase engine logfile is missing")
            record["status"] = "ERROR"
        else:
            base_steps = [
                int(item)
                for item in re.findall(r"Checking assertions in step (\d+)\.\.", base_log)
            ]
            base_status_lines = [
                match.group(1).lower()
                for match in re.finditer(r"\bStatus:\s*(\w+)", base_log)
            ]
            base_success_marker = "passed" in base_status_lines
            record["basecase_checked_through_step"] = max(base_steps) if base_steps else None
            record["engine_evidence"]["basecase"] = {
                "log_file": _relative(base_log_path),
                "log_sha256": _sha256(base_log_path),
                "assertion_steps": base_steps,
                "status_lines": base_status_lines,
                "success_marker_present": base_success_marker,
            }
            if base_steps != list(range(formal.PROVE_DEPTH)):
                record["errors"].append(
                    f"basecase engine assertion steps do not cover the complete range "
                    f"0..{formal.PROVE_DEPTH - 1}"
                )
                record["status"] = "ERROR"
            if not base_status_lines or any(item != "passed" for item in base_status_lines):
                record["errors"].append("basecase engine log does not report only passed status")
                record["status"] = "ERROR"
            if not base_success_marker:
                record["errors"].append("basecase engine log is missing the explicit success marker")
                record["status"] = "ERROR"
        if induction_log is None:
            record["induction_succeeded"] = False
            record["induction_depth"] = None
            record["errors"].append("induction engine logfile is missing")
            record["status"] = "ERROR"
        else:
            tried_steps = [
                int(item)
                for item in re.findall(r"Trying induction in step (\d+)\.\.", induction_log)
            ]
            induction_status_lines = [
                match.group(1).lower()
                for match in re.finditer(r"\bStatus:\s*(\w+)", induction_log)
            ]
            induction_success_marker = "passed" in induction_status_lines
            temporal_success = "Temporal induction successful." in induction_log
            last_step: int | None = None
            success_step: int | None = None
            for line in induction_log.splitlines():
                match = re.search(r"Trying induction in step (\d+)\.\.", line)
                if match:
                    last_step = int(match.group(1))
                if "Temporal induction successful." in line and success_step is None:
                    success_step = last_step
            record["induction_depth"] = success_step
            record["induction_succeeded"] = (
                success_step is not None
                and temporal_success
                and induction_success_marker
                and bool(induction_status_lines)
                and all(item == "passed" for item in induction_status_lines)
            )
            record["engine_evidence"]["induction"] = {
                "log_file": _relative(induction_log_path),
                "log_sha256": _sha256(induction_log_path),
                "tried_steps": tried_steps,
                "success_step": success_step,
                "temporal_induction_successful": temporal_success,
                "status_lines": induction_status_lines,
                "success_marker_present": induction_success_marker,
            }
            if not record["induction_succeeded"]:
                record["errors"].append("temporal induction did not report success")
                record["status"] = "ERROR"
            if not tried_steps or any(not (1 <= step <= formal.PROVE_DEPTH) for step in tried_steps):
                record["errors"].append(
                    f"induction tried steps are missing or outside 1..{formal.PROVE_DEPTH}"
                )
                record["status"] = "ERROR"
            elif success_step != tried_steps[-1]:
                record["errors"].append(
                    "induction success step does not match the final successful try"
                )
                record["status"] = "ERROR"
    elif final_status == "PASS" and mode == "cover":
        if cover_engine_evidence is not None:
            record["engine_evidence"]["cover"] = cover_engine_evidence
        record["proof_scope"] = "reachability"
    else:
        record["proof_scope"] = "error"

    if record["status"] == "PASS":
        for field in (
            "bound",
            "checked_through_step",
            "induction_depth",
            "basecase_depth",
            "basecase_checked_through_step",
        ):
            record.setdefault(field, None)
        record.setdefault("induction_succeeded", None)
    return record


def _validate_before_run() -> tuple[dict[str, Any], dict[str, str], list[str]]:
    baseline, baseline_errors = collect_baseline()
    tools = collect_tools()
    return baseline, tools, baseline_errors


def _clear_directory(path: Path, *, allowed_root: Path) -> None:
    resolved = path.resolve()
    allowed = allowed_root.resolve()
    if allowed not in resolved.parents:
        raise RuntimeError(f"refusing to clear directory outside allowed root: {resolved}")
    if resolved.exists():
        shutil.rmtree(resolved)


def _coverage_summary(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {"general": {}, "timing": {}}
    for kind, labels in (
        ("general", formal.GENERAL_COVER_LABELS),
        ("timing", formal.TIMING_COVER_LABELS),
    ):
        for depth in formal.DEPTHS:
            task_name = f"cover_d{depth}" if kind == "general" else f"timing_cover_d{depth}"
            task = next((item for item in tasks if item.get("task") == task_name), None)
            reached = 0
            if isinstance(task, dict) and isinstance(task.get("covers"), dict):
                reached = sum(
                    1
                    for label in labels
                    if task["covers"].get(label, {}).get("reached") is True
                )
            result[kind][str(depth)] = {
                "task": task_name,
                "expected_cover_goals": len(labels),
                "reached_cover_goals": reached,
                "all_reached": task is not None and task.get("status") == "PASS" and reached == len(labels),
            }
    return result


def run_tasks(
    baseline: dict[str, Any],
    tools: dict[str, str],
    instrumentation: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    GENERATED_ROOT.mkdir(parents=True, exist_ok=True)
    _clear_directory(WITNESS_ROOT, allowed_root=CURATED_ROOT)
    WITNESS_ROOT.mkdir(parents=True, exist_ok=True)

    copied_witnesses: dict[Path, dict[str, Any]] = {}
    tasks: list[dict[str, Any]] = []
    started = time.perf_counter()
    runner_log_dir = GENERATED_ROOT / "runner_logs"
    runner_log_dir.mkdir(parents=True, exist_ok=True)

    for spec in formal.TASK_SPECS.values():
        task_name = spec["task"]
        task_dir = GENERATED_ROOT / task_name
        if task_dir.exists():
            _clear_directory(task_dir, allowed_root=GENERATED_ROOT)
        task_dir.parent.mkdir(parents=True, exist_ok=True)
        command = ["sby", "-f", "-d", _relative(task_dir), SBY_FILE, task_name]
        print(f"[RUN] {task_name}", flush=True)
        start = time.perf_counter()
        stdout = ""
        stderr = ""
        timed_out = False
        exit_code: int | None = None
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=os.environ.copy(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=(os.name != "nt"),
        )
        try:
            stdout, stderr = process.communicate(timeout=TASK_TIMEOUT_SECONDS)
            exit_code = process.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            _terminate_process_tree(process)
            try:
                stdout, stderr = process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = "", ""
            exit_code = process.returncode if process.returncode is not None else -1

        runtime = time.perf_counter() - start
        runner_log = runner_log_dir / f"{task_name}.log"
        runner_log.write_text(
            "$ " + " ".join(command) + "\n"
            + f"exit_code={exit_code} runtime_seconds={runtime:.3f} timed_out={timed_out}\n\n"
            + "--- stdout ---\n" + stdout + "\n--- stderr ---\n" + stderr,
            encoding="utf-8",
        )
        if timed_out:
            task = _error_record(
                spec,
                runtime,
                exit_code,
                "TIMEOUT",
                f"sby exceeded {TASK_TIMEOUT_SECONDS} seconds",
                task_dir,
            )
        else:
            task = _parse_sby_task(
                spec,
                task_dir,
                runtime,
                int(exit_code if exit_code is not None else -1),
                WITNESS_ROOT,
                copied_witnesses,
            )
        task["runner_log_file"] = _relative(runner_log)
        task["runner_log_sha256"] = _sha256(runner_log)
        tasks.append(task)
        print(f"[{task['status']}] {task_name} runtime={task['runtime_seconds']}s", flush=True)

    elapsed = time.perf_counter() - started

    general_cover_tasks = [
        task for task in tasks if task["kind"] == "general" and task["mode"] == "cover"
    ]
    timing_cover_tasks = [
        task for task in tasks if task["kind"] == "timing" and task["mode"] == "cover"
    ]
    all_v = bool(general_cover_tasks) and all(
        task.get("status") == "PASS"
        and isinstance(task.get("covers"), dict)
        and all(
            task["covers"].get(label, {}).get("reached") is True
            for label in formal.VACUITY_COVERS
        )
        for task in general_cover_tasks
    )
    all_timing = bool(timing_cover_tasks) and all(
        task.get("status") == "PASS"
        and isinstance(task.get("covers"), dict)
        and all(
            task["covers"].get(label, {}).get("reached") is True
            for label in formal.TIMING_COVER_LABELS
        )
        for task in timing_cover_tasks
    )

    summary: dict[str, Any] = {
        "schema": 1,
        "phase": "3A.2",
        "review_revision": "v2 — FV-04, FV-05 and FV-06 corrections",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": "Top-level pipeline, streaming protocol, FIFO integration and conditional latency of the actual rtl/dot_product_top.sv; safety and cover only",
        "target_modes": list(formal.ALL_MODES),
        "status": "PASS",
        "closure_scope": "full",
        "baseline": baseline,
        "tools": tools,
        "instrumentation": instrumentation,
        "configurations": formal.CONFIGURATIONS,
        "property_ids": list(formal.ALL_PROPERTY_IDS),
        "property_catalog": formal.REQUIRED_PROPERTIES,
        "strengthening_ids": list(formal.STRENGTHENING_IDS),
        "strengthening_catalog": formal.STRENGTHENING_PROPERTIES,
        "cover_ids": list(formal.REQUIRED_COVERS),
        "cover_catalog": formal.REQUIRED_COVERS,
        "vacuity_cover_ids": list(formal.VACUITY_COVERS),
        "vacuity_cover_catalog": formal.VACUITY_COVERS,
        "timing_cover_ids": list(formal.TIMING_COVERS),
        "timing_cover_catalog": formal.TIMING_COVERS,
        "assumptions": list(formal.ASSUMPTIONS),
        "timing_assumptions": list(formal.TIMING_ASSUMPTIONS),
        "tasks": {task["task"]: task for task in tasks},
        "total_runtime_seconds": round(elapsed, 3),
        "coverage_summary": _coverage_summary(tasks),
        "vacuity_audit": {
            "status": "PASS" if all_v and all_timing else "FAIL",
            "cover_ids": list(formal.VACUITY_COVERS),
            "assumptions": list(formal.ASSUMPTIONS),
            "all_vacuity_covers_reached_at_all_depths": bool(all_v),
            "timing_cover_ids": list(formal.TIMING_COVER_LABELS),
            "timing_assumptions": list(formal.TIMING_ASSUMPTIONS),
            "all_timing_covers_reached_at_all_depths": bool(all_timing),
        },
        "known_limitations": [
            "Only the actual dot_product_top with DATA_WIDTH=18 and FIFO_DEPTH=1,3,4 is proved; no arbitrary-parameter claim.",
            "Arithmetic equivalence against an independent mathematical model is outside Phase 3A.2. T04 proves capture of the DUT's actual combinational sources.",
            "T06/T08 prove occupancy accounting and FIFO integration, not payload identity or FIFO data ordering. No Phase 3A.3 data-order claim is made.",
            "T10 is a separately conditioned timing scenario (reset-free continuous in_valid/out_ready after initial reset) and is not applied to the general safety environment.",
            "BMC tasks are bounded checks only; unbounded claims come solely from successful k-induction proof tasks.",
            "Covers demonstrate reachability of named control witnesses, not exhaustive functional coverage.",
            "No fairness/liveness, asynchronous-reset, arbitrary initial FIFO memory value, or formal-only-state-to-DUT influence is assumed or left unaudited.",
        ],
        "verdict": "PASS",
        "full_phase3a2_formal_pass": True,
    }

    validation_errors = formal.validate_formal_summary(summary)
    summary["validation"] = {"ok": not validation_errors, "errors": validation_errors}
    if validation_errors:
        summary["status"] = "FAIL"
        summary["verdict"] = "FAIL"
        summary["full_phase3a2_formal_pass"] = False

    generated_results = GENERATED_ROOT / "all_results.json"
    generated_results.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    CURATED_ROOT.mkdir(parents=True, exist_ok=True)
    curated_results = CURATED_ROOT / "results.json"
    curated_results.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return summary, 0 if not validation_errors else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline-check",
        action="store_true",
        help="Validate the approved merged baseline, immutable tags and RTL hashes, then exit",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run the complete 15-task top-level formal matrix (the default and only result-producing mode)",
    )
    args = parser.parse_args()

    print("Phase 3A.2 top-level pipeline/streaming formal verification")
    try:
        baseline, tools, baseline_errors = _validate_before_run()
    except Exception as error:
        print(f"[BASELINE/TOOL ERROR] {error}", file=sys.stderr)
        return 2
    if baseline_errors:
        for error in baseline_errors:
            print(f"[BASELINE ERROR] {error}", file=sys.stderr)
        return 2
    print(f"Baseline commit: {formal.BASELINE_COMMIT}")
    print(f"Baseline tag:    {formal.BASELINE_TAG}")
    print(f"DUT:             rtl/dot_product_top.sv sha256={baseline['dut_source_sha256']}")
    print(f"Yosys:           {tools['yosys']}")
    print(f"SBY:             {tools['sby']}")
    print(f"yosys-smtbmc:    {tools['yosys_smtbmc']}")
    print(f"Z3:              {tools['z3']}")
    if args.baseline_check:
        print(f"Baseline tag type:   {baseline['tag_object_type']}")
        print(f"Baseline tag object: {baseline['observed_tag_object_sha']}")
        print(f"Baseline tag target: {baseline['observed_tag_target_commit']}")
        print("Baseline preflight: PASS")
        return 0
    try:
        instrumentation, instrumentation_errors = top_instrumentation.collect_instrumentation()
    except Exception as error:
        print(f"[INSTRUMENTATION ERROR] {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if instrumentation_errors:
        for error in instrumentation_errors:
            print(f"[INSTRUMENTATION ERROR] {error}", file=sys.stderr)
        return 2
    print(
        "Instrumentation: PASS "
        f"({len(formal.INSTRUMENTATION_ALIASES)} hierarchical aliases width/driver-audited; "
        "formal-only state does not drive DUT)"
    )
    print()

    try:
        summary, exit_code = run_tasks(baseline, tools, instrumentation)
    except Exception as error:
        print(f"[FORMAL RUNNER ERROR] {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    print()
    print(f"Formal status: {summary['status']}")
    print(f"Verdict: {summary['verdict']}")
    print(f"Validation errors: {len(summary['validation']['errors'])}")
    for error in summary["validation"]["errors"][:25]:
        print(f"  - {error}")
    print("Results: reports/generated/phase3a/top/")
    if summary["full_phase3a2_formal_pass"]:
        print(
            "Full formal scope passed: T01-T10 proved; all required, audit and timing covers reached."
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
