"""Fail-closed parsers and validator for Phase 5 synthesis/STA evidence."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "4350e20c75944861532c3e1fb113828c2696cbd7"
EXPECTED_TARGETS = (
    "top_d1", "top_d3", "top_d4", "int8_multiply_lanes",
    "dot_product_add_tree", "sync_fifo_d1", "sync_fifo_d3", "sync_fifo_d4",
)
FROZEN_RTL = {
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
}
NAND2_AREA_UM2 = 0.798


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected JSON object")
    return value


def frozen_rtl_errors(root: Path = ROOT) -> list[str]:
    errors = []
    for relative, expected in FROZEN_RTL.items():
        path = root / relative
        if not path.is_file():
            errors.append(f"missing frozen RTL {relative}")
        elif sha256_file(path) != expected:
            errors.append(f"frozen RTL changed: {relative}")
    return errors


def parse_liberty_areas(text: str) -> dict[str, float]:
    """Read every cell's area from a Liberty file without an external parser."""
    starts = list(re.finditer(r"(?m)^\s*cell\s*\(\s*([A-Za-z0-9_]+)\s*\)\s*\{", text))
    areas: dict[str, float] = {}
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        region = text[match.end():end]
        area = re.search(r"(?m)^\s*area\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*;", region)
        if not area:
            raise ValueError(f"Liberty cell lacks area: {match.group(1)}")
        value = float(area.group(1))
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"invalid Liberty area for {match.group(1)}")
        areas[match.group(1)] = value
    if not areas:
        raise ValueError("no Liberty cells found")
    return areas


def parse_yosys_stat_json(text: str) -> dict[str, Any]:
    """Extract the last machine-readable `stat -json` object from a Yosys log."""
    marker = text.rfind('"creator": "Yosys')
    if marker < 0:
        raise ValueError("no Yosys stat JSON marker")
    start = text.rfind("{", 0, marker)
    if start < 0:
        raise ValueError("no opening brace for Yosys stat JSON")
    try:
        value, _end = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid Yosys stat JSON: {exc}") from exc
    if not isinstance(value, dict) or "design" not in value or "modules" not in value:
        raise ValueError("Yosys stat JSON lacks design/modules")
    return value


def summarize_mapped(
    stat: dict[str, Any], liberty_areas: dict[str, float], *, nand2_area_um2: float = NAND2_AREA_UM2
) -> dict[str, Any]:
    design = stat.get("design")
    if not isinstance(design, dict):
        raise ValueError("Yosys stat JSON lacks design")
    counts = design.get("num_cells_by_type")
    if not isinstance(counts, dict) or not counts:
        raise ValueError("Yosys mapped stat lacks num_cells_by_type")
    clean_counts: dict[str, int] = {}
    for name, count in counts.items():
        if not isinstance(name, str) or name.startswith("$") or name not in liberty_areas:
            raise ValueError(f"unmapped/unknown mapped cell type: {name!r}")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            raise ValueError(f"invalid cell count for {name}")
        clean_counts[name] = count
    total = int(design["num_cells"])
    if sum(clean_counts.values()) != total:
        raise ValueError("cell type counts do not sum to num_cells")
    sequential = {
        name: count for name, count in clean_counts.items()
        if name.startswith(("DFF", "SDFF", "DLH", "DLL", "DFFR", "DFFS", "DFFRS"))
    }
    seq_cells = sum(sequential.values())
    computed_area = sum(count * liberty_areas[name] for name, count in clean_counts.items())
    reported_area = float(design["area"])
    if not math.isclose(computed_area, reported_area, rel_tol=0.0, abs_tol=0.00001):
        raise ValueError("cell areas do not sum to Yosys reported area")
    seq_area = sum(count * liberty_areas[name] for name, count in sequential.items())
    rep_seq_area = float(design.get("sequential_area", seq_area))
    if not math.isclose(seq_area, rep_seq_area, rel_tol=0.0, abs_tol=0.00001):
        raise ValueError("sequential cell area mismatch")
    return {
        "status": "PASS", "total_cells": total, "sequential_cells": seq_cells,
        "combinational_cells": total - seq_cells,
        "area_um2": round(reported_area, 6),
        "area_ge": round(reported_area / nand2_area_um2, 6),
        "sequential_area_um2": round(seq_area, 6),
        "combinational_area_um2": round(reported_area - seq_area, 6),
        "cell_types": dict(sorted(clean_counts.items())),
        "sequential_cell_types": dict(sorted(sequential.items())),
    }


_FLOAT = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_NUM = re.compile(_FLOAT)


def parse_opensta_metric(text: str, name: str) -> float:
    """Parse a scalar WNS or TNS report (accepts numeric/colon/max forms)."""
    name_low = name.lower().replace("_", " ")
    candidates = []
    for line in text.splitlines():
        low = line.lower()
        if name_low in low or "worst negative slack" in low or "total negative slack" in low:
            values = _NUM.findall(line)
            if values:
                candidates.append(float(values[-1]))
    if candidates:
        return candidates[-1]
    values = _NUM.findall(text)
    if len(values) == 1:
        return float(values[0])
    raise ValueError(f"cannot parse {name} from OpenSTA report")


def parse_opensta_checks(text: str) -> dict[str, Any]:
    """Parse the first (worst) max-delay path summary from report_checks."""
    start = re.search(r"(?m)^\s*Startpoint:\s*(\S+)", text)
    end = re.search(r"(?m)^\s*Endpoint:\s*(\S+)", text)
    slack_line = ""
    slack_value = None
    for line in text.splitlines():
        if re.search(r"\bslack\s*\((?:MET|VIOLATED)\)", line):
            slack_line = line
            after = re.search(rf"slack\s*\((?:MET|VIOLATED)\)\s*({_FLOAT})", line)
            before = _NUM.findall(line.split("slack", 1)[0])
            if after:
                slack_value = float(after.group(1))
            elif before:
                slack_value = float(before[-1])
            break
    if not start or not end or slack_value is None:
        raise ValueError("OpenSTA report_checks lacks Startpoint/Endpoint/slack")
    # Count explicit pin/cell transition rows in this first path. This is a
    # reported cell-row count, not a Yosys topological length.
    region_start = start.end()
    region_end = text.find(slack_line, region_start)
    region = text[region_start:region_end if region_end >= 0 else len(text)]
    depth = 0
    for line in region.splitlines():
        if re.match(rf"^\s*{_FLOAT}\s+{_FLOAT}\s+[\^v]\s+\S+\s+\([A-Za-z][A-Za-z0-9_]*\)\s*$", line):
            if not re.search(r"\b(clock|data arrival|input external delay)\b", line):
                depth += 1
    return {"startpoint": start.group(1), "endpoint": end.group(1), "slack_ns": slack_value, "depth": depth}


def validate_provenance(provenance: dict[str, Any], root: Path = ROOT, *, require_local_library: bool = True) -> list[str]:
    errors = []
    if provenance.get("schema") != 1:
        errors.append("provenance schema must be 1")
    lib = provenance.get("library") or {}
    path = root / str(lib.get("local_path", ""))
    if require_local_library:
        if not path.is_file():
            errors.append("pinned Nangate45 Liberty is missing from ignored .tools")
        elif sha256_file(path) != lib.get("sha256"):
            errors.append("Nangate45 Liberty SHA-256 differs from provenance")
    if lib.get("nand2_x1", {}).get("area_um2") != NAND2_AREA_UM2:
        errors.append("NAND2_X1 area differs from validated 0.798 um^2")
    units = lib.get("liberty_units") or {}
    if units.get("time") != "1ns" or units.get("capacitive_load") != "1ff (1 fF)":
        errors.append("Liberty units are not the validated ns/fF pair")
    if (lib.get("license") or {}).get("spdx_id") != "Apache-2.0":
        errors.append("Nangate45 upstream license is not recorded as Apache-2.0")
    opensta = provenance.get("opensta") or {}
    if "not_installed_native_windows" not in str(opensta.get("status", "")):
        errors.append("unexpected OpenSTA native-host status")
    if opensta.get("official_master_commit_at_probe") != "f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3":
        errors.append("OpenSTA source commit is not pinned to the approved revision")
    if opensta.get("source_archive_sha256") != "56d20f68dc527e738c971105210509ac46bc1ad6caf7e605a30656b57d745342":
        errors.append("OpenSTA source archive hash is not recorded")
    return errors


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def validate_timing(timing: dict[str, Any]) -> list[str]:
    errors = []
    status = timing.get("status")
    if status == "UNAVAILABLE_TOOL_MISSING":
        if timing.get("sweep") != []:
            errors.append("unavailable timing must have empty sweep")
        for key in ("wns_ns", "tns_ns", "fmax_mhz", "critical_startpoint", "critical_endpoint"):
            if timing.get(key) is not None:
                errors.append(f"unavailable timing must not state {key}")
        if not timing.get("reason"):
            errors.append("unavailable timing needs an explicit reason")
    elif status == "AVAILABLE":
        sweep = timing.get("sweep")
        if not isinstance(sweep, list) or not sweep:
            errors.append("available timing requires a non-empty sweep")
        else:
            for point in sweep:
                if not _is_number(point.get("period_ns")) or point["period_ns"] <= 0:
                    errors.append("timing sweep has invalid period")
                for key in ("wns_ns", "tns_ns", "worst_slack_ns"):
                    if not _is_number(point.get(key)):
                        errors.append(f"timing point missing numeric {key}")
                if not point.get("startpoint") or not point.get("endpoint"):
                    errors.append("timing point lacks critical start/end")
                if not isinstance(point.get("depth"), int) or point["depth"] < 0:
                    errors.append("timing point lacks critical path cell-row depth")
            for key in ("max_measured_fmax_mhz", "fmax_lower_bound_mhz", "fmax_upper_bound_mhz"):
                value = timing.get(key)
                if value is not None and not _is_number(value):
                    errors.append(f"invalid measured Fmax field {key}")
            if "fmax_lower_bound_mhz" not in timing or "fmax_upper_bound_mhz" not in timing or "max_measured_fmax_mhz" not in timing:
                errors.append("available timing lacks Fmax sweep bounds")
            if not isinstance(timing.get("meets_10ns_target"), bool):
                errors.append("available timing lacks meets_10ns_target boolean")
    else:
        errors.append(f"unknown timing status {status!r}")
    return errors


def validate_results(summary: dict[str, Any], root: Path = ROOT, *, require_local_library: bool = True) -> list[str]:
    errors = []
    if summary.get("schema") != 1 or summary.get("stage") != "Phase5 Stage B":
        errors.append("summary schema/stage mismatch")
    if summary.get("baseline_commit") != BASE_COMMIT:
        errors.append("baseline commit mismatch")
    errors.extend(frozen_rtl_errors(root))
    if summary.get("original_rtl_sha256") != FROZEN_RTL:
        errors.append("original RTL hashes differ from frozen values")
    if summary.get("original_rtl_unchanged_before") is not True or summary.get("original_rtl_unchanged_after") is not True:
        errors.append("frozen RTL before/after check was not true")
    provenance_path = root / "synthesis" / "library_provenance.json"
    try:
        provenance = load_json(provenance_path)
    except Exception as exc:
        return errors + [f"library provenance cannot be loaded: {exc}"]
    errors.extend(validate_provenance(provenance, root, require_local_library=require_local_library))
    if summary.get("library", {}).get("sha256") != provenance.get("library", {}).get("sha256"):
        errors.append("summary library SHA-256 differs from provenance")
    mapped = summary.get("mapped") or {}
    targets = mapped.get("targets")
    if mapped.get("status") != "PASS" or not isinstance(targets, dict):
        errors.append("mapped synthesis status is not PASS")
    elif set(targets) != set(EXPECTED_TARGETS):
        errors.append("mapped targets differ from expected eight targets")
    else:
        for name, t in targets.items():
            if t.get("status") != "PASS":
                errors.append(f"{name}: mapped status not PASS")
            counts = t.get("cell_types")
            if not isinstance(counts, dict) or not counts:
                errors.append(f"{name}: missing mapped cell type counts")
                continue
            if any(c.startswith("$") for c in counts) or sum(counts.values()) != t.get("total_cells"):
                errors.append(f"{name}: unmapped or uncounted cells")
            if t.get("sequential_cells", -1) + t.get("combinational_cells", -1) != t.get("total_cells"):
                errors.append(f"{name}: seq+comb count mismatch")
            if not _is_number(t.get("area_um2")) or t["area_um2"] <= 0:
                errors.append(f"{name}: invalid mapped area")
            if _is_number(t.get("area_ge")) and _is_number(t.get("area_um2")):
                if not math.isclose(t["area_ge"], round(t["area_um2"] / NAND2_AREA_UM2, 6), abs_tol=1e-5):
                    errors.append(f"{name}: GE arithmetic mismatch")
            if not _is_number(t.get("sequential_area_um2")) or not _is_number(t.get("combinational_area_um2")):
                errors.append(f"{name}: missing sequential/combinational area")
            if not _is_number(t.get("area_um2")) or not math.isclose(t.get("sequential_area_um2", 0) + t.get("combinational_area_um2", 0), t.get("area_um2"), abs_tol=0.001):
                errors.append(f"{name}: area components do not sum to total")
    errors.extend(validate_timing(summary.get("timing") or {}))
    curated = root / "reports" / "phase5"
    manifest = curated / "SHA256SUMS.txt"
    if not manifest.is_file():
        errors.append("missing reports/phase5/SHA256SUMS.txt")
    else:
        entries = {}
        for line in manifest.read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})  ([^/][^\r\n]*)", line)
            if not match:
                errors.append("malformed curated manifest line")
                continue
            entries[match.group(2)] = match.group(1)
        actual = {p.name for p in curated.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt"}
        if set(entries) != actual:
            errors.append("curated manifest coverage mismatch")
        for name, digest in entries.items():
            if sha256_file(curated / name) != digest:
                errors.append(f"curated manifest hash mismatch: {name}")
    return errors
