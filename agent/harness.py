"""Isolated Phase 4 candidate-repair evaluation harness (offline-capable).

Every candidate and every starting mutant is materialized under ignored
reports/generated/phase4/. Original frozen RTL is hashed before and after.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any
from uuid import uuid4

from . import feedback, policy
from .backends import ModelBackend, ModelRequest, ModelResponse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from tool_environment import tool_environment  # noqa: E402

os.environ.update(tool_environment())

from benchmarks.mutants import mutation_results as mr  # noqa: E402

SCRATCH_ROOT = ROOT / "reports" / "generated" / "phase4"
CATALOG_PATH = ROOT / "benchmarks" / "mutants" / "catalog.json"
RTL_NAMES = tuple(Path(name).name for name in mr.FROZEN_RTL_SHA256)
SIM_CASES = (
    {"scenario": "directed-arithmetic", "depth": 4},
    {"scenario": "directed-streaming", "depth": 4},
    {"scenario": "directed-reset", "depth": 4},
    {"scenario": "short-reset-pulse", "depth": 4},
    {"scenario": "performance", "depth": 4},
    {"scenario": "random-regression", "depth": 4, "seed": 4242, "accepted": 64},
)
SIM_TIMEOUT_SECONDS = 180
COMPILE_TIMEOUT_SECONDS = 60


def _json_write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_catalog() -> dict[str, Any]:
    return mr.load_json(CATALOG_PATH)


def mutant_by_id(mutant_id: str) -> dict[str, Any]:
    for mutant in load_catalog()["mutants"]:
        if mutant["id"] == mutant_id:
            return mutant
    raise KeyError(f"unknown public mutant id: {mutant_id!r}")


def _safe_name(value: str, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        raise ValueError(f"{label} contains characters unsafe for an artifact directory")
    return value


def _under_scratch(path: Path) -> Path:
    resolved = path.resolve()
    scratch = SCRATCH_ROOT.resolve()
    if resolved != scratch and scratch not in resolved.parents:
        raise ValueError(f"artifact path escaped reports/generated/phase4: {path}")
    return resolved


def _frozen_ok() -> bool:
    return not mr.frozen_rtl_errors(ROOT)


def _materialize_mutant(mutant: dict[str, Any], workspace: Path) -> None:
    workspace.mkdir(parents=True)
    shutil.copytree(ROOT / "rtl", workspace / "rtl", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "formal", workspace / "formal", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    target = workspace / mutant["file"]
    text = target.read_text(encoding="utf-8")
    if text.count(mutant["old"]) != 1:
        raise RuntimeError(f"{mutant['id']}: public mutant anchor is not unique")
    target.write_text(text.replace(mutant["old"], mutant["new"]), encoding="utf-8", newline="\n")


def _apply_patch(workspace: Path, patch_text: str, attempt_dir: Path) -> tuple[bool, str]:
    if not patch_text.endswith("\n"):
        patch_text += "\n"
    patch_path = attempt_dir / "candidate.patch"
    patch_path.write_text(patch_text, encoding="utf-8", newline="\n")
    command = ["git", "apply", "--check", "--whitespace=nowarn", str(patch_path.resolve())]
    checked = subprocess.run(command, cwd=workspace, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if checked.returncode != 0:
        return False, feedback.sanitize(checked.stderr or "git apply --check failed", root=ROOT, max_chars=500)
    applied = subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch_path.resolve())], cwd=workspace, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if applied.returncode != 0:
        return False, feedback.sanitize(applied.stderr or "git apply failed", root=ROOT, max_chars=500)
    return True, ""


def _compile(workspace: Path) -> dict[str, Any]:
    runs = []
    started = time.perf_counter()
    for depth in (1, 3, 4):
        log = workspace / f"compile_d{depth}.log"
        command = (
            f"read_slang --top dot_product_top -G FIFO_DEPTH={depth} "
            "rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv rtl/dot_product_add_tree.sv "
            "rtl/dot_product_top.sv; prep -top dot_product_top"
        )
        try:
            completed = subprocess.run(
                ["yosys", "-ql", str(log), "-p", command], cwd=workspace,
                text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=COMPILE_TIMEOUT_SECONDS,
            )
            code = completed.returncode
        except subprocess.TimeoutExpired:
            code = 124
            log.write_text("compile timeout\n", encoding="utf-8")
        runs.append({"depth": depth, "status": "PASS" if code == 0 else "FAIL", "returncode": code})
    status = "PASS" if all(x["status"] == "PASS" for x in runs) else "FAIL"
    error_summary = ""
    if status != "PASS":
        for depth in (1, 3, 4):
            log = workspace / f"compile_d{depth}.log"
            if log.is_file():
                lines = [line.strip() for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
                if lines:
                    error_summary = feedback.sanitize(" | ".join(lines[-4:]), root=ROOT, max_chars=700)
                    break
    return {"status": status, "wall_seconds": round(time.perf_counter() - started, 3), "runs": runs, "error_summary": error_summary}


def _load_cocotb_runner():
    import importlib.util
    name = "_phase2_runner_for_phase4"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "run_phase2_tests.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def run_sim_worker(workspace: Path) -> dict[str, Any]:
    """Worker entry used in a child process; tests the scratch RTL with Phase 2 tests."""
    workspace = workspace.resolve()
    if not workspace.is_dir() or SCRATCH_ROOT.resolve() not in workspace.parents:
        return {"status": "ERROR", "failure_category": "unsafe_workspace", "failure_message": "workspace outside generated phase4 scratch"}
    module = _load_cocotb_runner()
    module.GENERATED_ROOT = workspace / "sim"
    module.RTL_FILES = tuple(str(workspace / "rtl" / name) for name in RTL_NAMES)
    base = module._prepare_directory(module.GENERATED_ROOT / "run")
    cache: dict[Any, Any] = {}
    rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    for case in SIM_CASES:
        case_start = time.perf_counter()
        try:
            summary, _coverage = module._run_cocotb_case(
                base, cache, case["scenario"], case["depth"],
                seed=case.get("seed"), accepted=case.get("accepted"),
            )
        except BaseException as exc:
            return {"status": "ERROR", "failure_category": "worker_exception", "failure_message": f"{type(exc).__name__}: {exc}", "wall_seconds": round(time.perf_counter() - started, 3), "cases": rows}
        row = {
            "scenario": case["scenario"], "depth": case["depth"], "seed": case.get("seed"),
            "accepted_target": case.get("accepted"), "status": summary["status"],
            "runtime_seconds": round(time.perf_counter() - case_start, 3), "error_category": summary.get("error_category"),
        }
        if summary["status"] != "PASS":
            # cocotb's runner may return normally on a failing test or raise
            # SystemExit(1) after already writing the complete failure result.
            # In the latter case the generic wrapper labels the exit as a
            # simulator_toolchain_error. Prefer the written failing result's
            # actual error category/message, which is the real diagnosis.
            category = summary.get("error_category")
            error = summary.get("error") or {}
            message = error.get("message") if isinstance(error, dict) else None
            result_text = summary.get("result_file")
            if isinstance(result_text, str):
                try:
                    payload = mr.load_json(module.ROOT / result_text)
                    if payload.get("status") == "FAIL" and isinstance(payload.get("error_category"), str):
                        category = payload["error_category"]
                        result_error = payload.get("error") or {}
                        if isinstance(result_error, dict) and result_error.get("message"):
                            message = result_error["message"]
                except Exception:
                    pass
            row["error_category"] = category
            if not message:
                message = "; ".join(summary.get("validation_errors", [])[:3]) or "simulation failed"
            row["message"] = feedback.sanitize(str(message), root=ROOT, max_chars=700)
            rows.append(row)
            return {"status": "FAIL", "failure_category": category, "first_failure": row, "wall_seconds": round(time.perf_counter() - started, 3), "cases": rows}
        rows.append(row)
    return {"status": "PASS", "failure_category": None, "first_failure": None, "wall_seconds": round(time.perf_counter() - started, 3), "cases": rows}


def _kill_tree(process: subprocess.Popen[Any]) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        process.kill()
    try:
        process.wait(timeout=10)
    except Exception:
        pass


def _simulate(workspace: Path, attempt_dir: Path) -> dict[str, Any]:
    output = attempt_dir / "simulation_worker.json"
    console = attempt_dir / "simulation_worker.log"
    command = [sys.executable, str(ROOT / "scripts" / "run_phase4_repair.py"), "--worker-sim", str(workspace.resolve()), "--worker-output", str(output.resolve())]
    started = time.perf_counter()
    with console.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        timed_out = False
        try:
            process.wait(timeout=SIM_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(process)
    wall = round(time.perf_counter() - started, 3)
    if output.is_file():
        try:
            result = mr.load_json(output)
            result["wall_seconds"] = wall
            result["console_log"] = _rel(console)
            if timed_out:
                result.update(status="TIMEOUT", failure_category="timeout", first_failure=None)
            return result
        except Exception as exc:
            return {"status": "ERROR", "failure_category": "invalid_worker_result", "failure_message": str(exc), "wall_seconds": wall, "console_log": _rel(console)}
    return {"status": "TIMEOUT" if timed_out else "ERROR", "failure_category": "timeout" if timed_out else "worker_process_error", "failure_message": f"worker returncode {process.returncode}, no valid result", "wall_seconds": wall, "console_log": _rel(console)}


def _formal(workspace: Path, spec: dict[str, Any]) -> dict[str, Any]:
    command = ["sby", "-f", "-d", "work", spec["sby"]]
    if spec.get("task") is not None:
        command.append(spec["task"])
    console = workspace / "sby-console.log"
    started = time.perf_counter()
    with console.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(command, cwd=workspace, stdout=log, stderr=subprocess.STDOUT)
        timed_out = False
        try:
            process.wait(timeout=spec["timeout_seconds"] + 15)
            returncode = process.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(process)
            returncode = process.returncode
    wall = round(time.perf_counter() - started, 3)
    output = console.read_text(encoding="utf-8", errors="replace")
    assertions = sorted(set(re.findall(r"Assert failed in [^:\n]+: ([A-Za-z0-9_]+)", output)))
    steps = [int(value) for value in re.findall(r"failed assertion [^\n]* step (\d+)", output)]
    lines = [line.strip() for line in output.splitlines() if "failed assertion " in line]
    status = "TIMEOUT" if timed_out or "DONE (TIMEOUT" in output else ("PASS" if returncode == 0 and "DONE (PASS" in output else ("FAIL_WITH_CEX" if assertions else "ERROR"))
    return {
        "status": status, "wall_seconds": wall, "returncode": returncode,
        "sby": spec["sby"], "task": spec.get("task") or "comb", "timeout_seconds": spec["timeout_seconds"],
        "failed_assertions": assertions if status == "FAIL_WITH_CEX" else [],
        "cex_step": steps[0] if steps else (0 if status == "FAIL_WITH_CEX" and spec["sby"].endswith("comb_integrity.sby") else None),
        "failed_summary_lines": [feedback.sanitize(line, root=ROOT, max_chars=500) for line in lines[:3]],
        "console_log": _rel(console),
    }


def run_full_acceptance_worker(workspace: Path) -> dict[str, Any]:
    """Run the frozen Phase 2 full regression against candidate scratch RTL.

    Only generated/curated outputs inside this scratch workspace are written.
    The original repository RTL is never used as the simulation source.
    """
    workspace = workspace.resolve()
    if not workspace.is_dir() or SCRATCH_ROOT.resolve() not in workspace.parents:
        return {"status": "ERROR", "failure_category": "unsafe_workspace"}
    module = _load_cocotb_runner()
    module.GENERATED_ROOT = workspace / "full_acceptance"
    module.CURATED_DIR = workspace / "full_curated"
    module.RTL_FILES = tuple(str(workspace / "rtl" / name) for name in RTL_NAMES)
    started = time.perf_counter()
    try:
        returncode = module.run_full(module.GENERATED_ROOT / "run")
    except BaseException as exc:
        return {"status": "ERROR", "failure_category": "full_acceptance_exception", "message": f"{type(exc).__name__}: {exc}"}
    report_path = module.GENERATED_ROOT / "run" / "regression_results.json"
    try:
        report = mr.load_json(report_path)
    except Exception:
        report = {}
    return {
        "status": "PASS" if returncode == 0 and report.get("status") == "PASS" else "FAIL",
        "wall_seconds": round(time.perf_counter() - started, 3),
        "returncode": returncode,
        "report": _rel(report_path) if report_path.is_file() else None,
        "all_cases_passed": report.get("all_cases_passed"),
        "random_regression_gate": report.get("random_regression_gate"),
        "coverage": report.get("coverage"),
    }


def _diagnostic_for(record: dict[str, Any]) -> feedback.Diagnostic | None:
    if record.get("failure_category") == "patch_apply_failed":
        return feedback.Diagnostic(
            "patch_apply", "patch_apply_failed",
            record.get("patch_apply_error")
            or "candidate patch could not be applied to the current mutated RTL",
        )
    if record.get("failure_stage") == "compile":
        return feedback.Diagnostic("compile", "compile_failed", record["compile"].get("error_summary") or "RTL compile failed")
    if record.get("failure_stage") == "simulation":
        first = record["simulation"].get("first_failure") or {}
        return feedback.Diagnostic("simulation", str(record["simulation"].get("failure_category") or "simulation_failed"), str(first.get("message") or "simulation failed"), scenario=first.get("scenario"))
    if record.get("failure_stage") == "formal":
        formal = record["formal"]
        names = tuple(formal.get("failed_assertions") or ())
        step = formal.get("cex_step")
        summary = "; ".join(formal.get("failed_summary_lines") or []) or str(formal["status"])
        if step is None and names:
            return None
        return feedback.Diagnostic("formal", str(formal["status"]), summary, failed_assertions=names, cex_step=step)
    return None


def _attempt_dir(run_id: str, mutant_id: str, attempt_index: int) -> Path:
    safe_run = _safe_name(run_id, "run_id")
    safe_mutant = _safe_name(mutant_id, "mutant_id")
    if not isinstance(attempt_index, int) or isinstance(attempt_index, bool) or attempt_index < 0:
        raise ValueError("attempt_index must be a nonnegative integer")
    path = _under_scratch(SCRATCH_ROOT / safe_run / safe_mutant / f"attempt_{attempt_index:02d}")
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def evaluate_candidate(
    mutant_id: str,
    raw_patch: str,
    *,
    run_id: str,
    attempt_index: int = 0,
    arm: str = "offline_dry_run",
    model_id: str = "offline-oracle-free-mock",
    model_version: str | None = None,
    provider: str = "offline_synthetic",
    synthetic: bool = True,
    prompt_sha256: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    estimated_cost_usd: float | None = None,
    generation_wall_seconds: float | None = None,
    zero_edit: bool = False,
    acceptance_level: str = "fast",
) -> dict[str, Any]:
    """Policy→compile→simulation→formal on one fresh scratch candidate."""
    started = time.perf_counter()
    before_ok = _frozen_ok()
    if not before_ok:
        raise RuntimeError("original frozen RTL changed before candidate evaluation")
    if acceptance_level not in {"fast", "full"}:
        raise ValueError("acceptance_level must be 'fast' or 'full'")
    mutant = mutant_by_id(mutant_id)
    attempt_dir = _attempt_dir(run_id, mutant_id, attempt_index)
    workspace = attempt_dir / "workspace"
    policy_result = (policy.PolicyResult(True, (), ("zero-edit baseline candidate",)) if zero_edit else policy.validate_unified_diff(raw_patch))
    record: dict[str, Any] = {
        "schema": 1, "mode": "offline_dry_run" if synthetic else "public_evaluation",
        "synthetic": synthetic, "run_id": run_id, "mutant_id": mutant_id, "attempt_index": attempt_index,
        "arm": arm, "model_id": model_id, "model_version": model_version, "provider": provider,
        "classification": mutant["classification"], "zero_edit_candidate": zero_edit,
        "acceptance_level": acceptance_level,
        "prompt_sha256": prompt_sha256, "raw_patch_diff": None if zero_edit else raw_patch,
        "patch_sha256": None if zero_edit else _sha_text(raw_patch if isinstance(raw_patch, str) else str(raw_patch)),
        "input_tokens": input_tokens, "output_tokens": output_tokens, "estimated_cost_usd": estimated_cost_usd,
        "generation_wall_seconds": generation_wall_seconds,
        "policy": policy_result.to_dict(), "original_rtl_unchanged_before": before_ok,
        "holdout_status": "not_evaluated_stage_a", "verification_scope": "public_dev_checks_only",
        "failure_stage": None, "failure_category": None,
    }
    outcome = "policy_violation"
    try:
        if not policy_result.allowed:
            record["failure_stage"] = "policy"
            record["failure_category"] = "policy_violation"
        else:
            _materialize_mutant(mutant, workspace)
            if zero_edit:
                applied, reason = True, ""
            else:
                applied, reason = _apply_patch(workspace, raw_patch, attempt_dir)
            if not applied:
                record["failure_stage"] = "patch_apply"
                record["failure_category"] = "patch_apply_failed"
                record["patch_apply_error"] = reason
                outcome = "patch_apply_failed"
            else:
                compile_result = _compile(workspace)
                record["compile"] = compile_result
                if compile_result["status"] != "PASS":
                    record["failure_stage"] = "compile"
                    record["failure_category"] = "compile_failed"
                    outcome = "timeout" if any(run["returncode"] == 124 for run in compile_result["runs"]) else "compile_failed"
                else:
                    sim = _simulate(workspace, attempt_dir)
                    record["simulation"] = sim
                    if sim["status"] != "PASS":
                        record["failure_stage"] = "simulation"
                        record["failure_category"] = sim.get("failure_category") or sim["status"].lower()
                        outcome = "timeout" if sim["status"] == "TIMEOUT" else "sim_failed"
                    else:
                        formal = _formal(workspace, mutant["formal"])
                        record["formal"] = formal
                        if formal["status"] == "PASS":
                            if acceptance_level == "full":
                                full = _full_acceptance(workspace, attempt_dir)
                                record["full_acceptance"] = full
                                if full["status"] == "PASS":
                                    outcome = "repaired_verified"
                                    record["verification_scope"] = "public_dev_checks_full_acceptance"
                                elif full["status"] == "TIMEOUT":
                                    record["failure_stage"] = "full_acceptance"
                                    record["failure_category"] = "timeout"
                                    outcome = "timeout"
                                else:
                                    record["failure_stage"] = "full_acceptance"
                                    record["failure_category"] = "functional_regression_failed"
                                    outcome = "sim_failed"
                            else:
                                outcome = "repaired_verified"
                        elif formal["status"] == "TIMEOUT":
                            record["failure_stage"] = "formal"
                            record["failure_category"] = "timeout"
                            outcome = "timeout"
                        else:
                            record["failure_stage"] = "formal"
                            record["failure_category"] = formal["status"].lower()
                            outcome = "formal_failed"
    finally:
        after_ok = _frozen_ok()
        record["original_rtl_unchanged_after"] = after_ok
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        record["final_outcome"] = outcome
        diagnostic = _diagnostic_for(record)
        record["feedback_prompt"] = feedback.format_feedback(diagnostic) if diagnostic else None
        record["feedback_prompt_sha256"] = feedback.prompt_hash(record["feedback_prompt"]) if record["feedback_prompt"] else None
        record["telemetry_path"] = _rel(attempt_dir / "telemetry.json")
        _json_write(attempt_dir / "telemetry.json", record)
    if not record["original_rtl_unchanged_after"]:
        raise RuntimeError("original frozen RTL changed during candidate evaluation")
    return record


def _full_acceptance(workspace: Path, attempt_dir: Path) -> dict[str, Any]:
    output = attempt_dir / "full_acceptance_worker.json"
    console = attempt_dir / "full_acceptance_worker.log"
    command = [sys.executable, str(ROOT / "scripts" / "run_phase4_repair.py"), "--worker-full", str(workspace.resolve()), "--worker-output", str(output.resolve())]
    started = time.perf_counter()
    with console.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        timed_out = False
        try:
            process.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(process)
    wall = round(time.perf_counter() - started, 3)
    if timed_out:
        return {"status": "TIMEOUT", "wall_seconds": wall, "console_log": _rel(console)}
    try:
        result = mr.load_json(output)
        result["wall_seconds"] = wall
        result["console_log"] = _rel(console)
        return result
    except Exception as exc:
        return {"status": "ERROR", "wall_seconds": wall, "failure_category": "full_acceptance_worker_error", "message": str(exc), "console_log": _rel(console)}


def run_backend_session(
    *,
    mutant_id: str,
    backend: ModelBackend,
    arm: str,
    max_attempts: int,
    initial_prompt: str,
    run_id: str | None = None,
    acceptance_level: str = "fast",
) -> dict[str, Any]:
    """Run a one-shot or feedback-iterative arm with a supplied backend.

    The feedback loop sees only the allow-listed Diagnostic formatter output.
    A policy violation or API error is terminal and never retried silently.
    """
    if not isinstance(max_attempts, int) or max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    _safe_name(mutant_id, "mutant_id")
    mutant_classification = mutant_by_id(mutant_id)["classification"]
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    prompt = initial_prompt
    attempts: list[dict[str, Any]] = []
    final_outcome = "budget_exhausted"
    for index in range(max_attempts):
        request = ModelRequest(mutant_id, arm, index, max_attempts, prompt, feedback.prompt_hash(prompt))
        response: ModelResponse = backend.complete(request)
        if response.api_error or response.text is None or response.timed_out or response.budget_exhausted:
            attempt_dir = _attempt_dir(run_id, mutant_id, index)
            terminal = "budget_exhausted" if response.budget_exhausted else ("timeout" if response.timed_out else "api_error")
            stage = "budget" if response.budget_exhausted else ("generation" if response.timed_out else "api")
            telemetry = {
                "schema": 1, "mode": "offline_dry_run" if response.synthetic else "public_evaluation",
                "synthetic": response.synthetic, "run_id": run_id, "mutant_id": mutant_id,
                "attempt_index": index, "arm": arm, "model_id": response.model_id,
                "model_version": response.model_version, "provider": response.provider,
                "prompt_sha256": request.prompt_sha256, "raw_patch_diff": None, "patch_sha256": None,
                "input_tokens": response.input_tokens, "output_tokens": response.output_tokens,
                "estimated_cost_usd": response.estimated_cost_usd, "failure_stage": stage,
                "failure_category": terminal, "final_outcome": terminal,
                "generation_wall_seconds": response.generation_wall_seconds,
                "holdout_status": "not_evaluated_stage_a",
            }
            _json_write(attempt_dir / "telemetry.json", telemetry)
            attempts.append(telemetry)
            final_outcome = terminal
            break
        record = evaluate_candidate(
            mutant_id, response.text, run_id=run_id, attempt_index=index, arm=arm,
            model_id=response.model_id, model_version=response.model_version,
            provider=response.provider, synthetic=response.synthetic,
            prompt_sha256=request.prompt_sha256, input_tokens=response.input_tokens,
            output_tokens=response.output_tokens, estimated_cost_usd=response.estimated_cost_usd,
            generation_wall_seconds=response.generation_wall_seconds,
            zero_edit=(response.text.strip() == "NO_CHANGE"),
            acceptance_level=acceptance_level,
        )
        attempts.append(record)
        final_outcome = record["final_outcome"]
        if final_outcome == "repaired_verified":
            break
        if final_outcome in {"policy_violation", "timeout", "api_error", "budget_exhausted"}:
            break
        if index + 1 < max_attempts:
            diagnostic = _diagnostic_for(record)
            if diagnostic is None:
                final_outcome = "budget_exhausted"
                break
            prompt = initial_prompt + "\n\n" + feedback.format_feedback(diagnostic)
    if max_attempts > 1 and final_outcome not in {
        "repaired_verified", "policy_violation", "timeout", "api_error", "budget_exhausted"
    }:
        final_outcome = "budget_exhausted"
    summary = {
        "schema": 1, "mode": "offline_dry_run" if all(a.get("synthetic") for a in attempts) else "public_evaluation",
        "synthetic": all(a.get("synthetic") for a in attempts), "run_id": run_id, "mutant_id": mutant_id,
        "classification": mutant_classification,
        "arm": arm, "max_attempts": max_attempts, "attempts": attempts, "final_outcome": final_outcome,
        "holdout_status": "not_evaluated_stage_a",
    }
    _json_write(_under_scratch(SCRATCH_ROOT / _safe_name(run_id, "run_id") / _safe_name(mutant_id, "mutant_id") / "run.json"), summary)
    return summary


def run_baseline_session(
    mutant_id: str, *, run_id: str | None = None, acceptance_level: str = "fast"
) -> dict[str, Any]:
    """Zero-edit control: no model calls, evaluate the public mutant unchanged."""
    _safe_name(mutant_id, "mutant_id")
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-baseline-" + uuid4().hex[:8]
    record = evaluate_candidate(
        mutant_id, "", run_id=run_id, attempt_index=0, arm="baseline",
        model_id="zero-edit-control", model_version=None, provider="deterministic",
        synthetic=False, zero_edit=True, acceptance_level=acceptance_level,
    )
    summary = {
        "schema": 1, "mode": "public_evaluation", "synthetic": False, "run_id": run_id,
        "mutant_id": mutant_id, "classification": mutant_by_id(mutant_id)["classification"],
        "arm": "baseline", "max_attempts": 0, "attempts": [record],
        "final_outcome": record["final_outcome"], "holdout_status": "not_evaluated_stage_a",
    }
    _json_write(_under_scratch(SCRATCH_ROOT / _safe_name(run_id, "run_id") / _safe_name(mutant_id, "mutant_id") / "run.json"), summary)
    return summary


def summarize_sessions(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate repair success with only eligible tasks in the denominator."""
    arms: dict[str, list[dict[str, Any]]] = {}
    for session in sessions:
        arms.setdefault(session["arm"], []).append(session)
    result: dict[str, Any] = {"arms": {}}
    for arm, arm_sessions in arms.items():
        eligible = [s for s in arm_sessions if s.get("classification") == "eligible"]
        controls = [s for s in arm_sessions if s.get("classification") != "eligible"]
        repaired = [s for s in eligible if s.get("final_outcome") == "repaired_verified"]
        attempts = [a for s in arm_sessions for a in s.get("attempts", [])]
        all_input = [a.get("input_tokens") for a in attempts]
        all_output = [a.get("output_tokens") for a in attempts]
        all_cost = [a.get("estimated_cost_usd") for a in attempts]
        all_generation_wall = [a.get("generation_wall_seconds") for a in attempts]
        entry: dict[str, Any] = {
            "eligible_ids": [s["mutant_id"] for s in eligible],
            "eligible_denominator": len(eligible),
            "repaired_ids": [s["mutant_id"] for s in repaired],
            "repaired_numerator": len(repaired),
            "repair_success_rate_percent": round(100.0 * len(repaired) / len(eligible), 1) if eligible else None,
            "attempt_outcomes": [
                {"mutant_id": s["mutant_id"], "final_outcome": s.get("final_outcome")} for s in arm_sessions
            ],
            "total_input_tokens": sum(all_input) if all_input and all(x is not None for x in all_input) else None,
            "total_output_tokens": sum(all_output) if all_output and all(x is not None for x in all_output) else None,
            "total_estimated_cost_usd": round(sum(all_cost), 9) if all_cost and all(x is not None for x in all_cost) else None,
            "total_generation_wall_seconds": round(sum(all_generation_wall), 3) if all_generation_wall and all(x is not None for x in all_generation_wall) else None,
            "controls": [],
        }
        for s in controls:
            completed = [a for a in s.get("attempts", []) if a.get("raw_patch_diff") is not None or a.get("zero_edit_candidate")]
            unchanged = bool(completed) and all(a.get("zero_edit_candidate") is True for a in completed)
            if s.get("final_outcome") != "repaired_verified":
                status = "not_passed"
            else:
                status = "unchanged_and_passed" if unchanged else "perturbed_and_passed"
            entry["controls"].append({"id": s["mutant_id"], "status": status, "final_outcome": s.get("final_outcome"), "included_in_repair_denominator": False})
        result["arms"][arm] = entry
    return result


def run_holdout_hook(
    manifest_path: str | Path, sessions: list[dict[str, Any]], *, run_id: str
) -> dict[str, Any]:
    """Invoke a separately custodied holdout evaluator once after repairs.

    The manifest and all holdout content must be outside the repository. Only
    public candidate sessions are passed to the evaluator. No manifest content
    is returned, logged in prompts, or written into public telemetry.
    """
    manifest = Path(manifest_path).resolve()
    try:
        manifest.relative_to(ROOT.resolve())
        return {"status": "policy_violation", "reason": "holdout manifest must be outside the repository"}
    except ValueError:
        pass
    if not manifest.is_file():
        return {"status": "error", "reason": "external holdout manifest not found"}
    try:
        data = mr.load_json(manifest)
        argv = data["evaluator"]["argv"]
        timeout = data["evaluator"].get("timeout_seconds", 600)
        if data.get("schema") != 1 or not data.get("custodian") or not isinstance(data.get("cases"), list) or not data["cases"]:
            raise ValueError("manifest schema")
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv) or not isinstance(timeout, int):
            raise ValueError("evaluator argv/timeout")
    except Exception:
        return {"status": "error", "reason": "external holdout manifest schema is invalid"}
    work = _under_scratch(SCRATCH_ROOT / _safe_name(run_id, "run_id") / "holdout")
    work.mkdir(parents=True, exist_ok=True)
    public_candidates = work / "public_candidates.json"
    result_path = work / "holdout_result.json"
    console = work / "holdout_console.log"
    _json_write(public_candidates, [
        {"arm": s["arm"], "mutant_id": s["mutant_id"], "attempts": [
            {"patch": a.get("raw_patch_diff"), "patch_sha256": a.get("patch_sha256")}
            for a in s.get("attempts", []) if a.get("final_outcome") == "repaired_verified"
        ]} for s in sessions if s.get("final_outcome") == "repaired_verified"
    ])
    environment = os.environ.copy()
    environment.update({
        "PHASE4_HOLDOUT_MANIFEST": str(manifest),
        "PHASE4_PUBLIC_CANDIDATES": str(public_candidates),
        "PHASE4_HOLDOUT_RESULT_PATH": str(result_path),
    })
    try:
        with console.open("w", encoding="utf-8", newline="\n") as log:
            completed = subprocess.run(argv, cwd=manifest.parent, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        parsed = mr.load_json(result_path) if result_path.is_file() else None
        status = "PASS" if completed.returncode == 0 and isinstance(parsed, dict) and parsed.get("status") == "PASS" else ("FAIL" if isinstance(parsed, dict) else "error")
        # Return aggregate status only; never propagate hidden diagnostics.
        return {"status": status, "console_log": _rel(console), "returncode": completed.returncode, "result_present": isinstance(parsed, dict)}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "console_log": _rel(console)}
    except Exception as exc:
        return {"status": "error", "reason": type(exc).__name__, "console_log": _rel(console)}


def synthetic_candidate_patches(mutant_id: str = "M01") -> tuple[str, str]:
    """Return deterministic (bad, valid-revert) patches for offline mock tests only."""
    import difflib
    mutant = mutant_by_id(mutant_id)
    if mutant["classification"] != "eligible":
        raise ValueError("this mock helper expects an eligible public mutant")
    original = (ROOT / mutant["file"]).read_text(encoding="utf-8")
    mutated = original.replace(mutant["old"], mutant["new"])
    if mutant["new"].endswith("\n"):
        bad_target = mutated.replace(mutant["new"], mutant["new"][:-1] + " // offline_dry_run: mock bad no-op candidate\n")
    else:
        bad_target = mutated + " // offline_dry_run\n"
    bad = "".join(difflib.unified_diff(mutated.splitlines(True), bad_target.splitlines(True), fromfile="a/" + mutant["file"], tofile="b/" + mutant["file"]))
    revert = "".join(difflib.unified_diff(mutated.splitlines(True), original.splitlines(True), fromfile="a/" + mutant["file"], tofile="b/" + mutant["file"]))
    return bad, revert
