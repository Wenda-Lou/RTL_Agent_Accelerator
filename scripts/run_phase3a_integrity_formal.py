#!/usr/bin/env python3
"""Run Phase 3A.3 Strategy C formal integrity tasks with fail-closed evidence."""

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
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from tool_environment import find_tool, tool_environment  # noqa: E402

os.environ.update(tool_environment())

from formal.integrity import integrity_instrumentation  # noqa: E402
from formal.integrity import integrity_results as formal  # noqa: E402

GENERATED_ROOT = ROOT / "reports" / "generated" / "phase3a" / "integrity"
CURATED_ROOT = ROOT / "reports" / "phase3a" / "integrity"
TASKS_ROOT = CURATED_ROOT / "tasks"
WITNESS_ROOT = CURATED_ROOT / "witnesses"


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
    lines = [
        line.strip()
        for line in (completed.stdout + "\n" + completed.stderr).splitlines()
        if line.strip()
    ]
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
    actual_rtl = {
        relative: hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        for relative in formal.PHASE1_BASELINE_RTL_SHA256
    }
    for relative, expected in formal.PHASE1_BASELINE_RTL_SHA256.items():
        if actual_rtl[relative] != expected:
            errors.append(f"frozen RTL hash mismatch: {relative}")
    try:
        tracked_status = _git("status", "--porcelain", "--untracked-files=no")
        tracked_clean = not tracked_status
        current_head = _git("rev-parse", "HEAD")
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        try:
            _git("merge-base", "--is-ancestor", formal.BASELINE_COMMIT, current_head)
            ancestor = True
        except RuntimeError:
            ancestor = False
            errors.append("the approved Phase 3A.2 baseline commit is not an ancestor of HEAD")
        tags: dict[str, Any] = {}
        for tag_name, expected_object, expected_target in (
            (formal.PHASE1_TAG, formal.PHASE1_TAG_OBJECT, formal.PHASE1_TARGET),
            (formal.BASELINE_TAG, formal.BASELINE_TAG_OBJECT, formal.PHASE2_TARGET),
        ):
            obj = _git("rev-parse", tag_name)
            target = _git("rev-parse", tag_name + "^{}")
            obj_type = _git("cat-file", "-t", tag_name)
            if obj != expected_object:
                errors.append(f"{tag_name} object mismatch: {obj}")
            if target != expected_target:
                errors.append(f"{tag_name} target mismatch: {target}")
            if obj_type != "tag":
                errors.append(f"{tag_name} is not an annotated tag (type {obj_type})")
            tags[tag_name] = {"object_sha": obj, "target_commit": target, "object_type": obj_type}
    except RuntimeError as error:
        errors.append(str(error))
        tracked_clean = False
        current_head = "unavailable"
        branch = "unavailable"
        ancestor = False
        tags = {}

    formal_hashes = {
        path.relative_to(ROOT).as_posix(): _sha256(path)
        for path in sorted((ROOT / "formal" / "integrity").glob("*"))
        if path.is_file() and path.suffix in {".sv", ".sby", ".py"}
    }
    baseline = {
        "commit": formal.BASELINE_COMMIT,
        "current_head": current_head,
        "branch": branch,
        "baseline_is_ancestor_of_head": ancestor,
        "tracked_worktree_clean": tracked_clean,
        "tag": formal.BASELINE_TAG,
        "tag_object_sha": formal.BASELINE_TAG_OBJECT,
        "tag_target_commit": formal.PHASE2_TARGET,
        "immutable_tags": tags,
        "rtl_sha256": actual_rtl,
        "rtl_file_count": len(actual_rtl),
        "dut_source": "rtl/dot_product_top.sv",
        "dut_source_sha256": actual_rtl["rtl/dot_product_top.sv"],
        "formal_files_sha256": formal_hashes,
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


def _clear_directory(path: Path, allowed_root: Path) -> None:
    resolved = path.resolve()
    allowed = allowed_root.resolve()
    if resolved != allowed and allowed not in resolved.parents:
        raise RuntimeError(f"refusing to clear directory outside allowed root: {resolved}")
    if resolved.exists():
        shutil.rmtree(resolved)


def _sanitize_text(text: str) -> str:
    variants = set()
    for root in (ROOT, ROOT.resolve()):
        variants.add(str(root))
        variants.add(root.as_posix())
    try:
        import socket

        hostname = socket.gethostname()
        if hostname and hostname.lower() not in {"localhost"}:
            variants.add(hostname)
    except OSError:
        pass
    for value in sorted(variants, key=len, reverse=True):
        text = text.replace(value, "<workspace>" if "RTL_Agent" in value else "<host>")
    text = re.sub(r'hostname="[^"]*"', 'hostname="host"', text)
    return text


def _write_curated_text(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    text = _sanitize_text(source.read_text(encoding="utf-8", errors="replace"))
    destination.write_text(text, encoding="utf-8", newline="\n")


def _copy_vcd(source: Path, destination: Path) -> None:
    if not source.is_file() or source.stat().st_size == 0:
        raise RuntimeError(f"missing/empty VCD source: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    if source.read_bytes() != destination.read_bytes():
        raise RuntimeError(f"VCD copy mismatch: {source} -> {destination}")


def _read(path: Path) -> str:
    if not path.is_file():
        raise RuntimeError(f"required evidence missing: {path}")
    return path.read_text(encoding="utf-8", errors="replace")


def _record_curated_files(
    raw_dir: Path, evidence_root: Path, spec: dict[str, Any]
) -> tuple[dict[str, str], dict[str, str]]:
    """Copy sanitized logs/XML and return task-relative curated paths and hashes."""
    task = spec["task"]
    destination = evidence_root / "tasks" / task
    paths: dict[str, str] = {}
    hashes: dict[str, str] = {}

    def copy_text(name: str, source: Path) -> None:
        target = destination / name
        _write_curated_text(source, target)
        paths[name] = _relative(target)
        hashes[name] = _sha256(target)

    copy_text("logfile.txt", raw_dir / "logfile.txt")
    copy_text("runner.log", raw_dir / "runner.log")
    copy_text("config.sby", raw_dir / "config.sby")
    copy_text("status", raw_dir / "status")
    xml_files = sorted(raw_dir.glob("*.xml"))
    if len(xml_files) != 1:
        raise RuntimeError(f"{task}: expected exactly one raw XML file, got {xml_files}")
    copy_text(xml_files[0].name, xml_files[0])
    for source in sorted((raw_dir / "engine_0").glob("logfile*.txt")):
        copy_text(f"engine_0/{source.name}", source)
    if (raw_dir / "PASS").is_file():
        copy_text("PASS", raw_dir / "PASS")
    if spec["kind"] == "transport":
        source = raw_dir / "src" / "cutpoints.txt"
        if not source.is_file():
            raise RuntimeError(f"{task}: cutpoints.txt is missing")
        copy_text("cutpoints.txt", source)
    return paths, hashes


def _make_task(spec: dict[str, Any], raw_dir: Path, runtime: float, exe: str, evidence_root: Path) -> dict[str, Any]:
    task_name = spec["task"]
    errors: list[str] = []
    paths, hashes = _record_curated_files(raw_dir, evidence_root, spec)

    status_detail, status_errors = formal.parse_sby_status(_read(raw_dir / "status"))
    errors.extend(status_errors)
    log_detail, log_errors = formal.parse_logfile(_read(raw_dir / "logfile.txt"))
    errors.extend(log_errors)
    if log_detail.get("done_pass") is not True:
        errors.append("top-level Sby log is not PASS")
    if status_detail.get("status") != "PASS":
        errors.append("Sby status is not PASS")

    xml_files = sorted(raw_dir.glob("*.xml"))
    xml_path = xml_files[0]
    xml_detail, xml_errors = formal.parse_xml_inventory(
        xml_path.read_text(encoding="utf-8", errors="replace"),
        expected_mode=spec["mode"],
        expected_assertions=spec["assertion_ids"],
        expected_covers=spec["cover_ids"],
        expected_suite=spec["suite_name"],
        expected_module=spec["module"],
        expected_package=spec["suite_package"],
    )
    errors.extend(xml_errors)
    if xml_detail.get("assertion_ids") != list(spec["assertion_ids"]) or xml_detail.get(
        "cover_ids"
    ) != list(spec["cover_ids"]):
        errors.append(f"{task_name}: parsed inventory does not equal task catalog")

    task: dict[str, Any] = {
        "task": task_name,
        "kind": spec["kind"],
        "mode": spec["mode"],
        "depth": spec["depth"],
        "data_width": spec["data_width"],
        "engine": "smtbmc",
        "solver": "z3",
        "status": "PASS" if not errors else "FAIL",
        "sby_status": status_detail.get("status"),
        "sby_exit_code": 0,
        "runtime_seconds": round(runtime, 3),
        "configured_timeout_seconds": spec["timeout_seconds"],
        "log_file": paths["logfile.txt"],
        "xml_file": paths[xml_path.name],
        "runner_log_file": paths["runner.log"],
        "sby_log_sha256": hashes["logfile.txt"],
        "sby_xml_sha256": hashes[xml_path.name],
        "runner_log_sha256": hashes["runner.log"],
        "assertion_ids": xml_detail.get("assertion_ids", []),
        "cover_ids": xml_detail.get("cover_ids", []),
        "properties": {},
        "covers": {},
        "engine_evidence": {},
        "counterexample_paths": [],
        "witness_paths": [],
        "errors": errors,
        "xml_assertion_states": xml_detail.get("assertion_states", {}),
        "xml_cover_states": xml_detail.get("cover_states", {}),
    }

    if spec["mode"] == "cover":
        task["proof_scope"] = "reachability"
        pass_text = _read(raw_dir / "PASS")
        pass_records, pass_errors = formal.parse_cover_pass_summary(
            pass_text, spec["module"], spec["cover_ids"]
        )
        errors.extend(pass_errors)
        engine_path = raw_dir / "engine_0" / "logfile.txt"
        engine_detail, engine_errors = formal.parse_cover_engine_log(
            _read(engine_path),
            spec["module"],
            spec["cover_ids"],
            spec["configured_depth"],
        )
        errors.extend(engine_errors)
        engine_detail["log_file"] = paths["engine_0/logfile.txt"]
        engine_detail["log_sha256"] = hashes["engine_0/logfile.txt"]
        task["engine_evidence"] = {"cover": engine_detail}
        expected_tracefiles = xml_detail.get("cover_tracefiles", {})
        expected_steps = {
            label: detail["step"] for label, detail in pass_records.items()
            if isinstance(detail.get("step"), int)
        }
        if engine_detail.get("reached") != expected_steps:
            errors.append(f"{task_name}: cover engine-log reach map disagrees with PASS summary")
        for label in spec["cover_ids"]:
            detail = pass_records.get(label)
            if detail is None:
                continue
            trace = detail["sby_trace"]
            if expected_tracefiles.get(label) != trace:
                errors.append(f"{task_name}: XML tracefile disagrees with PASS trace for {label}")
            raw_vcd = raw_dir / trace
            if raw_dir.resolve() not in raw_vcd.resolve().parents:
                errors.append(f"{task_name}: raw witness path escapes task directory: {trace}")
                continue
            target = evidence_root / "witnesses" / f"{spec['kind']}_d{spec['depth']}" / f"{label}.vcd"
            _copy_vcd(raw_vcd, target)
            digest = _sha256(target)
            size = target.stat().st_size
            task["covers"][label] = {
                "reached": True,
                "step": detail["step"],
                "sby_trace": trace,
                "witness": _relative(target),
                "witness_sha256": digest,
                "witness_size_bytes": size,
                "solver_trace_sha256": _sha256(raw_vcd),
            }
            task["witness_paths"].append(_relative(target))
        task["xml_cover_tracefiles"] = expected_tracefiles
        if set(task["covers"]) != set(spec["cover_ids"]):
            errors.append(f"{task_name}: cover details incomplete")
    else:
        task["properties"] = {label: "PASS" for label in spec["assertion_ids"]}
        if spec["mode"] == "bmc":
            task["proof_scope"] = "bounded_bmc"
            task["bound"] = formal.BMC_BOUND
            task["checked_through_step"] = formal.BMC_BOUND - 1
            source = raw_dir / "engine_0" / "logfile.txt"
            detail, log_errors_here = formal.parse_bmc_engine_log(
                _read(source), formal.BMC_BOUND
            )
            errors.extend(log_errors_here)
            detail["log_file"] = paths["engine_0/logfile.txt"]
            detail["log_sha256"] = hashes["engine_0/logfile.txt"]
            task["engine_evidence"] = {"bmc": detail}
        else:
            max_depth = (
                formal.COMB_PROOF_DEPTH if spec["kind"] == "comb" else formal.PROVE_DEPTH
            )
            task["proof_scope"] = (
                "combinational_exhaustive" if spec["kind"] == "comb" else "unbounded_induction"
            )
            task["basecase_depth"] = max_depth
            task["basecase_checked_through_step"] = max_depth - 1
            base_source = raw_dir / "engine_0" / "logfile_basecase.txt"
            ind_source = raw_dir / "engine_0" / "logfile_induction.txt"
            base_detail, base_errors = formal.parse_bmc_engine_log(
                _read(base_source), max_depth
            )
            ind_detail, ind_errors = formal.parse_induction_engine_log(
                _read(ind_source), max_depth
            )
            errors.extend(base_errors)
            errors.extend(ind_errors)
            task["induction_succeeded"] = ind_detail.get("temporal_induction_successful") is True
            task["induction_depth"] = ind_detail.get("success_step")
            base_detail["log_file"] = paths["engine_0/logfile_basecase.txt"]
            base_detail["log_sha256"] = hashes["engine_0/logfile_basecase.txt"]
            ind_detail["log_file"] = paths["engine_0/logfile_induction.txt"]
            ind_detail["log_sha256"] = hashes["engine_0/logfile_induction.txt"]
            task["engine_evidence"] = {"basecase": base_detail, "induction": ind_detail}

    if spec["kind"] == "transport":
        cut_lines = [line.strip() for line in _read(raw_dir / "src" / "cutpoints.txt").splitlines() if line.strip()]
        if cut_lines != list(formal.EXPECTED_CUTPOINTS):
            errors.append(f"{task_name}: cutpoint list is not exactly the four expected lane nets")
        smt_path = raw_dir / "model" / "design_smt2.smt2"
        smt_text = _read(smt_path)
        bvmul_count = smt_text.count("bvmul")
        if bvmul_count != 0:
            errors.append(f"{task_name}: generated transport SMT2 contains {bvmul_count} bvmul occurrences")
        task["cutpoint_check"] = {
            "checked": True,
            "cutpoints": cut_lines,
            "expected_cutpoints": list(formal.EXPECTED_CUTPOINTS),
            "exact_expected": cut_lines == list(formal.EXPECTED_CUTPOINTS),
            "cutpoints_file": paths["cutpoints.txt"],
            "smt2_bvmul_free": bvmul_count == 0,
            "bvmul_occurrences": bvmul_count,
            "smt2_sha256": _sha256(smt_path),
            "smt2_size_bytes": smt_path.stat().st_size,
        }

    if errors:
        task["status"] = "FAIL"
        task["errors"] = errors
    return task


def run_one(spec: dict[str, Any], work_root: Path, evidence_root: Path) -> dict[str, Any]:
    task_name = spec["task"]
    raw_dir = work_root / "tasks" / task_name
    _clear_directory(raw_dir, GENERATED_ROOT)
    raw_dir.parent.mkdir(parents=True, exist_ok=True)
    command = ["sby", "-f", "-d", _relative(raw_dir), spec["sby_file"]]
    if spec["sby_task"] is not None:
        command.append(spec["sby_task"])
    print(f"[RUN] {task_name}", flush=True)
    started = time.perf_counter()
    timed_out = False
    exit_code: int | None = None
    stdout = ""
    stderr = ""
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
        stdout, stderr = process.communicate(timeout=spec["timeout_seconds"] + 10)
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
    runtime = time.perf_counter() - started
    raw_runner_log = raw_dir / "runner.log"
    raw_runner_log.write_text(
        "$ " + " ".join(command) + "\n"
        + f"exit_code={exit_code} runtime_seconds={runtime:.3f} timed_out={timed_out}\n\n"
        + "--- stdout ---\n" + stdout + "\n--- stderr ---\n" + stderr,
        encoding="utf-8",
        newline="\n",
    )
    if timed_out or exit_code != 0:
        raise RuntimeError(
            f"{task_name}: sby exit={exit_code} timed_out={timed_out}; "
            f"see {_relative(raw_runner_log)}"
        )
    task = _make_task(spec, raw_dir, runtime, exit_code, evidence_root)
    if task["status"] != "PASS":
        raise RuntimeError(f"{task_name}: evidence validation failed: {task['errors']}")
    print(f"[{task['status']}] {task_name} runtime={task['runtime_seconds']}s", flush=True)
    return task


def _write_curated_readme(summary: dict[str, Any]) -> None:
    """Write the concise curated-evidence index; detailed prose lives in docs/."""
    lines = [
        "# Phase 3A.3 integrity formal evidence",
        "",
        f"Generated UTC: `{summary['generated_utc']}`",
        "",
        f"**Status:** {summary['status']}; **19 passed tasks**; "
        f"{summary['coverage_summary']['total_reached_goals']} cover goals; "
        "0 validation errors.",
        "",
        "This directory is the curated evidence from the fail-closed runner. "
        "The runner validates the raw SBY status, JUnit XML, engine logs and "
        "witness bytes before copying sanitized text logs and one byte-exact "
        "VCD per cover goal here.",
        "",
        "Machine-readable details are in `results.json`; the instrumentation "
        "audit is `instrumentation.json`; all curated files except "
        "`SHA256SUMS.txt` itself are covered by `SHA256SUMS.txt`.",
        "",
        "## Strategy C tasks",
        "",
        "| Task | Kind | Mode | Depth | Result | Runtime (s) |",
        "| --- | --- | --- | ---: | --- | ---: |",
    ]
    for name in formal.TASK_NAMES:
        task = summary["tasks"][name]
        lines.append(
            f"| `{name}` | {task['kind']} | {task['mode']} | "
            f"{task['depth'] if task['depth'] is not None else '—'} | "
            f"{task['status']} | {task['runtime_seconds']:.3f} |"
        )
    cov = summary["coverage_summary"]
    lines += [
        "",
        "## Witnesses",
        "",
        f"- FIFO ordering: {cov['fifo']['reached_goals']}/{cov['fifo']['expected_goals']} goals, "
        f"{cov['fifo']['curated_vcds']} curated VCDs, {cov['fifo']['curated_bytes']} bytes.",
        f"- Top transport: {cov['top_transport']['reached_goals']}/{cov['top_transport']['expected_goals']} goals, "
        f"{cov['top_transport']['curated_vcds']} curated VCDs, {cov['top_transport']['curated_bytes']} bytes.",
        f"- Total: {cov['total_reached_goals']}/{cov['total_expected_goals']} goals, "
        f"{cov['total_curated_vcds']} curated VCDs, {cov['total_curated_bytes']} bytes.",
        "",
        "Each goal has one named VCD copy (the solver may reuse the same trace "
        "for multiple goals; `witness_sha256` and `solver_trace_sha256` in "
        "`results.json` expose that reuse transparently).",
        "",
        "The transport tasks further record the exact four cutpoint nets and "
        "zero `bvmul` occurrences in the generated SMT2. Strategy C is valid "
        "only as the combination of the standalone comb proof, FIFO ordering "
        "lemma, and top transport proof. Strategy M is an exploratory timed-out "
        "probe only and is not a gate.",
        "",
        "See `docs/PHASE3A_INTEGRITY_REPORT.md` for the engineering report and "
        "`docs/PHASE3A_INTEGRITY_PLAN.md` for the approved design.",
        "",
    ]
    (CURATED_ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def write_manifest(root: Path) -> int:
    entries = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path != root / "SHA256SUMS.txt"
    )
    lines = [f"{_sha256(root / relative)}  {relative}" for relative in entries]
    (root / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def build_summary(
    tasks: list[dict[str, Any]],
    baseline: dict[str, Any],
    tools: dict[str, str],
    instrumentation: dict[str, Any],
    elapsed: float,
) -> dict[str, Any]:
    tasks_by_name = {task["task"]: task for task in tasks}
    coverage = formal.coverage_from_tasks(tasks_by_name)
    return {
        "schema": 1,
        "phase": "3A.3",
        "stage": "B",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "PASS",
        "verdict": "PASS",
        "scope": (
            "Formal payload integrity and ordering for the actual frozen dot_product_top "
            "and sync_fifo at DATA_WIDTH=18 and FIFO_DEPTH=1/3/4: safety only, no fairness."
        ),
        "proof_route": ["comb", "fifo_ordering", "top_transport"],
        "strategy_m_gate": False,
        "assumptions": list(formal.ASSUMPTIONS),
        "assumption_diff_from_phase3a2": [],
        "fairness_assumptions": list(formal.FAIRNESS_ASSUMPTIONS),
        "baseline": baseline,
        "tools": tools,
        "instrumentation": instrumentation,
        "task_names": list(formal.TASK_NAMES),
        "tasks": tasks_by_name,
        "total_runtime_seconds": round(sum(task["runtime_seconds"] for task in tasks), 3),
        "task_loop_wall_seconds": round(elapsed, 3),
        "coverage_summary": coverage,
        "validation": {"ok": True, "errors": []},
        "full_phase3a3_integrity_pass": True,
        "known_limitations": [
            "Safety only; no fairness or eventual-delivery claim.",
            "Only DATA_WIDTH=18, FIFO_DEPTH=1/3/4 actual RTL; arbitrary parameters and async reset are out of scope.",
            "Strategy C is a composition: standalone comb proof must be combined with the transport proof; neither transport alone nor Strategy M cover is a proof.",
            "BMC bound 32 is an independent bounded cross-check; unbounded safety comes only from k-induction.",
            "Covers and sensitivity checks are non-vacuity/sanity evidence, not exhaustive coverage or a mutation score.",
        ],
    }


def run_job(job: str) -> int:
    task_names = formal.JOB_TASKS[job]
    work_root = GENERATED_ROOT / "jobs" / job
    _clear_directory(work_root, GENERATED_ROOT)
    work_root.mkdir(parents=True, exist_ok=True)
    evidence_root = CURATED_ROOT if job == "all" else work_root / "curated"
    if job == "all":
        _clear_directory(TASKS_ROOT, CURATED_ROOT)
        _clear_directory(WITNESS_ROOT, CURATED_ROOT)
        for name in ("results.json", "instrumentation.json", "SHA256SUMS.txt"):
            path = CURATED_ROOT / name
            if path.exists():
                path.unlink()
    else:
        _clear_directory(evidence_root, work_root)
    TASKS_ROOT.mkdir(parents=True, exist_ok=True)
    WITNESS_ROOT.mkdir(parents=True, exist_ok=True)

    baseline, baseline_errors = collect_baseline()
    tools = collect_tools()
    if baseline_errors:
        raise RuntimeError("baseline errors: " + "; ".join(baseline_errors))
    if job == "all":
        print("Running Phase 3A.3 integrity instrumentation audit...", flush=True)
        instrumentation, instrumentation_errors = integrity_instrumentation.collect()
        if instrumentation_errors or instrumentation.get("status") != "PASS":
            raise RuntimeError("instrumentation audit failed: " + "; ".join(instrumentation_errors))
        _write_json(CURATED_ROOT / "instrumentation.json", instrumentation)
        print(
            f"Instrumentation: PASS ({instrumentation['depths'].keys()!r} audited)",
            flush=True,
        )
    else:
        instrumentation = None

    tasks: list[dict[str, Any]] = []
    started = time.perf_counter()
    for name in task_names:
        tasks.append(run_one(formal.TASK_SPECS[name], work_root, evidence_root))
    elapsed = time.perf_counter() - started
    if job != "all":
        errors: list[str] = []
        for task in tasks:
            errors.extend(formal.validate_task(task, formal.TASK_SPECS[task["task"]]))
        status = "PASS" if not errors else "FAIL"
        partial = {
            "job": job,
            "task_names": list(task_names),
            "tasks": {task["task"]: task for task in tasks},
            "total_runtime_seconds": round(sum(task["runtime_seconds"] for task in tasks), 3),
            "task_loop_wall_seconds": round(elapsed, 3),
            "errors": errors,
            "status": status,
        }
        _write_json(work_root / "job_results.json", partial)
        print(f"Job {job} status: {status}; validation errors: {len(errors)}")
        for error in errors[:25]:
            print(f"  - {error}")
        return 0 if not errors else 1

    assert instrumentation is not None
    summary = build_summary(tasks, baseline, tools, instrumentation, elapsed)
    errors = formal.validate_summary(summary)
    summary["validation"] = {"ok": not errors, "errors": errors}
    if errors:
        summary["status"] = "FAIL"
        summary["verdict"] = "FAIL"
        summary["full_phase3a3_integrity_pass"] = False
    _write_json(GENERATED_ROOT / "all_results.json", summary)
    _write_json(CURATED_ROOT / "results.json", summary)
    if errors:
        print(f"Formal status: FAIL\nValidation errors: {len(errors)}")
        for error in errors[:40]:
            print(f"  - {error}")
        return 1
    _write_curated_readme(summary)
    manifest_count = write_manifest(CURATED_ROOT)
    manifest_errors = formal.validate_curated_manifest(CURATED_ROOT)
    if manifest_errors:
        print("CURATED MANIFEST VALIDATION FAILED")
        for error in manifest_errors[:40]:
            print(f"  - {error}")
        return 1
    coverage = summary["coverage_summary"]
    print(f"Formal status: PASS")
    print("Verdict: PASS")
    print(f"Tasks: {len(tasks)}/{len(formal.TASK_NAMES)} PASS")
    print("Validation errors: 0")
    print(
        f"Cover goals: {coverage['total_reached_goals']}/{coverage['total_expected_goals']} "
        f"({coverage['fifo']['reached_goals']}/{coverage['fifo']['expected_goals']} FIFO, "
        f"{coverage['top_transport']['reached_goals']}/{coverage['top_transport']['expected_goals']} top transport)"
    )
    print(
        f"Curated cover VCDs: {coverage['total_curated_vcds']} files, "
        f"{coverage['total_curated_bytes']} bytes, "
        f"{coverage['unique_curated_sha256_count']} unique SHA-256 values"
    )
    print(f"Curated SHA256SUMS entries: {manifest_count}")
    print(f"Curated results: {_relative(CURATED_ROOT / 'results.json')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--baseline-check",
        action="store_true",
        help="validate branch ancestry, immutable tags, frozen RTL and tool availability, then exit",
    )
    group.add_argument(
        "--job",
        choices=sorted(formal.JOB_TASKS),
        help="run one approved clean shard or all 19 Strategy C tasks",
    )
    group.add_argument(
        "--validate-only",
        action="store_true",
        help="revalidate curated results and SHA256SUMS without running solvers",
    )
    args = parser.parse_args()
    if args.baseline_check:
        print("Phase 3A.3 integrity formal baseline preflight")
        try:
            baseline, errors = collect_baseline()
            tools = collect_tools()
        except Exception as error:
            print(f"[BASELINE/TOOL ERROR] {error}", file=sys.stderr)
            return 2
        for error in errors:
            print(f"[BASELINE ERROR] {error}", file=sys.stderr)
        print(f"Baseline commit: {formal.BASELINE_COMMIT}")
        print(f"Current HEAD:    {baseline['current_head']}")
        print(f"Current branch:  {baseline['branch']}")
        print(f"tracked worktree clean: {baseline['tracked_worktree_clean']}")
        print(f"Baseline ancestor: {baseline['baseline_is_ancestor_of_head']}")
        print(f"Yosys: {tools['yosys']}")
        print(f"SBY: {tools['sby']}")
        print(f"Z3: {tools['z3']}")
        for tag_name, detail in baseline.get("immutable_tags", {}).items():
            print(
                f"{tag_name}: type={detail['object_type']} object={detail['object_sha']} "
                f"target={detail['target_commit']}"
            )
        if errors:
            return 2
        print("Baseline preflight: PASS")
        return 0
    if args.validate_only:
        try:
            summary = json.loads((CURATED_ROOT / "results.json").read_text(encoding="utf-8"))
        except Exception as error:
            print(f"[VALIDATE-ONLY ERROR] cannot read curated results: {error}", file=sys.stderr)
            return 2
        errors = formal.validate_summary(summary)
        if summary.get("validation") != {"ok": True, "errors": []}:
            errors.append("curated validation field is not ok/empty")
        errors.extend(formal.validate_curated_manifest(CURATED_ROOT))
        print(f"Curated validation errors: {len(errors)}")
        for error in errors[:40]:
            print(f"  - {error}")
        print("Curated results validation: " + ("PASS" if not errors else "FAIL"))
        if not errors:
            print(f"Tasks: {len(summary.get('tasks', {}))}; verdict: {summary.get('verdict')}")
        return 0 if not errors else 1
    try:
        return run_job(args.job)
    except Exception as error:
        traceback.print_exc()
        print(f"[INTEGRITY RUNNER ERROR] {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
