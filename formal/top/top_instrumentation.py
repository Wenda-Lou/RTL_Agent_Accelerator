"""Elaboration audit for the Phase 3A.2 hierarchical observations and formal state."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from formal.top import top_results as formal


ROOT = Path(__file__).resolve().parents[2]
GENERATED_ROOT = ROOT / "reports" / "generated" / "phase3a" / "top"

def _cell_output_ports(cell_type: str) -> set[str] | None:
    if cell_type == "$dff":
        return {"Q"}
    if cell_type == "$memrd_v2":
        return {"DATA"}
    if cell_type in {"$check", "$memwr_v2"}:
        return set()
    if cell_type.startswith("$"):
        # Standard Yosys combinational cells (mux, arithmetic, comparisons,
        # reductions and buffers) use the Y output port.
        return {"Y"}
    return None


def _parse_cells(lines: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    cells: list[dict[str, Any]] = []
    errors: list[str] = []
    i = 0
    while i < len(lines):
        match = re.match(r"^\s*cell\s+(\S+)\s+(\S+)", lines[i])
        if not match:
            i += 1
            continue
        cell_type = match.group(1)
        block: list[str] = []
        i += 1
        while i < len(lines) and lines[i].strip() != "end":
            block.append(lines[i])
            i += 1
        ports: dict[str, list[tuple[str, str]]] = {}
        params: dict[str, str] = {}
        for raw_line in block:
            connect = re.match(
                r"^\s*connect\s+\\(\S+)\s+(\S+)(?:\s+#\s+(.*?))?\s*$",
                raw_line,
            )
            if connect:
                port = connect.group(1)
                wire_id = connect.group(2)
                comment = (connect.group(3) or "").strip()
                ports.setdefault(port, []).append((wire_id, comment))
                continue
            parameter = re.match(
                r"^\s*parameter\s+\\(\S+)\s+(.+?)\s*$",
                raw_line,
            )
            if parameter:
                params[parameter.group(1)] = parameter.group(2)
        if _cell_output_ports(cell_type) is None:
            errors.append(f"unexpected elaborated cell type {cell_type!r}")
        cells.append({"type": cell_type, "ports": ports, "params": params})
        i += 1
    return cells, errors


def _comment_net_name(port: str, comment: str) -> str | None:
    pieces = comment.split()
    if len(pieces) >= 2 and pieces[0] == "\\" + port:
        return pieces[1].lstrip("\\")
    return None


def parse_instrumentation_rtlil(text: str, depth: int) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    lines = text.splitlines()
    wire_widths: dict[str, int] = {}
    name_to_ids: dict[str, list[str]] = {}
    id_to_names: dict[str, list[str]] = {}

    for line in lines:
        match = re.match(
            r"^\s*wire(?:\s+width\s+(\d+))?\s+(\S+)\s+#\s+\\(.+?)\s*$",
            line,
        )
        if match:
            width = int(match.group(1) or "1")
            wire_id = match.group(2)
            name = match.group(3)
            wire_widths[name] = width
            name_to_ids.setdefault(name, []).append(wire_id)
            id_to_names.setdefault(wire_id, []).append(name)

    cells, cell_errors = _parse_cells(lines)
    errors.extend(cell_errors)

    # Connection records use the source/destination hierarchical comments added
    # by read_slang.  Only named wires count; a literal cannot satisfy an
    # expected alias.
    buf_aliases: list[dict[str, Any]] = []
    for cell_index, cell in enumerate(cells):
        if cell["type"] != "$buf":
            continue
        by_port: dict[str, tuple[str, str | None]] = {}
        for port, records in cell["ports"].items():
            if len(records) != 1:
                continue
            wire_id, comment = records[0]
            by_port[port] = (wire_id, _comment_net_name(port, comment))
        if "A" in by_port and "Y" in by_port:
            source_id, source_name = by_port["A"]
            destination_id, destination_name = by_port["Y"]
            if source_name and destination_name:
                try:
                    width = int(cell["params"].get("WIDTH", "1").strip())
                except ValueError:
                    width = -1
                buf_aliases.append(
                    {
                        "cell_index": cell_index,
                        "source": source_name,
                        "destination": destination_name,
                        "source_id": source_id,
                        "destination_id": destination_id,
                        "width": width,
                    }
                )

    expected_by_source = dict(formal.INSTRUMENTATION_ALIASES)
    expected_aliases = set(expected_by_source)
    expected_destinations = set(expected_by_source.values())
    unexpected_obs_aliases = sorted(
        {
            item["destination"]
            for item in buf_aliases
            if item["destination"].startswith("obs_")
            and item["destination"] not in expected_destinations
        }
    )
    if unexpected_obs_aliases:
        errors.append(f"unexpected observation aliases: {unexpected_obs_aliases}")

    drivers: dict[str, list[dict[str, str]]] = {}
    for cell in cells:
        outputs = _cell_output_ports(cell["type"])
        if outputs is None:
            continue
        for port in outputs:
            for wire_id, _comment in cell["ports"].get(port, []):
                drivers.setdefault(wire_id, []).append(
                    {"cell_type": cell["type"], "port": port}
                )

    expected_widths = formal.expected_alias_widths(depth)
    alias_records: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    width_errors: list[str] = []
    driver_errors: list[str] = []

    for source, destination in expected_by_source.items():
        expected_width = expected_widths[source]
        candidates = [
            item
            for item in buf_aliases
            if item["source"] == source and item["destination"] == destination
        ]
        source_width = wire_widths.get(source)
        destination_width = wire_widths.get(destination)
        if len(candidates) != 1:
            missing.append(f"{source}->{destination} (found {len(candidates)})")
            alias_records[destination] = {
                "source": source,
                "expected_width": expected_width,
                "source_width": source_width,
                "alias_width": destination_width,
                "alias_count": len(candidates),
                "ok": False,
            }
            continue
        alias = candidates[0]
        width_ok = (
            source_width == expected_width
            and destination_width == expected_width
            and alias["width"] == expected_width
        )
        if not width_ok:
            width_errors.append(
                f"{destination}: expected/source/alias/buffer widths "
                f"{expected_width}/{source_width}/{destination_width}/{alias['width']}"
            )

        source_drivers = drivers.get(alias["source_id"], [])
        destination_drivers = drivers.get(alias["destination_id"], [])
        source_connected = bool(source_drivers)
        dest_only_alias = (
            len(destination_drivers) == 1
            and destination_drivers[0]["cell_type"] == "$buf"
        )
        if not source_connected or not dest_only_alias:
            driver_errors.append(
                f"{destination}: source drivers={len(source_drivers)} "
                f"destination drivers={destination_drivers}"
            )

        alias_records[destination] = {
            "source": source,
            "expected_width": expected_width,
            "source_width": source_width,
            "alias_width": destination_width,
            "buffer_width": alias["width"],
            "source_drivers": sorted(
                {driver["cell_type"] for driver in source_drivers}
            ),
            "source_driver_count": len(source_drivers),
            "destination_driver_count": len(destination_drivers),
            "width_ok": width_ok,
            "drivers_ok": source_connected and dest_only_alias,
            "ok": width_ok and source_connected and dest_only_alias,
        }

    if missing:
        errors.append(f"missing/disconnected expected hierarchical aliases: {missing}")
    if len(alias_records) != len(expected_by_source):
        errors.append("not every expected observation alias has a record")
    if width_errors:
        errors.append("alias/network width errors: " + "; ".join(width_errors))
    if driver_errors:
        errors.append("alias/source drive errors: " + "; ".join(driver_errors))

    # Every initialized formal-only state register must start at zero.
    auxiliary_init: dict[str, dict[str, Any]] = {}
    for name in formal.AUX_HISTORY_STATE:
        match = re.search(
            r"^\s*attribute\s+\\init\s+(\S+)\s*$\n"
            r"\s*wire(?:\s+width\s+\d+)?\s+\S+\s+#\s+\\"
            + re.escape(name)
            + r"\s*$",
            text,
            re.MULTILINE,
        )
        value = match.group(1) if match else None
        is_zero = bool(value and re.fullmatch(r"\d+'[0]+", value))
        auxiliary_init[name] = {"init_value": value, "zero_initialized": is_zero}
        if not is_zero:
            errors.append(f"formal-only state {name} is not zero-initialized")
    history_guard_zero = auxiliary_init.get("f_past_valid", {}).get("zero_initialized", False)
    auxiliary_zero = all(item["zero_initialized"] for item in auxiliary_init.values())

    # Formal-only registers must not feed any DUT-owned state register input.
    # Build a forward signal graph through cell output ports and start from
    # every formal-only register Q net.
    dut_dff_inputs: set[str] = set()
    dut_dff_queries: list[str] = []
    for cell in cells:
        if cell["type"] != "$dff":
            continue
        q_records = cell["ports"].get("Q", [])
        d_records = cell["ports"].get("D", [])
        if not q_records or not d_records:
            continue
        q_id = q_records[0][0]
        if any(name.startswith("dut.") for name in id_to_names.get(q_id, [])):
            dut_dff_inputs.add(d_records[0][0])
            dut_dff_queries.append(q_records[0][1])

    adjacency: dict[str, set[str]] = {}
    for cell in cells:
        outputs = _cell_output_ports(cell["type"])
        if not outputs:
            continue
        output_ids = {
            wire_id
            for port in outputs
            for wire_id, _comment in cell["ports"].get(port, [])
        }
        input_ids = {
            wire_id
            for port, records in cell["ports"].items()
            if port not in outputs
            for wire_id, _comment in records
        }
        for input_id in input_ids:
            adjacency.setdefault(input_id, set()).update(output_ids)

    start_ids: set[str] = set()
    for name in formal.AUX_HISTORY_STATE:
        start_ids.update(name_to_ids.get(name, []))
    if len(start_ids) < len(formal.AUX_HISTORY_STATE):
        errors.append("not all formal-only state wires were found for noninterference audit")
    reached = set(start_ids)
    stack = list(start_ids)
    while stack:
        signal = stack.pop()
        for target in adjacency.get(signal, ()):
            if target not in reached:
                reached.add(target)
                stack.append(target)
    reached_dut_named = sorted(
        {
            name
            for wire_id in reached
            for name in id_to_names.get(wire_id, [])
            if name.startswith("dut.")
        }
    )
    reaches_dut_state = bool(reached & dut_dff_inputs) or bool(reached_dut_named)
    if reaches_dut_state:
        errors.append(
            "formal-only state reaches DUT-owned wires/state: "
            f"{reached_dut_named[:5]} (D-input hit={bool(reached & dut_dff_inputs)})"
        )

    detail = {
        "depth": depth,
        "data_width": 18,
        "all_aliases_connected": not missing
        and len(alias_records) == len(expected_by_source)
        and not unexpected_obs_aliases,
        "alias_widths_match": not width_errors,
        "alias_drivers_present": not driver_errors,
        "missing_alias_connections": missing,
        "alias_connections_found": sorted(
            f"{item['source']}->{item['destination']}" for item in buf_aliases
        ),
        "alias_connections": alias_records,
        "expected_alias_count": len(expected_by_source),
        "unexpected_observation_aliases": unexpected_obs_aliases,
        "history_guard_initialized_zero": history_guard_zero,
        "auxiliary_history_initialized_zero": auxiliary_zero,
        "auxiliary_history_init_evidence": auxiliary_init,
        "formal_only_state_does_not_drive_dut": not reaches_dut_state,
        "formal_only_state_start_wire_count": len(start_ids),
        "formal_only_state_reachable_wire_count": len(reached),
        "formal_only_state_reached_dut_named_wires": reached_dut_named,
        "dut_state_dff_count": len(dut_dff_inputs),
        "errors": errors,
    }
    return detail, errors


def collect_instrumentation() -> tuple[dict[str, Any], list[str]]:
    details: dict[str, Any] = {}
    errors: list[str] = []
    yosys = shutil.which("yosys")
    if yosys is None:
        return (
            {
                "status": "FAIL",
                "all_aliases_connected": False,
                "alias_widths_match": False,
                "alias_drivers_present": False,
                "history_guard_initialized_zero": False,
                "auxiliary_history_initialized_zero": False,
                "formal_only_state_does_not_drive_dut": False,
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
        relative_artifact = artifact.relative_to(ROOT).as_posix()
        pipeline = (
            f"read_slang --formal --top top_formal -G FIFO_DEPTH={depth} "
            "-G TIMING_MODE=0 rtl/sync_fifo.sv rtl/int8_multiply_lanes.sv "
            "rtl/dot_product_add_tree.sv rtl/dot_product_top.sv "
            f"formal/top/top_formal.sv; write_rtlil {relative_artifact}"
        )
        completed = subprocess.run(
            [yosys, "-q", "-p", pipeline],
            cwd=ROOT,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
        if completed.returncode != 0 or not artifact.is_file():
            detail = {
                "depth": depth,
                "all_aliases_connected": False,
                "alias_widths_match": False,
                "alias_drivers_present": False,
                "history_guard_initialized_zero": False,
                "auxiliary_history_initialized_zero": False,
                "formal_only_state_does_not_drive_dut": False,
                "errors": [
                    f"read_slang instrumentation elaboration failed with exit "
                    f"{completed.returncode}: "
                    + (completed.stdout + completed.stderr).strip()[-500:]
                ],
            }
            details[str(depth)] = detail
            errors.extend(f"depth {depth}: {detail['errors']}")
            continue
        detail, depth_errors = parse_instrumentation_rtlil(
            artifact.read_text(encoding="utf-8", errors="replace"), depth
        )
        detail["artifact"] = relative_artifact
        detail["read_slang_exit_code"] = completed.returncode
        details[str(depth)] = detail
        errors.extend(f"depth {depth}: {error}" for error in depth_errors)

    all_connected = bool(details) and all(
        detail.get("all_aliases_connected") is True for detail in details.values()
    )
    all_widths = bool(details) and all(
        detail.get("alias_widths_match") is True for detail in details.values()
    )
    all_drivers = bool(details) and all(
        detail.get("alias_drivers_present") is True for detail in details.values()
    )
    all_guard = bool(details) and all(
        detail.get("history_guard_initialized_zero") is True
        for detail in details.values()
    )
    all_aux = bool(details) and all(
        detail.get("auxiliary_history_initialized_zero") is True
        for detail in details.values()
    )
    noninterference = bool(details) and all(
        detail.get("formal_only_state_does_not_drive_dut") is True
        for detail in details.values()
    )
    status = (
        "PASS"
        if not errors
        and all_connected
        and all_widths
        and all_drivers
        and all_guard
        and all_aux
        and noninterference
        else "FAIL"
    )
    return (
        {
            "status": status,
            "frontend": "Yosys read_slang --formal with slang hierarchical references",
            "all_aliases_connected": all_connected,
            "alias_widths_match": all_widths,
            "alias_drivers_present": all_drivers,
            "history_guard_initialized_zero": all_guard,
            "auxiliary_history_initialized_zero": all_aux,
            "formal_only_state_does_not_drive_dut": noninterference,
            "alias_connections": dict(formal.INSTRUMENTATION_ALIASES),
            "depths": details,
            "errors": errors,
        },
        errors,
    )
