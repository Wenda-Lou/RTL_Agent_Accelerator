#!/usr/bin/env python3
"""Post-route OpenSTA stress-sweep runner for SiliconPilot-V Phase 6A artifacts.

Runs parameterized post-route STA sweeps over the already-hardened Stage B
netlists and extracted SPEFs (no place-and-route re-run required) across all
official corners for both IHP SG13G2 (3 corners) and SKY130 HD (9 corners).

Outputs:
  <out_dir>/results.json   Full structured sweep records + critical thresholds
  <out_dir>/results.csv    Flat spreadsheet-friendly table
  <out_dir>/SUMMARY.md     Human-readable summary highlighting pass/fail cliffs
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DESIGN_NAME = "tt_um_wenda_siliconpilot"
CLOCK_PORT = "clk"
MAX_FANOUT = 10.0
SMOKE_TEST_POINT = ("sky130A", "max_ss_100C_1v60", "clock_period_scaled_io", "T=20ns")
SMOKE_EXPECTED = {
    "setup_ws_ns": 6.079202202593725,
    "hold_ws_ns": 0.9182806996936561,
    "max_slew_viols": 254,
    "max_cap_viols": 0,
    "max_fanout_viols": 0,
}

DEFAULT_IHP_CORNERS = [
    "nom_slow_1p08V_125C",
    "nom_typ_1p20V_25C",
    "nom_fast_1p32V_m40C",
]

DEFAULT_SKY_CORNERS = [
    "max_ss_100C_1v60",
    "nom_ss_100C_1v60",
    "min_ss_100C_1v60",
    "max_tt_025C_1v80",
    "nom_tt_025C_1v80",
    "min_tt_025C_1v80",
    "max_ff_n40C_1v95",
    "nom_ff_n40C_1v95",
    "min_ff_n40C_1v95",
]

PDK_SPECS: dict[str, dict[str, Any]] = {
    "ihp-sg13g2": {
        "corners": DEFAULT_IHP_CORNERS,
        "driving_cell": "sg13g2_buf_4",
        "driving_pin": "X",
        "clk_driving_cell": "sg13g2_buf_4",
        "clk_driving_pin": "X",
        "baseline_load_pf": 0.006,
        "baseline_transition_ns": 0.15,
        "max_transition_ns": None,
        "max_capacitance_pf": None,
        "lib_rel_dir": "ihp-sg13g2/libs.ref/sg13g2_stdcell/lib",
        "lib_pattern": "sg13g2_stdcell_{pvt}.lib",
    },
    "sky130A": {
        "corners": DEFAULT_SKY_CORNERS,
        "driving_cell": "sky130_fd_sc_hd__inv_2",
        "driving_pin": "Y",
        "clk_driving_cell": "sky130_fd_sc_hd__clkinv_2",
        "clk_driving_pin": "Y",
        "baseline_load_pf": 0.033442,
        "baseline_transition_ns": 0.15,
        "max_transition_ns": 0.75,
        "max_capacitance_pf": 0.2,
        "lib_rel_dir": "sky130A/libs.ref/sky130_fd_sc_hd/lib",
        "lib_pattern": "sky130_fd_sc_hd__{pvt}.lib",
    },
}


@dataclass(frozen=True)
class SweepPoint:
    axis: str
    label: str
    clock_period_ns: float
    derate_early: float
    derate_late: float
    clock_uncertainty_ns: float
    io_delay_ns: float
    io_delay_desc: str
    output_load_pf: float | None  # None -> use PDK baseline_load_pf


def build_sweep_points() -> list[SweepPoint]:
    points: list[SweepPoint] = []

    # 1. Clock period sweep (IO delay scales at baseline 20% of period).
    for period in (20.0, 15.0, 12.0, 10.0, 8.0, 7.0, 6.0, 5.0, 4.0):
        points.append(
            SweepPoint(
                axis="clock_period_scaled_io",
                label=f"T={period:g}ns",
                clock_period_ns=period,
                derate_early=0.95,
                derate_late=1.05,
                clock_uncertainty_ns=0.25,
                io_delay_ns=round(0.20 * period, 4),
                io_delay_desc="20%T",
                output_load_pf=None,
            )
        )

    # 2. Clock period sweep with fixed 4.0 ns I/O delay (reveals internal reg-to-reg cliff).
    for period in (15.0, 12.0, 10.0, 8.0, 7.0, 6.0, 5.0):
        points.append(
            SweepPoint(
                axis="clock_period_fixed_io",
                label=f"T={period:g}ns_io4ns",
                clock_period_ns=period,
                derate_early=0.95,
                derate_late=1.05,
                clock_uncertainty_ns=0.25,
                io_delay_ns=4.0,
                io_delay_desc="4.0ns",
                output_load_pf=None,
            )
        )

    # 3. OCV timing derate sweep at T=20 ns and T=10 ns.
    for period in (20.0, 10.0):
        for pct in (0, 5, 10, 15, 20, 25):
            early = round(1.0 - pct / 100.0, 4)
            late = round(1.0 + pct / 100.0, 4)
            points.append(
                SweepPoint(
                    axis=f"ocv_derate_T{int(period)}ns",
                    label=f"T={period:g}ns_derate±{pct}%",
                    clock_period_ns=period,
                    derate_early=early,
                    derate_late=late,
                    clock_uncertainty_ns=0.25,
                    io_delay_ns=round(0.20 * period, 4),
                    io_delay_desc="20%T",
                    output_load_pf=None,
                )
            )

    # 4. Clock uncertainty sweep at T=20 ns and T=10 ns.
    for period in (20.0, 10.0):
        for unc in (0.25, 0.50, 0.75, 1.00, 1.50, 2.00):
            points.append(
                SweepPoint(
                    axis=f"clock_uncertainty_T{int(period)}ns",
                    label=f"T={period:g}ns_unc={unc:.2f}ns",
                    clock_period_ns=period,
                    derate_early=0.95,
                    derate_late=1.05,
                    clock_uncertainty_ns=unc,
                    io_delay_ns=round(0.20 * period, 4),
                    io_delay_desc="20%T",
                    output_load_pf=None,
                )
            )

    # 5. Output load sweep at T=20 ns (stress max-slew / max-cap).
    for load_pf in (0.006, 0.015, 0.030, 0.050, 0.100):
        points.append(
            SweepPoint(
                axis="output_load_T20ns",
                label=f"T=20ns_load={load_pf:.3f}pF",
                clock_period_ns=20.0,
                derate_early=0.95,
                derate_late=1.05,
                clock_uncertainty_ns=0.25,
                io_delay_ns=4.0,
                io_delay_desc="20%T",
                output_load_pf=load_pf,
            )
        )

    # 6. Combined worst-case stress profiles at T=20 ns and T=10 ns.
    profiles = [
        ("moderate", 0.90, 1.10, 0.50, 0.25, 0.015),
        ("harsh", 0.85, 1.15, 1.00, 0.30, 0.030),
        ("extreme", 0.80, 1.20, 1.50, 0.35, 0.050),
    ]
    for period in (20.0, 10.0):
        for name, early, late, unc, io_frac, load_pf in profiles:
            points.append(
                SweepPoint(
                    axis=f"combined_T{int(period)}ns",
                    label=f"T={period:g}ns_{name}",
                    clock_period_ns=period,
                    derate_early=early,
                    derate_late=late,
                    clock_uncertainty_ns=unc,
                    io_delay_ns=round(io_frac * period, 4),
                    io_delay_desc=f"{int(round(io_frac * 100))}%T",
                    output_load_pf=load_pf,
                )
            )

    return points


def split_corner(corner: str) -> tuple[str, str]:
    """Split 'max_ss_100C_1v60' -> ('max', 'ss_100C_1v60')."""
    rc, pvt = corner.split("_", 1)
    return rc, pvt


def resolve_sdc_baseline(sdc_path: Path, pdk: str) -> dict[str, Any]:
    """Read driving cells, output load and DRV limits from final/sdc if present."""
    spec = dict(PDK_SPECS[pdk])
    if not sdc_path.is_file():
        return spec
    text = sdc_path.read_text(encoding="utf-8", errors="replace")
    load_match = re.search(r"set_load\s+-pin_load\s+([0-9.eE+-]+)", text)
    if load_match:
        sdc_load = float(load_match.group(1))
        # write_sdc rounds set_load to 4 decimals; retain the exact PDK baseline
        # when the SDC value is only its rounded representation.
        if abs(sdc_load - round(float(spec["baseline_load_pf"]), 4)) > 1e-9:
            spec["baseline_load_pf"] = sdc_load
    drv_pattern = re.compile(
        r"set_driving_cell\s+-lib_cell\s+(\S+)\s+-pin\s+\{?([^}\s]+)\}?"
        r"[^\n]*?\[get_ports\s+\{?([^}]+?)\}?\]"
    )
    data_cell_from_sdc = False
    for drv_match in drv_pattern.finditer(text):
        cell, pin, port = drv_match.group(1), drv_match.group(2), drv_match.group(3)
        if port == CLOCK_PORT:
            spec["clk_driving_cell"] = cell
            spec["clk_driving_pin"] = pin
        elif not data_cell_from_sdc:
            spec["driving_cell"] = cell
            spec["driving_pin"] = pin
            data_cell_from_sdc = True
    max_transition = re.search(
        r"set_max_transition\s+([0-9.eE+-]+)\s+\[current_design\]", text
    )
    if max_transition:
        spec["max_transition_ns"] = float(max_transition.group(1))
    max_capacitance = re.search(
        r"set_max_capacitance\s+([0-9.eE+-]+)\s+\[current_design\]", text
    )
    if max_capacitance:
        spec["max_capacitance_pf"] = float(max_capacitance.group(1))
    return spec


def parse_float_after(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text, re.IGNORECASE)
    return float(m.group(1)) if m else None


def parse_violator_counts(viol_text: str) -> dict[str, int]:
    """Count max_slew, max_cap, and max_fanout violator lines in OpenSTA output."""
    counts = {"max_slew_viols": 0, "max_cap_viols": 0, "max_fanout_viols": 0}
    section: str | None = None
    for raw_line in viol_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("max slew"):
            section = "max_slew_viols"
            continue
        if low.startswith("max capacitance"):
            section = "max_cap_viols"
            continue
        if low.startswith("max fanout"):
            section = "max_fanout_viols"
            continue
        if low.startswith(("pin ", "---", "max ")):
            continue
        if section is not None and "(VIOLATED)" in line:
            counts[section] += 1
    return counts


def parse_path_endpoints(rpt_text: str) -> tuple[str | None, str | None, float | None]:
    """Return the startpoint, endpoint and slack of the worst-slack path in a report."""
    best_start = None
    best_end = None
    best_slack = None
    startpoint = None
    endpoint = None
    for line in rpt_text.splitlines():
        s = line.strip()
        if s.startswith("Startpoint:"):
            startpoint = s.split(":", 1)[1].strip()
        elif s.startswith("Endpoint:"):
            endpoint = s.split(":", 1)[1].strip()
        elif "slack (" in s.lower():
            m = re.match(r"([+-]?[0-9.]+)\s+slack\s*\(", s, re.IGNORECASE)
            if m:
                slack = float(m.group(1))
                if best_slack is None or slack < best_slack:
                    best_start, best_end, best_slack = startpoint, endpoint, slack
    return best_start, best_end, best_slack


def run_one_point(
    sta_bin: str,
    tcl_script: Path,
    pdk: str,
    corner: str,
    spec: dict[str, Any],
    netlist_file: Path,
    spef_file: Path,
    lib_file: Path,
    point: SweepPoint,
    work_dir: Path,
    keep_output: bool = False,
) -> dict[str, Any]:
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{pdk}__{corner}__{point.axis}__{point.label}")
    out_prefix = work_dir / safe_label
    load_pf = spec["baseline_load_pf"] if point.output_load_pf is None else point.output_load_pf

    env = dict(os.environ)
    env.update(
        {
            "DESIGN_NAME": DESIGN_NAME,
            "LIB_FILE": str(lib_file),
            "NETLIST_FILE": str(netlist_file),
            "SPEF_FILE": str(spef_file),
            "CLOCK_PORT": CLOCK_PORT,
            "CLOCK_PERIOD": f"{point.clock_period_ns:.6f}",
            "CLOCK_TRANSITION": f"{spec['baseline_transition_ns']:.6f}",
            "CLOCK_UNCERT": f"{point.clock_uncertainty_ns:.6f}",
            "IO_DELAY_NS": f"{point.io_delay_ns:.6f}",
            "OUTPUT_LOAD_PF": f"{load_pf:.6f}",
            "DRIVING_CELL": spec["driving_cell"],
            "DRIVING_PIN": spec["driving_pin"],
            "CLK_DRIVING_CELL": spec["clk_driving_cell"],
            "CLK_DRIVING_PIN": spec["clk_driving_pin"],
            "DERATE_EARLY": f"{point.derate_early:.6f}",
            "DERATE_LATE": f"{point.derate_late:.6f}",
            "MAX_FANOUT": f"{MAX_FANOUT:.6f}",
            "MAX_TRANSITION": (
                "" if spec["max_transition_ns"] is None else f"{spec['max_transition_ns']:.6f}"
            ),
            "MAX_CAPACITANCE": (
                "" if spec["max_capacitance_pf"] is None else f"{spec['max_capacitance_pf']:.6f}"
            ),
            "OUT_PREFIX": str(out_prefix),
        }
    )

    t0 = time.monotonic()
    proc = subprocess.run(
        [sta_bin, "-no_init", "-no_splash", "-exit", str(tcl_script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    elapsed_s = round(time.monotonic() - t0, 3)

    summary_file = Path(f"{out_prefix}.summary.txt")
    max_file = Path(f"{out_prefix}.max.rpt")
    min_file = Path(f"{out_prefix}.min.rpt")
    viol_file = Path(f"{out_prefix}.viol.rpt")

    if proc.returncode != 0 or not summary_file.is_file():
        error_record = {
            "pdk": pdk,
            "corner": corner,
            "axis": point.axis,
            "label": point.label,
            "clock_period_ns": point.clock_period_ns,
            "freq_mhz": round(1000.0 / point.clock_period_ns, 3),
            "derate_early": point.derate_early,
            "derate_late": point.derate_late,
            "clock_uncertainty_ns": point.clock_uncertainty_ns,
            "io_delay_ns": point.io_delay_ns,
            "io_delay_desc": point.io_delay_desc,
            "output_load_pf": load_pf,
            "status": "error",
            "returncode": proc.returncode,
            "elapsed_s": elapsed_s,
            "stdout_tail": (proc.stdout or "")[-3000:],
            "stderr_tail": (proc.stderr or "")[-600:],
        }
        if keep_output:
            error_record["stdout"] = proc.stdout or ""
            error_record["stderr"] = proc.stderr or ""
        return error_record

    summary_text = summary_file.read_text(encoding="utf-8", errors="replace")
    max_text = max_file.read_text(encoding="utf-8", errors="replace") if max_file.is_file() else ""
    min_text = min_file.read_text(encoding="utf-8", errors="replace") if min_file.is_file() else ""
    viol_text = viol_file.read_text(encoding="utf-8", errors="replace") if viol_file.is_file() else ""

    setup_ws = parse_float_after(r"worst slack max\s+([+-]?[0-9.eE+-]+)", summary_text)
    if setup_ws is None:
        setup_ws = parse_float_after(r"worst slack\s+([+-]?[0-9.eE+-]+)", summary_text)
    hold_ws = parse_float_after(r"worst slack min\s+([+-]?[0-9.eE+-]+)", summary_text)
    wns = parse_float_after(r"wns\s+(?:max\s+)?([+-]?[0-9.eE+-]+)", summary_text)
    tns = parse_float_after(r"tns\s+(?:max\s+)?([+-]?[0-9.eE+-]+)", summary_text)

    max_start, max_end, max_rpt_slack = parse_path_endpoints(max_text)
    min_start, min_end, min_rpt_slack = parse_path_endpoints(min_text)
    if setup_ws is None:
        setup_ws = max_rpt_slack
    if hold_ws is None:
        hold_ws = min_rpt_slack

    viols = parse_violator_counts(viol_text)

    # Clean up bulky intermediate reports once parsed (keep summary only on failure).
    for fp in (summary_file, max_file, min_file, viol_file):
        try:
            fp.unlink()
        except OSError:
            pass

    setup_pass = setup_ws is not None and setup_ws >= 0.0
    hold_pass = hold_ws is not None and hold_ws >= 0.0
    drv_clean = (
        viols["max_slew_viols"] == 0
        and viols["max_cap_viols"] == 0
        and viols["max_fanout_viols"] == 0
    )

    record = {
        "pdk": pdk,
        "corner": corner,
        "axis": point.axis,
        "label": point.label,
        "clock_period_ns": point.clock_period_ns,
        "freq_mhz": round(1000.0 / point.clock_period_ns, 3),
        "derate_early": point.derate_early,
        "derate_late": point.derate_late,
        "clock_uncertainty_ns": point.clock_uncertainty_ns,
        "io_delay_ns": point.io_delay_ns,
        "io_delay_desc": point.io_delay_desc,
        "output_load_pf": load_pf,
        "status": "ok",
        "elapsed_s": elapsed_s,
        "setup_ws_ns": setup_ws,
        "hold_ws_ns": hold_ws,
        "wns_max_ns": wns,
        "tns_max_ns": tns,
        "max_slew_viols": viols["max_slew_viols"],
        "max_cap_viols": viols["max_cap_viols"],
        "max_fanout_viols": viols["max_fanout_viols"],
        "setup_pass": setup_pass,
        "hold_pass": hold_pass,
        "drv_clean": drv_clean,
        "setup_startpoint": max_start,
        "setup_endpoint": max_end,
        "hold_startpoint": min_start,
        "hold_endpoint": min_end,
    }
    if keep_output:
        record["stdout"] = proc.stdout or ""
        record["stderr"] = proc.stderr or ""
    return record


def write_summary_md(records: list[dict[str, Any]], out_path: Path) -> None:
    lines: list[str] = [
        "# Post-Route OpenSTA Stress Sweep Summary",
        "",
        f"Total evaluated points: **{len(records)}**",
        "",
    ]
    errors = [r for r in records if r["status"] != "ok"]
    if errors:
        lines.append(f"**Errors:** {len(errors)} points failed to execute.")
        lines.append("")

    # Per-PDK, per-axis worst corner summary
    pdks = sorted({r["pdk"] for r in records})
    for pdk in pdks:
        lines.append(f"## {pdk}")
        lines.append("")
        pdk_rows = [r for r in records if r["pdk"] == pdk and r["status"] == "ok"]
        axes = []
        for r in pdk_rows:
            if r["axis"] not in axes:
                axes.append(r["axis"])
        for axis in axes:
            lines.append(f"### `{axis}`")
            lines.append("")
            lines.append(
                "| Point | Worst Setup WS (ns) | Corner (Setup) | Worst Hold WS (ns) | Corner (Hold) | Max Slew Viols | Max Cap Viols | Status |"
            )
            lines.append("| --- | ---: | --- | ---: | --- | ---: | ---: | --- |")
            axis_rows = [r for r in pdk_rows if r["axis"] == axis]
            labels = []
            for r in axis_rows:
                if r["label"] not in labels:
                    labels.append(r["label"])
            for label in labels:
                grp = [r for r in axis_rows if r["label"] == label]
                ws_setup = min(grp, key=lambda x: x["setup_ws_ns"] if x["setup_ws_ns"] is not None else 1e9)
                ws_hold = min(grp, key=lambda x: x["hold_ws_ns"] if x["hold_ws_ns"] is not None else 1e9)
                max_slew = max(r["max_slew_viols"] for r in grp)
                max_cap = max(r["max_cap_viols"] for r in grp)
                s_pass = ws_setup["setup_pass"]
                h_pass = ws_hold["hold_pass"]
                tag = "PASS" if (s_pass and h_pass and max_slew == 0 and max_cap == 0) else (
                    "FAIL_HOLD" if not h_pass else (
                        "FAIL_SETUP" if not s_pass else "WARN_DRV"
                    )
                )
                lines.append(
                    f"| {label} | {ws_setup['setup_ws_ns']:.4f} | `{ws_setup['corner']}` | "
                    f"{ws_hold['hold_ws_ns']:.4f} | `{ws_hold['corner']}` | "
                    f"{max_slew} | {max_cap} | **{tag}** |"
                )
            lines.append("")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OpenSTA post-route stress sweep.")
    parser.add_argument("--ihp-dir", type=Path, help="Stage B IHP artifact root (contains runs/wokwi/final).")
    parser.add_argument("--sky-dir", type=Path, help="Stage B SKY130 artifact root (contains runs/wokwi/final).")
    parser.add_argument("--ihp-pdk-root", type=Path, help="IHP PDK root (parent of ihp-sg13g2/).")
    parser.add_argument("--sky-pdk-root", type=Path, help="SKY130 PDK root (parent of sky130A/).")
    parser.add_argument("--pdks", nargs="+", choices=["ihp-sg13g2", "sky130A"], default=["ihp-sg13g2", "sky130A"])
    parser.add_argument("--out-dir", type=Path, default=Path("reports/generated/sta_stress_sweep"))
    parser.add_argument("--sta-bin", default=shutil.which("sta") or "sta")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, os.cpu_count() or 1)))
    parser.add_argument("--dry-run", action="store_true", help="Print sweep matrix and exit without running OpenSTA.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run only the SKY130 max_ss_100C_1v60 T=20ns baseline point and dump full OpenSTA output.",
    )
    args = parser.parse_args()

    tcl_script = Path(__file__).resolve().parent / "sta_stress_sweep.tcl"
    points = build_sweep_points()

    if args.dry_run:
        if args.smoke_test:
            print(f"Dry run (smoke test): 1 evaluation at {SMOKE_TEST_POINT}")
            return 0
        total = sum(len(PDK_SPECS[p]["corners"]) * len(points) for p in args.pdks)
        print(f"Dry run: {len(args.pdks)} PDKs, {len(points)} points/corner, {total} total evaluations")
        for p in args.pdks:
            print(f"  {p}: {len(PDK_SPECS[p]['corners'])} corners -> {PDK_SPECS[p]['corners']}")
        axes: dict[str, int] = {}
        for pt in points:
            axes[pt.axis] = axes.get(pt.axis, 0) + 1
        for ax, cnt in axes.items():
            print(f"  axis {ax}: {cnt} points")
        return 0

    if not tcl_script.is_file():
        print(f"ERROR: missing TCL script: {tcl_script}", file=sys.stderr)
        return 2
    if args.smoke_test and "sky130A" not in args.pdks:
        print("ERROR: --smoke-test requires sky130A in --pdks", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = args.out_dir / "_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)

    tasks: list[tuple[str, str, dict[str, Any], Path, Path, Path, SweepPoint]] = []
    for pdk in args.pdks:
        art_dir = args.ihp_dir if pdk == "ihp-sg13g2" else args.sky_dir
        pdk_root = args.ihp_pdk_root if pdk == "ihp-sg13g2" else args.sky_pdk_root
        if art_dir is None or pdk_root is None:
            print(f"ERROR: missing artifact/PDK root for {pdk}", file=sys.stderr)
            return 2
        final_dir = art_dir / "runs" / "wokwi" / "final"
        netlist = final_dir / "nl" / f"{DESIGN_NAME}.nl.v"
        sdc = final_dir / "sdc" / f"{DESIGN_NAME}.sdc"
        if not netlist.is_file():
            print(f"ERROR: missing netlist: {netlist}", file=sys.stderr)
            return 2
        spec = resolve_sdc_baseline(sdc, pdk)
        for corner in spec["corners"]:
            rc, pvt = split_corner(corner)
            spef = final_dir / "spef" / rc / f"{DESIGN_NAME}.{rc}.spef"
            lib = pdk_root / spec["lib_rel_dir"] / spec["lib_pattern"].format(pvt=pvt)
            if not spef.is_file():
                print(f"ERROR: missing SPEF: {spef}", file=sys.stderr)
                return 2
            if not lib.is_file():
                print(f"ERROR: missing Liberty: {lib}", file=sys.stderr)
                return 2
            for pt in points:
                if args.smoke_test and (pdk, corner, pt.axis, pt.label) != SMOKE_TEST_POINT:
                    continue
                tasks.append((pdk, corner, spec, netlist, spef, lib, pt))

    if args.smoke_test and len(tasks) != 1:
        print(f"ERROR: smoke test expected exactly 1 evaluation, got {len(tasks)}", file=sys.stderr)
        return 2
    print(f"Starting OpenSTA post-route stress sweep: {len(tasks)} evaluations (jobs={args.jobs})")
    t_start = time.monotonic()
    records: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = [
            pool.submit(
                run_one_point,
                args.sta_bin,
                tcl_script,
                pdk,
                corner,
                spec,
                netlist,
                spef,
                lib,
                pt,
                work_dir,
                keep_output=args.smoke_test,
            )
            for (pdk, corner, spec, netlist, spef, lib, pt) in tasks
        ]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            rec = fut.result()
            records.append(rec)
            done += 1
            if done % 50 == 0 or done == len(tasks):
                print(f"  progress: {done}/{len(tasks)} ({time.monotonic() - t_start:.1f}s)")

    records.sort(key=lambda r: (r["pdk"], r["axis"], r["clock_period_ns"], r["label"], r["corner"]))

    json_path = args.out_dir / "results.json"
    csv_path = args.out_dir / "results.csv"
    md_path = args.out_dir / "SUMMARY.md"

    payload = {
        "schema": 1,
        "design": DESIGN_NAME,
        "total_evaluations": len(records),
        "error_count": sum(1 for r in records if r["status"] != "ok"),
        "wall_seconds": round(time.monotonic() - t_start, 3),
        "records": records,
    }
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    csv_fields = [
        "pdk", "corner", "axis", "label", "clock_period_ns", "freq_mhz",
        "derate_early", "derate_late", "clock_uncertainty_ns", "io_delay_ns",
        "io_delay_desc", "output_load_pf", "status", "setup_ws_ns", "hold_ws_ns",
        "wns_max_ns", "tns_max_ns", "max_slew_viols", "max_cap_viols",
        "max_fanout_viols", "setup_pass", "hold_pass", "drv_clean", "elapsed_s",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)

    write_summary_md(records, md_path)

    try:
        work_dir.rmdir()
    except OSError:
        pass

    err_count = payload["error_count"]
    print(f"Done in {payload['wall_seconds']}s: {len(records)} records, {err_count} errors")
    if err_count:
        first_error = next(r for r in records if r["status"] != "ok")
        print("First error stdout tail:")
        print(first_error.get("stdout_tail", ""))
        print("First error stderr tail:")
        print(first_error.get("stderr_tail", ""))
    print(f"  JSON: {json_path}")
    print(f"  CSV:  {csv_path}")
    print(f"  MD:   {md_path}")
    smoke_ok = True
    if args.smoke_test:
        rec = records[0]
        print("=" * 72)
        print("SMOKE TEST: full OpenSTA stdout")
        print(rec.get("stdout", ""))
        print("SMOKE TEST: full OpenSTA stderr")
        print(rec.get("stderr", ""))
        print("SMOKE TEST: parsed result")
        print(
            json.dumps(
                {
                    k: rec.get(k)
                    for k in (
                        "status",
                        "pdk",
                        "corner",
                        "axis",
                        "label",
                        "setup_ws_ns",
                        "hold_ws_ns",
                        "max_slew_viols",
                        "max_cap_viols",
                        "max_fanout_viols",
                        "setup_startpoint",
                        "setup_endpoint",
                        "hold_startpoint",
                        "hold_endpoint",
                        "elapsed_s",
                        "returncode",
                    )
                },
                indent=2,
            )
        )
        smoke_ok = rec.get("status") == "ok"
        if smoke_ok:
            print("SMOKE TEST: baseline cross-check against Phase 6A Stage B")
            for key in ("setup_ws_ns", "hold_ws_ns"):
                expected = SMOKE_EXPECTED[key]
                actual = rec.get(key)
                match = actual is not None and abs(actual - expected) <= 0.0005
                print(
                    f"  {key}: official={expected:.6f} smoke="
                    f"{'None' if actual is None else f'{actual:.6f}'} "
                    f"delta={'n/a' if actual is None else f'{actual - expected:+.6f}'} match={match}"
                )
                smoke_ok = smoke_ok and match
            for key in ("max_slew_viols", "max_cap_viols", "max_fanout_viols"):
                match = rec.get(key) == SMOKE_EXPECTED[key]
                print(f"  {key}: official={SMOKE_EXPECTED[key]} smoke={rec.get(key)} match={match}")
                smoke_ok = smoke_ok and match
        print(f"SMOKE BASELINE MATCH: {'YES' if smoke_ok else 'NO'}")
        return 0 if smoke_ok else 1
    return 1 if err_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
