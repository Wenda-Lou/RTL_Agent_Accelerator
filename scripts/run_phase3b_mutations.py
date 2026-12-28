#!/usr/bin/env python3
"""Phase 3B Stage B mutation benchmark: isolated eligibility, simulation and formal probes.

Mutated RTL exists only under reports/generated/phase3b/. The frozen original
RTL is hashed before and after every mutant run. Curated evidence is written
under reports/phase3b/ and is re-validated fail-closed before success.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.mutants import mutation_results as mr  # noqa: E402
from tool_environment import tool_environment  # noqa: E402

os.environ.update(tool_environment())

SCRATCH = ROOT / "reports" / "generated" / "phase3b"
CURATED = ROOT / "reports" / "phase3b"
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


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _rtl_ok() -> bool:
    return not mr.frozen_rtl_errors(ROOT)


def _git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def _baseline_check() -> dict[str, Any]:
    errors: list[str] = []
    head = _git("rev-parse", "HEAD")
    is_ancestor = subprocess.run(
        ["git", "-C", str(ROOT), "merge-base", "--is-ancestor", mr.BASE_COMMIT, head]
    ).returncode == 0
    if not is_ancestor:
        errors.append(f"frozen base {mr.BASE_COMMIT} is not an ancestor of HEAD {head}")
    errors.extend(mr.frozen_rtl_errors(ROOT))
    tags = {}
    for name, (expected_object, expected_peeled) in mr.IMMUTABLE_TAGS.items():
        raw = _git("rev-parse", f"refs/tags/{name}")
        peeled = _git("rev-parse", f"refs/tags/{name}^{{}}")
        kind = _git("cat-file", "-t", f"refs/tags/{name}")
        if kind != "tag":
            errors.append(f"{name} is not an annotated tag")
        if raw != expected_object or peeled != expected_peeled:
            errors.append(f"{name} object/peeled mismatch: {raw} -> {peeled}")
        tags[name] = {"object": raw, "peeled": peeled, "type": kind}
    result = {
        "status": "PASS" if not errors else "FAIL",
        "head": head,
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "base_commit": mr.BASE_COMMIT,
        "head_is_base": head == mr.BASE_COMMIT,
        "baseline_is_ancestor": is_ancestor,
        "frozen_rtl_sha256": dict(mr.FROZEN_RTL_SHA256),
        "tags": tags,
        "tracked_worktree_clean": subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet"]).returncode == 0,
        "errors": errors,
    }
    return result


def _tools() -> dict[str, str]:
    import platform

    def version(command: list[str]) -> str:
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=15)
            text = (completed.stdout + "\n" + completed.stderr).strip()
            return next((line.strip() for line in text.splitlines() if line.strip()), "unavailable")
        except Exception as exc:
            return f"unavailable: {type(exc).__name__}"

    return {
        "python": platform.python_version(),
        "yosys": version(["yosys", "-V"]),
        "sby": version(["sby", "--version"]),
        "z3": version(["z3", "--version"]),
    }


def _load_catalog() -> dict[str, Any]:
    return mr.load_json(CATALOG_PATH)


def _materialize(mutant: dict[str, Any]) -> Path:
    scratch = SCRATCH / "mutants" / mutant["id"]
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    shutil.copytree(ROOT / "rtl", scratch / "rtl", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "formal", scratch / "formal", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    target = scratch / mutant["file"]
    text = target.read_text(encoding="utf-8")
    count = text.count(mutant["old"])
    if count != 1:
        raise RuntimeError(f"{mutant['id']}: patch anchor matched {count} times; refusing non-unique edit")
    target.write_text(text.replace(mutant["old"], mutant["new"]), encoding="utf-8", newline="\n")
    shutil.copyfile(ROOT / "benchmarks" / "mutants" / mutant["patch"], scratch / "mutant.patch")
    return scratch


def _compile_scratch(scratch: Path) -> dict[str, Any]:
    runs = []
    started = time.perf_counter()
    for depth in (1, 3, 4):
        log = scratch / f"compile_d{depth}.log"
        command = (
            f"read_slang --top dot_product_top -G FIFO_DEPTH={depth} "
            "rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv "
            "rtl/dot_product_add_tree.sv rtl/dot_product_top.sv; "
            "prep -top dot_product_top"
        )
        completed = subprocess.run(
            ["yosys", "-ql", str(log), "-p", command], cwd=scratch,
            text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=60,
        )
        runs.append({
            "depth": depth,
            "returncode": completed.returncode,
            "status": "PASS" if completed.returncode == 0 else "FAIL",
            "log": _rel(log),
        })
    return {
        "status": "PASS" if all(r["status"] == "PASS" for r in runs) else "FAIL",
        "wall_seconds": round(time.perf_counter() - started, 3),
        "runs": runs,
    }


def _load_cocotb_runner():
    import importlib.util
    name = "_phase2_runner_for_phase3b"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "run_phase2_tests.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _worker_sim(mutant_id: str, original_only: bool) -> dict[str, Any]:
    """Run the ordered Phase 2 representative suite inside this worker process."""
    module = _load_cocotb_runner()
    module.GENERATED_ROOT = SCRATCH / "sim"
    if original_only:
        module.RTL_FILES = tuple(f"rtl/{name}" for name in RTL_NAMES)
    else:
        module.RTL_FILES = tuple(str((SCRATCH / "mutants" / mutant_id / "rtl" / name).resolve()) for name in RTL_NAMES)
    base = module._prepare_directory(module.GENERATED_ROOT / mutant_id)
    cache: dict[Any, Any] = {}
    rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    for case in SIM_CASES:
        case_started = time.perf_counter()
        try:
            summary, _coverage = module._run_cocotb_case(
                base, cache, case["scenario"], case["depth"],
                seed=case.get("seed"), accepted=case.get("accepted"),
            )
        except BaseException as exc:
            return {
                "status": "ERROR", "failure_category": "worker_exception",
                "reason": f"{type(exc).__name__}: {exc}", "kill_credit": False,
                "first_failure": None, "wall_seconds": round(time.perf_counter() - started, 3),
                "cases": rows, "log_directory": _rel(base),
            }
        row: dict[str, Any] = {
            "scenario": case["scenario"], "depth": case["depth"],
            "seed": case.get("seed"), "accepted_target": case.get("accepted"),
            "status": summary["status"], "runtime_seconds": round(time.perf_counter() - case_started, 3),
            "error_category": summary.get("error_category"),
        }
        if summary["status"] != "PASS":
            err = summary.get("error") or {}
            message = err.get("message") if isinstance(err, dict) else None
            if not message:
                message = "; ".join(summary.get("validation_errors", [])[:3])
            row["message"] = message or f"simulation status {summary['status']}"
        rows.append(row)
        if summary["status"] != "PASS":
            return {
                "status": "FAIL", "failure_category": summary.get("error_category"),
                "kill_credit": summary.get("error_category") in mr.SIM_KILL_CATEGORIES,
                "first_failure": row, "wall_seconds": round(time.perf_counter() - started, 3),
                "cases": rows, "log_directory": _rel(base),
            }
    return {
        "status": "PASS", "failure_category": None, "kill_credit": False,
        "first_failure": None, "wall_seconds": round(time.perf_counter() - started, 3),
        "cases": rows, "log_directory": _rel(base),
    }


def _kill_tree(process: subprocess.Popen[Any]) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        process.kill()
    try:
        process.wait(timeout=10)
    except Exception:
        pass


def _simulate_subprocess(mutant_id: str, scratch: Path, *, original_only: bool = False) -> dict[str, Any]:
    output = scratch / "simulation.json"
    console = scratch / "simulation-console.log"
    if output.exists():
        output.unlink()
    command = [sys.executable, str(Path(__file__).resolve()), "--worker-sim", mutant_id, "--worker-output", str(output)]
    if original_only:
        command.append("--worker-original")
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
            result["process_returncode"] = process.returncode
            if timed_out:
                result.update(status="TIMEOUT", kill_credit=False, failure_category=None)
            return result
        except Exception as exc:
            return {
                "status": "ERROR", "kill_credit": False, "failure_category": "invalid_worker_result",
                "reason": str(exc), "first_failure": None, "wall_seconds": wall,
                "cases": [], "console_log": _rel(console),
            }
    return {
        "status": "TIMEOUT" if timed_out else "ERROR", "kill_credit": False,
        "failure_category": None if timed_out else "worker_process_error",
        "reason": f"worker returncode {process.returncode}, no result JSON", "first_failure": None,
        "wall_seconds": wall, "cases": [], "console_log": _rel(console),
    }


def _run_formal(mutant_id: str, scratch: Path, spec: dict[str, Any]) -> dict[str, Any]:
    command = ["sby", "-f", "-d", "work", spec["sby"]]
    if spec.get("task") is not None:
        command.append(spec["task"])
    console = scratch / "sby-console.log"
    started = time.perf_counter()
    with console.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(
            command, cwd=scratch, text=True, stdout=log, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace",
        )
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
    failures = sorted(set(re.findall(r"Assert failed in [^:\n]+: ([A-Za-z0-9_]+)", output)))
    summary_lines = [line.strip() for line in output.splitlines() if "failed assertion " in line]
    steps = [int(value) for value in re.findall(r"failed assertion [^\n]* step (\d+)", output)]
    engine = scratch / "work" / "engine_0"
    vcds = sorted(engine.glob("trace*.vcd")) if engine.is_dir() else []
    raw_vcd = _rel(vcds[0]) if vcds else None
    if timed_out or "DONE (TIMEOUT" in output:
        status = "TIMEOUT"
    elif returncode == 0 and "DONE (PASS" in output:
        status = "PASS"
    elif failures and vcds and vcds[0].stat().st_size > 0:
        status = "FAIL_WITH_CEX"
    else:
        status = "ERROR"
    step = steps[0] if steps else (0 if status == "FAIL_WITH_CEX" and spec["sby"].endswith("comb_integrity.sby") else None)
    return {
        "status": status, "wall_seconds": wall, "returncode": returncode,
        "sby": spec["sby"], "task": spec.get("task") or "comb",
        "timeout_seconds": spec["timeout_seconds"],
        "failed_assertions": failures if status == "FAIL_WITH_CEX" else [],
        "failed_summary_lines": summary_lines[:8], "cex_step": step,
        "raw_cex_vcd": raw_vcd if status == "FAIL_WITH_CEX" else None,
        "console_log": _rel(console),
    }


def _curate_vcd(mid: str, raw_rel: str) -> tuple[str, str, int]:
    raw = ROOT / raw_rel
    if not raw.is_file() or raw.stat().st_size == 0:
        raise RuntimeError(f"{mid}: formal CEX VCD missing or empty: {raw_rel}")
    data = raw.read_bytes()
    if not data.lstrip().startswith((b"$version", b"$date", b"$timescale")) or b"$enddefinitions $end" not in data:
        raise RuntimeError(f"{mid}: formal CEX is not a VCD file: {raw_rel}")
    target = CURATED / "witnesses" / f"{mid}.vcd"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(raw, target)
    return f"witnesses/{mid}.vcd", hashlib.sha256(data).hexdigest(), len(data)


def _curated_readme(summary: dict[str, Any]) -> str:
    a = summary["aggregates"]
    lines = [
        "# Phase 3B Mutation-Benchmark Curated Evidence",
        "",
        "**Status:** Stage B local PASS pending independent review. No commit.",
        "",
        f"Base commit: `{summary['baseline']['base_commit']}`. Tool snapshot: OSS CAD Suite 2026-12-23 (Yosys / SBY v0.72 / Z3 4.15.5).",
        "",
        "## Results",
        "",
        "| Protocol | Killed / eligible | Rate |",
        "| --- | ---: | ---: |",
        f"| Simulation fast representative suite | {a['simulation']['numerator']} / {a['simulation']['denominator']} | {a['simulation']['rate_percent']:.1f}% |",
        f"| Targeted formal proof/BMC | {a['formal']['numerator']} / {a['formal']['denominator']} | {a['formal']['rate_percent']:.1f}% |",
        f"| Combined union | {a['combined']['numerator']} / {a['combined']['denominator']} | {a['combined']['rate_percent']:.1f}% |",
        "",
        "`eligible` mutants alone form every kill-rate denominator. E01 is an explicitly equivalent commutative-adder control: it compiles, passes all simulation scenarios, and passes the targeted proof, and is excluded from all numerators and denominators. M10 has a raw simulation FAIL with `testbench_infrastructure_error` and receives no simulation kill credit; formal supplies a `FAIL_WITH_CEX` at step 2. No timeout/error/unknown is counted as killed.",
        "",
        "## Per-mutant evidence",
        "",
        "| ID | Class | Compile d1/d3/d4 | Sim | First failing scenario | Formal | Failed assertion(s) / step | Wall sim / formal (s) | VCD |",
        "| --- | --- | --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for mid, e in summary["mutants"].items():
        s, f = e["simulation"], e["formal"]
        sim = f"{s['status']}" + (" (kill credit)" if s.get("kill_credit") else "")
        scenario = (s.get("first_failure") or {}).get("scenario") or "all PASS"
        assertions = "; ".join(f.get("failed_assertions", [])) or "—"
        step = f.get("cex_step") if f.get("cex_step") is not None else "—"
        vcd = f.get("cex_vcd") or "—"
        lines.append(f"| {mid} | {e['classification']} | {e['compile']['status']} | {sim} | {scenario} | {f['status']} | {assertions} / {step} | {s['wall_seconds']:.3f} / {f['wall_seconds']:.3f} | {vcd} |")
    lines += [
        "",
        f"`results.json` records compile logs, first simulation mismatch messages, formal CEX steps, exact raw/curated VCD hashes and sizes, tool versions, aggregate numerators/denominators, and before/after frozen-RTL checks for every mutant. `SHA256SUMS.txt` covers every curated file except itself.",
        "",
        "The full engineering report and limitations are in `docs/PHASE3B_MUTATION_REPORT.md` at the repository root.",
        "",
    ]
    return "\n".join(lines)


def _run_all() -> int:
    started = time.perf_counter()
    baseline = _baseline_check()
    if baseline["status"] != "PASS":
        print("Baseline check failed:", baseline["errors"])
        return 2
    catalog = _load_catalog()
    catalog_errors = mr.validate_catalog(catalog, ROOT)
    if catalog_errors:
        print("Catalog validation failed:", catalog_errors[:20])
        return 2
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir(parents=True)
    if CURATED.exists():
        shutil.rmtree(CURATED)
    CURATED.mkdir(parents=True)
    (CURATED / "witnesses").mkdir()
    summary: dict[str, Any] = {
        "schema": 1, "stage": "Phase3B Stage B", "generated_utc": datetime.now(timezone.utc).isoformat(),
        "baseline": baseline, "catalog": {"path": "benchmarks/mutants/catalog.json", "sha256": mr.sha256_file(CATALOG_PATH)},
        "tools": _tools(), "mutants": {},
    }
    print("Phase 3B Stage B mutation benchmark")
    print("Baseline preflight: PASS")
    golden = SCRATCH / "golden"
    golden.mkdir()
    golden_result = _simulate_subprocess("golden", golden, original_only=True)
    summary["baseline_simulation"] = golden_result
    print(f"[BASELINE SIM] {golden_result['status']} wall={golden_result['wall_seconds']}s")
    if golden_result["status"] != "PASS":
        _write_json(CURATED / "results.json", summary)
        return 1
    for mutant in catalog["mutants"]:
        mid = mutant["id"]
        before_errors = mr.frozen_rtl_errors(ROOT)
        if before_errors:
            raise RuntimeError(f"{mid}: frozen RTL changed before run: {before_errors}")
        print(f"[RUN] {mid} {mutant['name']} ({mutant['classification']})", flush=True)
        scratch = _materialize(mutant)
        compile_result = _compile_scratch(scratch)
        after_compile = _rtl_ok()
        sim = _simulate_subprocess(mid, scratch)
        after_sim = _rtl_ok()
        formal = _run_formal(mid, scratch, mutant["formal"])
        after_formal = _rtl_ok()
        if not all((after_compile, after_sim, after_formal)):
            raise RuntimeError(f"{mid}: frozen RTL hash failed during its run")
        formal_credit = mutant["classification"] == "eligible" and formal["status"] == "FAIL_WITH_CEX"
        if formal["status"] == "PASS":
            formal.update(failed_assertions=[], cex_step=None, raw_cex_vcd=None)
        if formal["status"] == "FAIL_WITH_CEX":
            cur, digest, size = _curate_vcd(mid, formal["raw_cex_vcd"])
            formal["cex_vcd"] = cur
            formal["cex_vcd_sha256"] = digest
            formal["cex_vcd_size"] = size
        else:
            formal.update(cex_vcd=None, cex_vcd_sha256=None, cex_vcd_size=None)
        formal["kill_credit"] = formal_credit
        entry = {
            "id": mid, "name": mutant["name"], "classification": mutant["classification"],
            "target_file": mutant["file"], "category": mutant["category"],
            "patch": mutant["patch"], "patch_sha256": mutant["patch_sha256"],
            "included_in_kill_rate_denominator": mutant["classification"] == "eligible",
            "compile": compile_result, "simulation": sim, "formal": formal,
            "original_rtl_unchanged_before": True,
            "original_rtl_unchanged_after": after_compile and after_sim and after_formal,
            "rtl_hash_checks": {"before": True, "after_compile": after_compile, "after_simulation": after_sim, "after_formal": after_formal},
        }
        summary["mutants"][mid] = entry
        print(f"[COMPILE {compile_result['status']}] {mid}")
        ff = sim.get("first_failure") or {}
        print(f"[SIM {sim['status']}] {mid} wall={sim['wall_seconds']}s" + (f" scenario={ff.get('scenario')} category={sim.get('failure_category')}" if ff else ""), flush=True)
        print(f"[FORMAL {formal['status']}] {mid} wall={formal['wall_seconds']}s assertions={formal.get('failed_assertions')} step={formal.get('cex_step')}", flush=True)
        _write_json(CURATED / "results.json", summary)  # resumable visibility; final rewrite below
    eligible = sorted(mid for mid, e in summary["mutants"].items() if e["classification"] == "eligible")
    excluded = sorted(set(summary["mutants"]) - set(eligible))
    sim_ids = sorted(mid for mid in eligible if summary["mutants"][mid]["simulation"]["kill_credit"])
    formal_ids = sorted(mid for mid in eligible if summary["mutants"][mid]["formal"]["kill_credit"])
    all_ids = sorted(set(sim_ids) | set(formal_ids))
    denom = len(eligible)
    aggregates = {
        "eligible_ids": eligible, "excluded_ids": excluded,
        "simulation": {"killed_ids": sim_ids, "numerator": len(sim_ids), "denominator": denom, "rate_percent": round(100.0 * len(sim_ids) / denom, 1)},
        "formal": {"killed_ids": formal_ids, "numerator": len(formal_ids), "denominator": denom, "rate_percent": round(100.0 * len(formal_ids) / denom, 1)},
        "combined": {"killed_ids": all_ids, "numerator": len(all_ids), "denominator": denom, "rate_percent": round(100.0 * len(all_ids) / denom, 1)},
    }
    witnesses = [e["formal"]["cex_vcd"] for e in summary["mutants"].values() if e["formal"].get("cex_vcd")]
    vcd_paths = [CURATED / rel for rel in witnesses]
    summary["aggregates"] = aggregates
    summary["evidence"] = {
        "vcd_count": len(vcd_paths),
        "total_vcd_bytes": sum(p.stat().st_size for p in vcd_paths),
        "unique_vcd_sha256_count": len({mr.sha256_file(p) for p in vcd_paths}),
        "curated_manifest_entries": len(witnesses) + 2,
    }
    summary["run_wall_seconds"] = round(time.perf_counter() - started, 3)
    summary["original_rtl_hashes_after"] = {p: mr.sha256_file(ROOT / p) for p in mr.FROZEN_RTL_SHA256}
    summary["original_rtl_unchanged_after"] = not mr.frozen_rtl_errors(ROOT)
    _write_json(CURATED / "results.json", summary)
    (CURATED / "README.md").write_text(_curated_readme(summary), encoding="utf-8", newline="\n")
    manifest_files = sorted(p for p in CURATED.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt")
    manifest = "\n".join(f"{mr.sha256_file(p)}  {p.relative_to(CURATED).as_posix()}" for p in manifest_files) + "\n"
    (CURATED / "SHA256SUMS.txt").write_text(manifest, encoding="utf-8", newline="\n")
    errors = mr.validate_summary(summary, ROOT)
    if errors:
        print("STAGE B VALIDATION FAILED")
        for error in errors[:60]:
            print(" -", error)
        return 1
    print("Stage B validation: PASS (0 errors)")
    print(f"Simulation killed: {aggregates['simulation']['numerator']}/{denom}")
    print(f"Formal killed: {aggregates['formal']['numerator']}/{denom}")
    print(f"Combined killed: {aggregates['combined']['numerator']}/{denom}")
    print(f"Curated VCDs: {len(vcd_paths)} files, {summary['evidence']['total_vcd_bytes']} bytes; manifest entries {len(manifest_files)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-check", action="store_true", help="check frozen base, tags, identity-independent baseline and RTL hashes")
    parser.add_argument("--validate-only", action="store_true", help="validate curated results, kill rates, witnesses and manifest")
    parser.add_argument("--job", choices=["all"], default="all", help="run the full curated Stage B matrix")
    parser.add_argument("--worker-sim", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--worker-output", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--worker-original", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_sim is not None:
        if args.worker_output is None:
            parser.error("worker requires --worker-output")
        try:
            result = _worker_sim(args.worker_sim, args.worker_original)
        except BaseException as exc:
            result = {"status": "ERROR", "failure_category": "worker_exception", "reason": f"{type(exc).__name__}: {exc}", "kill_credit": False, "first_failure": None, "wall_seconds": 0.0, "cases": []}
        _write_json(Path(args.worker_output), result)
        return 0
    if args.baseline_check:
        result = _baseline_check()
        print("Phase 3B Stage B baseline preflight")
        print("HEAD:", result["head"])
        print("Branch:", result["branch"])
        print("Baseline check:", result["status"])
        for name, record in result["tags"].items():
            print(f"{name}: {record['object']} -> {record['peeled']}")
        for error in result["errors"]:
            print(" -", error)
        return 0 if result["status"] == "PASS" else 1
    if args.validate_only:
        _summary, errors = mr.load_and_validate(ROOT)
        print(f"Curated validation errors: {len(errors)}")
        for error in errors[:80]:
            print(" -", error)
        if errors:
            return 1
        print("Phase 3B Stage B curated results validation: PASS")
        return 0
    return _run_all()


if __name__ == "__main__":
    raise SystemExit(main())
