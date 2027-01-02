"""Directed pin-level cocotb tests for the Phase 6B Tiny Tapeout wrapper."""

from __future__ import annotations

from typing import Any

import cocotb

from asic.verification.cocotb.wrapper_harness import (
    WrapperHarness,
    execute_wrapper_test,
)
from asic.verification.cocotb.wrapper_helpers import (
    RECOVERY_WORD,
    SIX_FRAME_LABELS,
    SIX_FRAME_WORDS,
    read_frame,
    read_until_drained,
    write_frame,
    write_partial_bytes,
)
from reference.siliconpilot_ref import (
    DOT_PRODUCT_MAX,
    DOT_PRODUCT_MIN,
    dot_product,
    pack_input,
)
from verification.cocotb.errors import InvariantViolationError


def _require(condition: bool, message: str, **details: Any) -> None:
    if not condition:
        raise InvariantViolationError(message, **details)


def _hex_bytes(values: list[int] | tuple[int, ...]) -> list[str]:
    return [f"0x{value:02x}" for value in values]


def _expected_bytes(value: int) -> list[int]:
    from asic.verification.cocotb.wrapper_scoreboard import int24_bytes

    return int24_bytes(value)


ARITHMETIC_CASES = (
    ("minimum_-65024", (-128, -128, -128, -128), (127, 127, 127, 127), -65024),
    ("maximum_+65536", (-128, -128, -128, -128), (-128, -128, -128, -128), 65536),
    ("negative_-128", (1, 0, 0, 0), (-128, 0, 0, 0), -128),
    ("negative_-127", (1, 0, 0, 0), (-127, 0, 0, 0), -127),
    ("positive_127", (1, 0, 0, 0), (127, 0, 0, 0), 127),
    ("zero", (0, 0, 0, 0), (0, 0, 0, 0), 0),
    ("lane3_min", (0, 0, 0, 1), (0, 0, 0, -128), -128),
    ("pair_sum_32768", (-128, -128, 0, 0), (-128, -128, 0, 0), 32768),
    ("cancellation", (1, -1, 1, -1), (1, 1, 1, 1), 0),
)


async def _directed_arithmetic_body(harness: WrapperHarness) -> None:
    _require(
        DOT_PRODUCT_MIN == -65024 and DOT_PRODUCT_MAX == 65536,
        "reference-model arithmetic bounds changed",
    )
    case_evidence: list[dict[str, Any]] = []
    for label, activations, weights, expected in ARITHMETIC_CASES:
        word = pack_input(list(activations), list(weights))
        golden = dot_product(list(activations), list(weights))
        _require(
            golden == expected,
            "directed arithmetic table disagrees with the reference model",
            case=label,
            table_expected=expected,
            golden=golden,
        )
        before_completions = len(harness.completion_history)
        await write_frame(harness, word)
        _require(
            harness.scoreboard.outstanding == 1,
            "frame was not accepted exactly once before its read",
            case=label,
            scoreboard=harness.scoreboard.snapshot(),
        )
        read_outcome = await read_frame(harness)
        completed = read_outcome.completed
        _require(completed is not None, "read_frame did not return a completion")
        _require(
            len(harness.completion_history) == before_completions + 1,
            "directed arithmetic frame completed a wrong number of times",
            case=label,
        )
        record = harness.completion_history[-1]
        expected_bytes = _expected_bytes(expected)
        observed_bytes = [int(value, 16) for value in record["read_bytes_hex"]]
        _require(
            completed.actual == expected,
            "directed arithmetic result differs from the reference model",
            case=label,
            expected=expected,
            actual=completed.actual,
        )
        _require(
            observed_bytes == expected_bytes,
            "directed read byte stream differs from the golden int24 bytes",
            case=label,
            expected_bytes=_hex_bytes(expected_bytes),
            observed_bytes=record["read_bytes_hex"],
        )
        _require(
            record["raw_int24_hex"] == f"0x{expected & 0xFFFFFF:06x}",
            "directed raw int24 read stream is not bit-exact",
            case=label,
            record=record,
        )
        case_evidence.append(
            {
                "label": label,
                "input_word_hex": record["input_word_hex"],
                "expected": expected,
                "actual": completed.actual,
                "read_bytes_hex": list(record["read_bytes_hex"]),
                "raw_int24_hex": record["raw_int24_hex"],
                "expected_int24_hex": record["expected_int24_hex"],
                "passed": True,
            }
        )

    extremes = {case["label"]: case for case in case_evidence}
    _require(
        extremes["minimum_-65024"]["read_bytes_hex"] == ["0x00", "0x02", "0xff"]
        and extremes["minimum_-65024"]["raw_int24_hex"] == "0xff0200",
        "minimum extreme -65024 did not produce the expected sign-extended bytes",
        case=extremes["minimum_-65024"],
    )
    _require(
        extremes["maximum_+65536"]["read_bytes_hex"] == ["0x00", "0x00", "0x01"]
        and extremes["maximum_+65536"]["raw_int24_hex"] == "0x010000",
        "maximum extreme +65536 did not produce the expected bytes",
        case=extremes["maximum_+65536"],
    )
    _require(
        extremes["negative_-128"]["read_bytes_hex"][2] == "0xff",
        "negative byte-2 sign extension check failed",
        case=extremes["negative_-128"],
    )
    harness.test_metrics["directed_arithmetic"] = {
        "cases": case_evidence,
        "case_count": len(case_evidence),
        "minimum_extreme": extremes["minimum_-65024"],
        "maximum_extreme": extremes["maximum_+65536"],
        "sign_extension_byte2_observed": {
            "negative_-128_byte2": extremes["negative_-128"]["read_bytes_hex"][2],
            "positive_65536_byte2": extremes["maximum_+65536"]["read_bytes_hex"][2],
        },
    }


def _reset_word(value: int) -> int:
    return pack_input((value, -value, 2 * value, -value), (1, 2, 3, 4))


async def _directed_midframe_reset_body(harness: WrapperHarness) -> None:
    case_evidence: list[dict[str, Any]] = []
    for count in range(1, 8):
        partial_word = _reset_word(count)
        expected_partial = dot_product([count, -count, 2 * count, -count], [1, 2, 3, 4])
        _require(
            expected_partial == count,
            "reset test partial-word golden derivation failed",
            count=count,
        )
        partial_outcome = await write_partial_bytes(harness, partial_word, count)
        _require(partial_outcome is not None, "partial write produced no outcome")
        _require(
            harness.write_index == count,
            "host write index does not equal the number of accepted bytes",
            count=count,
            write_index=harness.write_index,
        )
        _require(
            partial_outcome.post_internal is not None
            and partial_outcome.post_internal.wr_idx_q == count
            and partial_outcome.post_internal.in_buf_valid_q == 0,
            "wrapper write index was not exactly the partial byte count",
            count=count,
            post_internal=(
                partial_outcome.post_internal.to_dict()
                if partial_outcome.post_internal is not None
                else None
            ),
        )
        _require(
            harness.scoreboard.outstanding == 0,
            "a partial frame produced an expected transaction before reset",
            count=count,
        )

        reset_outcome = await harness.step(
            ena=True, rst_n=False, wr_en=True, ui_in=0xA5, rd_en=True
        )
        _require(reset_outcome.reset_edge, "reset step was not recorded as a reset edge")
        _require(
            reset_outcome.post_internal is not None
            and reset_outcome.post_internal.wr_idx_q == 0
            and reset_outcome.post_internal.rd_idx_q == 0
            and reset_outcome.post_internal.in_buf_valid_q == 0,
            "sampled reset edge did not clear wrapper control state",
            count=count,
            post_internal=(
                reset_outcome.post_internal.to_dict()
                if reset_outcome.post_internal is not None
                else None
            ),
        )
        _require(
            reset_outcome.post.uio_out == 0 and reset_outcome.post.uo_out == 0,
            "wrapper pins were not quiescent after the reset edge",
            count=count,
            post=reset_outcome.post.to_dict(),
        )
        reset_event = harness.reset_history[-1]
        _require(
            reset_event["bytes_written_before_reset"] == count,
            "reset history did not record the partial byte count",
            count=count,
            reset_event=reset_event,
        )

        # Release reset and verify there is no ghost result or stale phase.
        for _ in range(2):
            idle = await harness.step(ena=True, rst_n=True, wr_en=False, rd_en=True)
            _require(
                idle.completed is None
                and idle.post.rd_valid == 0
                and harness.write_index == 0
                and harness.read_index == 0,
                "partial frame was not fully discarded by reset",
                count=count,
                cycle=idle.cycle,
                pins=idle.pre.to_dict(),
            )

        clean_value = count + 10
        clean_word = _reset_word(clean_value)
        expected_clean = dot_product(
            [clean_value, -clean_value, 2 * clean_value, -clean_value], [1, 2, 3, 4]
        )
        _require(
            expected_clean == clean_value,
            "reset test clean-word golden derivation failed",
            count=count,
        )
        await write_frame(harness, clean_word)
        clean_outcome = await read_frame(harness)
        _require(
            clean_outcome.completed is not None
            and clean_outcome.completed.actual == clean_value,
            "clean frame after reset returned the wrong result",
            count=count,
            expected=clean_value,
            completed=clean_outcome.completed,
        )
        _require(
            len(harness.completion_history) == count,
            "clean frame after reset did not complete exactly once",
            count=count,
        )
        ghost = await harness.step(ena=True, rst_n=True, wr_en=False, rd_en=True)
        _require(
            ghost.completed is None,
            "an unexpected extra result appeared after a clean frame",
            count=count,
            cycle=ghost.cycle,
        )
        case_evidence.append(
            {
                "bytes_written_before_reset": count,
                "reset_cleared_wr_idx_q": True,
                "reset_cleared_rd_idx_q": True,
                "reset_cleared_in_buf_valid_q": True,
                "post_reset_clean_result": clean_value,
                "ghost_outputs": 0,
                "passed": True,
            }
        )
    _require(
        harness.counters["reset_edges"] == 7,
        "not all seven mid-frame resets were sampled",
        counters=dict(harness.counters),
    )
    _require(
        harness.counters["reset_aborted_write_bytes"] == sum(range(1, 8)),
        "reset-aborted byte accounting is not 1+2+...+7",
        counters=dict(harness.counters),
    )
    harness.test_metrics["directed_midframe_reset"] = {
        "cases": case_evidence,
        "reset_edges": harness.counters["reset_edges"],
        "aborted_bytes_total": harness.counters["reset_aborted_write_bytes"],
    }


async def _directed_busy_write_rejection_body(harness: WrapperHarness) -> None:
    # Golden expectations come only from the reference-model unpacker.
    from reference.siliconpilot_ref import dot_product_from_word

    for word in SIX_FRAME_WORDS:
        await write_frame(harness, word)
    expected_values = [dot_product_from_word(word) for word in SIX_FRAME_WORDS]
    _require(
        harness.scoreboard.outstanding == 6,
        "six writes without reads did not leave six frames outstanding",
        scoreboard=harness.scoreboard.snapshot(),
    )
    # Re-snapshot the saturated state with one idle cycle for clean internal data.
    saturated_outcome = await harness.step(ena=True, wr_en=False, rd_en=False)
    _require(
        saturated_outcome.post.wr_ready == 0
        and saturated_outcome.post.in_buf_valid_diag == 1,
        "wrapper was not backpressured after six frames",
        post=saturated_outcome.post.to_dict(),
    )
    _require(
        saturated_outcome.post_internal is not None,
        "internal diagnostics were not sampled for saturation",
    )
    internal_before = saturated_outcome.post_internal
    _require(
        internal_before is not None
        and internal_before.wr_idx_q == 0
        and internal_before.in_buf_valid_q == 1
        and internal_before.core_advance == 0,
        "busy-write test did not reach the stalled input-buffer state",
        internal=internal_before.to_dict() if internal_before is not None else None,
    )
    in_buf_before = internal_before.in_buf_q
    poison_cycles = 0
    poison_accepts = 0
    busy_states: list[dict[str, Any]] = []
    for _ in range(12):
        outcome = await harness.step(
            ena=True,
            rst_n=True,
            wr_en=True,
            ui_in=0xA5,
            rd_en=False,
            reserved_uio=0x15,
            observe_internal=True,
        )
        poison_cycles += 1
        if outcome.write_fire:
            poison_accepts += 1
        _require(
            outcome.pre.wr_ready == 0
            and outcome.pre.in_buf_valid_diag == 1
            and outcome.write_fire is False,
            "busy wrapper accepted a poison write while wr_ready was low",
            cycle=outcome.cycle,
            pins=outcome.pre.to_dict(),
        )
        _require(
            outcome.post_internal is not None
            and outcome.post_internal.wr_idx_q == 0
            and outcome.post_internal.in_buf_valid_q == 1
            and outcome.post_internal.in_buf_q == in_buf_before
            and outcome.post_internal.core_advance == 0,
            "busy poison write changed wrapper state while wr_ready was low",
            cycle=outcome.cycle,
            post_internal=(
                outcome.post_internal.to_dict()
                if outcome.post_internal is not None
                else None
            ),
        )
        busy_states.append(outcome.post_internal.to_dict())
    _require(poison_accepts == 0, "poison write was accepted")
    _require(
        harness.scoreboard.outstanding == 6,
        "poison writes changed the outstanding frame count",
        scoreboard=harness.scoreboard.snapshot(),
    )

    await read_until_drained(harness)
    drained_values = [record["actual"] for record in harness.completion_history]
    _require(
        drained_values == expected_values,
        "six frames did not drain in order after busy-write rejection",
        expected=expected_values,
        drained=drained_values,
    )
    _require(
        len(harness.completion_history) == 6,
        "a seventh frame completed in the busy-write rejection test",
        completion_count=len(harness.completion_history),
    )
    after_drain = await harness.step(ena=True, wr_en=False, rd_en=True)
    _require(
        after_drain.post.wr_ready == 1 and after_drain.completed is None,
        "wrapper did not return to ready after the saturated frames drained",
        post=after_drain.post.to_dict(),
    )

    await write_frame(harness, RECOVERY_WORD)
    recovery_outcome = await read_frame(harness)
    _require(
        recovery_outcome.completed is not None
        and recovery_outcome.completed.actual == 0,
        "post-drain recovery frame returned the wrong result",
        completed=recovery_outcome.completed,
    )
    harness.test_metrics["directed_busy_write_rejection"] = {
        "frames_filled_before_poison": 6,
        "expected_frame_results": expected_values,
        "poison_cycles": poison_cycles,
        "poison_accepts": poison_accepts,
        "in_buf_q_unchanged": True,
        "wr_idx_stayed_zero": True,
        "busy_write_attempts_total": harness.counters["busy_write_attempts"],
        "busy_state_examples": busy_states[:2],
        "saturated_internal_before_poison": internal_before.to_dict(),
        "drained_results": drained_values,
        "seventh_result_absent": True,
        "post_drain_recovery_result": 0,
    }


async def _directed_ena_isolation_body(harness: WrapperHarness) -> None:
    first_word = pack_input((10, 20, 30, 40), (1, 2, 3, 4))
    second_word = pack_input((-128, -128, -128, -128), (127, 127, 127, 127))
    expected_first = dot_product([10, 20, 30, 40], [1, 2, 3, 4])
    expected_second = dot_product([-128, -128, -128, -128], [127, 127, 127, 127])

    await write_frame(harness, first_word)
    # Wait (without reading) until the queued result is visibly valid at the pins.
    pending_outcome = None
    for _ in range(20):
        pending_outcome = await harness.step(
            ena=True, wr_en=False, rd_en=False, observe_internal=True
        )
        if pending_outcome.post.rd_valid == 1:
            break
    _require(
        pending_outcome is not None
        and pending_outcome.post.rd_valid == 1
        and pending_outcome.post.rd_valid == 1,
        "first result never became pin-valid before ena isolation",
    )
    _require(
        pending_outcome.post_internal is not None
        and pending_outcome.post_internal.core_out_valid == 1,
        "core output was not internally valid at the pin-valid point",
    )

    partial_outcome = await write_partial_bytes(harness, second_word, 3)
    _require(partial_outcome is not None, "second partial frame produced no outcome")
    _require(
        partial_outcome.post_internal is not None
        and partial_outcome.post_internal.wr_idx_q == 3
        and partial_outcome.post_internal.in_buf_valid_q == 0,
        "second frame did not stop at three accepted bytes before ena isolation",
        post_internal=(
            partial_outcome.post_internal.to_dict()
            if partial_outcome.post_internal is not None
            else None
        ),
    )
    outstanding_before = harness.scoreboard.outstanding
    write_index_before = harness.write_index
    read_index_before = harness.read_index
    transfers_before = harness.counters["write_transfers"] + harness.counters["read_transfers"]

    ena_low_cycles = 0
    suppressed_cycles = 0
    core_valid_observed = 0
    for _ in range(6):
        outcome = await harness.step(
            ena=False,
            rst_n=True,
            wr_en=True,
            ui_in=0xA5,
            rd_en=True,
            reserved_uio=0x2A,
            observe_internal=True,
        )
        ena_low_cycles += 1
        _require(
            outcome.pre.uio_oe == 0xFC,
            "uio_oe changed while ena was low",
            cycle=outcome.cycle,
        )
        _require(
            outcome.pre.wr_ready == 0
            and outcome.pre.rd_valid == 0
            and outcome.pre.in_frame_start == 0
            and outcome.pre.out_byte0 == 0
            and outcome.pre.write_fire is False
            and outcome.pre.read_fire is False,
            "ena==0 did not suppress all host handshake pins",
            cycle=outcome.cycle,
            pins=outcome.pre.to_dict(),
        )
        suppressed_cycles += 1
        _require(
            outcome.post_internal is not None
            and outcome.post_internal.wr_idx_q == 3
            and outcome.post_internal.rd_idx_q == 0
            and outcome.post_internal.in_buf_valid_q == 0,
            "ena==0 changed host-visible wrapper control state",
            cycle=outcome.cycle,
            post_internal=(
                outcome.post_internal.to_dict()
                if outcome.post_internal is not None
                else None
            ),
        )
        _require(
            outcome.post_internal is not None
            and outcome.post_internal.core_out_valid == 1,
            "core result valid disappeared during ena isolation",
            cycle=outcome.cycle,
            post_internal=(
                outcome.post_internal.to_dict()
                if outcome.post_internal is not None
                else None
            ),
        )
        core_valid_observed += 1
        _require(
            harness.scoreboard.outstanding == outstanding_before
            and harness.write_index == write_index_before
            and harness.read_index == read_index_before
            and harness.counters["write_transfers"] + harness.counters["read_transfers"]
            == transfers_before,
            "ena==0 changed host transaction accounting",
            cycle=outcome.cycle,
        )

    # Restore ena and verify the queued result and partial frame resume exactly.
    first_read = await read_frame(harness)
    _require(
        first_read.completed is not None
        and first_read.completed.actual == expected_first,
        "queued result did not resume correctly after ena returned",
        expected=expected_first,
        completed=first_read.completed,
    )
    # The second frame already has its first three bytes accepted; finish it.
    await write_frame(harness, second_word, start_byte=3)
    second_read = await read_frame(harness)
    _require(
        second_read.completed is not None
        and second_read.completed.actual == expected_second,
        "partial frame did not resume correctly after ena returned",
        expected=expected_second,
        completed=second_read.completed,
    )
    _require(
        [record["actual"] for record in harness.completion_history]
        == [expected_first, expected_second],
        "post-ena results were not delivered in acceptance order",
        history=[record["actual"] for record in harness.completion_history],
    )
    harness.test_metrics["directed_ena_isolation"] = {
        "ena_low_cycles": ena_low_cycles,
        "pins_suppressed_every_cycle": suppressed_cycles == ena_low_cycles,
        "core_out_valid_while_pins_suppressed_cycles": core_valid_observed,
        "wr_idx_q_before": 3,
        "wr_idx_q_during_ena_low": 3,
        "rd_idx_q_before": 0,
        "rd_idx_q_during_ena_low": 0,
        "in_buf_valid_q_during_ena_low": 0,
        "outstanding_frames_unchanged": outstanding_before,
        "host_transfers_during_ena_low": 0,
        "queued_result_after_ena_restore": expected_first,
        "resumed_partial_frame_result": expected_second,
        "ordered_results": [expected_first, expected_second],
    }


async def _directed_six_frame_saturation_body(harness: WrapperHarness) -> None:
    expected_values: list[int] = []
    from reference.siliconpilot_ref import dot_product_from_word

    expected_values = [dot_product_from_word(word) for word in SIX_FRAME_WORDS]
    _require(
        expected_values == [70, 18, -65024, 65536, -128, 16129],
        "six-frame saturation golden results changed",
        expected=expected_values,
    )
    last_fill_outcome = None
    for index, word in enumerate(SIX_FRAME_WORDS):
        last_fill_outcome = await write_frame(harness, word)
        _require(
            harness.scoreboard.outstanding == index + 1,
            "fill frame did not increase outstanding count by exactly one",
            index=index,
            scoreboard=harness.scoreboard.snapshot(),
        )
    _require(last_fill_outcome is not None, "sixth fill frame produced no outcome")
    snapshot = last_fill_outcome.post_internal
    _require(
        snapshot is not None,
        "saturation state was not sampled internally",
    )
    assert snapshot is not None
    _require(
        snapshot.core_fifo_count == 4
        and snapshot.core_stage2_valid == 1
        and snapshot.core_stage1_valid == 0
        and snapshot.in_buf_valid_q == 1
        and snapshot.core_advance == 0
        and snapshot.wr_idx_q == 0
        and snapshot.rd_idx_q == 0,
        "six-frame saturation did not have the frozen FIFO=4, Stage2=1, "
        "Stage1=0, in_buf=1, advance=0 shape",
        snapshot=snapshot.to_dict(),
    )
    _require(
        last_fill_outcome.post.wr_ready == 0
        and last_fill_outcome.post.in_buf_valid_diag == 1
        and last_fill_outcome.post.core_in_ready_diag == 0
        and last_fill_outcome.post.rd_valid == 1,
        "saturated pin diagnostics are inconsistent with the frozen contract",
        post=last_fill_outcome.post.to_dict(),
    )
    _require(
        harness.scoreboard.max_outstanding == 6,
        "maximum outstanding frames did not equal six",
        scoreboard=harness.scoreboard.snapshot(),
    )

    seventh_offer_cycles = 0
    seventh_offer_accepts = 0
    for _ in range(12):
        outcome = await harness.step(
            ena=True,
            rst_n=True,
            wr_en=True,
            ui_in=0xC3,
            rd_en=False,
            reserved_uio=0x3F,
        )
        seventh_offer_cycles += 1
        if outcome.write_fire:
            seventh_offer_accepts += 1
        _require(
            outcome.pre.wr_ready == 0
            and outcome.pre.in_buf_valid_diag == 1
            and outcome.write_fire is False,
            "seventh frame was accepted while six frames were in flight",
            cycle=outcome.cycle,
            pins=outcome.pre.to_dict(),
        )
        _require(
            outcome.post_internal is not None
            and outcome.post_internal.wr_idx_q == 0
            and outcome.post_internal.in_buf_valid_q == 1
            and outcome.post_internal.core_fifo_count == 4
            and outcome.post_internal.core_stage2_valid == 1
            and outcome.post_internal.core_stage1_valid == 0
            and outcome.post_internal.core_advance == 0,
            "seventh offer changed the saturated wrapper/core state",
            cycle=outcome.cycle,
            post_internal=(
                outcome.post_internal.to_dict()
                if outcome.post_internal is not None
                else None
            ),
        )
    _require(
        seventh_offer_accepts == 0,
        "seventh frame was accepted during the refusal window",
    )
    _require(
        harness.scoreboard.outstanding == 6,
        "refused seventh frame changed outstanding count",
        scoreboard=harness.scoreboard.snapshot(),
    )

    drain_outcomes = await read_until_drained(harness)
    saturation_completions = [
        {
            "tx_id": record["tx_id"],
            "expected": record["expected"],
            "actual": record["actual"],
            "read_bytes_hex": list(record["read_bytes_hex"]),
            "raw_int24_hex": record["raw_int24_hex"],
            "expected_int24_hex": record["expected_int24_hex"],
        }
        for record in harness.completion_history
    ]
    _require(
        [entry["actual"] for entry in saturation_completions] == expected_values,
        "six saturated frames did not drain bit-exactly in FIFO order",
        expected=expected_values,
        drained=saturation_completions,
    )
    _require(
        len(saturation_completions) == 6,
        "drain did not produce exactly six results",
        completion_count=len(saturation_completions),
    )
    _require(
        all(
            entry["read_bytes_hex"][2]
            == f"0x{(entry['expected'] >> 16) & 0xFF:02x}"
            for entry in saturation_completions
        ),
        "sign-extended byte 2 was not exact for every saturated frame",
        completions=saturation_completions,
    )
    _require(
        harness.counters["frames_completed"] == 6,
        "frames_completed counter disagrees with the six-frame drain",
        counters=dict(harness.counters),
    )
    last_drain = drain_outcomes[-1]
    _require(
        last_drain.completed is None and last_drain.post.rd_valid == 0,
        "an extra (seventh) output appeared during the quiescent drain check",
        cycle=last_drain.cycle,
    )
    ready_after = await harness.step(ena=True, wr_en=False, rd_en=True)
    _require(
        ready_after.post.wr_ready == 1,
        "wrapper did not return to wr_ready after saturation drained",
        post=ready_after.post.to_dict(),
    )
    await write_frame(harness, RECOVERY_WORD)
    recovery = await read_frame(harness)
    _require(
        recovery.completed is not None and recovery.completed.actual == 0,
        "post-saturation recovery frame returned the wrong result",
        completed=recovery.completed,
    )
    harness.test_metrics["directed_six_frame_saturation"] = {
        "frames_accepted_without_reads": 6,
        "saturation_snapshot": snapshot.to_dict(),
        "saturation_shape": {
            "FIFO": snapshot.core_fifo_count,
            "Stage2": snapshot.core_stage2_valid,
            "Stage1": snapshot.core_stage1_valid,
            "in_buf": snapshot.in_buf_valid_q,
            "advance": snapshot.core_advance,
        },
        "saturation_pin_state": last_fill_outcome.post.to_dict(),
        "expected_results": expected_values,
        "expected_labels": list(SIX_FRAME_LABELS),
        "seventh_offer_cycles": seventh_offer_cycles,
        "seventh_offer_accepts": seventh_offer_accepts,
        "max_outstanding": harness.scoreboard.max_outstanding,
        "saturation_completions": saturation_completions,
        "bit_exact_six_frame_drain": True,
        "extra_outputs_after_drain": 0,
        "wr_ready_after_drain": 1,
        "post_saturation_recovery_result": 0,
    }


@cocotb.test()
async def test_wrapper_arithmetic(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-directed-arithmetic",
        body=_directed_arithmetic_body,
        include_completion_history=True,
    )


@cocotb.test()
async def test_wrapper_midframe_reset(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-directed-midframe-reset",
        body=_directed_midframe_reset_body,
        observe_internal=True,
        include_completion_history=True,
    )


@cocotb.test()
async def test_wrapper_busy_write_rejection(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-directed-busy-write-rejection",
        body=_directed_busy_write_rejection_body,
        observe_internal=True,
        include_completion_history=True,
    )


@cocotb.test()
async def test_wrapper_ena_isolation(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-directed-ena-isolation",
        body=_directed_ena_isolation_body,
        observe_internal=True,
        include_completion_history=True,
    )


@cocotb.test()
async def test_wrapper_six_frame_saturation(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-directed-six-frame-saturation",
        body=_directed_six_frame_saturation_body,
        observe_internal=True,
        include_completion_history=True,
    )
