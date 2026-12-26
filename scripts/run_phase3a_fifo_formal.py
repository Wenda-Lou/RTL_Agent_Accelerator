#!/usr/bin/env python3
"""Run Phase 3A.1 FIFO formal tasks with SymbiYosys and fail-closed evidence."""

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

from formal.fifo import fifo_results as formal

GENERATED_ROOT = ROOT / "reports" / "generated" / "phase3a" / "fifo"
CURATED_ROOT = ROOT / "reports" / "phase3a" / "fifo"
WITNESS_ROOT = CURATED_ROOT / "witnesses"
SBY_FILE = "formal/fifo/fifo.sby"
TASK_TIMEOUT_SECONDS = 650.0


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
    actual_rtl = {relative: _sha256(ROOT / relative) for relative in formal.PHASE2_BASELINE_RTL_SHA256}
    for relative, expected in formal.PHASE2_BASELINE_RTL_SHA256.items():
        if actual_rtl[relative] != expected:
            errors.append(f"frozen RTL hash mismatch: {relative}")
    try:
        tag_target = _git("rev-parse", formal.BASELINE_TAG + "^{}")
        if tag_target != formal.BASELINE_COMMIT:
            errors.append(f"Phase 2 tag target mismatch: {tag_target}")
        tag_object = _git("rev-parse", formal.BASELINE_TAG)
        if tag_object != formal.BASELINE_TAG_OBJECT:
            errors.append(f"Phase 2 tag object mismatch: {tag_object}")
        tag_type = _git("cat-file", "-t", formal.BASELINE_TAG)
        if tag_type != "tag":
            errors.append(f"Phase 2 baseline must be an annotated tag, got type {tag_type}")
        current_head = _git("rev-parse", "HEAD")
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    except RuntimeError as error:
        errors.append(str(error))
        current_head = "unavailable"
        branch = "unavailable"
        tag_target = "unavailable"
        tag_object = "unavailable"
        tag_type = "unavailable"

    baseline = {
        "commit": formal.BASELINE_COMMIT,
        "tag": formal.BASELINE_TAG,
        "tag_object_sha": formal.BASELINE_TAG_OBJECT,
        "tag_target_commit": formal.BASELINE_COMMIT,
        "observed_tag_object_sha": tag_object,
        "observed_tag_target_commit": tag_target,
        "tag_object_type": tag_type,
        "current_head": current_head,
        "branch": branch,
        "rtl_sha256": actual_rtl,
        "dut_source": "rtl/sync_fifo.sv",
        "dut_source_sha256": actual_rtl["rtl/sync_fifo.sv"],
        "formal_harness_sha256": _sha256(ROOT / "formal" / "fifo" / "fifo_formal.sv"),
        "formal_sby_sha256": _sha256(ROOT / SBY_FILE),
    }
    return baseline, errors


def _parse_instrumentation_rtlil(text: str, depth: int) -> dict[str, Any]:
    errors: list[str] = []
    alias_blocks: list[tuple[str | None, str | None]] = []
    block: list[str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("cell $buf "):
            block = []
            continue
        if block is not None:
            block.append(line)
            if stripped == "end":
                source = None
                destination = None
                for item in block:
                    if "#" not in item:
                        continue
                    parts = item.split("#", 1)[1].strip().split()
                    if len(parts) >= 2 and parts[0] == "\\A":
                        source = parts[1].lstrip("\\")
                    if len(parts) >= 2 and parts[0] == "\\Y":
                        destination = parts[1].lstrip("\\")
                alias_blocks.append((source, destination))
                block = None

    found_aliases = {f"{source}->{destination}" for source, destination in alias_blocks if source and destination}
    expected_aliases = {
        f"{source}->{destination}"
        for source, destination in formal.INSTRUMENTATION_ALIASES.items()
    }
    missing_aliases = sorted(expected_aliases - found_aliases)
    if missing_aliases:
        errors.append(f"missing hierarchical alias connections: {missing_aliases}")

    def wire_width(name: str) -> int | None:
        match = re.search(
            r"^\s*wire(?:\s+width\s+(\d+))?\s+\S+\s+#\s+\\" + re.escape(name) + r"\s*$",
            text,
            re.MULTILINE,
        )
        if not match:
            return None
        return int(match.group(1)) if match.group(1) is not None else 1

    count_width = wire_width("dut.count")
    read_ptr_width = wire_width("dut.read_ptr")
    write_ptr_width = wire_width("dut.write_ptr")
    expected_count_width = max(1, depth.bit_length())
    expected_addr_width = max(1, (depth - 1).bit_length())
    width_checks_ok = (
        count_width == expected_count_width
        and read_ptr_width == expected_addr_width
        and write_ptr_width == expected_addr_width
    )
    if not width_checks_ok:
        errors.append(
            "DUT internal wire widths disagree: "
            f"count={count_width} read={read_ptr_width} write={write_ptr_width}; "
            f"expected {expected_count_width}/{expected_addr_width}/{expected_addr_width}"
        )

    memory_match = re.search(
        r"^\s*memory\s+width\s+(\d+)\s+size\s+(\d+)\s+\S+\s+#\s+\\dut\.memory\s*$",
        text,
        re.MULTILINE,
    )
    memory_width = int(memory_match.group(1)) if memory_match else None
    memory_size = int(memory_match.group(2)) if memory_match else None
    if memory_width != 18 or memory_size != depth:
        errors.append(
            f"DUT memory connection/parameters disagree: width={memory_width} size={memory_size}"
        )

    guard_zero = bool(
        re.search(
            r"^\s*attribute\s+\\init\s+1'0\s*$\n\s*wire(?:\s+width\s+\d+)?\s+\S+\s+#\s+\\f_past_valid\s*$",
            text,
            re.MULTILINE,
        )
    )
    if not guard_zero:
        errors.append("f_past_valid history-valid guard is not initialized to zero")

    auxiliary_init: dict[str, bool] = {}
    for name in formal.AUX_HISTORY_STATE:
        match = re.search(
            r"^\s*attribute\s+\\init\s+(\S+)\s*$\n\s*wire(?:\s+width\s+\d+)?\s+\S+\s+#\s+\\"
            + re.escape(name)
            + r"\s*$",
            text,
            re.MULTILINE,
        )
        is_zero = bool(match and re.fullmatch(r"\d+'[0]+", match.group(1)))
        auxiliary_init[name] = is_zero
        if not is_zero:
            errors.append(f"auxiliary history state {name} is not initialized to zero")
    auxiliary_zero = all(auxiliary_init.values())

    return {
        "depth": depth,
        "data_width": 18,
        "all_aliases_connected": not missing_aliases,
        "alias_connections_found": sorted(found_aliases),
        "missing_alias_connections": missing_aliases,
        "internal_widths": {
            "count": count_width,
            "read_ptr": read_ptr_width,
            "write_ptr": write_ptr_width,
        },
        "expected_internal_widths": {
            "count": expected_count_width,
            "read_ptr": expected_addr_width,
            "write_ptr": expected_addr_width,
        },
        "memory_width": memory_width,
        "memory_size": memory_size,
        "history_guard_initialized_zero": guard_zero,
        "auxiliary_history_initialized_zero": auxiliary_zero,
        "auxiliary_history_init_evidence": auxiliary_init,
        "errors": errors,
    }


def collect_instrumentation() -> tuple[dict[str, Any], list[str]]:
    details: dict[str, Any] = {}
    errors: list[str] = []
    yosys = find_tool("yosys")
    if yosys is None:
        return (
            {
                "status": "FAIL",
                "all_checked_signals_connected": False,
                "history_guard_initialized_zero": False,
                "depths": {},
                "errors": ["yosys is unavailable"],
            },
            ["yosys is unavailable"],
        )
    for depth in formal.DEPTHS:
        artifact = GENERATED_ROOT / f"instrumentation_d{depth}.il"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        if artifact.exists():
            artifact.unlink()
        command = [
            yosys,
            "-q",
            "-p",
            f"read_slang --formal --top fifo_formal -G DEPTH={depth} -G DATA_WIDTH=18 "
            f"rtl/sync_fifo.sv formal/fifo/fifo_formal.sv; write_rtlil {_relative(artifact)}",
        ]
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if completed.returncode != 0 or not artifact.is_file():
            detail = {
                "depth": depth,
                "all_aliases_connected": False,
                "history_guard_initialized_zero": False,
                "auxiliary_history_initialized_zero": False,
                "errors": [
                    f"read_slang connectivity elaboration failed with exit {completed.returncode}: "
                    + (completed.stdout + completed.stderr).strip()[-500:]
                ],
            }
            details[str(depth)] = detail
            errors.append(f"depth {depth}: instrumentation elaboration failed")
            continue
        text = artifact.read_text(encoding="utf-8", errors="replace")
        detail = _parse_instrumentation_rtlil(text, depth)
        detail["artifact"] = _relative(artifact)
        detail["read_slang_exit_code"] = completed.returncode
        details[str(depth)] = detail
        errors.extend(f"depth {depth}: {error}" for error in detail["errors"])

    all_connected = bool(details) and all(
        detail.get("all_aliases_connected") is True for detail in details.values()
    )
    all_guard_zero = bool(details) and all(
        detail.get("history_guard_initialized_zero") is True for detail in details.values()
    )
    all_aux_zero = bool(details) and all(
        detail.get("auxiliary_history_initialized_zero") is True for detail in details.values()
    )
    return (
        {
            "status": "PASS" if not errors and all_connected and all_guard_zero and all_aux_zero else "FAIL",
            "frontend": "Yosys read_slang --formal with slang hierarchical references",
            "all_checked_signals_connected": all_connected,
            "history_guard_initialized_zero": all_guard_zero,
            "auxiliary_history_initialized_zero": all_aux_zero,
            "alias_connections": dict(formal.INSTRUMENTATION_ALIASES),
            "depths": details,
            "errors": errors,
        },
        errors,
    )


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
    task_name: str,
    mode: str,
    depth: int,
    data_width: int,
    runtime: float,
    exit_code: int | None,
    status: str,
    message: str,
    task_dir: Path,
) -> dict[str, Any]:
    return {
        "task": task_name,
        "mode": mode,
        "depth": depth,
        "data_width": data_width,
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
    depth: int,
    witness_root: Path,
    copied: dict[Path, dict[str, Any]],
) -> dict[str, Any] | None:
    if source in copied:
        return copied[source]
    if not source.is_file() or source.stat().st_size == 0:
        return None
    target = witness_root / f"depth{depth}_{source.name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    detail = {
        "witness": _relative(target),
        "witness_size_bytes": target.stat().st_size,
    }
    copied[source] = detail
    return detail


def _parse_cover_details(
    task_dir: Path,
    depth: int,
    witness_root: Path,
    copied: dict[Path, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    errors: list[str] = []
    covers: dict[str, dict[str, Any]] = {}
    summary = _read_text(task_dir / "PASS")
    if summary is None:
        return covers, errors, ["sby cover PASS summary is missing"]

    current_trace: str | None = None
    for raw_line in summary.splitlines():
        line = raw_line.strip()
        match = re.match(r"cover trace:\s+(.+?\.vcd)\s*$", line)
        if match:
            current_trace = match.group(1)
            continue
        match = re.search(
            r"reached cover statement fifo_formal\.([A-Za-z0-9_]+)\s+at\s+.*?\s+step\s+(\d+)",
            line,
        )
        if not match:
            continue
        label, step_text = match.group(1), match.group(2)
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
        copied_detail = _copy_witness(source, depth, witness_root, copied)
        if copied_detail is None:
            errors.append(f"cover {label} witness is missing/empty: {current_trace}")
            continue
        covers[label] = {
            "reached": True,
            "step": int(step_text),
            **copied_detail,
        }

    for label in formal.ALL_COVER_LABELS:
        if label not in covers:
            errors.append(f"required cover not reported as reached: {label}")
            covers[label] = {
                "reached": False,
                "step": None,
                "witness": None,
                "witness_size_bytes": 0,
            }
    return covers, errors, []


def _parse_xml_inventory(
    xml_path: Path,
    expected_mode: str,
) -> tuple[set[str], set[str], list[str]]:
    errors: list[str] = []
    assertion_ids: set[str] = set()
    cover_ids: set[str] = set()
    try:
        root = ElementTree.parse(xml_path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        return assertion_ids, cover_ids, [f"malformed sby XML: {type(error).__name__}: {error}"]
    suites = list(root.iter("testsuite"))
    if not suites:
        return assertion_ids, cover_ids, ["sby XML contains no testsuite"]
    suite = suites[0]
    for field in ("errors", "failures"):
        value = suite.get(field)
        if value != "0":
            errors.append(f"sby XML testsuite reports {field}={value!r}")
    for testcase in root.iter("testcase"):
        kind = testcase.get("type")
        identifier = testcase.get("id")
        if identifier and kind == "ASSERT":
            assertion_ids.add(identifier)
        elif identifier and kind == "COVER":
            cover_ids.add(identifier)

    # Sby's XML includes both ASSERT and COVER objects in every mode.  The
    # inactive class is counted in the suite's skipped attribute (without a
    # per-testcase skipped attribute): covers are skipped in bmc/prove tasks,
    # assertions are skipped in cover tasks.
    total_expected = len(formal.EXPECTED_ASSERTION_LABELS) + len(formal.ALL_COVER_LABELS)
    skipped_expected = (
        len(formal.ALL_COVER_LABELS)
        if expected_mode in ("bmc", "prove")
        else len(formal.EXPECTED_ASSERTION_LABELS)
        if expected_mode == "cover"
        else None
    )
    if skipped_expected is None:
        errors.append(f"unknown expected mode {expected_mode!r}")
        return assertion_ids, cover_ids, errors
    if suite.get("tests") != str(total_expected):
        errors.append(
            f"sby XML reports tests={suite.get('tests')!r}, expected {total_expected} formal objects"
        )
    if suite.get("skipped") != str(skipped_expected):
        errors.append(
            f"sby XML reports skipped={suite.get('skipped')!r}, expected {skipped_expected}"
        )
    if assertion_ids != set(formal.EXPECTED_ASSERTION_LABELS):
        errors.append(
            f"sby XML assertion inventory differs from the {len(formal.EXPECTED_ASSERTION_LABELS)} expected assertions"
        )
        missing = sorted(set(formal.EXPECTED_ASSERTION_LABELS) - assertion_ids)
        extra = sorted(assertion_ids - set(formal.EXPECTED_ASSERTION_LABELS))
        errors.append(f"sby XML assertion inventory missing={missing} extra={extra}")
    if cover_ids != set(formal.ALL_COVER_LABELS):
        errors.append(
            f"sby XML cover inventory differs from the {len(formal.ALL_COVER_LABELS)} expected covers"
        )
        missing = sorted(set(formal.ALL_COVER_LABELS) - cover_ids)
        extra = sorted(cover_ids - set(formal.ALL_COVER_LABELS))
        errors.append(f"sby XML cover inventory missing={missing} extra={extra}")
    return assertion_ids, cover_ids, errors


def _parse_sby_task(
    task_name: str,
    mode: str,
    depth: int,
    data_width: int,
    task_dir: Path,
    runtime: float,
    exit_code: int,
    witness_root: Path,
    copied_witnesses: dict[Path, dict[str, Any]],
) -> dict[str, Any]:
    errors: list[str] = []
    sby_status = _status_token(task_dir)
    if sby_status is None:
        return _error_record(
            task_name,
            mode,
            depth,
            data_width,
            runtime,
            exit_code,
            "ERROR",
            "sby status file is missing",
            task_dir,
        )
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
        errors.append(
            f"sby DONE status {done_status!r} contradicts status file {sby_status!r}"
        )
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
    xml_hash = ""
    if xml_path is not None:
        xml_hash = _sha256(xml_path)
        assertion_ids, cover_ids, xml_errors = _parse_xml_inventory(xml_path, mode)
        errors.extend(xml_errors)
        if xml_errors and final_status == "PASS":
            final_status = "ERROR"

    covers: dict[str, dict[str, Any]] = {}
    witness_paths: list[str] = []
    properties: dict[str, str] = {}
    strengthening: dict[str, str] = {}

    if mode == "cover" and final_status == "PASS":
        covers, cover_errors, fatal = _parse_cover_details(
            task_dir, depth, witness_root, copied_witnesses
        )
        errors.extend(cover_errors)
        if fatal:
            errors.extend(fatal)
            final_status = "ERROR"
        elif cover_errors:
            final_status = "ERROR"
        witness_paths = sorted(
            {detail["witness"] for detail in covers.values() if detail.get("witness")}
        )

    if mode in ("bmc", "prove") and final_status == "PASS":
        properties = {key: "PASS" for key in formal.PROPERTY_IDS}
        strengthening = {key: "PASS" for key in formal.STRENGTHENING_IDS}

    record: dict[str, Any] = {
        "task": task_name,
        "mode": mode,
        "depth": depth,
        "data_width": data_width,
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


def run_tasks(
    modes: tuple[str, ...],
    baseline: dict[str, Any],
    tools: dict[str, str],
    instrumentation: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    GENERATED_ROOT.mkdir(parents=True, exist_ok=True)
    if "cover" in modes:
        _clear_directory(WITNESS_ROOT, allowed_root=CURATED_ROOT)
        WITNESS_ROOT.mkdir(parents=True, exist_ok=True)

    copied_witnesses: dict[Path, dict[str, Any]] = {}
    tasks: list[dict[str, Any]] = []
    started = time.perf_counter()
    runner_log_dir = GENERATED_ROOT / "runner_logs"
    runner_log_dir.mkdir(parents=True, exist_ok=True)

    for mode in formal.MODES:
        if mode not in modes:
            continue
        for depth in formal.DEPTHS:
            task_name = f"{mode}_d{depth}"
            task_dir = GENERATED_ROOT / task_name
            _clear_directory(task_dir, allowed_root=GENERATED_ROOT) if task_dir.exists() else None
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
                    task_name,
                    mode,
                    depth,
                    formal.CONFIGURATIONS[
                        next(name for name, cfg in formal.CONFIGURATIONS.items() if cfg["depth"] == depth)
                    ]["data_width"],
                    runtime,
                    exit_code,
                    "TIMEOUT",
                    f"sby exceeded {TASK_TIMEOUT_SECONDS} seconds",
                    task_dir,
                )
            else:
                task = _parse_sby_task(
                    task_name,
                    mode,
                    depth,
                    18,
                    task_dir,
                    runtime,
                    int(exit_code if exit_code is not None else -1),
                    WITNESS_ROOT,
                    copied_witnesses,
                )
            task["runner_log_file"] = _relative(runner_log)
            tasks.append(task)
            print(f"[{task['status']}] {task_name} runtime={task['runtime_seconds']}s", flush=True)

    elapsed = time.perf_counter() - started
    for task in tasks:
        if task["mode"] == "bmc" and task.get("bound") is None:
            task["bound"] = formal.BMC_BOUND

    summary: dict[str, Any] = {
        "schema": 1,
        "phase": "3A.1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": "FIFO formal verification of actual rtl/sync_fifo.sv; safety and cover only",
        "target_modes": list(modes),
        "status": "PASS",
        "closure_scope": "full" if set(modes) == set(formal.MODES) else "partial",
        "baseline": baseline,
        "tools": tools,
        "instrumentation": instrumentation,
        "configurations": formal.CONFIGURATIONS,
        "property_ids": list(formal.PROPERTY_IDS),
        "property_catalog": formal.REQUIRED_PROPERTIES,
        "strengthening_ids": list(formal.STRENGTHENING_IDS),
        "strengthening_catalog": formal.STRENGTHENING_PROPERTIES,
        "cover_ids": list(formal.REQUIRED_COVERS),
        "cover_catalog": formal.REQUIRED_COVERS,
        "vacuity_cover_ids": list(formal.VACUITY_COVERS),
        "vacuity_cover_catalog": formal.VACUITY_COVERS,
        "assumptions": list(formal.ASSUMPTIONS),
        "tasks": {task["task"]: task for task in tasks},
        "total_runtime_seconds": round(elapsed, 3),
        "known_limitations": [
            "Only DATA_WIDTH=18 and DEPTH=1,3,4 are proved; no claim is made for arbitrary parameters.",
            "FIFO data ordering / full data-integrity proof is out of scope for Phase 3A.1.",
            "BMC tasks are bounded checks, not unbounded proofs; only prove tasks carry unbounded safety claims.",
            "Cover tasks demonstrate reachability, not safety.",
            "Proof results are simulation-free but solver- and bounds-specific to the recorded pinned tools.",
        ],
    }

    if "cover" in modes:
        cover_tasks = [task for task in tasks if task["mode"] == "cover"]
        cover_tasks_present = bool(cover_tasks)
        all_v = cover_tasks_present and all(
            task.get("status") == "PASS"
            and isinstance(task.get("covers"), dict)
            and all(
                task["covers"].get(label, {}).get("reached") is True
                for label in formal.VACUITY_COVERS
            )
            for task in cover_tasks
        )
        summary["vacuity_audit"] = {
            "status": "PASS" if cover_tasks_present and all_v else "FAIL",
            "cover_ids": list(formal.VACUITY_COVERS),
            "assumptions": list(formal.ASSUMPTIONS),
            "all_vacuity_covers_reached_at_all_depths": bool(cover_tasks_present and all_v),
        }
    else:
        summary["vacuity_audit"] = {
            "status": "NOT_RUN",
            "cover_ids": list(formal.VACUITY_COVERS),
            "assumptions": list(formal.ASSUMPTIONS),
            "all_vacuity_covers_reached_at_all_depths": False,
        }

    validation_errors = formal.validate_formal_summary(summary, modes)
    summary["validation"] = {
        "ok": not validation_errors,
        "errors": validation_errors,
    }
    if validation_errors:
        summary["status"] = "FAIL"
        summary["verdict"] = "FAIL"
    elif set(modes) == set(formal.MODES):
        summary["verdict"] = "PASS"
    else:
        summary["verdict"] = "PARTIAL_PASS"
    summary["full_phase3a1_formal_pass"] = (
        not validation_errors and set(modes) == set(formal.MODES)
    )

    mode_label = "all" if set(modes) == set(formal.MODES) else "_".join(modes)
    generated_results = GENERATED_ROOT / f"{mode_label}_results.json"
    generated_results.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if set(modes) == set(formal.MODES):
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
        "--mode",
        choices=("bmc", "prove", "cover", "all"),
        default="all",
        help="Run one formal task class, or all classes for full formal closure",
    )
    parser.add_argument(
        "--baseline-check",
        action="store_true",
        help="Validate the frozen annotated baseline tag object, peeled target commit, and RTL hashes, then exit",
    )
    args = parser.parse_args()
    modes = tuple(formal.MODES) if args.mode == "all" else (args.mode,)

    print("Phase 3A.1 FIFO formal verification")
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
    print(f"DUT:             rtl/sync_fifo.sv sha256={baseline['dut_source_sha256']}")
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
        instrumentation, instrumentation_errors = collect_instrumentation()
    except Exception as error:
        print(f"[INSTRUMENTATION ERROR] {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if instrumentation_errors:
        for error in instrumentation_errors:
            print(f"[INSTRUMENTATION ERROR] {error}", file=sys.stderr)
        return 2
    print(
        "Instrumentation: PASS "
        "(5 DUT-internal aliases and memory verified via read_slang)"
    )
    print()

    try:
        summary, exit_code = run_tasks(modes, baseline, tools, instrumentation)
    except Exception as error:
        print(f"[FORMAL RUNNER ERROR] {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    print()
    print(f"Formal status: {summary['status']}")
    print(f"Verdict: {summary['verdict']}")
    print(f"Validation errors: {len(summary['validation']['errors'])}")
    for error in summary["validation"]["errors"][:25]:
        print(f"  - {error}")
    print(f"Results: reports/generated/phase3a/fifo/")
    if summary["full_phase3a1_formal_pass"]:
        print("Full formal scope passed: F01-F08 proven, all required covers reached.")
    elif summary["verdict"] == "PARTIAL_PASS":
        print("Partial formal scope passed; full Phase 3A.1 formal closure requires --mode all.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
