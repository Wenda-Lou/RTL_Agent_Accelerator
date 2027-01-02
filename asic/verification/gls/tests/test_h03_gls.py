"""Phase 6C pin-level gate-level simulation of the frozen H-03 netlist.

The test module observes only the top-level Tiny Tapeout wrapper pins.  It
never reads a hierarchical netlist probe.  Every expected arithmetic result
and every expected FIFO ordering decision comes from the independent golden
model in ``reference/siliconpilot_ref``.

Two suites are supported through environment variables:

* ``H03_GLS_SUITE=smoke``: startup/reset and the directed arithmetic table.
* ``H03_GLS_SUITE=full``: startup/reset, arithmetic, mid-frame reset,
  ena isolation, six-frame saturation with busy-write rejection, and the
  multi-seed random regression.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import time
import traceback
from typing import Any

import cocotb

from asic.verification.cocotb.wrapper_scoreboard import int24_bytes
from asic.verification.gls.h03_gls_harness import (
    GlsError,
    H03GlsHarness,
    word_bytes,
)
from reference.siliconpilot_ref import dot_product, dot_product_from_word, pack_input

RANDOM_SEEDS = (6101, 6203, 6301, 6407)
RANDOM_FRAMES_PER_SEED = 250
RANDOM_TOTAL_TARGET = len(RANDOM_SEEDS) * RANDOM_FRAMES_PER_SEED
CLOCK_PERIOD_NS = 20.0
BOUNDARY_OPERANDS = (-128, -127, -1, 0, 1, 126, 127)
# Required arithmetic cases from the task plus additional sign-extension and
# boundary cases already exercised by the Phase 6B RTL DV table.
ARITHMETIC_CASES = (
    ("minimum_-65024", (-128, -128, -128, -128), (127, 127, 127, 127), -65024, (0x00, 0x02, 0xFF)),
    ("maximum_+65536", (-128, -128, -128, -128), (-128, -128, -128, -128), 65536, (0x00, 0x00, 0x01)),
    ("negative_-128", (1, 0, 0, 0), (-128, 0, 0, 0), -128, (0x80, 0xFF, 0xFF)),
    ("zero", (0, 0, 0, 0), (0, 0, 0, 0), 0, (0x00, 0x00, 0x00)),
    ("negative_-127", (1, 0, 0, 0), (-127, 0, 0, 0), -127, (0x81, 0xFF, 0xFF)),
    ("positive_127", (1, 0, 0, 0), (127, 0, 0, 0), 127, (0x7F, 0x00, 0x00)),
    ("lane3_min", (0, 0, 0, 1), (0, 0, 0, -128), -128, (0x80, 0xFF, 0xFF)),
    ("pair_sum_32768", (-128, -128, 0, 0), (-128, -128, 0, 0), 32768, (0x00, 0x80, 0x00)),
    ("cancellation", (1, -1, 1, -1), (1, 1, 1, 1), 0, (0x00, 0x00, 0x00)),
)

SIX_FRAME_WORDS = (
    pack_input((1, 2, 3, 4), (5, 6, 7, 8)),
    pack_input((-1, -2, -3, -4), (5, -6, 7, -8)),
    pack_input((-128, -128, -128, -128), (127, 127, 127, 127)),
    pack_input((-128, -128, -128, -128), (-128, -128, -128, -128)),
    pack_input((0, 0, 0, 1), (0, 0, 0, -128)),
    pack_input((127, 0, 0, 0), (127, 0, 0, 0)),
)
RECOVERY_WORD = pack_input((1, -1, 1, -1), (1, 1, 1, 1))
CLEAN_RESET_WORD = pack_input((127, 0, 0, 0), (127, 0, 0, 0))
SEVENTH_WORD = pack_input((1, 1, 1, 1), (1, 1, 1, 1))


def _counter_delta(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
    return {key: after[key] - before.get(key, 0) for key in after}


def _result_path() -> Path:
    configured = os.environ.get("H03_GLS_RESULT_FILE")
    if configured:
        return Path(configured)
    return Path("reports/generated/h03_gls/cocotb_result.json")


def _write_result(payload: dict[str, Any]) -> None:
    path = _result_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _expected_bytes(value: int) -> list[int]:
    return int24_bytes(value)


def _require(condition: bool, message: str, **details: Any) -> None:
    if not condition:
        raise GlsError(message + (f": {details}" if details else ""))


def _random_frame_word(rng: random.Random) -> int:
    specials = (
        ((-128, -128, -128, -128), (127, 127, 127, 127)),
        ((-128, -128, -128, -128), (-128, -128, -128, -128)),
        ((127, 127, 127, 127), (127, 127, 127, 127)),
        ((0, 0, 0, 0), (0, 0, 0, 0)),
        ((-128, -128, -128, -128), (-128, -128, 127, 127)),
        ((1, -1, 1, -1), (1, 1, 1, 1)),
        ((-128, -127, -1, 0), (1, 126, 127, -128)),
    )
    draw = rng.random()
    if draw < 0.15:
        activations, weights = specials[rng.randrange(len(specials))]
        return pack_input(activations, weights)
    if draw < 0.35:
        return rng.getrandbits(64)

    def operand() -> int:
        if rng.random() < 0.35:
            return rng.choice(BOUNDARY_OPERANDS)
        return rng.randint(-128, 127)

    return pack_input(
        tuple(operand() for _ in range(4)),
        tuple(operand() for _ in range(4)),
    )


def _completion_digest(scoreboard: Any) -> str:
    digest = hashlib.sha256()
    for item in scoreboard.completed_records:
        digest.update(
            (
                f"{item.transaction.tx_id}:"
                f"{item.transaction.input_word:016x}:"
                f"{item.transaction.expected}:"
                f"{item.actual}\n"
            ).encode("ascii")
        )
    return digest.hexdigest()


async def _scenario_arithmetic(harness: H03GlsHarness) -> dict[str, Any]:
    await harness.begin_scenario(name="arithmetic")
    records: list[dict[str, Any]] = []
    for label, activations, weights, table_value, table_bytes in ARITHMETIC_CASES:
        word = pack_input(activations, weights)
        golden = dot_product(activations, weights)
        _require(
            golden == table_value,
            "arithmetic table disagrees with the independent reference model",
            case=label,
            golden=golden,
            table=table_value,
        )
        expected_bytes = _expected_bytes(golden)
        _require(
            expected_bytes == list(table_bytes),
            "golden int24 bytes disagree with the expected sign-extended byte stream",
            case=label,
            golden=expected_bytes,
            table=list(table_bytes),
        )
        await harness.write_frame(word, phase=f"arithmetic:{label}:write")
        completion = await harness.read_frame(phase=f"arithmetic:{label}:read")
        observed_bytes = completion["read_bytes"]
        _require(
            completion["actual"] == golden,
            "gate-level result differs from the reference model",
            case=label,
            expected=golden,
            actual=completion["actual"],
        )
        _require(
            observed_bytes == expected_bytes,
            "gate-level read byte stream differs from the golden bytes",
            case=label,
            expected=expected_bytes,
            observed=observed_bytes,
        )
        _require(
            completion["raw_int24"] == f"0x{golden & 0xFFFFFF:06x}",
            "gate-level raw int24 stream is not bit-exact",
            case=label,
            expected=f"0x{golden & 0xFFFFFF:06x}",
            observed=completion["raw_int24"],
        )
        records.append(
            {
                "label": label,
                "input_word_hex": f"0x{word:016x}",
                "expected": golden,
                "actual": completion["actual"],
                "read_bytes_hex": [f"0x{value:02x}" for value in observed_bytes],
                "raw_int24": completion["raw_int24"],
                "passed": True,
            }
        )

    extremes = {record["label"]: record for record in records}
    _require(
        extremes["minimum_-65024"]["read_bytes_hex"] == ["0x00", "0x02", "0xff"],
        "minimum extreme -65024 did not read as 00 02 FF",
    )
    _require(
        extremes["maximum_+65536"]["read_bytes_hex"] == ["0x00", "0x00", "0x01"],
        "maximum +65536 did not read as 00 00 01",
    )
    _require(
        extremes["negative_-128"]["read_bytes_hex"] == ["0x80", "0xff", "0xff"],
        "negative -128 did not read as 80 FF FF",
    )
    _require(
        extremes["zero"]["read_bytes_hex"] == ["0x00", "0x00", "0x00"],
        "zero did not read as 00 00 00",
    )
    await harness.drain_and_check(phase="arithmetic:drain")
    return {
        "case_count": len(records),
        "required_cases": [
            "minimum_-65024",
            "maximum_+65536",
            "negative_-128",
            "zero",
        ],
        "cases": records,
    }


async def _scenario_midframe_reset(harness: H03GlsHarness) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    clean_expected = dot_product_from_word(CLEAN_RESET_WORD)
    for count in range(1, 8):
        name = f"midframe-reset-{count}"
        await harness.begin_scenario(name=name)
        partial_word = pack_input(
            (count, -count, 2 * count, -count), (1, 2, 3, 4)
        )
        _require(
            dot_product_from_word(partial_word) == count,
            "partial-frame reference calculation changed",
            count=count,
        )
        await harness.write_bytes(
            word_bytes(partial_word)[:count],
            phase=f"{name}:partial-write",
        )
        _require(
            harness.write_index == count,
            "host write index does not equal accepted partial bytes",
            count=count,
            write_index=harness.write_index,
        )
        _require(
            harness.scoreboard.outstanding == 0,
            "partial frame produced an outstanding transaction before reset",
            count=count,
        )

        reset_outcome = await harness.step(
            rst_n=False,
            ena=True,
            wr_en=True,
            rd_en=True,
            ui_in=0xA5,
            reserved=0,
            phase=f"{name}:assert-reset",
        )
        _require(
            reset_outcome.reset_edge,
            "mid-frame reset cycle was not recorded as a reset edge",
            count=count,
        )
        _require(
            not reset_outcome.write_fire and not reset_outcome.read_fire,
            "reset cycle accepted a host write or read",
            count=count,
        )
        _require(
            harness.write_index == 0 and harness.scoreboard.outstanding == 0,
            "reset did not clear the host write phase and outstanding frames",
            count=count,
        )

        release_outcome = await harness.step(
            rst_n=True,
            ena=True,
            wr_en=False,
            rd_en=True,
            ui_in=0,
            reserved=0,
            phase=f"{name}:reset-release",
        )
        _require(
            release_outcome.pins.rd_valid == 0 and release_outcome.pins.uo_out == 0,
            "ghost output appeared after a mid-frame reset",
            count=count,
            pins=release_outcome.pins.to_dict(),
        )
        _require(
            harness.write_index == 0 and harness.read_index == 0,
            "host phases did not return to zero after reset",
            count=count,
        )

        await harness.write_frame(CLEAN_RESET_WORD, phase=f"{name}:clean-frame-write")
        completion = await harness.read_frame(phase=f"{name}:clean-frame-read")
        _require(
            completion["actual"] == clean_expected,
            "clean frame after reset returned the wrong result",
            count=count,
            expected=clean_expected,
            actual=completion["actual"],
        )
        _require(
            completion["read_bytes"] == _expected_bytes(clean_expected),
            "clean frame after reset returned the wrong byte stream",
            count=count,
            expected=_expected_bytes(clean_expected),
            observed=completion["read_bytes"],
        )
        await harness.drain_and_check(phase=f"{name}:drain")
        rows.append(
            {
                "accepted_bytes_before_reset": count,
                "reset_edge": True,
                "ghost_outputs": 0,
                "clean_expected": clean_expected,
                "clean_actual": completion["actual"],
                "clean_read_bytes_hex": [
                    f"0x{value:02x}" for value in completion["read_bytes"]
                ],
                "passed": True,
            }
        )

    return {
        "reset_after_byte_counts": list(range(1, 8)),
        "clean_frame_recovery_count": len(rows),
        "rows": rows,
    }


async def _scenario_ena_isolation(harness: H03GlsHarness) -> dict[str, Any]:
    records: list[dict[str, Any]] = []

    # Case A: a result is pending and then the read is interrupted mid-frame.
    await harness.begin_scenario(name="ena-isolation-pending-result")
    word = pack_input((1, 2, 3, 4), (5, 6, 7, 8))
    expected = dot_product_from_word(word)
    expected_bytes = _expected_bytes(expected)
    await harness.write_frame(word, phase="ena-isolation-a:write")
    valid = await harness.wait_for_rd_valid(phase="ena-isolation-a:wait-valid")
    _require(
        valid.pins.rd_valid == 1,
        "expected a pending result before ena isolation",
    )
    for _ in range(2):
        masked = await harness.step(
            rst_n=True,
            ena=False,
            wr_en=True,
            rd_en=True,
            ui_in=0xA5,
            reserved=0,
            phase="ena-isolation-a:ena-low-pending",
        )
        _require(
            not masked.write_fire and not masked.read_fire,
            "ena=0 accepted a write or read while a result was pending",
            pins=masked.pins.to_dict(),
        )
        _require(
            masked.pins.wr_ready == 0
            and masked.pins.rd_valid == 0
            and masked.pins.in_frame_start == 0
            and masked.pins.out_byte0 == 0,
            "ena=0 did not mask host handshake/status pins",
            pins=masked.pins.to_dict(),
        )

    first_byte = await harness.read_bytes(
        1, phase="ena-isolation-a:read-byte-0"
    )
    _require(
        first_byte == [expected_bytes[0]],
        "first result byte was wrong after resuming ena",
        expected=[expected_bytes[0]],
        observed=first_byte,
    )
    for _ in range(2):
        masked = await harness.step(
            rst_n=True,
            ena=False,
            wr_en=False,
            rd_en=True,
            ui_in=0,
            reserved=0,
            phase="ena-isolation-a:ena-low-mid-read",
        )
        _require(
            not masked.read_fire,
            "ena=0 accepted a read in the middle of a result frame",
            pins=masked.pins.to_dict(),
        )
        _require(
            masked.pins.rd_valid == 0 and masked.pins.out_byte0 == 0,
            "ena=0 did not mask rd_valid/out_byte0 during a partial read",
            pins=masked.pins.to_dict(),
        )

    remaining = await harness.read_bytes(
        2, phase="ena-isolation-a:read-bytes-1-2"
    )
    _require(
        first_byte + remaining == expected_bytes,
        "resumed read stream differs from the golden bytes",
        expected=expected_bytes,
        observed=first_byte + remaining,
    )
    completion = harness.last_completion
    _require(
        completion is not None and completion["actual"] == expected,
        "result pending across ena=0 did not complete correctly",
        expected=expected,
        completion=completion,
    )
    await harness.drain_and_check(phase="ena-isolation-a:drain")
    records.append(
        {
            "case": "pending-result-and-mid-read",
            "input_word_hex": f"0x{word:016x}",
            "expected": expected,
            "actual": completion["actual"],
            "read_bytes_hex": [f"0x{value:02x}" for value in expected_bytes],
            "ena_low_cycles": 4,
            "passed": True,
        }
    )

    # Case B: ena is low during a partial write; poison bytes must not advance
    # the host write phase or corrupt the eventual frame.
    await harness.begin_scenario(name="ena-isolation-partial-write")
    word_b = pack_input((-128, -128, -128, -128), (127, 127, 127, 127))
    expected_b = dot_product_from_word(word_b)
    expected_b_bytes = _expected_bytes(expected_b)
    await harness.write_bytes(
        word_bytes(word_b)[:3], phase="ena-isolation-b:partial-write"
    )
    _require(
        harness.write_index == 3,
        "partial-write isolation started at the wrong byte phase",
        write_index=harness.write_index,
    )
    for _ in range(2):
        masked = await harness.step(
            rst_n=True,
            ena=False,
            wr_en=True,
            rd_en=False,
            ui_in=0x5A,
            reserved=0,
            phase="ena-isolation-b:ena-low-partial-write",
        )
        _require(
            not masked.write_fire,
            "ena=0 accepted a poison write during a partial frame",
            pins=masked.pins.to_dict(),
        )
        _require(
            masked.pins.wr_ready == 0,
            "wr_ready was not masked during ena=0",
            pins=masked.pins.to_dict(),
        )
        _require(
            harness.write_index == 3,
            "ena=0 poison write changed the accepted byte count",
            write_index=harness.write_index,
        )

    await harness.write_bytes(
        word_bytes(word_b)[3:], phase="ena-isolation-b:resume-write"
    )
    completion_b = await harness.read_frame(phase="ena-isolation-b:read")
    _require(
        completion_b["actual"] == expected_b,
        "resumed partial write produced the wrong result",
        expected=expected_b,
        actual=completion_b["actual"],
    )
    _require(
        completion_b["read_bytes"] == expected_b_bytes,
        "resumed partial write produced the wrong byte stream",
        expected=expected_b_bytes,
        observed=completion_b["read_bytes"],
    )
    await harness.drain_and_check(phase="ena-isolation-b:drain")
    records.append(
        {
            "case": "partial-write-poison-rejection",
            "input_word_hex": f"0x{word_b:016x}",
            "partial_bytes": 3,
            "ena_low_cycles": 2,
            "expected": expected_b,
            "actual": completion_b["actual"],
            "read_bytes_hex": [f"0x{value:02x}" for value in completion_b["read_bytes"]],
            "passed": True,
        }
    )

    return {"records": records}


async def _scenario_six_frame_saturation(
    harness: H03GlsHarness,
) -> dict[str, Any]:
    await harness.begin_scenario(name="six-frame-saturation")
    expected = [dot_product_from_word(word) for word in SIX_FRAME_WORDS]

    # Fill without any host reads, so the wrapper reaches its serial-host
    # saturation point of FIFO_DEPTH + 2 = 6 accepted frames.
    for index, word in enumerate(SIX_FRAME_WORDS):
        await harness.write_frame(word, phase=f"saturation:fill-frame-{index}")
        _require(
            harness.scoreboard.outstanding == index + 1,
            "saturation fill did not leave the expected outstanding count",
            frame=index,
            outstanding=harness.scoreboard.outstanding,
        )
    _require(
        harness.scoreboard.outstanding == 6,
        "six frames did not fill the host-reachable saturation capacity",
        outstanding=harness.scoreboard.outstanding,
    )
    _require(
        harness.scoreboard.max_outstanding == 6,
        "maximum outstanding count did not reach six",
        max_outstanding=harness.scoreboard.max_outstanding,
    )

    # The seventh frame must be refused. Offer its first byte for several
    # cycles; no write may fire and the host write phase must stay at zero.
    seventh_byte = word_bytes(SEVENTH_WORD)[0]
    seventh_refusals: list[dict[str, Any]] = []
    for _ in range(3):
        offer = await harness.step(
            rst_n=True,
            ena=True,
            wr_en=True,
            rd_en=False,
            ui_in=seventh_byte,
            reserved=0,
            phase="saturation:seventh-write-attempt",
        )
        _require(
            not offer.write_fire,
            "seventh frame byte was accepted while six frames were outstanding",
            pins=offer.pins.to_dict(),
        )
        _require(
            offer.pins.wr_ready == 0,
            "wr_ready was not low while saturated",
            pins=offer.pins.to_dict(),
        )
        _require(
            harness.write_index == 0,
            "seventh frame poison byte changed the accepted byte count",
            write_index=harness.write_index,
        )
        seventh_refusals.append(
            {
                "wr_ready": offer.pins.wr_ready,
                "write_fire": offer.write_fire,
                "write_index": harness.write_index,
            }
        )

    # Drain in exact FIFO order and check every result byte.
    drained: list[dict[str, Any]] = []
    for index, expected_value in enumerate(expected):
        completion = await harness.read_frame(
            phase=f"saturation:read-frame-{index}"
        )
        expected_bytes = _expected_bytes(expected_value)
        _require(
            completion["actual"] == expected_value,
            "saturation drain result is out of FIFO order",
            frame=index,
            expected=expected_value,
            actual=completion["actual"],
        )
        _require(
            completion["read_bytes"] == expected_bytes,
            "saturation drain byte stream mismatch",
            frame=index,
            expected=expected_bytes,
            observed=completion["read_bytes"],
        )
        drained.append(
            {
                "index": index,
                "expected": expected_value,
                "actual": completion["actual"],
                "read_bytes_hex": [f"0x{value:02x}" for value in expected_bytes],
                "passed": True,
            }
        )

    after_drain = await harness.drain_and_check(phase="saturation:drain")
    _require(
        after_drain.pins.wr_ready == 1,
        "wr_ready did not recover after draining all six frames",
        pins=after_drain.pins.to_dict(),
    )

    # A recovery frame must pass after the saturation drain.
    recovery_expected = dot_product_from_word(RECOVERY_WORD)
    await harness.write_frame(RECOVERY_WORD, phase="saturation:recovery-write")
    recovery = await harness.read_frame(phase="saturation:recovery-read")
    _require(
        recovery["actual"] == recovery_expected,
        "post-saturation recovery frame returned the wrong result",
        expected=recovery_expected,
        actual=recovery["actual"],
    )
    _require(
        recovery["read_bytes"] == _expected_bytes(recovery_expected),
        "post-saturation recovery frame returned the wrong bytes",
        expected=_expected_bytes(recovery_expected),
        observed=recovery["read_bytes"],
    )
    await harness.drain_and_check(phase="saturation:final-drain")

    return {
        "frames_accepted_before_first_read": 6,
        "frames_drained": len(drained),
        "drain_order": drained,
        "seventh_frame_refusals": seventh_refusals,
        "seventh_frame_was_accepted": any(item["write_fire"] for item in seventh_refusals),
        "wr_ready_after_drain": after_drain.pins.wr_ready,
        "recovery_expected": recovery_expected,
        "recovery_actual": recovery["actual"],
        "recovery_read_bytes_hex": [
            f"0x{value:02x}" for value in recovery["read_bytes"]
        ],
        "passed": True,
    }


async def _run_random_seed(
    harness: H03GlsHarness, seed: int, target: int
) -> dict[str, Any]:
    await harness.begin_scenario(name=f"random-seed-{seed}")
    before = harness.counters_snapshot()

    rng_words = random.Random(seed ^ 0x5EED_0001)
    rng_host = random.Random(seed ^ 0x5EED_0002)
    rng_read = random.Random(seed ^ 0x5EED_0003)
    rng_reserved = random.Random(seed ^ 0x5EED_0004)
    words = [_random_frame_word(rng_words) for _ in range(target)]
    word_index = 0
    byte_index = 0
    current_bytes = word_bytes(words[0])
    pattern_cycle = 0
    max_cycles = target * 40 + 5000
    forced_read_low_cycles = 0
    write_bubble_cycles = 0
    forced_write_bubble_cycles = 0
    reserved_randomized_cycles = 0
    read_high_probability = 0.78

    while word_index < target or harness.scoreboard.outstanding > 0:
        if pattern_cycle > max_cycles:
            raise GlsError(
                "random regression exceeded its cycle bound",
                seed=seed,
                pattern_cycle=pattern_cycle,
                target=target,
                word_index=word_index,
                outstanding=harness.scoreboard.outstanding,
            )

        if word_index < target:
            forced_bubble = (pattern_cycle % 17) in (7, 8)
            bubble = forced_bubble or (rng_host.random() < 0.12)
            wr_en = not bubble
            if wr_en:
                ui_in = current_bytes[byte_index]
            else:
                ui_in = 0
                write_bubble_cycles += 1
                if forced_bubble:
                    forced_write_bubble_cycles += 1
        else:
            wr_en = False
            ui_in = 0

        rd_en = rng_read.random() < read_high_probability
        # A long read-low window every 200 cycles forces real host backpressure
        # and guarantees busy-write and read-stall coverage.
        if 40 <= (pattern_cycle % 200) < 120:
            rd_en = False
            forced_read_low_cycles += 1
        reserved = rng_reserved.getrandbits(6)
        reserved_randomized_cycles += 1

        outcome = await harness.step(
            rst_n=True,
            ena=True,
            wr_en=wr_en,
            rd_en=rd_en,
            ui_in=ui_in,
            reserved=reserved,
            phase=f"random-{seed}",
        )
        pattern_cycle += 1
        if outcome.write_fire:
            byte_index += 1
            if byte_index == 8:
                word_index += 1
                byte_index = 0
                if word_index < target:
                    current_bytes = word_bytes(words[word_index])

    quiescent = await harness.drain_and_check(phase=f"random-{seed}:drain")
    after = harness.counters_snapshot()
    delta = _counter_delta(before, after)
    accounting = harness.scoreboard.accounting.snapshot()
    _require(
        accounting["accepted"] == target
        and accounting["completed"] == target
        and accounting["flushed"] == 0
        and accounting["outstanding"] == 0,
        "random seed did not account every frame exactly once",
        seed=seed,
        target=target,
        accounting=accounting,
    )
    _require(
        delta["frames_completed"] == target,
        "random seed completed a different number of frames than requested",
        seed=seed,
        target=target,
        frames_completed=delta["frames_completed"],
    )
    _require(
        harness.scoreboard.max_outstanding <= 6,
        "random regression exceeded the six-frame capacity bound",
        seed=seed,
        max_outstanding=harness.scoreboard.max_outstanding,
    )
    _require(
        delta["write_bubble_cycles"] > 0 and write_bubble_cycles > 0,
        "random seed never inserted a write bubble",
        seed=seed,
        delta=delta,
        local_write_bubble_cycles=write_bubble_cycles,
    )
    _require(
        delta["read_stall_cycles"] > 0 and forced_read_low_cycles > 0,
        "random seed never exercised read backpressure",
        seed=seed,
        delta=delta,
        forced_read_low_cycles=forced_read_low_cycles,
    )
    _require(
        delta["busy_write_attempts"] > 0,
        "random seed never exercised a busy-write attempt",
        seed=seed,
        delta=delta,
    )
    _require(
        delta["reserved_nonzero_cycles"] > 0
        and reserved_randomized_cycles > 0,
        "random seed never randomized reserved uio_in bits",
        seed=seed,
        delta=delta,
        reserved_randomized_cycles=reserved_randomized_cycles,
    )

    digest = _completion_digest(harness.scoreboard)
    return {
        "seed": seed,
        "target_frames": target,
        "frames_accepted": accounting["accepted"],
        "frames_completed": accounting["completed"],
        "frames_flushed": accounting["flushed"],
        "max_outstanding": harness.scoreboard.max_outstanding,
        "cycles": delta["cycles"],
        "write_bubble_cycles": write_bubble_cycles,
        "forced_write_bubble_cycles": forced_write_bubble_cycles,
        "read_stall_cycles": delta["read_stall_cycles"],
        "read_bubble_cycles": delta["read_bubble_cycles"],
        "busy_write_attempts": delta["busy_write_attempts"],
        "forced_read_low_cycles": forced_read_low_cycles,
        "reserved_randomized_cycles": reserved_randomized_cycles,
        "reserved_nonzero_cycles": delta["reserved_nonzero_cycles"],
        "read_high_probability": read_high_probability,
        "max_cycles_bound": max_cycles,
        "quiescent_wr_ready": quiescent.pins.wr_ready,
        "completion_digest_sha256": digest,
        "passed": True,
    }


async def _scenario_random(harness: H03GlsHarness) -> dict[str, Any]:
    seeds: list[dict[str, Any]] = []
    for seed in RANDOM_SEEDS:
        seeds.append(await _run_random_seed(harness, seed, RANDOM_FRAMES_PER_SEED))
    total_completed = sum(item["frames_completed"] for item in seeds)
    _require(
        len(seeds) >= 2,
        "random regression used fewer than two seeds",
        seed_count=len(seeds),
    )
    _require(
        total_completed >= 1000,
        "random regression completed fewer than 1,000 frames",
        total_completed=total_completed,
    )
    totals = {
        key: sum(item[key] for item in seeds)
        for key in (
            "frames_accepted",
            "frames_completed",
            "write_bubble_cycles",
            "read_stall_cycles",
            "read_bubble_cycles",
            "busy_write_attempts",
            "reserved_randomized_cycles",
            "cycles",
        )
    }
    return {
        "seeds": list(RANDOM_SEEDS),
        "frames_per_seed": RANDOM_FRAMES_PER_SEED,
        "total_frames_target": RANDOM_TOTAL_TARGET,
        "total_frames_completed": total_completed,
        "totals": totals,
        "per_seed": seeds,
    }


async def _run_named_scenario(
    harness: H03GlsHarness, name: str, body: Any
) -> dict[str, Any]:
    before = harness.counters_snapshot()
    xz_before = harness.xz_errors
    details = await body(harness)
    after = harness.counters_snapshot()
    return {
        "name": name,
        "status": "PASS",
        "frames_completed": after["frames_completed"] - before["frames_completed"],
        "xz_error_count": harness.xz_errors - xz_before,
        "counter_delta": _counter_delta(before, after),
        "details": details,
    }


@cocotb.test()
async def test_h03_gls(dut: Any) -> None:
    suite = os.environ.get("H03_GLS_SUITE", "full")
    mode = os.environ.get("H03_GLS_MODE", "unknown")
    corner = os.environ.get("H03_GLS_CORNER", "")
    started_utc = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    results: dict[str, Any] = {
        "schema": 1,
        "phase": "Phase 6C H-03 post-route gate-level simulation",
        "suite": suite,
        "mode": mode,
        "corner": corner or None,
        "status": "RUNNING",
        "started_utc": started_utc,
        "clock_period_ns": CLOCK_PERIOD_NS,
        "random_total_target": RANDOM_TOTAL_TARGET,
        "directed_scenarios": [],
        "random_regression": None,
    }
    harness = H03GlsHarness(dut)
    current_scenario: str | None = None
    try:
        if suite not in ("smoke", "full"):
            raise GlsError(f"unsupported H03_GLS_SUITE={suite!r}")
        await harness.start()
        startup = harness.evidence()
        startup_record = {
            "name": "power-on-reset-x-safety",
            "status": "PASS",
            "frames_completed": 0,
            "xz_error_count": startup["xz_error_count"],
            "details": {
                "pre_reset": startup["startup_pre_reset"],
                "reset_locked": startup["startup_reset_locked"],
                "reset_release": startup["startup_reset_release"],
            },
        }
        results["directed_scenarios"].append(startup_record)

        current_scenario = "arithmetic"
        results["directed_scenarios"].append(
            await _run_named_scenario(
                harness, current_scenario, _scenario_arithmetic
            )
        )

        if suite == "full":
            current_scenario = "midframe-reset"
            results["directed_scenarios"].append(
                await _run_named_scenario(
                    harness, current_scenario, _scenario_midframe_reset
                )
            )
            current_scenario = "ena-isolation"
            results["directed_scenarios"].append(
                await _run_named_scenario(
                    harness, current_scenario, _scenario_ena_isolation
                )
            )
            current_scenario = "six-frame-saturation"
            results["directed_scenarios"].append(
                await _run_named_scenario(
                    harness, current_scenario, _scenario_six_frame_saturation
                )
            )
            current_scenario = "random"
            results["random_regression"] = await _run_named_scenario(
                harness, current_scenario, _scenario_random
            )
        else:
            current_scenario = "smoke-complete"

        results["status"] = "PASS"
    except BaseException as error:
        results["status"] = "FAIL"
        results["failure"] = {
            "scenario": current_scenario,
            "type": type(error).__name__,
            "message": str(error),
            "traceback": traceback.format_exc(),
        }
        raise
    finally:
        evidence = harness.evidence()
        results["wall_seconds"] = round(time.monotonic() - started, 6)
        results["simulation_cycles"] = harness.cycle
        results["xz_error_count"] = harness.xz_errors
        results["counters"] = evidence["counter_snapshot"]
        results["frames_completed_total"] = evidence["counter_snapshot"][
            "frames_completed"
        ]
        results["checks"] = evidence["check_counts"]
        results["interface"] = evidence["interface"]
        results["input_drive_phase"] = evidence["input_drive_phase"]
        results["output_sample_phase"] = evidence["output_sample_phase"]
        results["startup"] = {
            "pre_reset": evidence["startup_pre_reset"],
            "reset_locked": evidence["startup_reset_locked"],
            "reset_release": evidence["startup_reset_release"],
        }
        results["xz_failures"] = evidence["xz_failures"]
        if results["random_regression"] is not None:
            random_details = results["random_regression"]["details"]
            results["random_frames_completed"] = random_details[
                "total_frames_completed"
            ]
            results["random_completed_target_met"] = (
                random_details["total_frames_completed"]
                >= RANDOM_TOTAL_TARGET
            )
            results["random_seed_count"] = len(random_details["seeds"])
        _write_result(results)
