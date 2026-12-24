"""Representative pin-only cocotb tests for the explicit black-box mode."""

from __future__ import annotations

from typing import Any

import cocotb

from reference.siliconpilot_ref import dot_product, pack_input
from verification.cocotb.errors import (
    ArithmeticMismatchError,
    InvariantViolationError,
    VerificationTimeoutError,
)
from verification.cocotb.harness import (
    CocotbHarness,
    execute_cocotb_test,
)
from verification.cocotb.test_helpers import send_and_drain, unique_word


def _require(condition: bool, message: str, **details: Any) -> None:
    if not condition:
        raise InvariantViolationError(message, **details)


def _require_blackbox_mode(harness: CocotbHarness) -> None:
    _require(
        harness.mode == "blackbox"
        and not harness.whitebox_enabled
        and harness.invariants is None
        and not harness.coverage.collect_whitebox,
        "black-box test was not launched in black-box-only harness mode",
        mode=harness.mode,
    )


async def _blackbox_arithmetic_body(harness: CocotbHarness) -> None:
    _require_blackbox_mode(harness)
    await harness.reset(2)
    vectors = (
        ("zero", (0, 0, 0, 0), (0, 0, 0, 0)),
        ("all_positive", (1, 2, 3, 4), (5, 6, 7, 8)),
        ("maximum_65536", (-128, -128, -128, -128), (-128, -128, -128, -128)),
        ("minimum_-65024", (-128, -128, -128, -128), (127, 127, 127, 127)),
        ("pair_sum_a", (-128, -128, -128, -128), (-128, -128, 127, 127)),
        ("pair_sum_b", (-128, -128, -128, -128), (127, 127, -128, -128)),
        ("cancellation", (1, -1, 1, -1), (1, 1, 1, 1)),
        ("four_lane_mixed", (-128, 127, -1, 64), (127, 127, -128, 127)),
    )
    results: dict[str, int] = {}
    for label, activations, weights in vectors:
        expected = dot_product(activations, weights)
        await send_and_drain(
            harness, pack_input(activations, weights), limit=64
        )
        completed = harness.scoreboard.completed_records[-1]
        if completed.actual != expected:
            raise ArithmeticMismatchError(
                f"black-box-only arithmetic mismatch for {label}",
                label=label,
                expected=expected,
                actual=completed.actual,
            )
        results[label] = completed.actual

    harness.test_metrics["blackbox_arithmetic_cases"] = len(vectors)
    harness.test_metrics["blackbox_arithmetic_results"] = results


async def _blackbox_streaming_body(harness: CocotbHarness) -> None:
    _require_blackbox_mode(harness)
    depth = harness.fifo_depth
    await harness.reset(2)

    continuous_count = max(12, 2 * depth + 8)
    for index in range(continuous_count):
        harness.driver.offer(unique_word(index))
        outcome = await harness.step(out_ready=True)
        _require(
            outcome.accepted is not None,
            "black-box-only continuous input was not accepted",
            index=index,
            cycle=outcome.cycle,
        )
    await harness.drain(limit=64)

    words = [unique_word(100 + index) for index in range(10)]
    ready_pattern = (True, False, True, True, False, True, False, True)
    backpressure_outcomes = []
    index = 0
    while words or harness.driver.pending is not None:
        if harness.driver.pending is None and words:
            harness.driver.offer(words.pop(0))
        outcome = await harness.step(
            out_ready=ready_pattern[index % len(ready_pattern)]
        )
        backpressure_outcomes.append(outcome)
        index += 1
        if index > 300:
            raise VerificationTimeoutError(
                "black-box-only backpressure phase exceeded its bound",
                cycle=harness.cycle,
                accepted=harness.scoreboard.accounting.accepted,
            )
    backpressure_outcomes.extend(await harness.drain(limit=64))
    _require(
        any(outcome.pre.output_stalled for outcome in backpressure_outcomes),
        "black-box-only periodic backpressure did not observe an output stall",
    )
    _require(
        harness.scoreboard.outstanding == 0,
        "black-box-only stream did not drain to zero outstanding",
        accounting=harness.scoreboard.accounting.snapshot(),
    )

    # Exercise an externally visible reset flush without consulting internals.
    harness.driver.offer(unique_word(900))
    accepted = await harness.step(out_ready=False)
    _require(
        accepted.accepted is not None,
        "black-box-only reset setup input was not accepted",
        cycle=accepted.cycle,
    )
    _require(
        harness.scoreboard.outstanding > 0,
        "black-box-only reset setup had no outstanding work",
    )
    await harness.reset(1, out_ready=False)
    quiet = await harness.step(out_ready=True)
    _require(
        quiet.completed is None and harness.scoreboard.outstanding == 0,
        "black-box-only reset left stale external output or outstanding work",
        cycle=quiet.cycle,
    )
    await send_and_drain(harness, unique_word(901), limit=64)

    harness.test_metrics["blackbox_streaming"] = {
        "continuous_inputs": continuous_count,
        "backpressure_inputs": 10,
        "reset_exercised": True,
        "outstanding_after_drain": harness.scoreboard.outstanding,
    }


@cocotb.test()
async def test_blackbox_arithmetic(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="blackbox-arithmetic", body=_blackbox_arithmetic_body
    )


@cocotb.test()
async def test_blackbox_streaming(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="blackbox-streaming", body=_blackbox_streaming_body
    )
