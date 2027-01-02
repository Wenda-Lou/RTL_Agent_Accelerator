"""Seeded pin-level random regression for the Phase 6B Tiny Tapeout wrapper."""

from __future__ import annotations

import random
from typing import Any

import cocotb

from asic.verification.cocotb.wrapper_harness import (
    WrapperHarness,
    execute_wrapper_test,
    word_bytes,
)
from asic.verification.cocotb.wrapper_helpers import random_frame_word
from verification.cocotb.errors import (
    InvariantViolationError,
    UnexpectedOutputError,
    VerificationTimeoutError,
)


def _require(condition: bool, message: str, **details: Any) -> None:
    if not condition:
        raise InvariantViolationError(message, **details)


async def _random_regression_body(harness: WrapperHarness) -> None:
    target = harness.target_frames if harness.target_frames is not None else 1000
    seed = harness.seed if harness.seed is not None else 6101
    _require(target > 0, "random target must be positive")
    rng_words = random.Random(seed ^ 0x5EED_0001)
    rng_host = random.Random(seed ^ 0x5EED_0002)
    rng_read = random.Random(seed ^ 0x5EED_0003)
    rng_reserved = random.Random(seed ^ 0x5EED_0004)

    words = [random_frame_word(rng_words) for _ in range(target)]
    word_index = 0
    byte_index = 0
    current_bytes = word_bytes(words[0]) if words else []
    max_cycles = target * 40 + 5000

    write_bubble_cycles = 0
    forced_write_bubble_cycles = 0
    forced_read_low_cycles = 0
    reserved_cycles = 0
    read_high_probability = 0.78

    while word_index < target or harness.scoreboard.outstanding > 0:
        if harness.cycle > max_cycles:
            raise VerificationTimeoutError(
                "random wrapper regression exceeded its cycle bound",
                cycle=harness.cycle,
                words_written=word_index,
                target=target,
                scoreboard=harness.scoreboard.snapshot(),
                counters=dict(harness.counters),
            )
        pattern_cycle = harness.cycle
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
        if (pattern_cycle % 29) in (17, 18, 19, 20):
            rd_en = False
            forced_read_low_cycles += 1
        reserved = rng_reserved.getrandbits(6)
        reserved_cycles += 1

        outcome = await harness.step(
            ena=True,
            rst_n=True,
            wr_en=wr_en,
            ui_in=ui_in,
            rd_en=rd_en,
            reserved_uio=reserved,
        )
        if outcome.write_fire:
            byte_index += 1
            if byte_index == 8:
                word_index += 1
                byte_index = 0
                if word_index < target:
                    current_bytes = word_bytes(words[word_index])

    quiescent = await harness.step(ena=True, rst_n=True, wr_en=False, rd_en=True)
    if quiescent.completed is not None:
        raise UnexpectedOutputError(
            "an extra result frame completed after the random regression drained",
            cycle=harness.cycle,
            pins=quiescent.pre.to_dict(),
        )

    accounting = harness.scoreboard.accounting.snapshot()
    _require(
        accounting["accepted"] == target
        and accounting["completed"] == target
        and accounting["flushed"] == 0
        and accounting["outstanding"] == 0,
        "random regression did not account every frame exactly once",
        accounting=accounting,
        target=target,
    )
    _require(
        harness.counters["frames_accepted"] == target
        and harness.counters["frames_completed"] == target,
        "random regression frame counters disagree with the scoreboard",
        counters=dict(harness.counters),
        target=target,
    )
    _require(
        harness.counters["read_transfers"] == 3 * target,
        "random regression did not read exactly three bytes per completed frame",
        read_transfers=harness.counters["read_transfers"],
        target=target,
    )
    _require(
        harness.counters["busy_write_attempts"] > 0,
        "random regression never exercised a busy write attempt",
        counters=dict(harness.counters),
    )
    _require(
        write_bubble_cycles > 0,
        "random regression never inserted a byte-write bubble",
        write_bubble_cycles=write_bubble_cycles,
    )
    _require(
        harness.counters["read_stall_cycles"] > 0,
        "random regression never observed output ready/valid backpressure",
        counters=dict(harness.counters),
    )
    _require(
        harness.counters["read_bubble_cycles"] > 0,
        "random regression never offered a read while no result was valid",
        counters=dict(harness.counters),
    )
    _require(
        harness.scoreboard.max_outstanding <= 6,
        "random regression exceeded the six-frame saturation bound",
        scoreboard=harness.scoreboard.snapshot(),
    )
    harness.test_metrics["random_regression"] = {
        "seed": seed,
        "target_frames": target,
        "frames_accepted": accounting["accepted"],
        "frames_completed": accounting["completed"],
        "frames_flushed": accounting["flushed"],
        "max_outstanding": harness.scoreboard.max_outstanding,
        "write_bubble_cycles": write_bubble_cycles,
        "forced_write_bubble_cycles": forced_write_bubble_cycles,
        "forced_read_low_cycles": forced_read_low_cycles,
        "read_high_probability": read_high_probability,
        "reserved_bits_randomized_cycles": reserved_cycles,
        "word_stream_sha256": harness.completion_digest.hexdigest(),
        "max_cycles_bound": max_cycles,
    }


@cocotb.test()
async def test_wrapper_random(dut) -> None:
    await execute_wrapper_test(
        dut,
        scenario="wrapper-random",
        body=_random_regression_body,
    )
