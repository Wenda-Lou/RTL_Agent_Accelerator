#!/usr/bin/env python3
"""Prepare and run Phase 6C H-03 post-route gate-level simulation.

The actual GLS is always run inside the pinned LibreLane Linux container by
``.github/workflows/ihp-h03-gls.yml``.  This host-side script has two
subcommands:

* ``prepare``: verify the downloaded H-03 artifact and the pinned IHP Verilog
  models, then stage a small provenance-checked input bundle.
* ``run``: verify the staged bundle, build Icarus for zero-delay or SDF mode,
  run the pure pin-level cocotb suite, and summarize simulator/SDF diagnostics.

No command here launches LibreLane hardening or changes any design source.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
for candidate in (str(ROOT), str(SCRIPTS_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

H03_RUN_ID = "53237875009"
H03_RUN_URL = "https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53237875009"
H03_ARTIFACT_NAME = "phase6a-B-02-ihp-sg13g2-raw"
H03_WORKFLOW_COMMIT = "c05aca84853cb991824b22195b54fa68132f2a4d"
H03_GDS_SHA256 = "0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a"
H03_NETLIST_SHA256 = "c5778bc1473793a07e3593ae1a50a0da785d2a6f982a69a8baff97612ea8e323"
H03_SDF_SHA256 = {
    "nom_fast_1p32V_m40C": "2806c3af1b6eec689aab7645a06776c4677bef64547e8db82c208af84cd82d6d",
    "nom_typ_1p20V_25C": "7ea8efb325ded61925b44525308b4457cadd924241edb7d9d5cd2c7bc44388e1",
    "nom_slow_1p08V_125C": "7e2eb13881abec55a3399087784a7e4a38615174d6194c081141b7cb15c18446",
}
IHP_PDK_COMMIT = "e73adb4045731ddec21634146d536380057f6a26"
IHP_STDCELL_VERILOG_SHA256 = "ec69a3e404d24fad3fb27e6acd847b6a627c1af9af9522847dc8377a1563d5c8"
IHP_UDP_VERILOG_SHA256 = "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055"
HDL_TOPLEVEL = "h03_gls_top"
NETLIST_MODULE = "tt_um_wenda_siliconpilot"
SIMULATOR = "icarus"
CLOCK_PERIOD_NS = 20.0
SDF_SELECTION = "typ"
TIMING_BUILD_ARGS = ["-gspecify", "-ginterconnect", "-T", SDF_SELECTION]
ZERO_DELAY_BUILD_ARGS = ["-gno-specify"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise SystemExit(f"missing {label}: {path}")


def _require_hash(path: Path, expected: str, label: str) -> str:
    _require_file(path, label)
    actual = _sha256(path)
    if actual != expected:
        raise SystemExit(
            f"{label} SHA-256 mismatch: actual={actual}, expected={expected}"
        )
    return actual


def _load_json(path: Path) -> Any:
    _require_file(path, "JSON file")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _netlist_header(text: str) -> str:
    match = re.search(r"\bmodule\s+" + re.escape(NETLIST_MODULE) + r"\b", text)
    if not match:
        raise ValueError(f"netlist does not define module {NETLIST_MODULE}")
    end = text.find(");", match.start())
    if end < 0:
        raise ValueError("could not find the netlist module port terminator")
    return text[match.start() : end + 2]


def _netlist_contract(text: str) -> dict[str, Any]:
    header = _netlist_header(text)
    left = header.find("(")
    right = header.rfind(")")
    if left < 0 or right <= left:
        raise ValueError("could not parse the netlist module port list")
    ports = set(re.findall(r"[A-Za-z_]\w*", header[left + 1 : right]))
    expected = {"clk", "ena", "rst_n", "ui_in", "uio_in", "uio_out", "uo_out", "uio_oe"}
    missing = sorted(expected - ports)
    power_pins = sorted(ports & {"VDD", "VSS"})
    return {
        "module": NETLIST_MODULE,
        "ports": sorted(ports),
        "expected_ports_present": not missing,
        "missing_ports": missing,
        "power_pins_present": bool(power_pins),
        "power_pins": sorted(set(power_pins)),
        "header": header,
    }


def _build_info_check(build_info: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    expected = {
        "run_label": "H-03",
        "pdk": "ihp-sg13g2",
        "tile": "1x2",
        "clock_period_ns": 20,
        "clock_hz": 50000000,
        "workflow_run_id": H03_RUN_ID,
        "workflow_commit_sha": H03_WORKFLOW_COMMIT,
    }
    for key, value in expected.items():
        if build_info.get(key) != value:
            errors.append(
                f"phase6a_build_info.json {key}={build_info.get(key)!r}, expected {value!r}"
            )
    experiment = build_info.get("experiment")
    expected_experiment = {
        "PL_RESIZER_HOLD_SLACK_MARGIN": 0.3,
        "GRT_RESIZER_HOLD_SLACK_MARGIN": 0.25,
        "PL_TARGET_DENSITY_PCT": 60,
    }
    if experiment != expected_experiment:
        errors.append(
            f"phase6a_build_info.json experiment={experiment!r}, "
            f"expected {expected_experiment!r}"
        )
    return errors


def _stage_file(source: Path, destination: Path) -> dict[str, Any]:
    _require_file(source, "source file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return {
        "source": source.as_posix(),
        "staged": destination.as_posix(),
        "sha256": _sha256(destination),
        "bytes": destination.stat().st_size,
    }


def _find_pdk_files(pdk_root: Path) -> tuple[Path, Path]:
    verilog_dir = pdk_root / "ihp-sg13g2" / "libs.ref" / "sg13g2_stdcell" / "verilog"
    stdcell = verilog_dir / "sg13g2_stdcell.v"
    udp = verilog_dir / "sg13g2_udp.v"
    if not stdcell.is_file() or not udp.is_file():
        matches = list(pdk_root.rglob("sg13g2_stdcell.v"))
        if len(matches) == 1:
            stdcell = matches[0]
            udp = stdcell.with_name("sg13g2_udp.v")
        else:
            raise SystemExit(
                f"could not locate pinned IHP Verilog models under {pdk_root}; "
                f"looked in {verilog_dir}"
            )
    return stdcell, udp


def prepare(args: argparse.Namespace) -> int:
    artifact = args.artifact_dir.resolve()
    inputs = args.inputs_dir.resolve()
    pdk_root = args.pdk_root.resolve()

    build_info_path = artifact / "phase6a_build_info.json"
    build_info = _load_json(build_info_path)
    errors = _build_info_check(build_info)
    if errors:
        print("H-03 provenance check FAILED:", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1

    netlist = artifact / "runs/wokwi/final/nl" / f"{NETLIST_MODULE}.nl.v"
    gds = artifact / "runs/wokwi/final/gds" / f"{NETLIST_MODULE}.gds"
    sdfs = {
        corner: artifact
        / "runs/wokwi/final/sdf"
        / corner
        / f"{NETLIST_MODULE}__{corner}.sdf"
        for corner in H03_SDF_SHA256
    }
    gds_sha_record = artifact / "phase6a_gds_sha256.txt"
    _require_file(gds_sha_record, "H-03 GDS SHA record")

    _require_hash(gds, H03_GDS_SHA256, "H-03 GDS")
    _require_hash(netlist, H03_NETLIST_SHA256, "H-03 netlist")
    for corner, expected in H03_SDF_SHA256.items():
        _require_hash(sdfs[corner], expected, f"H-03 SDF {corner}")

    netlist_text = netlist.read_text(encoding="utf-8", errors="replace")
    contract = _netlist_contract(netlist_text)
    if not contract["expected_ports_present"]:
        raise SystemExit(
            f"netlist is missing expected ports: {contract['missing_ports']}"
        )
    if contract["power_pins_present"]:
        raise SystemExit(
            "final/nl unexpectedly exposes VDD/VSS; power-pin handling must be revisited"
        )

    standard_cell, udp = _find_pdk_files(pdk_root)
    _require_hash(standard_cell, IHP_STDCELL_VERILOG_SHA256, "IHP sg13g2_stdcell.v")
    _require_hash(udp, IHP_UDP_VERILOG_SHA256, "IHP sg13g2_udp.v")

    if inputs.exists():
        shutil.rmtree(inputs)
    inputs.mkdir(parents=True)

    staged_netlist = inputs / "netlist.v"
    staged_gds = inputs / "gds.gds"
    staged_models = inputs / "models"
    staged_stdcell = _stage_file(standard_cell, staged_models / "sg13g2_stdcell.v")
    staged_udp = _stage_file(udp, staged_models / "sg13g2_udp.v")
    staged_netlist_meta = _stage_file(netlist, staged_netlist)
    staged_gds_meta = _stage_file(gds, staged_gds)
    shutil.copyfile(gds_sha_record, inputs / "phase6a_gds_sha256.txt")
    shutil.copyfile(build_info_path, inputs / "phase6a_build_info.json")
    staged_sdfs: dict[str, Any] = {}
    for corner, source in sdfs.items():
        destination = inputs / "sdf" / f"{corner}.sdf"
        meta = _stage_file(source, destination)
        meta["corner"] = corner
        staged_sdfs[corner] = meta

    provenance = {
        "schema": 1,
        "label": "H-03",
        "hardening_run_id": H03_RUN_ID,
        "hardening_run_url": H03_RUN_URL,
        "artifact_name": H03_ARTIFACT_NAME,
        "artifact_id": str(args.artifact_id) if args.artifact_id else None,
        "workflow_commit_sha": H03_WORKFLOW_COMMIT,
        "pdk": "ihp-sg13g2",
        "tile": "1x2",
        "clock_period_ns": 20,
        "clock_hz": 50000000,
        "experiment": {
            "PL_RESIZER_HOLD_SLACK_MARGIN": 0.3,
            "GRT_RESIZER_HOLD_SLACK_MARGIN": 0.25,
            "PL_TARGET_DENSITY_PCT": 60,
        },
        "netlist": {
            "source": "runs/wokwi/final/nl/tt_um_wenda_siliconpilot.nl.v",
            "staged": staged_netlist_meta["staged"],
            "sha256": staged_netlist_meta["sha256"],
            "bytes": staged_netlist_meta["bytes"],
            "contract": {
                key: contract[key]
                for key in (
                    "module",
                    "ports",
                    "expected_ports_present",
                    "missing_ports",
                    "power_pins_present",
                    "power_pins",
                )
            },
        },
        "gds": {
            "source": "runs/wokwi/final/gds/tt_um_wenda_siliconpilot.gds",
            "staged": staged_gds_meta["staged"],
            "sha256": staged_gds_meta["sha256"],
            "bytes": staged_gds_meta["bytes"],
        },
        "sdf": staged_sdfs,
        "pdk_models": {
            "pdk_commit": IHP_PDK_COMMIT,
            "pdk_family": "ihp-sg13",
            "stdcell_verilog": staged_stdcell,
            "udp_verilog": staged_udp,
            "expected_stdcell_sha256": IHP_STDCELL_VERILOG_SHA256,
            "expected_udp_sha256": IHP_UDP_VERILOG_SHA256,
        },
    }
    _write_json(inputs / "provenance.json", provenance)
    print("H-03 GLS input provenance: PASS")
    print(f"  netlist  {staged_netlist_meta['sha256']}  {staged_netlist}")
    print(f"  gds      {H03_GDS_SHA256}  {staged_gds}")
    for corner, meta in staged_sdfs.items():
        print(f"  sdf {corner}  {meta['sha256']}")
    print(f"  models   {IHP_STDCELL_VERILOG_SHA256}  {staged_stdcell}")
    print(f"  udp      {IHP_UDP_VERILOG_SHA256}  {staged_udp}")
    return 0


def _verify_inputs(inputs: Path) -> dict[str, Any]:
    provenance_path = inputs / "provenance.json"
    provenance = _load_json(provenance_path)
    errors: list[str] = []
    if provenance.get("label") != "H-03":
        errors.append("provenance label is not H-03")
    if str(provenance.get("hardening_run_id")) != H03_RUN_ID:
        errors.append("provenance hardening run ID is not H-03 run 53237875009")
    if provenance.get("pdk") != "ihp-sg13g2":
        errors.append("provenance pdk is not ihp-sg13g2")
    if provenance.get("clock_period_ns") != 20:
        errors.append("provenance clock period is not 20 ns")

    expected_hashes = {
        inputs / "netlist.v": H03_NETLIST_SHA256,
        inputs / "gds.gds": H03_GDS_SHA256,
        inputs / "models/sg13g2_stdcell.v": IHP_STDCELL_VERILOG_SHA256,
        inputs / "models/sg13g2_udp.v": IHP_UDP_VERILOG_SHA256,
    }
    for path, expected in expected_hashes.items():
        if not path.is_file():
            errors.append(f"missing staged input: {path}")
            continue
        actual = _sha256(path)
        if actual != expected:
            errors.append(f"staged input SHA-256 mismatch: {path}")
    for corner, expected in H03_SDF_SHA256.items():
        path = inputs / "sdf" / f"{corner}.sdf"
        if not path.is_file():
            errors.append(f"missing staged SDF: {corner}")
            continue
        actual = _sha256(path)
        if actual != expected:
            errors.append(f"staged SDF SHA-256 mismatch: {corner}")

    netlist_text = (inputs / "netlist.v").read_text(
        encoding="utf-8", errors="replace"
    )
    contract = _netlist_contract(netlist_text)
    if contract["power_pins_present"]:
        errors.append("staged final/nl netlist exposes power pins")
    if not contract["expected_ports_present"]:
        errors.append("staged netlist is missing required top-level ports")

    if errors:
        raise SystemExit("staged GLS inputs FAILED: " + "; ".join(errors))
    return {"provenance": provenance, "netlist_contract": contract}


def _tool_version(name: str, arguments: list[str]) -> str:
    executable = shutil.which(name)
    if executable is None:
        return "not found"
    try:
        completed = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"unavailable: {error}"
    lines = [
        line.strip()
        for line in (completed.stdout + "\n" + completed.stderr).splitlines()
        if line.strip()
    ]
    return lines[0][:250] if lines else "unknown"


def _build_summary_entry(
    *,
    suite: str,
    result: dict[str, Any],
    log_paths: dict[str, Path],
) -> dict[str, Any]:
    return {
        "suite": suite,
        "result_file": result.get("_result_file"),
        "log_files": {key: str(value) for key, value in log_paths.items()},
        "test_status": result.get("status"),
        "failure": result.get("failure"),
        "wall_seconds_test": result.get("wall_seconds"),
    }


def _scan_logs(log_paths: dict[str, Path]) -> dict[str, Any]:
    parts: list[tuple[str, Path]] = [
        (name, path) for name, path in log_paths.items() if path.is_file()
    ]
    all_lines: list[tuple[str, str]] = []
    for name, path in parts:
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            all_lines.append((name, line))
    sdf_errors = [line for _, line in all_lines if "SDF ERROR" in line]
    sdf_warnings = [line for _, line in all_lines if "SDF WARNING" in line]
    timingcheck_sdf_warnings = [
        line for line in sdf_warnings if "TIMINGCHECK not supported" in line
    ]
    interleaved_sdf_warnings = [
        line
        for line in sdf_warnings
        if "TIMINGCHECK not supported" not in line
        and (
            "cocotb." in line
            or " INFO " in line
            or "passed" in line
        )
    ]
    other_sdf_warnings = [
        line
        for line in sdf_warnings
        if "TIMINGCHECK not supported" not in line
        and line not in interleaved_sdf_warnings
    ]
    sdf_error_records: list[dict[str, Any]] = []
    for line in sdf_errors:
        match = re.search(r"SDF ERROR: .*\.sdf:(\d+): (.*)$", line)
        if match:
            sdf_error_records.append(
                {"sdf_line": int(match.group(1)), "message": match.group(2).strip()}
            )
    sdf_error_categories: dict[str, int] = {
        "header_metadata": 0,
        "interconnect": 0,
        "iopath": 0,
        "other": 0,
    }
    for record in sdf_error_records:
        message = record["message"]
        if "Chosen value not defined" in message:
            sdf_error_categories["header_metadata"] += 1
        elif "Could not find intermodpath" in message:
            sdf_error_categories["interconnect"] += 1
        elif "Unable to match ModPath" in message or "Unable to match modpath" in message:
            sdf_error_categories["iopath"] += 1
        else:
            sdf_error_categories["other"] += 1
    timingcheck_compile_warnings = [
        line
        for _, line in all_lines
        if "Timing checks are not supported" in line
    ]
    warning_lines = [
        line for _, line in all_lines if "warning:" in line.lower()
    ]
    error_lines = [
        line for _, line in all_lines if "error:" in line.lower()
    ]
    timing_violation_lines = [
        line
        for _, line in all_lines
        if "Timing violation" in line or "timing violation" in line
    ]
    vpi_error_lines = [line for _, line in all_lines if "VPI error:" in line]
    return {
        "log_files_scanned": {
            name: str(path) for name, path in parts
        },
        "sdf_error_count": len(sdf_errors),
        "sdf_error_records": sdf_error_records[:50],
        "sdf_error_categories": sdf_error_categories,
        "sdf_delay_entry_error_count": (
            sdf_error_categories["interconnect"]
            + sdf_error_categories["iopath"]
            + sdf_error_categories["other"]
        ),
        "vpi_error_count": len(vpi_error_lines),
        "vpi_error_examples": sorted(set(vpi_error_lines))[:10],
        "sdf_warning_count": len(sdf_warnings),
        "sdf_timingcheck_unsupported_count": len(timingcheck_sdf_warnings),
        "sdf_timingcheck_message_count": sum(
            line.count("TIMINGCHECK not supported") for line in sdf_warnings
        ),
        "sdf_interleaved_warning_count": len(interleaved_sdf_warnings),
        "sdf_interleaved_warning_examples": sorted(set(interleaved_sdf_warnings))[:5],
        "sdf_other_warning_count": len(other_sdf_warnings),
        "sdf_other_warnings": sorted(set(other_sdf_warnings))[:20],
        "compile_timingcheck_warning_count": len(timingcheck_compile_warnings),
        "compile_timingcheck_warning_examples": sorted(set(timingcheck_compile_warnings))[:5],
        "warning_line_count": len(warning_lines),
        "error_line_count": len(error_lines),
        "timing_violation_line_count": len(timing_violation_lines),
        "timing_violation_examples": sorted(set(timing_violation_lines))[:10],
        "annotation_begin_markers": sum(
            1 for _, line in all_lines if "H03_GLS_SDF_ANNOTATE_BEGIN" in line
        ),
        "annotation_end_markers": sum(
            1 for _, line in all_lines if "H03_GLS_SDF_ANNOTATE_END" in line
        ),
    }


def _sdf_file_counts(path: Path) -> dict[str, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    cell_blocks = sum(
        1 for line in text.splitlines() if line.strip() == "(CELL"
    )
    return {
        "cell_blocks": cell_blocks,
        "interconnect_entries": text.count("(INTERCONNECT "),
        "iopath_entries": text.count("(IOPATH "),
        "timingcheck_sections": text.count("(TIMINGCHECK"),
        "setup_checks": text.count("(SETUP"),
        "hold_checks": text.count("(HOLD"),
        "width_checks": text.count("(WIDTH"),
        "recovery_checks": text.count("(RECOVERY"),
        "removal_checks": text.count("(REMOVAL"),
    }


def _check_junit(xml_path: Path, testcase: str) -> list[str]:
    if not xml_path.is_file():
        return [f"cocotb JUnit XML is missing: {xml_path}"]
    try:
        root = ElementTree.parse(xml_path).getroot()
    except ElementTree.ParseError as error:
        return [f"malformed cocotb JUnit XML: {error}"]
    errors: list[str] = []
    cases = list(root.iter("testcase"))
    if not cases:
        errors.append("cocotb JUnit XML has no testcases")
    for case in cases:
        if case.get("name") != testcase:
            errors.append(
                f"JUnit testcase {case.get('name')!r} does not match {testcase!r}"
            )
        if case.find("failure") is not None or case.find("error") is not None:
            errors.append("JUnit testcase contains a failure or error")
        if case.find("skipped") is not None:
            errors.append("JUnit testcase was skipped")
    return errors


def _validate_payload(payload: dict[str, Any], *, mode: str, corner: str, suite: str) -> list[str]:
    errors: list[str] = []
    if payload.get("status") != "PASS":
        errors.append(f"cocotb result status is {payload.get('status')!r}")
    if payload.get("mode") != mode:
        errors.append(f"cocotb result mode is {payload.get('mode')!r}, expected {mode!r}")
    if mode == "sdf" and payload.get("corner") != corner:
        errors.append(f"cocotb result corner is {payload.get('corner')!r}, expected {corner!r}")
    if payload.get("xz_error_count") != 0:
        errors.append("cocotb result reports non-zero X/Z errors")
    if suite == "smoke":
        names = [item.get("name") for item in payload.get("directed_scenarios", [])]
        if "arithmetic" not in names:
            errors.append("smoke result has no arithmetic directed scenario")
    elif suite == "full":
        names = [item.get("name") for item in payload.get("directed_scenarios", [])]
        for required in (
            "power-on-reset-x-safety",
            "arithmetic",
            "midframe-reset",
            "ena-isolation",
            "six-frame-saturation",
        ):
            if required not in names:
                errors.append(f"full result is missing directed scenario {required!r}")
        random_result = payload.get("random_regression")
        if not isinstance(random_result, dict) or random_result.get("status") != "PASS":
            errors.append("full result has no passing random regression")
        else:
            details = random_result.get("details", {})
            if int(details.get("total_frames_completed", 0)) < 1000:
                errors.append("full result completed fewer than 1,000 random frames")
    return errors


def _compose_summary(
    *,
    mode: str,
    corner: str,
    suite: str,
    provenance: dict[str, Any],
    build_args: list[str],
    test_args: dict[str, Any],
    run_records: list[dict[str, Any]],
    build_log: Path,
    build_error: str | None,
    started: float,
) -> dict[str, Any]:
    scan = _scan_logs(
        {
            "build": build_log,
            **{
                f"test-{record['suite']}": Path(record["log_files"]["test"])
                for record in run_records
            },
        }
    )
    sdf_counts: dict[str, Any] = {
        "used": mode == "sdf",
        "selection": SDF_SELECTION if mode == "sdf" else None,
        "corner": corner if mode == "sdf" else None,
    }
    if mode == "sdf":
        sdf_path = Path(test_args["sdf_path"])
        sdf_counts["file"] = str(sdf_path)
        sdf_counts["sha256"] = _sha256(sdf_path)
        entries = _sdf_file_counts(sdf_path)
        sdf_counts["entries"] = entries
        delay_total = (
            entries["interconnect_entries"] + entries["iopath_entries"]
        )
        categories = scan["sdf_error_categories"]
        header_errors = categories["header_metadata"]
        interconnect_errors = categories["interconnect"]
        iopath_errors = categories["iopath"]
        other_errors = categories["other"]
        unparsed_errors = scan["sdf_error_count"] - sum(categories.values())
        if unparsed_errors > 0:
            other_errors += unparsed_errors
        sdf_counts["delay_entries_total"] = delay_total
        sdf_counts["interconnect_entries_total"] = entries["interconnect_entries"]
        sdf_counts["iopath_entries_total"] = entries["iopath_entries"]
        sdf_counts["header_metadata_errors"] = header_errors
        sdf_counts["interconnect_errors"] = interconnect_errors
        sdf_counts["iopath_errors"] = iopath_errors
        sdf_counts["other_sdf_errors"] = other_errors
        sdf_counts["unparsed_sdf_errors"] = unparsed_errors
        if other_errors == 0:
            sdf_counts["interconnect_entries_annotated"] = (
                entries["interconnect_entries"] - interconnect_errors
            )
            sdf_counts["interconnect_entries_unannotated"] = interconnect_errors
            sdf_counts["iopath_entries_annotated"] = (
                entries["iopath_entries"] - iopath_errors
            )
            sdf_counts["iopath_entries_unannotated"] = iopath_errors
            sdf_counts["delay_entries_annotated"] = (
                delay_total - interconnect_errors - iopath_errors
            )
            sdf_counts["delay_entries_unannotated"] = (
                interconnect_errors + iopath_errors
            )
        else:
            sdf_counts["interconnect_entries_annotated"] = None
            sdf_counts["interconnect_entries_unannotated"] = None
            sdf_counts["iopath_entries_annotated"] = None
            sdf_counts["iopath_entries_unannotated"] = None
            sdf_counts["delay_entries_annotated"] = None
            sdf_counts["delay_entries_unannotated"] = None
        sdf_counts["unannotated_delay_entry_details"] = [
            record
            for record in scan["sdf_error_records"]
            if "Chosen value not defined" not in record["message"]
        ]
        sdf_counts["timing_checks_supported"] = False
        sdf_counts["timing_check_violations"] = None
        sdf_counts["timing_check_violation_note"] = (
            "Icarus Verilog 13.0 annotates SDF delays but does not implement "
            "SDF/HDL timing checks; no setup/hold notifier X-propagation is "
            "available. This is not a timing-check-clean claim."
        )
        sdf_counts["timingcheck_sections_ignored"] = entries["timingcheck_sections"]
        sdf_counts["timingcheck_warning_lines"] = scan[
            "sdf_timingcheck_unsupported_count"
        ]
        sdf_counts["timingcheck_warning_message_count"] = scan[
            "sdf_timingcheck_message_count"
        ]
        sdf_counts["interleaved_sdf_warning_lines"] = scan[
            "sdf_interleaved_warning_count"
        ]
        marker_count = (
            scan["annotation_begin_markers"] + scan["annotation_end_markers"]
        )
        delay_annotation_complete = other_errors == 0 and (
            interconnect_errors == 0 and iopath_errors == 0
        )
        annotation_clean = (
            not build_error
            and scan["sdf_error_count"] == 0
            and scan["sdf_other_warning_count"] == 0
            and marker_count >= 2
            and scan["timing_violation_line_count"] == 0
        )
        if annotation_clean:
            annotation_status = "DELAY_ANNOTATED_TIMING_CHECKS_UNSUPPORTED"
        elif delay_annotation_complete and header_errors:
            annotation_status = (
                "DELAYS_ANNOTATED_WITH_HEADER_METADATA_ERRORS_"
                "AND_TIMING_CHECKS_UNSUPPORTED"
            )
        elif delay_annotation_complete:
            annotation_status = "DELAYS_ANNOTATED_WITH_WARNINGS"
        else:
            annotation_status = "PARTIAL_DELAY_ANNOTATION"
        sdf_counts["annotation_status"] = annotation_status
        sdf_counts["annotation_complete_for_delays"] = delay_annotation_complete
        sdf_counts["annotation_clean_no_sdf_errors"] = annotation_clean
        sdf_counts["zero_delay_flag_used"] = False
    else:
        sdf_counts["annotation_status"] = "NOT_APPLICABLE_ZERO_DELAY"
        sdf_counts["zero_delay_flag_used"] = "-gno-specify" in build_args

    test_passes: list[str] = []
    for record in run_records:
        result = record["result"]
        test_passes.append(str(result.get("status")))
    functional_tests_passed = all(value == "PASS" for value in test_passes) and all(
        not record.get("junit_errors") for record in run_records
    )
    status = "PASS"
    errors: list[str] = []
    if build_error:
        errors.append(f"simulation build failed: {build_error}")
    for record in run_records:
        result = record["result"]
        errors.extend(
            _validate_payload(
                result, mode=mode, corner=corner if mode == "sdf" else "", suite=record["suite"]
            )
        )
        errors.extend(
            f"{record['suite']}: {item}" for item in record.get("junit_errors", [])
        )
        if result.get("status") != "PASS":
            errors.append(f"{record['suite']}: cocotb test did not pass")
    if mode == "sdf":
        if "-gspecify" not in build_args or "-ginterconnect" not in build_args:
            errors.append("SDF mode was not built with -gspecify and -ginterconnect")
        if "-gno-specify" in build_args:
            errors.append("SDF mode used -gno-specify")
        if not sdf_counts.get("annotation_clean_no_sdf_errors", False):
            errors.append(
                "Icarus SDF annotation is not clean: "
                f"{scan['sdf_error_count']} SDF ERROR line(s) "
                f"({sdf_counts.get('header_metadata_errors', 0)} header metadata, "
                f"{sdf_counts.get('interconnect_errors', 0)} interconnect, "
                f"{sdf_counts.get('iopath_errors', 0)} IOPATH, "
                f"{sdf_counts.get('other_sdf_errors', 0)} other); "
                f"delay entries annotated {sdf_counts.get('delay_entries_annotated')}"
                f"/{sdf_counts.get('delay_entries_total')}; "
                f"timingcheck sections unsupported "
                f"{sdf_counts.get('timingcheck_sections_ignored', 0)}. "
                "This is not a timing-annotated pass."
            )
    else:
        if "-gno-specify" not in build_args:
            errors.append("zero-delay mode was not built with -gno-specify")
        if scan["annotation_begin_markers"] or scan["sdf_error_count"]:
            errors.append("zero-delay run unexpectedly contains SDF diagnostics")
    if errors:
        status = "FAIL"

    return {
        "schema": 1,
        "phase": "Phase 6C H-03 post-route GLS",
        "mode": mode,
        "corner": corner if mode == "sdf" else None,
        "suite": suite,
        "status": status,
        "functional_tests_passed": functional_tests_passed,
        "errors": errors,
        "wall_seconds": round(time.monotonic() - started, 6),
        "clock_period_ns": CLOCK_PERIOD_NS,
        "simulator": {
            "iverilog": _tool_version("iverilog", ["-V"]),
            "vvp": _tool_version("vvp", ["-V"]),
            "python": sys.version.split()[0],
            "cocotb": importlib.metadata.version("cocotb"),
            "simulator_name": SIMULATOR,
        },
        "build": {
            "build_args": list(build_args),
            "defines": test_args["defines"],
            "build_log": str(build_log),
            "error": build_error,
        },
        "sdf": sdf_counts,
        "diagnostics": scan,
        "runs": [
            {
                "suite": record["suite"],
                "status": record["result"].get("status"),
                "wall_seconds_test": record["result"].get("wall_seconds"),
                "simulation_cycles": record["result"].get("simulation_cycles"),
                "frames_completed_total": record["result"].get("frames_completed_total"),
                "xz_error_count": record["result"].get("xz_error_count"),
                "failure": record["result"].get("failure"),
                "runner_error": record["result"].get("runner_error"),
                "result_file": str(record["result_file"]),
                "log_file": str(record["log_files"]["test"]),
                "results_xml": str(record["xml_path"]),
                "junit_errors": record["junit_errors"],
                "directed_scenarios": record["result"].get("directed_scenarios"),
                "random_regression": record["result"].get("random_regression"),
                "counters": record["result"].get("counters"),
            }
            for record in run_records
        ],
        "provenance": provenance,
    }


def _run_one_suite(
    runner: Any,
    *,
    suite: str,
    mode: str,
    corner: str,
    out_dir: Path,
    build_dir: Path,
    build_log: Path,
) -> dict[str, Any]:
    result_file = out_dir / "results" / f"{suite}.json"
    xml_path = out_dir / "results" / f"{suite}.xml"
    test_log = out_dir / "logs" / f"{suite}.log"
    for stale in (result_file, xml_path, test_log):
        stale.parent.mkdir(parents=True, exist_ok=True)
        if stale.exists():
            stale.unlink()

    extra_env = {
        "H03_GLS_RESULT_FILE": str(result_file),
        "H03_GLS_SUITE": suite,
        "H03_GLS_MODE": mode,
        "H03_GLS_CORNER": corner if mode == "sdf" else "",
    }
    old_pythonpath = os.environ.get("PYTHONPATH", "")
    extra_env["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + old_pythonpath if old_pythonpath else ""
    )

    runner_error: str | None = None
    try:
        runner.test(
            test_module="asic.verification.gls.tests.test_h03_gls",
            hdl_toplevel=HDL_TOPLEVEL,
            testcase="test_h03_gls",
            test_dir=str(ROOT),
            build_dir=str(build_dir),
            results_xml=str(xml_path),
            log_file=str(test_log),
            extra_env=extra_env,
            seed=0,
            waves=False,
            timescale=("1ns", "1ps"),
        )
    except BaseException as error:  # cocotb's runner may raise SystemExit
        runner_error = f"{type(error).__name__}: {error}"

    payload: dict[str, Any] = {}
    if result_file.is_file():
        try:
            payload = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            payload = {
                "status": "FAIL",
                "failure": {
                    "type": type(error).__name__,
                    "message": f"could not parse cocotb result JSON: {error}",
                },
            }
    else:
        payload = {
            "status": "FAIL",
            "failure": {
                "type": "MissingResult",
                "message": "cocotb result JSON was not written",
            },
        }
    if runner_error:
        payload["runner_error"] = runner_error
        payload["status"] = "FAIL"
        if "failure" not in payload:
            payload["failure"] = {"type": "RunnerError", "message": runner_error}
    payload["_result_file"] = str(result_file)
    junit_errors = _check_junit(xml_path, "test_h03_gls")
    return {
        "suite": suite,
        "result": payload,
        "result_file": result_file,
        "xml_path": xml_path,
        "log_files": {"test": test_log},
        "junit_errors": junit_errors,
    }


def run(args: argparse.Namespace) -> int:
    started = time.monotonic()
    inspected = _verify_inputs(args.inputs_dir.resolve())
    provenance = inspected["provenance"]
    mode = args.mode
    corner = args.corner or ""
    if mode == "sdf" and corner not in H03_SDF_SHA256:
        raise SystemExit(f"--corner must be one of {sorted(H03_SDF_SHA256)}")
    if mode == "zero-delay" and args.corner:
        raise SystemExit("--corner is only valid in --mode sdf")
    if mode == "zero-delay" and args.suite == "all":
        suites = ["smoke", "full"]
    elif mode == "sdf" and args.suite != "full":
        raise SystemExit("SDF mode requires --suite full")
    else:
        suites = [args.suite]

    out_dir = args.out_dir.resolve()
    build_dir = out_dir / "build" / f"{mode}-{corner or 'zero'}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results").mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(parents=True, exist_ok=True)
    build_log = out_dir / "logs" / "build.log"

    inputs = args.inputs_dir.resolve()
    sources = [
        ROOT / "asic" / "verification" / "gls" / "h03_gls_top.sv",
        inputs / "models" / "sg13g2_udp.v",
        inputs / "models" / "sg13g2_stdcell.v",
        inputs / "netlist.v",
    ]
    for source in sources:
        if not source.is_file():
            raise SystemExit(f"missing simulation source: {source}")

    build_args = list(
        TIMING_BUILD_ARGS if mode == "sdf" else ZERO_DELAY_BUILD_ARGS
    )
    sdf_path = inputs / "sdf" / f"{corner}.sdf" if mode == "sdf" else None
    defines: dict[str, str] = {}
    if mode == "sdf":
        if sdf_path is None or not sdf_path.is_file():
            raise SystemExit(f"missing SDF for corner {corner}")
        defines["H03_TIMING"] = "1"
        defines["H03_SDF_FILE"] = json.dumps(str(sdf_path.resolve()))
    print(
        f"H-03 GLS run: mode={mode}, corner={corner or '-'}, suites={suites}, "
        f"build_args={build_args}"
    )

    # Imported only for the run path; the prepare path deliberately uses only
    # the standard library so it works on a fresh GitHub-hosted runner.
    from cocotb_tools.runner import get_runner

    runner = get_runner(SIMULATOR)
    build_error: str | None = None
    try:
        runner.build(
            sources=[str(source) for source in sources],
            hdl_toplevel=HDL_TOPLEVEL,
            build_dir=str(build_dir),
            always=True,
            defines=defines,
            build_args=build_args,
            timescale=("1ns", "1ps"),
            waves=False,
            log_file=str(build_log),
        )
    except BaseException as error:
        build_error = f"{type(error).__name__}: {error}"

    run_records: list[dict[str, Any]] = []
    if build_error is None:
        for suite in suites:
            record = _run_one_suite(
                runner,
                suite=suite,
                mode=mode,
                corner=corner,
                out_dir=out_dir,
                build_dir=build_dir,
                build_log=build_log,
            )
            run_records.append(record)
            payload = record["result"]
            print(
                f"  {suite}: cocotb status={payload.get('status')} "
                f"frames={payload.get('frames_completed_total')} "
                f"xz_errors={payload.get('xz_error_count')} "
                f"junit_errors={len(record['junit_errors'])}"
            )
            if payload.get("status") != "PASS":
                break

    summary = _compose_summary(
        mode=mode,
        corner=corner,
        suite=args.suite,
        provenance=provenance,
        build_args=build_args,
        test_args={
            "defines": defines,
            "sdf_path": str(sdf_path) if sdf_path is not None else "",
        },
        run_records=run_records,
        build_log=build_log,
        build_error=build_error,
        started=started,
    )
    summary_path = out_dir / "summary.json"
    _write_json(summary_path, summary)
    print(f"H-03 GLS SUMMARY: {summary['status']}")
    print(f"  summary: {summary_path}")
    if summary["status"] != "PASS":
        for error in summary["errors"]:
            print(f"  ERROR: {error}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    prepare_parser = subparsers.add_parser(
        "prepare", help="verify H-03 artifact and stage GLS inputs"
    )
    prepare_parser.add_argument(
        "--artifact-dir",
        type=Path,
        required=True,
        help="directory containing the extracted H-03 raw artifact",
    )
    prepare_parser.add_argument(
        "--pdk-root",
        type=Path,
        required=True,
        help="version root produced by ciel for the pinned IHP commit",
    )
    prepare_parser.add_argument(
        "--inputs-dir",
        type=Path,
        required=True,
        help="output directory for the staged GLS input bundle",
    )
    prepare_parser.add_argument(
        "--artifact-id",
        default=None,
        help="optional GitHub Actions artifact ID recorded in provenance",
    )
    prepare_parser.set_defaults(func=prepare)

    run_parser = subparsers.add_parser(
        "run", help="build and run the pin-level GLS suite"
    )
    run_parser.add_argument(
        "--mode", choices=("zero-delay", "sdf"), required=True
    )
    run_parser.add_argument(
        "--suite", choices=("smoke", "full", "all"), required=True
    )
    run_parser.add_argument(
        "--corner",
        choices=tuple(H03_SDF_SHA256),
        help="required for SDF mode; rejected for zero-delay mode",
    )
    run_parser.add_argument("--inputs-dir", type=Path, required=True)
    run_parser.add_argument("--out-dir", type=Path, required=True)
    run_parser.set_defaults(func=run)

    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
