"""Property catalog and Sby evidence validation for the Phase 6B wrapper formal.

The low-level Sby status/log/XML parsers are the reviewed Phase 3A.3 parsers
from ``formal.integrity.integrity_results``; this module reuses them unchanged
and adds the Phase 6B inventory and per-mode state requirements.
"""

from __future__ import annotations

from typing import Any, Iterable

from formal.integrity.integrity_results import (
    parse_logfile,
    parse_sby_status,
    parse_xml_inventory,
)

REQUIRED_ASSERTIONS = (
    "A01_uio_oe_constant",
    "A02_uio_out_low_bits_zero",
    "A03_uio_out_pin_map",
    "A04_wr_ready_equation",
    "A05_rd_valid_equation",
    "A06_in_frame_start_equation",
    "A07_out_byte0_equation",
    "A08_core_input_aliases",
    "A09_monitor_wr_idx_equiv",
    "A09b_core_in_valid_only_after_frame",
    "A10_monitor_in_buf_valid_equiv",
    "A10b_rd_idx_bounds",
    "A11_monitor_rd_idx_equiv",
    "A12_no_core_valid_before_frame",
    "A12a_accepted_byte_monitor_relation",
    "A12b_accepted_byte_monitor_bound",
    "A12c_no_frame_valid_before_eight_bytes",
    "A13_core_input_stall_valid_stable",
    "A14_core_input_stall_data_stable",
    "A15_core_out_ready_only_byte2_handshake",
    "A15b_core_out_ready_equation",
    "A16_reset_clears_wr_idx",
    "A17_reset_clears_rd_idx",
    "A18_reset_clears_in_buf_valid",
    "A19_ena_or_reset_masks_host_handshake",
    "A20_busy_write_refused",
    "A21_wr_idx_holds_without_handshake",
    "A22_rd_idx_holds_without_handshake",
    "A23_core_handoff_clears_input_buffer",
    "A25_invalid_core_output_is_zero",
    "A26a_byte0_is_result_lsb",
    "A26b_byte1_is_result_mid",
    "A26c_byte2_sign_extends_int18",
)

REQUIRED_COVERS = (
    "C01_first_write_byte_accepted",
    "C02_frame_buffer_filled",
    "C03_core_input_handshake",
    "C04_core_input_stall",
    "C05_core_result_valid",
    "C06_read_byte0_handshake",
    "C07_read_byte1_handshake",
    "C08_read_byte2_handshake_pops",
    "C09_ena_low_blocks_pending_result",
    "C10_busy_write_rejected",
    "C11_mid_frame_reset_asserted",
    "C12_six_frame_saturation",
    "C13_seventh_frame_refused",
    "C14_reset_after_a_result",
    "C15_recovered_frame_after_reset",
)

# Required user-facing proof obligations mapped to the formal properties that
# establish them.  Every named property is proved by the unbounded k-induction
# task and is also included in the bounded BMC and cover inventories.
FORMAL_REQUIREMENTS: dict[str, dict[str, Any]] = {
    "uio_oe_constant_11111100": {
        "description": "uio_oe is the constant 8'b1111_1100 on every cycle, including reset",
        "assertions": ("A01_uio_oe_constant",),
    },
    "no_core_in_valid_before_eight_accepted_bytes": {
        "description": "core_in_valid cannot be high before eight accepted host write bytes",
        "assertions": (
            "A12_no_core_valid_before_frame",
            "A12a_accepted_byte_monitor_relation",
            "A12b_accepted_byte_monitor_bound",
            "A12c_no_frame_valid_before_eight_bytes",
            "A09b_core_in_valid_only_after_frame",
            "A09_monitor_wr_idx_equiv",
            "A10_monitor_in_buf_valid_equiv",
        ),
    },
    "core_input_valid_and_data_stable_while_stalled": {
        "description": "core_in_valid and core_in_data remain stable while core_in_valid && !core_in_ready",
        "assertions": (
            "A13_core_input_stall_valid_stable",
            "A14_core_input_stall_data_stable",
        ),
    },
    "core_out_ready_only_on_byte2_read_handshake": {
        "description": "core_out_ready is asserted only for the byte-2 host read handshake",
        "assertions": (
            "A05_rd_valid_equation",
            "A11_monitor_rd_idx_equiv",
            "A15_core_out_ready_only_byte2_handshake",
            "A15b_core_out_ready_equation",
        ),
    },
    "reset_clears_host_control_state": {
        "description": "a sampled reset edge clears wr_idx_q, rd_idx_q and in_buf_valid_q",
        "assertions": (
            "A16_reset_clears_wr_idx",
            "A17_reset_clears_rd_idx",
            "A18_reset_clears_in_buf_valid",
        ),
    },
    "ena_and_reset_pin_isolation": {
        "description": "ena==0 or rst_n==0 masks every exposed ready/valid/status handshake pin",
        "assertions": (
            "A04_wr_ready_equation",
            "A19_ena_or_reset_masks_host_handshake",
            "A20_busy_write_refused",
        ),
    },
    "byte_slice_sign_extension_and_x_safe_mask": {
        "description": "result bytes are LSB-first with sign-extended byte 2 and zero mask when invalid",
        "assertions": (
            "A25_invalid_core_output_is_zero",
            "A26a_byte0_is_result_lsb",
            "A26b_byte1_is_result_mid",
            "A26c_byte2_sign_extends_int18",
        ),
    },
}


def parse_task_xml(
    xml_text: str, *, task: str
) -> tuple[dict[str, Any], list[str]]:
    """Parse one task XML against the Phase 6B inventory."""
    return parse_xml_inventory(
        xml_text,
        expected_mode=task,
        expected_assertions=REQUIRED_ASSERTIONS,
        expected_covers=REQUIRED_COVERS,
        expected_suite=task,
        expected_module="tt_wrapper_formal",
        expected_package="tt_wrapper",
    )


def validate_parsed_states(
    task: str, xml_detail: dict[str, Any]
) -> list[str]:
    """Require the expected per-mode assertion/cover states."""
    errors: list[str] = []
    assertion_states = xml_detail.get("assertion_states", {})
    cover_states = xml_detail.get("cover_states", {})
    if set(assertion_states) != set(REQUIRED_ASSERTIONS):
        errors.append("assertion inventory does not match the Phase 6B catalog")
    if set(cover_states) != set(REQUIRED_COVERS):
        errors.append("cover inventory does not match the Phase 6B catalog")
    if task in {"bmc", "prove"}:
        bad_assertions = {
            name: state
            for name, state in assertion_states.items()
            if state != "passed"
        }
        if bad_assertions:
            errors.append(f"assertions not passed: {bad_assertions}")
        bad_covers = {
            name: state for name, state in cover_states.items() if state != "skipped"
        }
        if bad_covers:
            errors.append(f"covers were not skipped in proof mode: {bad_covers}")
    elif task == "cover":
        bad_covers = {
            name: state for name, state in cover_states.items() if state != "passed"
        }
        if bad_covers:
            errors.append(f"covers not reached: {bad_covers}")
        bad_assertions = {
            name: state
            for name, state in assertion_states.items()
            if state != "skipped"
        }
        if bad_assertions:
            errors.append(f"assertions were not skipped in cover mode: {bad_assertions}")
        tracefiles = xml_detail.get("cover_tracefiles", {})
        missing = sorted(set(REQUIRED_COVERS) - set(tracefiles))
        if missing:
            errors.append(f"cover witness traces missing: {missing}")
    else:
        errors.append(f"unknown Sby task mode: {task!r}")
    return errors


__all__ = [
    "FORMAL_REQUIREMENTS",
    "REQUIRED_ASSERTIONS",
    "REQUIRED_COVERS",
    "parse_logfile",
    "parse_sby_status",
    "parse_task_xml",
    "validate_parsed_states",
]
