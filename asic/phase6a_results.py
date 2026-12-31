"""Fail-closed validator and parsers for Phase 6A Stage B evidence.

The validator checks the curated results against the preserved official
LibreLane metrics/statistics evidence, the SHA-256 manifest, the frozen RTL
digests, run provenance, area derivations, all configured timing corners, and
the recorded signoff status.  It deliberately accepts a missing check as an
error rather than silently passing.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CURATED_REL = Path("reports/asic/phase6a")
RUN_ID = 52863922116
RUN_URL = "https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52863922116"
WORKFLOW_COMMIT = "429bf4b50bd9f2d069550e50f79a8ef1841f7d2b"
BASELINE_COMMIT = "2aa7a0680d2f9969a81b171718a930be9e9934ed"
WRAPPER = "asic/phase6a/tt_um_wenda_siliconpilot.sv"
WRAPPER_SHA256 = "3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b"
FROZEN_RTL_SHA256 = {
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
}
TOOL_IMAGE = "ghcr.io/librelane/librelane:3.1.0"
TOOL_IMAGE_DIGEST = "sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830"
TT_SUPPORT_COMMIT = "c32fff6af67e5c959a4ffdd608e95bfa8bf3b199"
TT_GDS_ACTION_COMMIT = "cb8b42247b1281559588339aa31dc0229e10a273"
EXPECTED_TARGETS = {
    "sky130A": {
        "label": "B-01",
        "display": "SKY130 HD",
        "template": "sky130A",
        "template_commit": "9b7c4c5441c83268b3e53596b471a4e92a3e2ab5",
        "pdk_source": "open_pdks",
        "pdk_version": "18519922fbe66f4bb44388c662ab9bb1daa19f53",
        "job_id": 163652165267,
        "artifact_name": "phase6a-B-01-sky130A-raw",
        "artifact_zip_bytes": 48990566,
        "artifact_zip_sha256": "446e7774a3d38b759a7d0d69ccc41758bde86376643005c866e653ee467810b4",
        "gds_bytes": 4857540,
        "gds_sha256": "8a09e28198ff88d2c28c43bcdb34e85bc39355ec594737787e86f92a7d8ba50c",
        "corner_count": 9,
        "max_slew_violation_count": 254,
        "stage_a_proxy_pct": 51.68,
        "rv6a01_proxy_pct": 51.75,
        "nand2_area_um2": 3.7536,
    },
    "ihp-sg13g2": {
        "label": "B-02",
        "display": "IHP SG13G2",
        "template": "ihp-sg13g2",
        "template_commit": "3b87b05b738e62103995470f655c4d218d6407fb",
        "pdk_source": "IHP-Open-PDK",
        "pdk_version": "e73adb4045731ddec21634146d536380057f6a26",
        "job_id": 163652165835,
        "artifact_name": "phase6a-B-02-ihp-sg13g2-raw",
        "artifact_zip_bytes": 35462785,
        "artifact_zip_sha256": "038bfa9ad646c3062252e0c38c9c69ca9c3949b0af3f00082ccb71ae30f5ef2d",
        "gds_bytes": 3106142,
        "gds_sha256": "1111bcdc1e5aa361dc3494b96b37a883d0d76e32678dfca0a11a857f1add47e9",
        "corner_count": 3,
        "max_slew_violation_count": 0,
        "stage_a_proxy_pct": 56.94,
        "rv6a01_proxy_pct": 57.03,
        "nand2_area_um2": 7.2576,
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_metrics_csv(path: Path) -> dict[str, str]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    if not rows or rows[0] != ["Metric", "Value"]:
        raise ValueError("metrics.csv header is not Metric,Value")
    metrics: dict[str, str] = {}
    for row in rows[1:]:
        if len(row) != 2 or not row[0] or row[0] in metrics:
            raise ValueError(f"malformed metrics.csv row: {row!r}")
        metrics[row[0]] = row[1]
    if not metrics:
        raise ValueError("metrics.csv is empty")
    return metrics


def parse_manifest(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    entries: dict[str, str] = {}
    for line in text.splitlines():
        if not line:
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise ValueError(f"malformed SHA256SUMS line: {line!r}")
        digest, relative = match.groups()
        posix = Path(relative)
        if relative.startswith("/") or ".." in posix.parts or "\\" in relative:
            raise ValueError(f"unsafe manifest path: {relative!r}")
        if relative in entries:
            raise ValueError(f"duplicate manifest path: {relative}")
        entries[relative] = digest
    if not entries:
        raise ValueError("SHA256SUMS is empty")
    return entries


def validate_manifest(curated_dir: Path) -> list[str]:
    errors: list[str] = []
    manifest_path = curated_dir / "SHA256SUMS.txt"
    if not manifest_path.is_file():
        return [f"missing manifest: {manifest_path}"]
    try:
        entries = parse_manifest(manifest_path)
    except Exception as exc:
        return [f"SHA256SUMS invalid: {exc}"]
    if "SHA256SUMS.txt" in entries:
        errors.append("SHA256SUMS must not list itself")
    actual = {
        path.relative_to(curated_dir).as_posix(): path
        for path in curated_dir.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.txt"
    }
    for relative in sorted(set(entries) - set(actual)):
        errors.append(f"manifest entry missing on disk: {relative}")
    for relative in sorted(set(actual) - set(entries)):
        errors.append(f"unlisted curated file: {relative}")
    for relative in sorted(set(entries) & set(actual)):
        path = actual[relative]
        if path.stat().st_size == 0:
            errors.append(f"empty curated file: {relative}")
        elif sha256_file(path) != entries[relative]:
            errors.append(f"SHA256SUMS mismatch: {relative}")
    return errors


def _check_forbidden_paths(curated_dir: Path) -> list[str]:
    errors: list[str] = []
    patterns = ("/home/runner/", "C:\\Users\\", "/Users/")
    for path in sorted(p for p in curated_dir.rglob("*") if p.is_file()):
        if path.suffix.lower() not in {
            ".json", ".md", ".txt", ".csv", ".yaml", ".yml"
        }:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in patterns:
            if pattern in text:
                errors.append(
                    f"runner-host-specific path pattern {pattern!r} in "
                    f"{path.relative_to(curated_dir).as_posix()}"
                )
    return errors


def _close(actual: Any, expected: float, tol: float = 1e-3) -> bool:
    return (
        isinstance(actual, (int, float))
        and not isinstance(actual, bool)
        and math.isfinite(float(actual))
        and math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=tol)
    )


def _metric_float(metrics: dict[str, str], name: str, errors: list[str]) -> float | None:
    try:
        return float(metrics[name])
    except Exception:
        errors.append(f"metrics.csv missing/non-numeric {name}")
        return None


def _validate_metrics_against_results(
    target: dict[str, Any], pdk: str, curated_dir: Path, expected: dict[str, Any]
) -> list[str]:
    errors: list[str] = []
    evidence = curated_dir / "evidence" / pdk
    try:
        metrics = parse_metrics_csv(evidence / "metrics.csv")
    except Exception as exc:
        return [f"{pdk}: cannot parse evidence metrics.csv: {exc}"]
    area = target["area"]
    impl = target["implementation"]
    signoff = target["signoff"]
    timing = target["timing"]
    overall = timing["overall"]

    mapping = {
        "design__instance__count": area["total_instance_count"],
        "design__instance__area": area["total_instance_area_um2"],
        "design__instance__count__stdcell": area["stdcell_count_excluding_fill_decap"],
        "design__instance__area__stdcell": area["stdcell_area_excluding_fill_decap_um2"],
        "design__instance__utilization": impl["final_instance_utilization_fraction"],
        "route__wirelength": impl["wirelength_um"],
        "route__vias": impl["via_count"],
        "route__drc_errors": impl["route_drc_errors"],
        "magic__drc_error__count": signoff["magic_drc_violation_count"],
        "route__antenna_violation__count": signoff["antenna_violation_count"],
        "antenna_diodes_count": signoff["antenna_diodes_count"],
        "global_route__vias": impl["global_route_vias"],
        "route__vias__singlecut": impl["via_singlecut"],
        "route__vias__multicut": impl["via_multicut"],
        "global_route__wirelength": impl["global_route_wirelength_um"],
        "route__wirelength__estimated": impl["route_wirelength_estimated_um"],
        "timing__setup__ws": overall["setup_worst_slack_ns"],
        "timing__hold__ws": overall["hold_worst_slack_ns"],
        "timing__setup__wns": overall["setup_wns_ns"],
        "timing__setup__tns": overall["setup_tns_ns"],
        "timing__hold__wns": overall["hold_wns_ns"],
        "timing__hold__tns": overall["hold_tns_ns"],
        "timing__setup_vio__count": overall["setup_violation_count"],
        "timing__hold_vio__count": overall["hold_violation_count"],
        "timing__clock__fmax": overall["clock_fmax_mhz"],
        "timing__unannotated_net__count": overall["unannotated_net_count"],
    }
    for metric_name, reported in mapping.items():
        value = _metric_float(metrics, metric_name, errors)
        if value is not None and not _close(reported, value, 1e-5):
            errors.append(
                f"{pdk}: results {metric_name}={reported!r} != evidence {value!r}"
            )
    for name, count in area["class_counts"].items():
        value = _metric_float(metrics, f"design__instance__count__class:{name}", errors)
        if value is not None and int(round(value)) != count:
            errors.append(f"{pdk}: class count disagreement for {name}")
    for name, area_value in area["class_areas_um2"].items():
        value = _metric_float(metrics, f"design__instance__area__class:{name}", errors)
        if value is not None and not _close(area_value, value, 0.001):
            errors.append(f"{pdk}: class area disagreement for {name}")
    for name, count in signoff["lvs_metric_error_counts"].items():
        value = _metric_float(metrics, name, errors)
        if value is not None and int(round(value)) != int(count):
            errors.append(f"{pdk}: LVS metric disagreement for {name}")
    lvs_error_count = _metric_float(metrics, "design__lvs_error__count", errors)
    if lvs_error_count is not None and int(round(lvs_error_count)) != 0:
        errors.append(f"{pdk}: evidence design__lvs_error__count is not zero")

    # Per-corner values are the actual post-route numbers for every corner the
    # official flow was configured to evaluate.
    seen_corners: list[str] = []
    for corner in timing["corners"]:
        name = corner["corner"]
        seen_corners.append(name)
        suffix = f"__corner:{name}"
        mapping_corner = {
            f"timing__setup__ws{suffix}": corner["setup_ws_ns"],
            f"timing__setup__wns{suffix}": corner["setup_wns_ns"],
            f"timing__setup__tns{suffix}": corner["setup_tns_ns"],
            f"timing__setup_vio__count{suffix}": corner["setup_violation_count"],
            f"timing__hold__ws{suffix}": corner["hold_ws_ns"],
            f"timing__hold__wns{suffix}": corner["hold_wns_ns"],
            f"timing__hold__tns{suffix}": corner["hold_tns_ns"],
            f"timing__hold_vio__count{suffix}": corner["hold_violation_count"],
        }
        for metric_name, reported in mapping_corner.items():
            value = _metric_float(metrics, metric_name, errors)
            if value is not None and not _close(reported, value, 1e-5):
                errors.append(f"{pdk}: corner {name}: {metric_name} disagreement")
        for key, metric_name in (
            ("max_slew_violation_count", f"design__max_slew_violation__count{suffix}"),
            ("max_cap_violation_count", f"design__max_cap_violation__count{suffix}"),
            ("max_fanout_violation_count", f"design__max_fanout_violation__count{suffix}"),
        ):
            value = _metric_float(metrics, metric_name, errors)
            if value is not None and int(round(value)) != corner[key]:
                errors.append(f"{pdk}: corner {name}: {key} disagreement")
        fmax_key = f"timing__clock__fmax{suffix}__clock:clk"
        if fmax_key not in metrics:
            fmax_key = f"timing__clock__fmax{suffix}"
        if fmax_key in metrics and corner["clock_fmax_mhz"] is not None:
            if not _close(corner["clock_fmax_mhz"], float(metrics[fmax_key]), 1e-3):
                errors.append(f"{pdk}: corner {name}: fmax disagreement")

    if len(seen_corners) != len(set(seen_corners)):
        errors.append(f"{pdk}: duplicate timing corner names")
    if len(seen_corners) != expected["corner_count"]:
        errors.append(f"{pdk}: expected {expected['corner_count']} corners, got {len(seen_corners)}")
    if seen_corners != target["provenance"]["resolved_sta_corners"]:
        errors.append(f"{pdk}: timing corner list differs from resolved STA_CORNERS")
    if overall["unconstrained_endpoint_count"] != 0:
        errors.append(f"{pdk}: unconstrained endpoint count is not zero")
    if any(overall["unconstrained_endpoint_findings_by_corner"].values()):
        errors.append(f"{pdk}: unconstrained endpoint findings are non-zero")
    if overall["max_slew_violation_count"] != expected["max_slew_violation_count"]:
        errors.append(f"{pdk}: max-slew total differs from recorded Stage B result")
    if overall["max_slew_violation_count"] != max(
        c["max_slew_violation_count"] for c in timing["corners"]
    ):
        errors.append(f"{pdk}: max-slew total is not max across corners")
    if not _close(
        overall["setup_worst_slack_ns"],
        min(c["setup_ws_ns"] for c in timing["corners"]),
        1e-4,
    ):
        errors.append(f"{pdk}: overall setup worst slack is not the corner minimum")
    if not _close(
        overall["hold_worst_slack_ns"],
        min(c["hold_ws_ns"] for c in timing["corners"]),
        1e-4,
    ):
        errors.append(f"{pdk}: overall hold worst slack is not the corner minimum")

    # Official OpenDP_Util + wirelength summary from tt_tool.py --print-stats.
    stats_text = (evidence / "stats.txt").read_text(encoding="utf-8")
    stats_match = re.search(r"\|\s*([0-9.]+)\s*%\s*\|\s*(\d+)\s*\|", stats_text)
    if not stats_match:
        errors.append(f"{pdk}: cannot parse official stats.txt")
    else:
        if not _close(impl["open_dp_util_pct"], float(stats_match.group(1)), 0.001):
            errors.append(f"{pdk}: OpenDP_Util disagrees with official stats.txt")
        if int(stats_match.group(2)) != int(impl["stats_wirelength_um"]):
            errors.append(f"{pdk}: stats.txt wirelength disagrees")

    # Derived netlist cell types and official categories.
    try:
        with (evidence / "cell_types.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        counts: dict[str, int] = {}
        category_counts: dict[str, int] = {}
        for row in rows:
            if set(row) != {"cell_type", "count", "official_category"}:
                raise ValueError("unexpected cell_types.csv columns")
            name = row["cell_type"]
            count = int(row["count"])
            counts[name] = counts.get(name, 0) + count
            category_counts[row["official_category"]] = (
                category_counts.get(row["official_category"], 0) + count
            )
    except Exception as exc:
        errors.append(f"{pdk}: cannot parse evidence cell_types.csv: {exc}")
    else:
        if sum(counts.values()) != area["total_instance_count"]:
            errors.append(f"{pdk}: cell_types.csv total does not equal total instance count")
        if counts != area["netlist_cell_type_counts"]:
            errors.append(f"{pdk}: cell_types.csv differs from recorded cell-type counts")
        if category_counts != area["official_category_counts"]:
            errors.append(f"{pdk}: official category counts disagree with cell_types.csv")
        if sum(category_counts.values()) != area["official_categories_total"]:
            errors.append(f"{pdk}: official category total mismatch")
        seq_from_types = sum(
            number
            for name, number in counts.items()
            if name.endswith(("dfxtp_1", "edfxtp_1", "dfrbpq_1"))
        )
        if seq_from_types != area["sequential_ff_count"]:
            errors.append(f"{pdk}: sequential FF count disagrees with cell names")
        decap_from_types = sum(
            number for name, number in counts.items() if "decap" in name
        )
        fill_from_types = sum(number for name, number in counts.items() if "fill" in name)
        if decap_from_types != area["decap_count"] or fill_from_types != area["filler_count"]:
            errors.append(f"{pdk}: decap/filler split disagrees with cell types")

    # Sanitized GDS digest record (binary intentionally not tracked).
    try:
        digest = load_json(evidence / "gds_digest.json")
    except Exception as exc:
        errors.append(f"{pdk}: cannot read gds_digest.json: {exc}")
    else:
        if digest.get("sha256") != signoff["gds_sha256"] or not re.fullmatch(
            r"[0-9a-f]{64}", str(signoff["gds_sha256"])
        ):
            errors.append(f"{pdk}: GDS SHA-256 disagrees with gds_digest.json")
        if digest.get("bytes") != signoff["gds_bytes"]:
            errors.append(f"{pdk}: GDS byte count disagrees with gds_digest.json")
        if digest.get("committed_to_git") is not False:
            errors.append(f"{pdk}: gds_digest must state GDS is not committed")
    if signoff["gds_bytes"] != expected["gds_bytes"] or signoff["gds_sha256"] != expected["gds_sha256"]:
        errors.append(f"{pdk}: GDS digest/size differs from the recorded real artifact")

    # Sanitized config summary must match the validated implementation config.
    try:
        config = load_json(evidence / "config_summary.json")
    except Exception as exc:
        errors.append(f"{pdk}: cannot read config_summary.json: {exc}")
    else:
        if config != target["provenance"]["implementation_config"]:
            errors.append(f"{pdk}: config_summary.json disagrees with provenance config")
    return errors


def validate_summary(summary: dict[str, Any], curated_dir: Path, root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    required = {
        "schema", "stage", "baseline_commit", "candidate", "workflow",
        "container_toolset", "targets", "comparison", "limitations",
    }
    missing = required - set(summary)
    if missing:
        return [f"results.json missing top-level keys: {sorted(missing)}"]
    if summary.get("schema") != 1 or summary.get("stage") != "Phase 6A Stage B":
        errors.append("results.json schema/stage is not Phase 6A Stage B schema 1")
    if summary.get("baseline_commit") != BASELINE_COMMIT:
        errors.append("baseline commit is not 2aa7a06...")
    candidate = summary.get("candidate", {})
    if candidate.get("variant") != "A" or candidate.get("fifo_depth") != 4:
        errors.append("candidate is not Variant A / FIFO_DEPTH=4")
    if candidate.get("wrapper_path") != WRAPPER:
        errors.append("candidate wrapper path does not match tracked candidate")
    wrapper = root / WRAPPER
    if not wrapper.is_file() or sha256_file(wrapper) != WRAPPER_SHA256:
        errors.append("tracked Variant A wrapper hash does not match Stage B candidate")
    if candidate.get("wrapper_sha256") != WRAPPER_SHA256:
        errors.append("candidate wrapper hash record differs")
    if candidate.get("rv6a01_ena_gating_applied") is not True:
        errors.append("RV-6A-01 ena gating is not marked applied")
    wrapper_text = wrapper.read_text(encoding="utf-8") if wrapper.is_file() else ""
    if "assign wr_ready = rst_n && ena && !in_buf_valid_q;" not in wrapper_text:
        errors.append("wrapper does not contain corrected wr_ready equation")
    if "assign rd_valid = rst_n && ena && core_out_valid;" not in wrapper_text:
        errors.append("wrapper does not contain corrected rd_valid equation")

    workflow = summary["workflow"]
    for key, expected in {
        "run_id": RUN_ID, "run_attempt": 1, "run_url": RUN_URL,
        "event": "push", "workflow_commit_sha": WORKFLOW_COMMIT,
        "conclusion": "success", "file": ".github/workflows/asic-feasibility.yml",
    }.items():
        if workflow.get(key) != expected:
            errors.append(f"workflow.{key} does not match Stage B run provenance")
    if workflow.get("hardening_runs_used") != 2 or workflow.get("hardening_run_cap") != 7:
        errors.append("hardening run count/cap is not the recorded 2 of 7")
    if workflow.get("fallback_40ns_used") is not False:
        errors.append("40 ns fallback was unexpectedly used")
    if workflow.get("variant_b_runs") != []:
        errors.append("Variant B hardening must not be claimed as run")

    toolset = summary["container_toolset"]
    if toolset.get("image") != TOOL_IMAGE or toolset.get("index_digest") != TOOL_IMAGE_DIGEST:
        errors.append("container image/digest differs from the recorded official image")
    tools = toolset.get("normalized_tools", {})
    for name, version in {
        "librelane": "3.1.0", "openroad": "26.4.post5", "opensta": "2026-09-26",
        "yosys": "0.72", "magic": "8.3.706", "netgen": "1.5.336",
        "klayout": "0.30.14", "verilator": "5.054", "iverilog": "13.0",
    }.items():
        if tools.get(name) != version:
            errors.append(f"container tool version {name} mismatch")

    targets = summary["targets"]
    if not isinstance(targets, dict) or set(targets) != set(EXPECTED_TARGETS):
        errors.append("targets must contain exactly sky130A and ihp-sg13g2")
        return errors

    for pdk, expected in EXPECTED_TARGETS.items():
        target = targets[pdk]
        if target.get("label") != expected["label"] or target.get("pdk") != pdk:
            errors.append(f"{pdk}: label/pdk mismatch")
        if target.get("pdk_display") != expected["display"] or target.get("tile") != "1x2":
            errors.append(f"{pdk}: display/tile mismatch")
        if target.get("clock_period_ns") != 20.0 or target.get("clock_port") != "clk":
            errors.append(f"{pdk}: clock target is not 20 ns / clk")
        if target.get("clock_hz") != 50000000 or target.get("default_density_target_pct") != 60.0:
            errors.append(f"{pdk}: clock_hz or default density target mismatch")
        build = target.get("build_info", {})
        for key, value in {
            "run_label": expected["label"], "workflow_run_id": RUN_ID,
            "workflow_run_attempt": 1, "workflow_commit_sha": WORKFLOW_COMMIT,
            "job_id": expected["job_id"], "job_conclusion": "success",
            "artifact_name": expected["artifact_name"],
            "artifact_zip_bytes": expected["artifact_zip_bytes"],
            "artifact_zip_sha256": expected["artifact_zip_sha256"],
        }.items():
            if build.get(key) != value:
                errors.append(f"{pdk}: build_info.{key} mismatch")
        provenance = target.get("provenance", {})
        if "pdk_root" in provenance:
            errors.append(f"{pdk}: curated provenance leaks pdk_root")
        for key, value in {
            "tt_support_tools_commit": TT_SUPPORT_COMMIT,
            "tt_gds_action_reference_commit": TT_GDS_ACTION_COMMIT,
            "tt_template": expected["template"],
            "tt_template_commit": expected["template_commit"],
            "librelane_version": "3.1.0",
            "librelane_resolved_version": "3.1.0",
            "container_image": TOOL_IMAGE,
            "container_index_digest": TOOL_IMAGE_DIGEST,
            "pdk": pdk,
            "pdk_source": expected["pdk_source"],
            "pdk_version": expected["pdk_version"],
        }.items():
            if provenance.get(key) != value:
                errors.append(f"{pdk}: provenance.{key} mismatch")
        inputs = provenance.get("input_sha256_file", {})
        if inputs.get("src/tt_um_wenda_siliconpilot.sv") != WRAPPER_SHA256:
            errors.append(f"{pdk}: evidence wrapper hash mismatch")
        for rtl, digest in FROZEN_RTL_SHA256.items():
            if inputs.get("src/" + Path(rtl).name) != digest:
                errors.append(f"{pdk}: evidence frozen RTL hash mismatch for {rtl}")
        if provenance.get("implementation_config", {}).get("CLOCK_PERIOD") != 20:
            errors.append(f"{pdk}: resolved CLOCK_PERIOD is not 20")
        if provenance.get("implementation_config", {}).get("CLOCK_PORT") != "clk":
            errors.append(f"{pdk}: resolved CLOCK_PORT is not clk")

        area = target["area"]
        impl = target["implementation"]
        signoff = target["signoff"]
        timing = target["timing"]
        if area["total_instance_count"] != area["stdcell_count_excluding_fill_decap"] + area["fill_decap_count"]:
            errors.append(f"{pdk}: total instance count does not split into stdcell + fill/decap")
        if sum(area["class_counts"].values()) != area["total_instance_count"]:
            errors.append(f"{pdk}: class counts do not sum to total instance count")
        if area["netlist_cell_type_counts"] and sum(area["netlist_cell_type_counts"].values()) != area["total_instance_count"]:
            errors.append(f"{pdk}: netlist cell types do not sum to total instance count")
        if area["pure_logic_count_excluding_tap_antenna_fill"] != (
            area["sequential_ff_count"] + area["general_combinational_count"]
            + area["buffer_clock_inverter_count"]
        ):
            errors.append(f"{pdk}: pure logic count derivation mismatch")
        if not _close(
            area["pure_logic_area_um2"],
            area["stdcell_area_excluding_fill_decap_um2"]
            - area["tap_cell_area_um2"] - area["antenna_diode_cell_area_um2"],
            0.001,
        ):
            errors.append(f"{pdk}: pure logic area derivation mismatch")
        if not _close(
            area["pure_logic_area_um2"],
            area["sequential_ff_area_um2"] + area["general_combinational_area_um2"]
            + area["buffer_clock_inverter_area_um2"],
            0.2,
        ):
            errors.append(f"{pdk}: pure logic class-area sum mismatch")
        if area["decap_count"] + area["filler_count"] != area["fill_decap_count"]:
            errors.append(f"{pdk}: decap+filler does not equal fill/decap count")
        if abs(area["librelane_class_area_sum_delta_um2"]) > 0.2:
            errors.append(f"{pdk}: class-area rounding residual is unexpectedly large")
        if not _close(impl["final_instance_utilization_pct"], impl["final_instance_utilization_fraction"] * 100, 0.001):
            errors.append(f"{pdk}: utilization percent/fraction mismatch")
        if signoff.get("lvs_status") != "PASS" or signoff.get("lvs_final_result") != "Circuits match uniquely.":
            errors.append(f"{pdk}: Netgen LVS is not recorded as PASS")
        if signoff.get("magic_drc_violation_count") != 0 or signoff.get("magic_drc_report_count") != 0:
            errors.append(f"{pdk}: Magic DRC is not zero")
        if impl.get("route_drc_errors") != 0:
            errors.append(f"{pdk}: detailed-route DRC errors are not zero")
        if signoff.get("antenna_violation_count") != 0:
            errors.append(f"{pdk}: antenna violations are not zero")
        if signoff.get("gds_generated") is not True:
            errors.append(f"{pdk}: GDS generation is not true")
        klayout = signoff.get("klayout_drc", {})
        if klayout.get("status") != "NOT_RUN_BY_OFFICIAL_TEMPLATE" or klayout.get("enabled") is not False or klayout.get("violation_count") is not None:
            errors.append(f"{pdk}: KLayout DRC must be recorded as not run, not zero")
        overall = timing["overall"]
        if overall.get("setup_wns_ns") != 0 or overall.get("setup_tns_ns") != 0:
            errors.append(f"{pdk}: setup WNS/TNS is not clean")
        if overall.get("hold_wns_ns") != 0 or overall.get("hold_tns_ns") != 0:
            errors.append(f"{pdk}: hold WNS/TNS is not clean")
        if overall.get("setup_violation_count") != 0 or overall.get("hold_violation_count") != 0:
            errors.append(f"{pdk}: setup/hold violation count is not zero")

        comparison = summary.get("comparison", {}).get("targets", {}).get(pdk, {})
        if comparison.get("actual_open_dp_util_pct") != impl["open_dp_util_pct"]:
            errors.append(f"{pdk}: comparison OpenDP_Util mismatch")
        if comparison.get("actual_final_instance_utilization_pct") != impl["final_instance_utilization_pct"]:
            errors.append(f"{pdk}: comparison final utilization mismatch")
        if comparison.get("stage_a_original_proxy_utilization_pct") != expected["stage_a_proxy_pct"]:
            errors.append(f"{pdk}: Stage A original proxy mismatch")
        if comparison.get("rv6a01_corrected_local_proxy_utilization_pct") != expected["rv6a01_proxy_pct"]:
            errors.append(f"{pdk}: RV-6A-01 corrected proxy mismatch")
        if not _close(comparison.get("actual_pure_logic_area_um2"), area["pure_logic_area_um2"], 0.001):
            errors.append(f"{pdk}: comparison pure logic area mismatch")

        errors.extend(_validate_metrics_against_results(target, pdk, curated_dir, expected))

    if not isinstance(summary.get("limitations"), list) or not summary["limitations"]:
        errors.append("limitations must be a non-empty list")
    local = summary.get("local_revalidation_after_rv6a01", {})
    if local.get("wrapper_sha256") != WRAPPER_SHA256:
        errors.append("local revalidation wrapper hash mismatch")
    if local.get("pin_tb_checks", {}).get("fail_total") != 0 or local.get("pin_tb_checks", {}).get("frames") != 212:
        errors.append("local pin revalidation did not record 212 clean frames")
    if not local.get("frontend", {}).get("all_wall_lints_clean"):
        errors.append("local frontend revalidation not clean")
    if not local.get("equivalence", {}).get("all_equiv_pass"):
        errors.append("local equivalence revalidation not proven")
    return errors


def validate_curated(curated_dir: Path | None = None, root: Path = ROOT) -> list[str]:
    curated_dir = Path(curated_dir) if curated_dir is not None else Path(root) / CURATED_REL
    if not curated_dir.is_dir():
        return [f"curated directory missing: {curated_dir}"]
    errors = validate_manifest(curated_dir)
    try:
        summary = load_json(curated_dir / "results.json")
    except Exception as exc:
        return errors + [f"cannot load results.json: {exc}"]
    if not isinstance(summary, dict):
        return errors + ["results.json root is not an object"]
    try:
        errors.extend(validate_summary(summary, curated_dir, Path(root)))
    except Exception as exc:
        errors.append(f"validator exception (fail closed): {type(exc).__name__}: {exc}")
    errors.extend(_check_forbidden_paths(curated_dir))
    return errors


if __name__ == "__main__":
    import sys

    failures = validate_curated()
    if failures:
        print(f"Phase 6A Stage B validation FAILED ({len(failures)} errors):")
        for failure in failures:
            print(" -", failure)
        raise SystemExit(1)
    print("Phase 6A Stage B curated validation: PASS (0 errors)")
