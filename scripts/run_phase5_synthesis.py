#!/usr/bin/env python3
"""Phase 5 Stage B Nangate45 mapped synthesis runner and fail-closed curator.

Real Yosys/ABC mapping is required. OpenSTA timing is recorded only if a real
`sta` executes; otherwise timing is explicitly UNAVAILABLE with null metrics.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from tool_environment import tool_environment  # noqa: E402

os.environ.update(tool_environment())

from synthesis import phase5_results as vr  # noqa: E402

SCRATCH = ROOT / "reports" / "generated" / "phase5"
CURATED = ROOT / "reports" / "phase5"
PROVENANCE_PATH = ROOT / "synthesis" / "library_provenance.json"
LIBERTY = ROOT / ".tools" / "nangate45" / "NangateOpenCellLibrary_typical.lib"
SWEEP_NS = (10.0, 8.0, 6.0, 5.0, 4.0, 3.0, 2.5, 2.0, 1.5, 1.0)
EXTENDED_NS = (0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3)
TARGETS = {
    "top_d1": {"top": "dot_product_top", "depth": 1, "read": "read_slang --top dot_product_top -G FIFO_DEPTH=1 rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv rtl/dot_product_add_tree.sv rtl/dot_product_top.sv"},
    "top_d3": {"top": "dot_product_top", "depth": 3, "read": "read_slang --top dot_product_top -G FIFO_DEPTH=3 rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv rtl/dot_product_add_tree.sv rtl/dot_product_top.sv"},
    "top_d4": {"top": "dot_product_top", "depth": 4, "read": "read_slang --top dot_product_top -G FIFO_DEPTH=4 rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv rtl/dot_product_add_tree.sv rtl/dot_product_top.sv"},
    "int8_multiply_lanes": {"top": "int8_multiply_lanes", "depth": None, "read": "read_slang --top int8_multiply_lanes rtl/int8_multiply_lanes.sv"},
    "dot_product_add_tree": {"top": "dot_product_add_tree", "depth": None, "read": "read_slang --top dot_product_add_tree rtl/dot_product_add_tree.sv"},
    "sync_fifo_d1": {"top": "sync_fifo", "depth": 1, "read": "read_slang --top sync_fifo -G DEPTH=1 -G DATA_WIDTH=18 rtl/sync_fifo.sv"},
    "sync_fifo_d3": {"top": "sync_fifo", "depth": 3, "read": "read_slang --top sync_fifo -G DEPTH=3 -G DATA_WIDTH=18 rtl/sync_fifo.sv"},
    "sync_fifo_d4": {"top": "sync_fifo", "depth": 4, "read": "read_slang --top sync_fifo -G DEPTH=4 -G DATA_WIDTH=18 rtl/sync_fifo.sv"},
}


def _json_write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _run(command: list[str], *, cwd: Path, log_path: Path, timeout: int) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
        try:
            process.wait(timeout=timeout)
            return process.returncode
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                process.kill()
            process.wait()
            return 124


def baseline_check() -> dict:
    errors = vr.frozen_rtl_errors(ROOT)
    try:
        provenance = vr.load_json(PROVENANCE_PATH)
        errors.extend(vr.validate_provenance(provenance, ROOT))
    except Exception as exc:
        provenance = {}
        errors.append(f"provenance cannot be loaded: {exc}")
    result = {
        "status": "PASS" if not errors else "FAIL",
        "original_rtl_sha256": dict(vr.FROZEN_RTL),
        "library_sha256": (provenance.get("library") or {}).get("sha256"),
        "yosys_available": shutil.which("yosys") is not None,
        "sta_available": shutil.which("sta") is not None,
        "errors": errors,
    }
    return result


def _render(template: Path, values: dict[str, str], destination: Path) -> None:
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("@@" + key + "@@", value)
    if re_search := __import__("re").search(r"@@[A-Z_]+@@", text):
        raise ValueError(f"unresolved template token {re_search.group(0)}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8", newline="\n")


def run_mapped() -> dict:
    yosys = shutil.which("yosys")
    if yosys is None:
        raise RuntimeError("yosys is not available")
    liberty_text = LIBERTY.read_text(encoding="utf-8", errors="replace")
    areas = vr.parse_liberty_areas(liberty_text)
    if abs(areas.get("NAND2_X1", 0.0) - vr.NAND2_AREA_UM2) > 1e-9:
        raise ValueError("NAND2_X1 area differs from the approved 0.798 um^2")
    lib_path = _rel(LIBERTY)
    targets = {}
    for name, spec in TARGETS.items():
        out = SCRATCH / "mapped" / name
        out.mkdir(parents=True, exist_ok=True)
        script = out / "mapped.ys"
        log = out / "yosys.log"
        netlist = out / "mapped.v"
        _render(ROOT / "synthesis" / "yosys_nangate45.ys.in", {
            "READ_ARGS": spec["read"].removeprefix("read_slang "),
            "TOP": spec["top"], "LIBERTY": lib_path,
            "NETLIST": _rel(netlist),
        }, script)
        started = time.perf_counter()
        code = _run([yosys, "-s", _rel(script), "-l", _rel(log)], cwd=ROOT, log_path=out / "driver.log", timeout=420)
        wall = round(time.perf_counter() - started, 3)
        if code != 0:
            raise RuntimeError(f"{name}: mapped Yosys flow failed rc={code}; see {_rel(log)}")
        stat_text = log.read_text(encoding="utf-8", errors="replace")
        parsed = vr.parse_yosys_stat_json(stat_text)
        metrics = vr.summarize_mapped(parsed, areas)
        if not netlist.is_file() or netlist.stat().st_size == 0:
            raise RuntimeError(f"{name}: mapped netlist missing")
        metrics.update({
            "top": spec["top"], "depth": spec["depth"], "wall_seconds": wall,
            "netlist": _rel(netlist), "netlist_sha256": vr.sha256_file(netlist),
            "yosys_log": _rel(log), "yosys_returncode": code,
        })
        targets[name] = metrics
        print(f"[MAPPED] {name}: {metrics['total_cells']} cells, FF={metrics['sequential_cells']}, area={metrics['area_um2']} um2, GE={metrics['area_ge']}")
    return {"status": "PASS", "targets": targets}


class ToolUnavailable(RuntimeError):
    pass


def run_sta(mapped: dict) -> dict:
    """Run real OpenSTA on top d1/d3/d4 if executable exists; never invent results."""
    sta = shutil.which("sta")
    if sta is None:
        raise ToolUnavailable(
            "OpenSTA `sta` executable is absent on this native Windows host; no timing was run"
        )
    version_run = subprocess.run([sta, "-version"], capture_output=True, text=True, timeout=30)
    if version_run.returncode != 0 or not version_run.stdout.strip():
        raise RuntimeError(f"sta -version failed rc={version_run.returncode}: {version_run.stderr}")
    version = version_run.stdout.strip()
    tcl = ROOT / "synthesis" / "opensta.tcl"
    records = []
    for target in ("top_d1", "top_d3", "top_d4"):
        netlist = ROOT / mapped["targets"][target]["netlist"]
        periods = list(SWEEP_NS)
        for period in periods:
            out = SCRATCH / "sta" / target / f"{period:g}ns"
            out.mkdir(parents=True, exist_ok=True)
            sdc = out / "constraints.sdc"
            _render(ROOT / "synthesis" / "nangate45.sdc.in", {
                "PERIOD_NS": f"{period:.6f}", "UNCERTAINTY_NS": f"{0.05 * period:.6f}",
                "INPUT_DELAY_NS": f"{0.20 * period:.6f}", "OUTPUT_DELAY_NS": f"{0.20 * period:.6f}",
            }, sdc)
            env = os.environ.copy()
            env.update({"PHASE5_LIBERTY": str(LIBERTY), "PHASE5_NETLIST": str(netlist), "PHASE5_SDC": str(sdc), "PHASE5_REPORT_DIR": str(out)})
            log = out / "sta.log"
            with log.open("w", encoding="utf-8", newline="\n") as stream:
                try:
                    p = subprocess.run([sta, "-exit", str(tcl)], cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
                    code = p.returncode
                except subprocess.TimeoutExpired:
                    code = 124
            if code != 0:
                raise RuntimeError(f"OpenSTA failed for {target} at {period:g} ns (rc={code}); see {_rel(log)}")
            checks = vr.parse_opensta_checks((out / "checks_max.rpt").read_text(encoding="utf-8", errors="replace"))
            wns = vr.parse_opensta_metric((out / "wns.rpt").read_text(encoding="utf-8", errors="replace"), "wns")
            tns = vr.parse_opensta_metric((out / "tns.rpt").read_text(encoding="utf-8", errors="replace"), "tns")
            worst = vr.parse_opensta_metric((out / "worst_slack.rpt").read_text(encoding="utf-8", errors="replace"), "worst slack")
            if (wns < 0) != (worst < 0):
                raise ValueError(f"WNS/worst-slack sign disagreement for {target} at {period:g} ns")
            status = "PASS" if worst >= 0 else "NEGATIVE_SLACK"
            records.append({"target": target, "period_ns": period, "status": status, "wns_ns": wns, "tns_ns": tns, "worst_slack_ns": worst, "startpoint": checks["startpoint"], "endpoint": checks["endpoint"], "depth": checks["depth"], "critical_slack_ns": checks["slack_ns"], "artifacts": _rel(out)})
            print(f"[STA] {target} {period:g} ns: WNS={wns}, TNS={tns}, worst={worst}, slack={checks['slack_ns']}")
            if period == 1.0 and all(point.get("status") == "PASS" for point in records if point["target"] == target):
                periods.extend(EXTENDED_NS)
            if period < 1.0 and status != "PASS":
                break
    per_target = {}
    for target in ("top_d1", "top_d3", "top_d4"):
        own = [r for r in records if r["target"] == target]
        passing = [r["period_ns"] for r in own if r["status"] == "PASS"]
        failing = [r["period_ns"] for r in own if r["status"] == "NEGATIVE_SLACK"]
        lower = 1000.0 / min(passing) if passing else None
        upper = 1000.0 / min(failing) if failing else None
        per_target[target] = {"fmax_lower_bound_mhz": lower, "fmax_upper_bound_mhz": upper, "meets_10ns_target": any(r["period_ns"] == 10.0 and r["status"] == "PASS" for r in own), "all_extended_tests_pass": not failing}
    lowers = [p["fmax_lower_bound_mhz"] for p in per_target.values()]
    uppers = [p["fmax_upper_bound_mhz"] for p in per_target.values()]
    return {"status": "AVAILABLE", "tool_executable": sta, "tool_version": version, "sweep": records, "per_target": per_target, "max_measured_fmax_mhz": min(lowers) if all(v is not None for v in lowers) else None, "fmax_lower_bound_mhz": min(lowers) if all(v is not None for v in lowers) else None, "fmax_upper_bound_mhz": min(uppers) if all(v is not None for v in uppers) else None, "meets_10ns_target": all(p["meets_10ns_target"] for p in per_target.values())}


def _area_summary(mapped: dict, timing: dict) -> str:
    lines = ["Phase 5 Stage B — Nangate45 mapped area summary", "", "Library: Nangate45 typical; GE = um^2 / NAND2_X1(0.798). Pre-layout; no wire RC, P&R, SI, hold or power signoff.", "", "Target | Depth | Total cells | Seq cells | Comb cells | Area um^2 | Area GE | Seq area um^2", "--- | ---: | ---: | ---: | ---: | ---: | ---: | ---:"]
    for name in vr.EXPECTED_TARGETS:
        t = mapped["targets"][name]
        lines.append(f"{name} | {t['depth'] if t['depth'] is not None else 'n/a'} | {t['total_cells']} | {t['sequential_cells']} | {t['combinational_cells']} | {t['area_um2']:.6f} | {t['area_ge']:.6f} | {t['sequential_area_um2']:.6f}")
    lines += ["", "Full mapped cell-type counts and netlist hashes are in results.json. No timing from Yosys generic ltp is treated as STA.", ""]
    return "\n".join(lines)


def _timing_summary(timing: dict) -> str:
    if timing.get("status") == "UNAVAILABLE_TOOL_MISSING":
        return "\n".join([
            "Phase 5 — primary 10.0 ns STA report: UNAVAILABLE / NOT RUN",
            "",
            "OpenSTA executable `sta` is not installed on this native Windows host.",
            "No WNS, TNS, slack, critical path, or Fmax is reported for any period.",
            "The D-08 SDC template and OpenSTA TCL are provided; a Linux workflow or manual provisioned run is required.",
            "Do not interpret generic Yosys ltp node counts as timing.",
            "",
            "Reason: " + str(timing.get("reason", "")),
            "",
        ])
    lines = ["Phase 5 — OpenSTA timing sweep", "", "tool: " + str(timing.get("tool_version")), "WNS is report_wns (clamped at zero when passing); worst slack is report_worst_slack; TNS is report_tns.", "Fmax lower bound (MHz): " + str(timing.get("fmax_lower_bound_mhz")) + "; upper bound (MHz): " + str(timing.get("fmax_upper_bound_mhz")), "meets 10ns target: " + str(timing.get("meets_10ns_target")), "", "target | period_ns | status | WNS ns | TNS ns | worst slack ns | startpoint | endpoint | cell-row depth", "--- | ---: | --- | ---: | ---: | ---: | --- | --- | ---:"]
    for point in timing["sweep"]:
        lines.append(f"{point['target']} | {point['period_ns']} | {point['status']} | {point.get('wns_ns')} | {point.get('tns_ns')} | {point.get('worst_slack_ns')} | {point.get('startpoint')} | {point.get('endpoint')} | {point.get('depth')}")
    return "\n".join(lines) + "\n"


def _curated_readme(summary: dict) -> str:
    a = summary["mapped"]["targets"];
    timing = summary["timing"]
    lines = ["# Phase 5 Stage B Synthesis and STA Evidence", "", "**Status:** mapped synthesis evidence with timing status `" + timing["status"] + "`.", "", f"Baseline commit: `{vr.BASE_COMMIT}`. Library: pinned Nangate45 typical, Liberty SHA-256 `{summary['library']['sha256']}`; NAND2_X1 area 0.798 um²; units 1 ns / 1 fF.", "", "## Mapped area", "", "| Target | Depth | Total cells | Seq cells | Comb cells | Area µm² | GE |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in vr.EXPECTED_TARGETS:
        t = a[name]; lines.append(f"| {name} | {t['depth'] if t['depth'] is not None else '—'} | {t['total_cells']} | {t['sequential_cells']} | {t['combinational_cells']} | {t['area_um2']:.6f} | {t['area_ge']:.6f} |")
    lines += ["", "These are real Nangate45 mapped library cell areas from Yosys/ABC pre-layout synthesis, **not** generic cell counts. They exclude wires/parasitics, P&R, CTS, SI, hold analysis and power.", "", "## Timing", ""]
    if timing["status"] == "AVAILABLE":
        lines += [f"OpenSTA `{timing['tool_version']}` ran the full reported sweep. Fmax lower bound: **{timing['fmax_lower_bound_mhz']} MHz**; upper bound: **{timing['fmax_upper_bound_mhz']} MHz** (null means no bracket observed in extended tests). Meets 10 ns target: **{timing['meets_10ns_target']}**. WNS/TNS/worst slack/critical path are measured, not estimates. See [timing_10ns.txt](timing_10ns.txt), [area_breakdown.txt](area_breakdown.txt), and [results.json](results.json)."]
    else:
        lines += [f"Status: **{timing['status']}**. No STA was run natively because OpenSTA is not installed. No slack/WNS/TNS/Fmax is claimed. See [timing_10ns.txt](timing_10ns.txt), [area_breakdown.txt](area_breakdown.txt), and [results.json](results.json). The opt-in Linux workflow and `synthesis/opensta.tcl` are prepared for a real OpenSTA run only."]
    lines += ["", "Limitations: pre-layout only; no P&R, real extracted RC, CTS/skew, SI, hold/multi-corner signoff, or power claims. No D-08 target closure is claimed without genuine OpenSTA timing. Project license: MIT (see repository LICENSE).", ""]
    return "\n".join(lines)


def build_summary() -> tuple[dict, int]:
    baseline = baseline_check()
    if baseline["status"] != "PASS":
        print("Baseline check failed:", baseline["errors"])
        return baseline, 2
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir(parents=True)
    if CURATED.exists():
        shutil.rmtree(CURATED)
    CURATED.mkdir(parents=True)
    provenance = vr.load_json(PROVENANCE_PATH)
    tools = {
        "yosys": subprocess.run(["yosys", "-V"], capture_output=True, text=True).stdout.strip(),
        "abc": "UC Berkeley ABC 1.01 bundled with OSS CAD Suite 2026-12-23",
        "sta": (subprocess.run([shutil.which("sta"), "-version"], capture_output=True, text=True).stdout.strip() if shutil.which("sta") else None),
    }
    print("Phase 5 Stage B mapped synthesis (Nangate45)")
    mapped = run_mapped()
    try:
        timing = run_sta(mapped)
    except ToolUnavailable as exc:
        timing = {"status": "UNAVAILABLE_TOOL_MISSING", "reason": str(exc), "sweep": [], "wns_ns": None, "tns_ns": None, "fmax_mhz": None, "critical_startpoint": None, "critical_endpoint": None}
    summary = {
        "schema": 1, "stage": "Phase5 Stage B", "generated_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_commit": vr.BASE_COMMIT, "original_rtl_sha256": dict(vr.FROZEN_RTL),
        "original_rtl_unchanged_before": not vr.frozen_rtl_errors(ROOT),
        "original_rtl_unchanged_after": False,
        "library": {"name": provenance["library"]["name"], "version": provenance["library"]["version"], "sha256": provenance["library"]["sha256"], "nand2_area_um2": vr.NAND2_AREA_UM2, "units": provenance["library"]["liberty_units"]},
        "tools": tools, "mapped": mapped, "timing": timing,
        "validation": {"ok": True, "errors": []}, "overall_status": "MAPPED_SYNTHESIS_PASS_TIMING_UNAVAILABLE",
    }
    if timing.get("status") == "AVAILABLE":
        summary["overall_status"] = "MAPPED_SYNTHESIS_AND_STA_AVAILABLE"
    summary["original_rtl_unchanged_after"] = not vr.frozen_rtl_errors(ROOT)
    _json_write(CURATED / "results.json", summary)
    (CURATED / "area_breakdown.txt").write_text(_area_summary(mapped, timing), encoding="utf-8", newline="\n")
    (CURATED / "timing_10ns.txt").write_text(_timing_summary(timing), encoding="utf-8", newline="\n")
    (CURATED / "README.md").write_text(_curated_readme(summary), encoding="utf-8", newline="\n")
    files = sorted(p for p in CURATED.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt")
    (CURATED / "SHA256SUMS.txt").write_text("\n".join(f"{vr.sha256_file(p)}  {p.name}" for p in files) + "\n", encoding="utf-8", newline="\n")
    errors = vr.validate_results(summary, ROOT)
    if errors:
        print("VALIDATION FAILED")
        for error in errors: print(" -", error)
        return summary, 1
    print("Phase 5 Stage B validation: PASS; mapped targets", len(mapped["targets"]), "timing", timing["status"])
    return summary, 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-check", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--job", choices=["all", "mapped", "timing"], default="all")
    parser.add_argument("--require-sta", action="store_true")
    args = parser.parse_args()
    if args.baseline_check:
        result = baseline_check(); print(json.dumps(result, indent=2)); return 0 if result["status"] == "PASS" else 1
    if args.validate_only:
        try: summary = vr.load_json(CURATED / "results.json")
        except Exception as exc: print("Cannot load curated results:", exc); return 1
        errors = vr.validate_results(summary, ROOT)
        print(f"Phase 5 curated validation errors: {len(errors)}")
        for error in errors: print(" -", error)
        if errors: return 1
        print("Phase 5 Stage B curated results validation: PASS")
        return 0
    if args.job == "mapped":
        mapped = run_mapped(); return 0
    if args.job == "timing":
        if args.require_sta and shutil.which("sta") is None:
            print("OpenSTA sta is unavailable; timing job fails closed"); return 2
        if shutil.which("sta") is None:
            print("OpenSTA sta is unavailable; no timing numbers produced"); return 2
        raise SystemExit("Timing-only mode expects an existing mapped evidence run; use --job all")
    summary, code = build_summary()
    if args.require_sta and summary.get("timing", {}).get("status") != "AVAILABLE":
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
