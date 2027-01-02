"""Fail-closed validation for the curated Phase 6B wrapper DV/formal evidence.

The validator checks the SHA-256 manifest, the frozen D-09-A4 contract, the
promoted wrapper and frozen core hashes, every per-case cocotb result payload,
the formal task status/log/XML evidence, all 15 cover VCD witnesses, and the
required report/spec statements.  It never runs a simulator or formal tool and
never edits RTL.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from asic.formal.tt_wrapper_results import (
    FORMAL_REQUIREMENTS,
    REQUIRED_ASSERTIONS,
    REQUIRED_COVERS,
    parse_logfile,
    parse_sby_status,
    parse_task_xml,
    validate_parsed_states,
)
from asic.phase6b_constants import (
    DIRECTED_CASES,
    DV_SEEDS,
    DV_TARGET_PER_SEED,
    DV_TOTAL_COMPLETED_TARGET,
    FIFO_DEPTH,
    FORMAL_SBY_FILE,
    FROZEN_RTL_SHA256,
    PHASE6B_SCHEMA,
    RANDOM_CASE,
    SIX_FRAME_LIMIT,
    UIO_OE_LITERAL,
    WRAPPER_PROMOTED,
    WRAPPER_SHA256,
    WRAPPER_SIZE_BYTES,
    WRAPPER_SOURCE,
)

ROOT = Path(__file__).resolve().parents[1]
CURATED = ROOT / "reports" / "asic" / "phase6b"
SCENARIOS = {
    "arithmetic": "wrapper-directed-arithmetic",
    "midframe-reset": "wrapper-directed-midframe-reset",
    "busy-write-rejection": "wrapper-directed-busy-write-rejection",
    "ena-isolation": "wrapper-directed-ena-isolation",
    "six-frame-saturation": "wrapper-directed-six-frame-saturation",
    "random": "wrapper-random",
}
SATURATION_SHAPE = {
    "FIFO": 4,
    "Stage2": 1,
    "Stage1": 0,
    "in_buf": 1,
    "advance": 0,
}
SATURATION_EXPECTED = [70, 18, -65024, 65536, -128, 16129]
SATURATION_EXPECTED_BYTES = [
    ["0x46", "0x00", "0x00"],
    ["0x12", "0x00", "0x00"],
    ["0x00", "0x02", "0xff"],
    ["0x00", "0x00", "0x01"],
    ["0x80", "0xff", "0xff"],
    ["0x01", "0x3f", "0x00"],
]
ERROR_KEYS = {"arithmetic", "ordering", "protocol", "x_state", "simulation"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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
    patterns = ("/home/runner/", "C:\\Users\\", "/Users/", "\\AppData\\")
    drive_pattern = re.compile(r"\b[A-Za-z]:[\\/]")
    text_suffixes = {".json", ".md", ".txt", ".csv", ".yaml", ".yml", ".sby", ".xml"}
    for path in sorted(p for p in curated_dir.rglob("*") if p.is_file()):
        if path.suffix.lower() not in text_suffixes:
            continue
        relative = path.relative_to(curated_dir).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in patterns:
            if pattern in text:
                errors.append(
                    f"runner-host-specific path pattern {pattern!r} in {relative}"
                )
        if drive_pattern.search(text):
            errors.append(f"absolute drive-letter path in {relative}")
    return errors


def _within(base: Path, relative: Any) -> Path | None:
    if not isinstance(relative, str) or not relative:
        return None
    if relative.startswith("/") or "\\" in relative:
        return None
    posix = Path(relative)
    if ".." in posix.parts:
        return None
    candidate = (base / relative).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    return candidate


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"0x[0-9a-f]{16}", value) is not None


def _error_counts_zero(payload: dict[str, Any], errors: list[str], label: str) -> None:
    counts = payload.get("error_counts")
    if not isinstance(counts, dict):
        errors.append(f"{label}: error_counts missing")
        return
    if set(counts) != ERROR_KEYS:
        errors.append(f"{label}: error_counts keys are not the five required classes")
        return
    if any(value != 0 for value in counts.values()):
        errors.append(f"{label}: non-zero error count")


def _general_dv_checks(
    case: str, payload: Any, errors: list[str], *, seed: int | None, target: int | None
) -> None:
    label = f"DV[{case}]"
    if not isinstance(payload, dict):
        errors.append(f"{label}: evidence is not a JSON object")
        return
    if payload.get("status") != "PASS":
        errors.append(f"{label}: status is not PASS")
    if payload.get("scenario") != SCENARIOS[case]:
        errors.append(f"{label}: scenario mismatch")
    if payload.get("fifo_depth") != FIFO_DEPTH:
        errors.append(f"{label}: FIFO_DEPTH is not 4")
    _error_counts_zero(payload, errors, label)
    scoreboard = payload.get("scoreboard")
    if not isinstance(scoreboard, dict):
        errors.append(f"{label}: scoreboard snapshot is missing")
        return
    if scoreboard.get("capacity_limit") != SIX_FRAME_LIMIT:
        errors.append(f"{label}: scoreboard capacity limit is not six")
    if scoreboard.get("input_buffer_capacity") != 1:
        errors.append(f"{label}: scoreboard input-buffer capacity is not one")
    if scoreboard.get("fifo_depth") != FIFO_DEPTH:
        errors.append(f"{label}: scoreboard FIFO depth is not four")
    accepted = scoreboard.get("accepted")
    completed = scoreboard.get("completed")
    flushed = scoreboard.get("flushed")
    outstanding = scoreboard.get("outstanding")
    if not all(_is_int(value) for value in (accepted, completed, flushed, outstanding)):
        errors.append(f"{label}: scoreboard accounting values are not integers")
        return
    if outstanding != 0:
        errors.append(f"{label}: scoreboard did not drain")
    if accepted != completed + flushed:
        errors.append(f"{label}: accepted != completed + flushed")
    max_outstanding = scoreboard.get("max_outstanding")
    if not _is_int(max_outstanding) or not 0 <= max_outstanding <= SIX_FRAME_LIMIT:
        errors.append(f"{label}: maximum outstanding is outside 0..6")

    counters = payload.get("counters")
    if not isinstance(counters, dict):
        errors.append(f"{label}: counters missing")
        counters = {}
    checks = payload.get("checks")
    if not isinstance(checks, dict):
        errors.append(f"{label}: checks missing")
        checks = {}
    cycles = payload.get("cycles")
    if not _is_int(cycles) or cycles <= 0:
        errors.append(f"{label}: cycle count is not positive")
    if counters.get("frames_accepted") != accepted:
        errors.append(f"{label}: frame acceptance counter disagrees with scoreboard")
    if counters.get("frames_completed") != completed:
        errors.append(f"{label}: frame completion counter disagrees with scoreboard")
    if checks.get("completed_frame_checks") != completed:
        errors.append(f"{label}: completed-frame check count disagrees with scoreboard")
    if not _is_int(checks.get("pin_contract_samples")) or checks["pin_contract_samples"] <= 0:
        errors.append(f"{label}: no pin contract samples recorded")
    if checks.get("uio_oe_constant_checks") != checks.get("pin_contract_samples"):
        errors.append(f"{label}: uio_oe was not checked at every pin contract sample")
    if _is_int(cycles) and checks.get("output_x_state_samples") != 2 * cycles:
        errors.append(f"{label}: output X-state sample count is not 2 per cycle")
    if not _is_int(checks.get("read_byte_value_checks")) or checks["read_byte_value_checks"] <= 0:
        errors.append(f"{label}: no read-byte value checks recorded")

    expected_write_transfers = 8 * accepted + counters.get(
        "reset_aborted_write_bytes", 0
    )
    if counters.get("write_transfers") != expected_write_transfers:
        errors.append(f"{label}: write transfer accounting disagrees with frames/reset")
    expected_read_transfers = 3 * completed + counters.get("reset_aborted_read_bytes", 0)
    if counters.get("read_transfers") != expected_read_transfers:
        errors.append(f"{label}: read transfer accounting disagrees with frames/reset")

    if case == RANDOM_CASE:
        if payload.get("seed") != seed:
            errors.append(f"{label}: seed mismatch")
        if payload.get("target_frames") != target:
            errors.append(f"{label}: target frame count mismatch")
        if accepted != target or completed != target or flushed != 0:
            errors.append(f"{label}: random run did not complete exactly its target")
        if counters.get("read_transfers") != 3 * int(target or -1):
            errors.append(f"{label}: random read transfers are not three per frame")
        if counters.get("reset_edges") != 0:
            errors.append(f"{label}: random regression unexpectedly reset")
        metrics = payload.get("test_metrics", {}).get("random_regression", {})
        if metrics.get("seed") != seed or metrics.get("target_frames") != target:
            errors.append(f"{label}: random test metrics seed/target mismatch")
        if metrics.get("frames_completed") != target:
            errors.append(f"{label}: random test metrics completion count mismatch")
        if metrics.get("frames_flushed") != 0:
            errors.append(f"{label}: random test metrics report flushed frames")
        if not _is_int(metrics.get("write_bubble_cycles")) or metrics["write_bubble_cycles"] <= 0:
            errors.append(f"{label}: random regression never inserted write bubbles")
        if not _is_int(metrics.get("forced_read_low_cycles")) or metrics["forced_read_low_cycles"] <= 0:
            errors.append(f"{label}: random regression never forced read backpressure")
        if not _is_int(metrics.get("reserved_bits_randomized_cycles")) or metrics["reserved_bits_randomized_cycles"] <= 0:
            errors.append(f"{label}: random regression never randomized reserved bits")
        if not _is_sha256(metrics.get("word_stream_sha256")):
            errors.append(f"{label}: random word-stream digest is not a SHA-256")
        if not _is_sha256(payload.get("completion_sequence_sha256")):
            errors.append(f"{label}: random completion digest is not a SHA-256")
        for counter in ("busy_write_attempts", "read_stall_cycles", "read_bubble_cycles"):
            if not _is_int(counters.get(counter)) or counters[counter] <= 0:
                errors.append(f"{label}: random regression never exercised {counter}")
        if payload.get("completion_count") != target:
            errors.append(f"{label}: random completion history count mismatch")
    else:
        if payload.get("seed") is not None or payload.get("target_frames") is not None:
            errors.append(f"{label}: directed case unexpectedly has seed/target")


def _validate_arithmetic(payload: dict[str, Any], errors: list[str]) -> None:
    label = "DV[arithmetic]"
    metrics = payload.get("test_metrics", {}).get("directed_arithmetic", {})
    cases = metrics.get("cases")
    if not isinstance(cases, list) or len(cases) < 9:
        errors.append(f"{label}: arithmetic case table is incomplete")
        return
    if metrics.get("case_count") != len(cases):
        errors.append(f"{label}: arithmetic case_count mismatch")
    by_label = {case.get("label"): case for case in cases if isinstance(case, dict)}
    expected = {
        "minimum_-65024": (-65024, ["0x00", "0x02", "0xff"], "0xff0200"),
        "maximum_+65536": (65536, ["0x00", "0x00", "0x01"], "0x010000"),
        "negative_-128": (-128, ["0x80", "0xff", "0xff"], "0xffff80"),
    }
    for name, (value, byte_list, raw) in expected.items():
        case = by_label.get(name)
        if not isinstance(case, dict):
            errors.append(f"{label}: missing arithmetic case {name}")
            continue
        if case.get("expected") != value or case.get("actual") != value:
            errors.append(f"{label}: arithmetic case {name} has wrong value")
        if case.get("read_bytes_hex") != byte_list or case.get("raw_int24_hex") != raw:
            errors.append(f"{label}: arithmetic case {name} has wrong read bytes")
        if case.get("passed") is not True:
            errors.append(f"{label}: arithmetic case {name} is not marked passed")
    for case in cases:
        if not isinstance(case, dict) or case.get("passed") is not True:
            errors.append(f"{label}: an arithmetic case is not marked passed")
        if not _is_hex64(case.get("input_word_hex")):
            errors.append(f"{label}: an arithmetic case has an invalid input word")
    if cases[-1].get("actual") != 0:
        errors.append(f"{label}: arithmetic evidence tail is not the cancellation case")


def _validate_midframe_reset(payload: dict[str, Any], errors: list[str]) -> None:
    label = "DV[midframe-reset]"
    metrics = payload.get("test_metrics", {}).get("directed_midframe_reset", {})
    cases = metrics.get("cases")
    if not isinstance(cases, list) or len(cases) != 7:
        errors.append(f"{label}: expected seven mid-frame reset cases")
        return
    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            errors.append(f"{label}: malformed reset case")
            continue
        if case.get("bytes_written_before_reset") != index:
            errors.append(f"{label}: reset case byte count is not {index}")
        for flag in (
            "reset_cleared_wr_idx_q",
            "reset_cleared_rd_idx_q",
            "reset_cleared_in_buf_valid_q",
            "passed",
        ):
            if case.get(flag) is not True:
                errors.append(f"{label}: reset case {index} lacks {flag}")
        if case.get("ghost_outputs") != 0:
            errors.append(f"{label}: reset case {index} reports a ghost output")
        if case.get("post_reset_clean_result") != index + 10:
            errors.append(f"{label}: reset case {index} clean-frame result mismatch")
    if metrics.get("reset_edges") != 7:
        errors.append(f"{label}: reset_edges is not seven")
    if metrics.get("aborted_bytes_total") != sum(range(1, 8)):
        errors.append(f"{label}: aborted byte total is not 28")
    counters = payload.get("counters", {})
    if counters.get("reset_edges") != 7 or counters.get("reset_aborted_write_bytes") != 28:
        errors.append(f"{label}: reset counters mismatch")
    scoreboard = payload.get("scoreboard", {})
    if scoreboard.get("accepted") != 7 or scoreboard.get("completed") != 7:
        errors.append(f"{label}: reset test did not complete seven clean frames")


def _validate_busy_write(payload: dict[str, Any], errors: list[str]) -> None:
    label = "DV[busy-write-rejection]"
    metrics = payload.get("test_metrics", {}).get("directed_busy_write_rejection", {})
    if metrics.get("frames_filled_before_poison") != 6:
        errors.append(f"{label}: not six frames filled")
    if not _is_int(metrics.get("poison_cycles")) or metrics["poison_cycles"] <= 0:
        errors.append(f"{label}: poison write window is missing")
    if metrics.get("poison_accepts") != 0:
        errors.append(f"{label}: a poison write was accepted")
    if metrics.get("in_buf_q_unchanged") is not True or metrics.get("wr_idx_stayed_zero") is not True:
        errors.append(f"{label}: busy rejection did not preserve input-buffer state")
    if metrics.get("expected_frame_results") != SATURATION_EXPECTED:
        errors.append(f"{label}: expected frame results mismatch")
    if metrics.get("drained_results") != SATURATION_EXPECTED:
        errors.append(f"{label}: drained results mismatch or reordered")
    if metrics.get("seventh_result_absent") is not True:
        errors.append(f"{label}: seventh-result absence not recorded")
    if metrics.get("post_drain_recovery_result") != 0:
        errors.append(f"{label}: post-drain recovery result mismatch")
    if not _is_int(metrics.get("busy_write_attempts_total")) or metrics["busy_write_attempts_total"] <= 0:
        errors.append(f"{label}: no busy write attempts recorded")
    if not isinstance(metrics.get("busy_state_examples"), list) or not metrics["busy_state_examples"]:
        errors.append(f"{label}: busy-state examples missing")
    scoreboard = payload.get("scoreboard", {})
    if scoreboard.get("accepted") != 7 or scoreboard.get("completed") != 7:
        errors.append(f"{label}: expected six saturated frames plus one recovery frame")


def _validate_ena_isolation(payload: dict[str, Any], errors: list[str]) -> None:
    label = "DV[ena-isolation]"
    metrics = payload.get("test_metrics", {}).get("directed_ena_isolation", {})
    cycles = metrics.get("ena_low_cycles")
    if not _is_int(cycles) or cycles <= 0:
        errors.append(f"{label}: ena-low cycle count missing")
        return
    if metrics.get("pins_suppressed_every_cycle") is not True:
        errors.append(f"{label}: pin suppression was not observed every cycle")
    if metrics.get("core_out_valid_while_pins_suppressed_cycles") != cycles:
        errors.append(f"{label}: pending core result was not observed during every ena-low cycle")
    expected_values = {
        "wr_idx_q_before": 3,
        "wr_idx_q_during_ena_low": 3,
        "rd_idx_q_before": 0,
        "rd_idx_q_during_ena_low": 0,
        "in_buf_valid_q_during_ena_low": 0,
        "outstanding_frames_unchanged": 1,
        "host_transfers_during_ena_low": 0,
        "queued_result_after_ena_restore": 300,
        "resumed_partial_frame_result": -65024,
    }
    for key, value in expected_values.items():
        if metrics.get(key) != value:
            errors.append(f"{label}: {key} is not {value}")
    if metrics.get("ordered_results") != [300, -65024]:
        errors.append(f"{label}: post-ena ordered results mismatch")
    if payload.get("counters", {}).get("ena_low_cycles") != cycles:
        errors.append(f"{label}: ena_low_cycles counter mismatch")


def _validate_saturation(payload: dict[str, Any], errors: list[str]) -> None:
    label = "DV[six-frame-saturation]"
    metrics = payload.get("test_metrics", {}).get("directed_six_frame_saturation", {})
    if metrics.get("frames_accepted_without_reads") != 6:
        errors.append(f"{label}: did not accept six frames without reads")
    shape = metrics.get("saturation_shape")
    if shape != SATURATION_SHAPE:
        errors.append(f"{label}: saturation shape is not FIFO=4/Stage2=1/Stage1=0/in_buf=1/advance=0")
    snapshot = metrics.get("saturation_snapshot")
    if not isinstance(snapshot, dict):
        errors.append(f"{label}: saturation snapshot missing")
    else:
        expected_snapshot = {
            "core_fifo_count": 4,
            "core_stage2_valid": 1,
            "core_stage1_valid": 0,
            "in_buf_valid_q": 1,
            "core_advance": 0,
            "wr_idx_q": 0,
            "rd_idx_q": 0,
            "core_in_valid": 1,
            "core_in_ready": 0,
            "core_out_valid": 1,
        }
        for key, value in expected_snapshot.items():
            if snapshot.get(key) != value:
                errors.append(f"{label}: saturation snapshot {key} is not {value}")
    if metrics.get("expected_results") != SATURATION_EXPECTED:
        errors.append(f"{label}: expected result list mismatch")
    if metrics.get("expected_labels") != ["70", "18", "-65024", "65536", "-128", "16129"]:
        errors.append(f"{label}: expected label list mismatch")
    cycles = metrics.get("seventh_offer_cycles")
    if not _is_int(cycles) or cycles <= 0:
        errors.append(f"{label}: seventh-offer window missing")
    if metrics.get("seventh_offer_accepts") != 0:
        errors.append(f"{label}: seventh offer was accepted")
    if metrics.get("max_outstanding") != 6:
        errors.append(f"{label}: maximum outstanding was not six")
    completions = metrics.get("saturation_completions")
    if not isinstance(completions, list) or len(completions) != 6:
        errors.append(f"{label}: six saturation completions are not recorded")
    else:
        for index, (record, expected_value, expected_bytes) in enumerate(
            zip(completions, SATURATION_EXPECTED, SATURATION_EXPECTED_BYTES)
        ):
            if not isinstance(record, dict):
                errors.append(f"{label}: malformed saturation completion")
                continue
            if record.get("expected") != expected_value or record.get("actual") != expected_value:
                errors.append(f"{label}: saturation completion {index} value mismatch")
            if record.get("read_bytes_hex") != expected_bytes:
                errors.append(f"{label}: saturation completion {index} read bytes mismatch")
            if record.get("tx_id") != index + 1:
                errors.append(f"{label}: saturation completion {index} tx_id mismatch")
    for flag in (
        "bit_exact_six_frame_drain",
    ):
        if metrics.get(flag) is not True:
            errors.append(f"{label}: {flag} not recorded")
    if metrics.get("extra_outputs_after_drain") != 0:
        errors.append(f"{label}: extra output after drain")
    if metrics.get("wr_ready_after_drain") != 1:
        errors.append(f"{label}: wr_ready did not return high after drain")
    if metrics.get("post_saturation_recovery_result") != 0:
        errors.append(f"{label}: post-saturation recovery result mismatch")
    scoreboard = payload.get("scoreboard", {})
    if (
        scoreboard.get("accepted") != 7
        or scoreboard.get("completed") != 7
        or scoreboard.get("max_outstanding") != 6
    ):
        errors.append(f"{label}: scoreboard totals mismatch for six frames plus recovery")
    if payload.get("counters", {}).get("frames_completed") != 7:
        errors.append(f"{label}: frames_completed counter is not seven")


def validate_dv_payload(
    case: str,
    payload: Any,
    *,
    expected_seed: int | None = None,
    expected_target: int | None = None,
) -> list[str]:
    errors: list[str] = []
    if case not in SCENARIOS:
        return [f"unknown DV case: {case!r}"]
    _general_dv_checks(
        case,
        payload,
        errors,
        seed=expected_seed,
        target=expected_target,
    )
    if not isinstance(payload, dict) or payload.get("status") != "PASS":
        return errors
    if case == "arithmetic":
        _validate_arithmetic(payload, errors)
    elif case == "midframe-reset":
        _validate_midframe_reset(payload, errors)
    elif case == "busy-write-rejection":
        _validate_busy_write(payload, errors)
    elif case == "ena-isolation":
        _validate_ena_isolation(payload, errors)
    elif case == "six-frame-saturation":
        _validate_saturation(payload, errors)
    return errors


def _validate_wrapper_and_core_hashes(contract: dict[str, Any], root: Path) -> list[str]:
    errors: list[str] = []
    wrapper = contract.get("wrapper")
    if not isinstance(wrapper, dict):
        return ["contract.wrapper is missing"]
    if wrapper.get("source") != WRAPPER_SOURCE:
        errors.append("wrapper source path is not the reviewed Phase 6A source")
    if wrapper.get("promoted") != WRAPPER_PROMOTED:
        errors.append("wrapper promoted path is not asic/rtl/tt_um_wenda_siliconpilot.sv")
    if wrapper.get("sha256") != WRAPPER_SHA256:
        errors.append("contract wrapper SHA-256 is not the frozen value")
    if wrapper.get("size_bytes") != WRAPPER_SIZE_BYTES:
        errors.append("contract wrapper size is not 7,098 bytes")
    if wrapper.get("byte_identical_to_source") is not True:
        errors.append("contract does not assert byte-identical wrapper promotion")
    source = root / WRAPPER_SOURCE
    promoted = root / WRAPPER_PROMOTED
    for relative, path in ((WRAPPER_SOURCE, source), (WRAPPER_PROMOTED, promoted)):
        if not path.is_file():
            errors.append(f"missing wrapper file: {relative}")
        elif sha256_file(path) != WRAPPER_SHA256:
            errors.append(f"actual wrapper SHA-256 mismatch: {relative}")
    if source.is_file() and promoted.is_file() and source.read_bytes() != promoted.read_bytes():
        errors.append("promoted wrapper is not byte-identical to the reviewed source")
    frozen_rtl = contract.get("frozen_rtl")
    if not isinstance(frozen_rtl, dict):
        errors.append("contract frozen_rtl map is missing")
    else:
        if frozen_rtl != FROZEN_RTL_SHA256:
            errors.append("contract frozen RTL hash map does not equal the approved baseline")
    for relative, expected in FROZEN_RTL_SHA256.items():
        path = root / relative
        if not path.is_file():
            errors.append(f"missing frozen RTL file: {relative}")
        elif sha256_file(path) != expected:
            errors.append(f"frozen RTL changed: {relative}")
    return errors


def _validate_documents(root: Path, curated_dir: Path) -> list[str]:
    errors: list[str] = []
    spec_path = root / "docs" / "ASIC_SPEC.md"
    report_path = root / "docs" / "PHASE6B_WRAPPER_REPORT.md"
    readme_path = curated_dir / "README.md"
    for label, path in (
        ("specification", spec_path),
        ("Phase 6B report", report_path),
        ("curated README", readme_path),
    ):
        if not path.is_file():
            errors.append(f"missing {label}: {path}")
        elif path.stat().st_size == 0:
            errors.append(f"empty {label}: {path}")
    if spec_path.is_file():
        spec = spec_path.read_text(encoding="utf-8", errors="replace")
        for token in (
            "D-09-A4",
            "D-10 is APPROVED and FROZEN as H-03",
            "8'b1111_1100",
            "six-frame",
            "selected_byte & {8{core_out_valid}}",
            "-65,024",
            "+65,536",
            "wr_en && wr_ready",
            "sign-extended",
            "3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b",
        ):
            if token not in spec:
                errors.append(f"ASIC_SPEC.md missing frozen contract token {token!r}")
    if report_path.is_file():
        report = report_path.read_text(encoding="utf-8", errors="replace")
        for token in (
            "D-09-A4",
            "D-10",
            "10,400",
            "3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b",
            "STOP",
            "independent review",
            "PASS",
            "six-frame",
        ):
            if token not in report:
                errors.append(f"PHASE6B_WRAPPER_REPORT.md missing required token {token!r}")
    return errors


def _validate_dv(summary: dict[str, Any], curated_dir: Path) -> list[str]:
    errors: list[str] = []
    dv = summary.get("dv")
    if not isinstance(dv, dict):
        return ["results.json dv section is missing"]
    if dv.get("status") != "PASS":
        errors.append("DV summary status is not PASS")
    if dv.get("mode") != "full":
        errors.append("DV summary mode is not full")
    directed = dv.get("directed")
    if not isinstance(directed, dict) or set(directed) != set(DIRECTED_CASES):
        errors.append("DV directed case set is not exactly the five required cases")
        directed = directed if isinstance(directed, dict) else {}
    directed_completed = 0
    for case in DIRECTED_CASES:
        entry = directed.get(case)
        if not isinstance(entry, dict):
            errors.append(f"DV directed entry missing for {case}")
            continue
        if entry.get("status") != "PASS":
            errors.append(f"DV directed {case} is not PASS")
        path = _within(curated_dir, entry.get("evidence_file"))
        if path is None or not path.is_file():
            errors.append(f"DV directed {case} evidence file missing or unsafe")
            continue
        if entry.get("sha256") != sha256_file(path):
            errors.append(f"DV directed {case} evidence SHA-256 mismatch")
        try:
            payload = load_json(path)
        except Exception as exc:
            errors.append(f"DV directed {case} evidence unreadable: {exc}")
            continue
        case_errors = validate_dv_payload(case, payload)
        errors.extend(case_errors)
        if isinstance(payload, dict):
            if entry.get("cycles") != payload.get("cycles"):
                errors.append(f"DV directed {case} cycles disagree with evidence")
            scoreboard = payload.get("scoreboard", {})
            if entry.get("completed_frames") != scoreboard.get("completed"):
                errors.append(f"DV directed {case} completed frames disagree with evidence")
            if _is_int(scoreboard.get("completed")):
                directed_completed += int(scoreboard["completed"])
    random_section = dv.get("random")
    if not isinstance(random_section, dict):
        errors.append("DV random section is missing")
        random_section = {}
    if random_section.get("seeds") != list(DV_SEEDS):
        errors.append("DV random seeds are not the four deterministic frozen seeds")
    if random_section.get("target_frames_per_seed") != DV_TARGET_PER_SEED:
        errors.append("DV random per-seed frame target is not 2,600")
    runs = random_section.get("runs")
    if not isinstance(runs, list) or len(runs) != len(DV_SEEDS):
        errors.append("DV random run list does not have four entries")
        runs = []
    run_seeds: list[int] = []
    random_completed = 0
    for run in runs:
        if not isinstance(run, dict):
            errors.append("DV random run entry is malformed")
            continue
        seed = run.get("seed")
        target = run.get("target_frames")
        if seed not in DV_SEEDS:
            errors.append(f"DV random run has unknown seed {seed!r}")
        else:
            run_seeds.append(seed)
        if target != DV_TARGET_PER_SEED:
            errors.append(f"DV random seed {seed} target is not 2,600")
        if run.get("status") != "PASS":
            errors.append(f"DV random seed {seed} is not PASS")
        path = _within(curated_dir, run.get("evidence_file"))
        if path is None or not path.is_file():
            errors.append(f"DV random seed {seed} evidence file missing or unsafe")
            continue
        if run.get("sha256") != sha256_file(path):
            errors.append(f"DV random seed {seed} evidence SHA-256 mismatch")
        try:
            payload = load_json(path)
        except Exception as exc:
            errors.append(f"DV random seed {seed} evidence unreadable: {exc}")
            continue
        errors.extend(
            validate_dv_payload(
                RANDOM_CASE, payload, expected_seed=seed, expected_target=target
            )
        )
        if isinstance(payload, dict):
            if run.get("cycles") != payload.get("cycles"):
                errors.append(f"DV random seed {seed} cycles disagree with evidence")
            scoreboard = payload.get("scoreboard", {})
            if run.get("completed_frames") != scoreboard.get("completed"):
                errors.append(f"DV random seed {seed} completed frames disagree with evidence")
            if _is_int(scoreboard.get("completed")):
                random_completed += int(scoreboard["completed"])
    if sorted(run_seeds) != sorted(DV_SEEDS):
        errors.append("DV random runs do not cover each deterministic seed exactly once")
    if random_section.get("completed_total") != random_completed:
        errors.append("DV random completed_total disagrees with per-seed evidence")
    if random_completed != DV_TOTAL_COMPLETED_TARGET:
        errors.append("DV random total completed frames is not 10,400")
    if random_completed < 10000:
        errors.append("DV random regression did not reach 10,000 completed transactions")
    if random_section.get("completed_per_seed") != {
        str(seed): DV_TARGET_PER_SEED for seed in DV_SEEDS
    }:
        errors.append("DV random completed_per_seed map is not 2,600 for every seed")
    totals = dv.get("totals")
    if not isinstance(totals, dict):
        errors.append("DV totals section is missing")
        totals = {}
    if totals.get("random_completed_frames") != random_completed:
        errors.append("DV totals random completion count mismatch")
    if totals.get("directed_completed_frames") != directed_completed:
        errors.append("DV totals directed completion count mismatch")
    if totals.get("all_cases_completed_frames") != random_completed + directed_completed:
        errors.append("DV totals all-cases count mismatch")
    if totals.get("requirement_minimum_completed") != 10000:
        errors.append("DV totals minimum requirement is not 10,000")
    if totals.get("requirement_met") is not True:
        errors.append("DV totals do not record the 10,000-transaction requirement met")
    if totals.get("error_counts") != {
        "arithmetic": 0,
        "ordering": 0,
        "protocol": 0,
        "x_state": 0,
        "simulation": 0,
    }:
        errors.append("DV totals error counts are not all zero")
    return errors


def _validate_formal(summary: dict[str, Any], curated_dir: Path) -> list[str]:
    errors: list[str] = []
    formal = summary.get("formal")
    if not isinstance(formal, dict):
        return ["results.json formal section is missing"]
    if formal.get("status") != "PASS":
        errors.append("formal summary status is not PASS")
    if formal.get("sby_file") != FORMAL_SBY_FILE:
        errors.append("formal sby_file is not asic/formal/tt_wrapper.sby")
    if formal.get("formal_harness") != "asic/formal/tt_wrapper_formal.sv":
        errors.append("formal harness path mismatch")
    if formal.get("required_assertions") != list(REQUIRED_ASSERTIONS):
        errors.append("formal required assertion inventory mismatch")
    if formal.get("required_covers") != list(REQUIRED_COVERS):
        errors.append("formal required cover inventory mismatch")
    proof = formal.get("proof_summary")
    if not isinstance(proof, dict):
        errors.append("formal proof_summary is missing")
    else:
        if proof.get("bmc_depth") != 48 or proof.get("prove_depth") != 20 or proof.get("cover_depth") != 160:
            errors.append("formal proof/cover depth record mismatch")
        if proof.get("unbounded_proof") != "PASS by k-induction":
            errors.append("formal unbounded proof result is not PASS by k-induction")
    requirements = formal.get("requirements")
    if not isinstance(requirements, dict) or set(requirements) != set(FORMAL_REQUIREMENTS):
        errors.append("formal requirements map does not match the required obligation catalog")
    else:
        for name, spec in FORMAL_REQUIREMENTS.items():
            entry = requirements.get(name)
            if not isinstance(entry, dict):
                errors.append(f"formal requirement {name} is malformed")
                continue
            if entry.get("proved") is not True:
                errors.append(f"formal requirement {name} is not proved")
            if list(entry.get("assertions", [])) != list(spec["assertions"]):
                errors.append(f"formal requirement {name} assertion list mismatch")

    tasks = formal.get("tasks")
    if not isinstance(tasks, dict) or set(tasks) != {"bmc", "prove", "cover"}:
        errors.append("formal task set is not exactly bmc/prove/cover")
        tasks = tasks if isinstance(tasks, dict) else {}
    for task in ("bmc", "prove", "cover"):
        entry = tasks.get(task)
        if not isinstance(entry, dict):
            errors.append(f"formal task {task} is missing")
            continue
        if entry.get("status") != "PASS" or entry.get("sby_status") != "PASS":
            errors.append(f"formal task {task} status is not PASS")
        evidence = entry.get("evidence")
        if not isinstance(evidence, dict):
            errors.append(f"formal task {task} evidence paths are missing")
            continue
        status_path = _within(curated_dir, evidence.get("status_file"))
        log_path = _within(curated_dir, evidence.get("log_file"))
        config_path = _within(curated_dir, evidence.get("config_file"))
        xml_path = _within(curated_dir, evidence.get("xml_file"))
        for label, path in (
            ("status_file", status_path),
            ("log_file", log_path),
            ("config_file", config_path),
            ("xml_file", xml_path),
        ):
            if path is None or not path.is_file():
                errors.append(f"formal task {task} {label} missing or unsafe")
        if status_path is not None and status_path.is_file():
            detail, status_errors = parse_sby_status(
                status_path.read_text(encoding="utf-8", errors="replace")
            )
            errors.extend(f"formal {task}: {item}" for item in status_errors)
            if detail.get("status") != "PASS":
                errors.append(f"formal {task}: status file is not PASS")
        if log_path is not None and log_path.is_file():
            _detail, log_errors = parse_logfile(
                log_path.read_text(encoding="utf-8", errors="replace")
            )
            errors.extend(f"formal {task}: {item}" for item in log_errors)
        if config_path is not None and config_path.is_file():
            config = config_path.read_text(encoding="utf-8", errors="replace")
            for token in (
                "read_slang --formal --top tt_wrapper_formal -G FIFO_DEPTH=4",
                "prep -top tt_wrapper_formal",
                "tt_um_wenda_siliconpilot.sv",
                "sync_fifo.sv",
                "int8_multiply_lanes.sv",
                "dot_product_add_tree.sv",
                "dot_product_top.sv",
                "tt_wrapper_formal.sv",
            ):
                if token not in config:
                    errors.append(f"formal {task}: config.sby missing {token!r}")
        if xml_path is not None and xml_path.is_file():
            xml_detail, xml_errors = parse_task_xml(
                xml_path.read_text(encoding="utf-8", errors="replace"), task=task
            )
            errors.extend(f"formal {task}: {item}" for item in xml_errors)
            errors.extend(
                f"formal {task}: {item}"
                for item in validate_parsed_states(task, xml_detail)
            )
            if entry.get("assertion_states") != xml_detail.get("assertion_states"):
                errors.append(f"formal task {task} assertion_state map disagrees with XML")
            if entry.get("cover_states") != xml_detail.get("cover_states"):
                errors.append(f"formal task {task} cover_state map disagrees with XML")
            if entry.get("assertion_count") != len(xml_detail.get("assertion_ids", [])):
                errors.append(f"formal task {task} assertion_count disagrees with XML")
            if entry.get("cover_count") != len(xml_detail.get("cover_ids", [])):
                errors.append(f"formal task {task} cover_count disagrees with XML")

    witnesses = formal.get("witnesses")
    if not isinstance(witnesses, dict) or set(witnesses) != set(REQUIRED_COVERS):
        errors.append("formal witnesses are not exactly the 15 required covers")
        witnesses = witnesses if isinstance(witnesses, dict) else {}
    for label in REQUIRED_COVERS:
        entry = witnesses.get(label)
        if not isinstance(entry, dict):
            errors.append(f"formal witness {label} is missing")
            continue
        path = _within(curated_dir, entry.get("file"))
        if path is None or not path.is_file():
            errors.append(f"formal witness {label} file missing or unsafe")
            continue
        data = path.read_bytes()
        if not data or b"$enddefinitions" not in data:
            errors.append(f"formal witness {label} is not a nonempty VCD")
        if entry.get("sha256") != hashlib.sha256(data).hexdigest():
            errors.append(f"formal witness {label} SHA-256 mismatch")
        if entry.get("size_bytes") != len(data):
            errors.append(f"formal witness {label} size mismatch")
        solver_trace = entry.get("solver_tracefile")
        if (
            not isinstance(solver_trace, str)
            or not solver_trace.endswith(".vcd")
            or solver_trace.startswith("/")
            or ".." in solver_trace.replace("\\", "/").split("/")
        ):
            errors.append(f"formal witness {label} solver trace path is unsafe")
    coverage = formal.get("coverage_summary")
    if not isinstance(coverage, dict):
        errors.append("formal coverage_summary is missing")
    elif (
        coverage.get("expected_cover_goals") != len(REQUIRED_COVERS)
        or coverage.get("reached_cover_goals") != len(REQUIRED_COVERS)
    ):
        errors.append("formal cover goal coverage is not 15/15")
    return errors


def validate_summary(
    summary: Any, curated_dir: Path, root: Path = ROOT
) -> list[str]:
    errors: list[str] = []
    if not isinstance(summary, dict):
        return ["results.json is not a JSON object"]
    if summary.get("schema") != PHASE6B_SCHEMA:
        errors.append("results.json schema is not 1")
    if summary.get("status") != "PASS":
        errors.append("results.json status is not PASS")
    decision = summary.get("decision")
    if not isinstance(decision, dict):
        errors.append("results.json decision section is missing")
    else:
        d09 = decision.get("D-09", {})
        d10 = decision.get("D-10", {})
        if not isinstance(d09, dict) or d09.get("decision") != "D-09-A4" or d09.get("status") != "FROZEN":
            errors.append("D-09 is not recorded as FROZEN D-09-A4")
        if (
            not isinstance(d10, dict)
            or d10.get("status") != "OPEN"
            or d10.get("recommendation_frozen") is not False
        ):
            errors.append("D-10 is not recorded as OPEN / not frozen")
    contract = summary.get("contract")
    if not isinstance(contract, dict):
        errors.append("results.json contract section is missing")
    else:
        if contract.get("fifo_depth") != FIFO_DEPTH:
            errors.append("contract FIFO_DEPTH is not 4")
        if contract.get("uio_oe_constant") != UIO_OE_LITERAL:
            errors.append("contract uio_oe constant is not 8'b1111_1100")
        if contract.get("six_frame_saturation_limit") != SIX_FRAME_LIMIT:
            errors.append("contract six-frame limit is not six")
        if contract.get("saturation_shape") != SATURATION_SHAPE:
            errors.append("contract saturation shape mismatch")
        if contract.get("seventh_frame_refused") is not True:
            errors.append("contract does not record the refused seventh frame")
        if contract.get("x_safe_mask") != "selected_byte & {8{core_out_valid}}":
            errors.append("contract X-safe mask mismatch")
        if contract.get("spec_file") != "docs/ASIC_SPEC.md":
            errors.append("contract spec_file is not docs/ASIC_SPEC.md")
        if contract.get("variant") != "Variant A (no BIST)":
            errors.append("contract variant is not Variant A (no BIST)")
        errors.extend(_validate_wrapper_and_core_hashes(contract, root))
    errors.extend(_validate_dv(summary, curated_dir))
    errors.extend(_validate_formal(summary, curated_dir))
    errors.extend(_validate_documents(root, curated_dir))
    return errors


def validate_curated(curated_dir: Path | None = None, root: Path = ROOT) -> list[str]:
    directory = CURATED if curated_dir is None else curated_dir
    errors = validate_manifest(directory)
    if not (directory / "results.json").is_file():
        return errors + [f"missing results.json: {directory / 'results.json'}"]
    try:
        summary = load_json(directory / "results.json")
    except Exception as exc:
        return errors + [f"results.json could not be parsed: {exc}"]
    errors.extend(_check_forbidden_paths(directory))
    errors.extend(validate_summary(summary, directory, root))
    return errors


def main() -> int:
    errors = validate_curated()
    if errors:
        print(f"Phase 6B wrapper validation FAILED ({len(errors)} errors):")
        for error in errors:
            print(f" - {error}")
        return 1
    summary = load_json(CURATED / "results.json")
    print(
        "Phase 6B wrapper validation: PASS (0 errors); "
        f"DV random completed frames: {summary['dv']['random']['completed_total']}; "
        f"formal tasks: {', '.join(sorted(summary['formal']['tasks']))}; "
        f"cover witnesses: {len(summary['formal']['witnesses'])}/{len(REQUIRED_COVERS)}; "
        "D-09-A4 frozen; Phase 6B evidence records D-10 OPEN (D-10 subsequently frozen as H-03)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
