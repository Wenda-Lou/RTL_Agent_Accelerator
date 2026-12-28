"""Elaboration audit for the Phase 3A.3 integrity harnesses.

The generic alias/width/initialization/noninterference checker from
formal.top.top_instrumentation is reused by supplying the new, small
observation catalogs.  The existing checker is not modified.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from formal.top import top_instrumentation as generic
from scripts.tool_environment import tool_environment

GENERATED_ROOT = (
    ROOT / "reports" / "generated" / "phase3a" / "integrity" / "instrumentation"
)
DEPTHS = (1, 3, 4)

FIFO_ALIASES = {
    "dut.count": "obs_fifo_count",
    "dut.read_ptr": "obs_fifo_read_ptr",
    "dut.write_ptr": "obs_fifo_write_ptr",
    "dut.push": "obs_fifo_push",
    "dut.pop": "obs_fifo_pop",
}

TOP_ALIASES = {
    "dut.stage1_valid": "obs_stage1_valid",
    "dut.stage2_valid": "obs_stage2_valid",
    "dut.advance": "obs_advance",
    "dut.product0_q": "obs_product0_q",
    "dut.product1_q": "obs_product1_q",
    "dut.product2_q": "obs_product2_q",
    "dut.product3_q": "obs_product3_q",
    "dut.lane_product0": "obs_lane_product0",
    "dut.lane_product1": "obs_lane_product1",
    "dut.lane_product2": "obs_lane_product2",
    "dut.lane_product3": "obs_lane_product3",
    "dut.sum_comb": "obs_sum_comb",
    "dut.sum_q": "obs_sum_q",
    "dut.u_output_fifo.count": "obs_fifo_count",
    "dut.u_output_fifo.read_ptr": "obs_fifo_read_ptr",
    "dut.u_output_fifo.write_ptr": "obs_fifo_write_ptr",
    "dut.u_output_fifo.in_ready": "obs_fifo_in_ready",
}

FIFO_STATE = ("f_past_valid", "f_tracking", "f_trk_data", "f_trk_ahead")
TOP_STATE = (
    "ghost_count",
    "f_past_valid",
    "f_tracking",
    "f_trk_data",
    "f_trk_ahead",
    "f_trk_lane0",
    "f_trk_lane1",
    "f_trk_lane2",
    "f_trk_lane3",
    "f_trk_stall_run",
    "f_trk_head_stall_run",
    "f_trk_seen_max_ahead",
    "f_trk_wrap_seen",
    "f_reset_recovery_stage",
)


def fifo_widths(depth: int) -> dict[str, int]:
    return {
        "dut.count": max(1, depth.bit_length()),
        "dut.read_ptr": max(1, (depth - 1).bit_length()),
        "dut.write_ptr": max(1, (depth - 1).bit_length()),
        "dut.push": 1,
        "dut.pop": 1,
    }


def top_widths(depth: int) -> dict[str, int]:
    widths = {
        "dut.stage1_valid": 1,
        "dut.stage2_valid": 1,
        "dut.advance": 1,
        "dut.lane_product0": 16,
        "dut.lane_product1": 16,
        "dut.lane_product2": 16,
        "dut.lane_product3": 16,
        "dut.product0_q": 16,
        "dut.product1_q": 16,
        "dut.product2_q": 16,
        "dut.product3_q": 16,
        "dut.sum_comb": 18,
        "dut.sum_q": 18,
        "dut.u_output_fifo.count": max(1, depth.bit_length()),
        "dut.u_output_fifo.read_ptr": max(1, (depth - 1).bit_length()),
        "dut.u_output_fifo.write_ptr": max(1, (depth - 1).bit_length()),
        "dut.u_output_fifo.in_ready": 1,
    }
    assert set(widths) == set(TOP_ALIASES)
    return widths


def _parse_with_catalog(
    text: str,
    depth: int,
    aliases: dict[str, str],
    state: tuple[str, ...],
    widths: dict[str, int],
) -> tuple[dict[str, Any], list[str]]:
    original = generic.formal
    generic.formal = SimpleNamespace(
        INSTRUMENTATION_ALIASES=aliases,
        AUX_HISTORY_STATE=state,
        expected_alias_widths=lambda _depth: widths,
    )
    try:
        return generic.parse_instrumentation_rtlil(text, depth)
    finally:
        generic.formal = original


def _memory_records(text: str) -> list[dict[str, Any]]:
    records = []
    for line in text.splitlines():
        match = re.match(
            r"^\s*memory(?:\s+width\s+(\d+))?\s+size\s+(\d+)\s+(\S+)\s+#\s+\\(\S+)\s*$",
            line,
        )
        if match:
            records.append(
                {
                    "width": int(match.group(1) or "1"),
                    "size": int(match.group(2)),
                    "name": match.group(4),
                }
            )
    return records


def _memrd_count(text: str) -> int:
    return len(re.findall(r"^\s*cell \$memrd_v2\b", text, re.MULTILINE))


def collect() -> tuple[dict[str, Any], list[str]]:
    out = os.environ.copy()
    out.update(tool_environment())
    yosys = shutil.which("yosys", path=out["PATH"])
    if yosys is None:
        return {"status": "FAIL", "errors": ["yosys is unavailable"]}, ["yosys is unavailable"]

    GENERATED_ROOT.mkdir(parents=True, exist_ok=True)
    details: dict[str, Any] = {}
    errors: list[str] = []
    for kind, aliases, state, widths_fn in (
        ("fifo", FIFO_ALIASES, FIFO_STATE, fifo_widths),
        ("top_transport", TOP_ALIASES, TOP_STATE, top_widths),
    ):
        for depth in DEPTHS:
            artifact = GENERATED_ROOT / f"{kind}_d{depth}.il"
            if kind == "fifo":
                command = (
                    f"read_slang --formal --top fifo_ordering_formal -G DEPTH={depth} "
                    "rtl/sync_fifo.sv formal/integrity/fifo_ordering_formal.sv"
                )
            else:
                command = (
                    f"read_slang --formal --top top_integrity_formal -DTRANSPORT_ONLY "
                    f"-G FIFO_DEPTH={depth} rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv "
                    "rtl/dot_product_add_tree.sv rtl/dot_product_top.sv "
                    "formal/integrity/top_integrity_formal.sv"
                )
            completed = subprocess.run(
                [yosys, "-q", "-p", command + f"; write_rtlil {artifact.as_posix()}"],
                cwd=ROOT,
                env=out,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                check=False,
            )
            key = f"{kind}_d{depth}"
            if completed.returncode != 0 or not artifact.is_file():
                detail = {
                    "status": "FAIL",
                    "errors": [
                        f"read_slang failed with exit {completed.returncode}: "
                        + (completed.stdout + completed.stderr).strip()[-500:]
                    ],
                }
                details[key] = detail
                errors.append(f"{key}: {detail['errors']}")
                continue

            text = artifact.read_text(encoding="utf-8", errors="replace")
            detail, detail_errors = _parse_with_catalog(
                text, depth, aliases, state, widths_fn(depth)
            )
            memories = _memory_records(text)
            expected_memory = {
                "name": "dut.memory" if kind == "fifo" else "dut.u_output_fifo.memory",
                "width": 18,
                "size": depth,
            }
            memory_ok = any(
                item["name"] == expected_memory["name"]
                and item["width"] == 18
                and item["size"] == depth
                for item in memories
            )
            memrd = _memrd_count(text)
            detail.update(
                {
                    "artifact": artifact.relative_to(ROOT).as_posix(),
                    "memories": memories,
                    "expected_memory": expected_memory,
                    "memory_geometry_ok": memory_ok,
                    "memory_read_cell_count": memrd,
                }
            )
            status_ok = (
                not detail_errors
                and detail.get("all_aliases_connected") is True
                and detail.get("alias_widths_match") is True
                and detail.get("alias_drivers_present") is True
                and detail.get("auxiliary_history_initialized_zero") is True
                and detail.get("formal_only_state_does_not_drive_dut") is True
                and memory_ok
                and memrd >= 1
            )
            detail["status"] = "PASS" if status_ok else "FAIL"
            details[key] = detail
            errors.extend(f"{key}: {item}" for item in detail_errors)
            if not memory_ok:
                errors.append(f"{key}: expected FIFO memory geometry absent/incorrect: {memories}")
            if memrd < 1:
                errors.append(f"{key}: no memory read cell observed")

    overall = {
        "status": "PASS" if details and not errors else "FAIL",
        "frontend": "Yosys read_slang --formal; generic top instrumentation checker reused via injected catalogs",
        "depths": details,
        "errors": errors,
    }
    return overall, errors


if __name__ == "__main__":
    report, problem_list = collect()
    destination = (
        ROOT / "reports" / "generated" / "phase3a" / "integrity"
        / "instrumentation_audit.json"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, detail in report["depths"].items():
        print(
            f"{name}: {detail['status']} aliases={detail.get('expected_alias_count')} "
            f"state={len(detail.get('auxiliary_history_init_evidence', {}))} "
            f"reached_dut={detail.get('formal_only_state_reached_dut_named_wires')} "
            f"memory={detail.get('memory_geometry_ok')} memrd={detail.get('memory_read_cell_count')} "
            f"errors={detail.get('errors')}"
        )
    print("OVERALL", report["status"], "errors", len(problem_list))
    raise SystemExit(0 if report["status"] == "PASS" else 1)
