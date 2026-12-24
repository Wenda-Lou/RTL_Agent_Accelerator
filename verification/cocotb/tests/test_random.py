"""Constrained-random cocotb regressions for Phase 2."""

from __future__ import annotations

import random

import cocotb

from verification.cocotb.errors import (
    InvariantViolationError,
    VerificationTimeoutError,
)
from verification.cocotb.harness import (
    CocotbHarness,
    execute_cocotb_test,
)
from verification.cocotb.stimulus import ConstrainedRandomStimulus


def _require(condition: bool, message: str, **details: object) -> None:
    if not condition:
        raise InvariantViolationError(message, **details)


async def _random_regression_body(harness: CocotbHarness) -> None:
    target = harness.accepted_target or 1000
    seed = harness.seed if harness.seed is not None else 0
    plan = ConstrainedRandomStimulus(
        fifo_depth=harness.fifo_depth,
        seed=seed,
        accepted_target=target,
    )

    await harness.reset(2)
    starting_accepted = harness.scoreboard.accounting.accepted
    while harness.scoreboard.accounting.accepted - starting_accepted < target:
        if plan.cycles_planned >= plan.max_cycles:
            raise VerificationTimeoutError(
                "random regression did not reach its accepted target within the cycle bound",
                cycle=harness.cycle,
                accepted=harness.scoreboard.accounting.accepted - starting_accepted,
                accepted_target=target,
                accounting=harness.scoreboard.accounting.snapshot(),
            )
        pending_before = harness.driver.pending is not None
        word, out_ready = plan.begin_cycle(pending_before)
        if word is not None:
            harness.driver.offer(word)
        outcome = await harness.step(out_ready=out_ready)
        if outcome.accepted is not None:
            plan.on_input_accepted()

    _require(
        harness.driver.pending is None,
        "random input driver still had a pending offer when the accepted target was reached",
    )
    await harness.drain(limit=256)
    accepted_this_run = (
        harness.scoreboard.accounting.accepted - starting_accepted
    )
    _require(
        accepted_this_run >= target,
        "random regression accepted fewer transactions than targeted",
        accepted=accepted_this_run,
        target=target,
    )
    _require(
        harness.scoreboard.accounting.flushed == 0,
        "reset-free random regression unexpectedly flushed transactions",
    )
    _require(
        harness.scoreboard.accounting.completed == accepted_this_run,
        "random regression did not complete every accepted transaction",
        accepted=accepted_this_run,
        completed=harness.scoreboard.accounting.completed,
    )
    harness.test_metrics["random_regression"] = {
        "accepted_this_run": accepted_this_run,
        "completed_this_run": harness.scoreboard.accounting.completed,
        "flushed_this_run": harness.scoreboard.accounting.flushed,
        "outstanding_this_run": harness.scoreboard.accounting.outstanding,
        "max_outstanding": harness.scoreboard.max_outstanding,
        "stimulus_plan": plan.snapshot(),
    }


async def _random_reset_body(harness: CocotbHarness) -> None:
    target = harness.accepted_target or 300
    seed = harness.seed if harness.seed is not None else 0
    post_reset_target = max(30, min(80, target // 4))
    plan = ConstrainedRandomStimulus(
        fifo_depth=harness.fifo_depth,
        seed=seed ^ 0x5A_17,
        accepted_target=target,
        max_cycles=target * 30 + 2000,
    )
    reset_rng = random.Random(seed ^ 0x91_C3_44)
    reset_at = sorted(
        [
            reset_rng.randint(25, 45),
            reset_rng.randint(60, 90),
            reset_rng.randint(100, 135),
        ]
    )
    reset_events: list[dict[str, int]] = []
    reset_index = 0
    accepted_at_last_reset = 0
    await harness.reset(2)

    while (
        reset_index < len(reset_at)
        or harness.scoreboard.accounting.accepted < target
        or harness.scoreboard.accounting.accepted
        < accepted_at_last_reset + post_reset_target
        or harness.driver.pending is not None
    ):
        if plan.cycles_planned >= plan.max_cycles:
            raise VerificationTimeoutError(
                "random-reset scenario exceeded its active-cycle bound",
                cycle=harness.cycle,
                accepted=harness.scoreboard.accounting.accepted,
                reset_index=reset_index,
                reset_at=reset_at,
                accounting=harness.scoreboard.accounting.snapshot(),
            )

        if (
            reset_index < len(reset_at)
            and harness.cycle >= reset_at[reset_index]
            and harness.scoreboard.outstanding > 0
        ):
            outstanding_before = harness.scoreboard.outstanding
            reset_outcomes = await harness.reset(1, out_ready=False)
            plan.on_reset()
            accepted_at_last_reset = harness.scoreboard.accounting.accepted
            reset_events.append(
                {
                    "cycle": reset_outcomes[0].cycle,
                    "outstanding_before": outstanding_before,
                    "flushed": len(reset_outcomes[0].flushed),
                }
            )
            reset_index += 1
            continue

        pending_before = harness.driver.pending is not None
        word, out_ready = plan.begin_cycle(pending_before)
        if word is not None:
            harness.driver.offer(word)
        outcome = await harness.step(out_ready=out_ready)
        if outcome.accepted is not None:
            plan.on_input_accepted()

    await harness.drain(limit=256)
    accounting = harness.scoreboard.accounting.snapshot()
    _require(
        accounting["accepted"] == accounting["completed"] + accounting["flushed"],
        "random-reset scenario failed accepted = completed + flushed",
        accounting=accounting,
    )
    _require(
        accounting["outstanding"] == 0,
        "random-reset scenario did not drain to zero outstanding",
        accounting=accounting,
    )
    _require(
        len(reset_events) == len(reset_at),
        "not all planned randomized reset pulses were delivered",
        reset_events=reset_events,
        reset_at=reset_at,
    )
    _require(
        harness.scoreboard.accounting.accepted - accepted_at_last_reset
        >= post_reset_target,
        "random-reset scenario did not exercise post-reset recovery after the final reset",
        accepted_since_last_reset=(
            harness.scoreboard.accounting.accepted - accepted_at_last_reset
        ),
        post_reset_target=post_reset_target,
    )
    _require(
        accounting["flushed"] > 0,
        "random-reset scenario did not flush any accepted transaction",
        accounting=accounting,
    )
    harness.test_metrics["random_reset"] = {
        "reset_cycles_planned": reset_at,
        "reset_events": reset_events,
        "post_reset_target": post_reset_target,
        "accepted_since_last_reset": (
            harness.scoreboard.accounting.accepted - accepted_at_last_reset
        ),
        "accounting": accounting,
        "max_outstanding": harness.scoreboard.max_outstanding,
        "stimulus_plan": plan.snapshot(),
    }


@cocotb.test()
async def test_random_regression(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="random-regression", body=_random_regression_body
    )


@cocotb.test()
async def test_random_reset(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="random-reset", body=_random_reset_body
    )
