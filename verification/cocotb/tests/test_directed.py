"""Directed cocotb bring-up and contract tests for Phase 2."""

from __future__ import annotations

from typing import Any

import cocotb
from cocotb.triggers import ReadOnly, Timer

from reference.siliconpilot_ref import dot_product, pack_input
from verification.cocotb.errors import (
    ArithmeticMismatchError,
    InvariantViolationError,
    TestbenchInfrastructureError,
    VerificationTimeoutError,
)
from verification.cocotb.harness import (
    CocotbHarness,
    execute_cocotb_test,
)
from verification.cocotb.sampling import (
    ExternalSample,
    InternalSample,
    sample_external,
    sample_internal,
)
from verification.cocotb.test_helpers import (
    send_and_drain,
    unique_word,
)


def _require(condition: bool, message: str, **details: Any) -> None:
    if not condition:
        raise InvariantViolationError(message, **details)


def _arithmetic_cases() -> list[tuple[str, tuple[int, int, int, int], tuple[int, int, int, int], int]]:
    cases: list[tuple[str, tuple[int, int, int, int], tuple[int, int, int, int], int]] = [
        ("zero", (0, 0, 0, 0), (0, 0, 0, 0), 0),
        ("all_positive", (1, 2, 3, 4), (5, 6, 7, 8), 70),
        ("all_negative", (-1, -2, -3, -4), (-5, -6, -7, -8), 70),
        ("mixed_signs", (-1, -2, -3, -4), (5, -6, 7, -8), 18),
        ("maximum_65536", (-128, -128, -128, -128), (-128, -128, -128, -128), 65536),
        ("minimum_-65024", (-128, -128, -128, -128), (127, 127, 127, 127), -65024),
        ("cancellation", (1, -1, 1, -1), (1, 1, 1, 1), 0),
        ("lane0_max", (127, 0, 0, 0), (127, 0, 0, 0), 16129),
        ("lane1_min_squared", (0, -128, 0, 0), (0, -128, 0, 0), 16384),
        ("lane2_negative", (0, 0, -128, 0), (0, 0, 127, 0), -16256),
        ("lane3_sign_extension", (0, 0, 0, 1), (0, 0, 0, -128), -128),
        (
            "pair_sum_boundaries",
            (-128, -128, -128, -128),
            (-128, -128, 127, 127),
            256,
        ),
        (
            "pair_sum_boundaries_swapped",
            (-128, -128, -128, -128),
            (127, 127, -128, -128),
            256,
        ),
        (
            "boundary_operand_values",
            (-128, -127, -1, 0),
            (1, 126, 127, -128),
            -16257,
        ),
        ("four_lane_mixed", (-128, 127, -1, 64), (127, 127, -128, 127), 8129),
    ]
    for x_rep, x_sign in ((-3, "negative"), (0, "zero"), (4, "positive")):
        for w_rep, w_sign in ((-3, "negative"), (0, "zero"), (4, "positive")):
            cases.append(
                (
                    f"sign_{x_sign}_{w_sign}",
                    (x_rep, x_rep, x_rep, x_rep),
                    (w_rep, w_rep, w_rep, w_rep),
                    4 * x_rep * w_rep,
                )
            )
    return cases


ARITHMETIC_CASES = _arithmetic_cases()


async def _directed_arithmetic_body(harness: CocotbHarness) -> None:
    await harness.reset(2)
    pair_sum_evidence = []
    for label, activations, weights, expected in ARITHMETIC_CASES:
        word = pack_input(activations, weights)
        if dot_product(activations, weights) != expected:
            raise TestbenchInfrastructureError(
                "directed arithmetic table disagrees with the golden model",
                case=label,
                table_expected=expected,
                golden=dot_product(activations, weights),
            )
        before = len(harness.scoreboard.completed_records)
        await send_and_drain(harness, word)
        if len(harness.scoreboard.completed_records) != before + 1:
            raise InvariantViolationError(
                "directed vector did not complete exactly once",
                case=label,
            )
        completed = harness.scoreboard.completed_records[-1]
        if completed.actual != expected:
            raise ArithmeticMismatchError(
                f"directed vector {label} returned wrong result",
                case=label,
                expected=expected,
                actual=completed.actual,
                input_word=word,
            )
        if label in ("pair_sum_boundaries", "pair_sum_boundaries_swapped"):
            products = tuple(
                activations[index] * weights[index] for index in range(4)
            )
            pair_sum_evidence.append(
                {
                    "label": label,
                    "pair01_sum": products[0] + products[1],
                    "pair23_sum": products[2] + products[3],
                    "expected": expected,
                    "actual": completed.actual,
                }
            )
    harness.test_metrics["directed_arithmetic_cases"] = len(ARITHMETIC_CASES)
    harness.test_metrics["directed_result_values"] = [
        record.actual for record in harness.scoreboard.completed_records
    ]
    harness.test_metrics["pair_sum_evidence"] = pair_sum_evidence


async def _directed_streaming_body(harness: CocotbHarness) -> None:
    depth = harness.fifo_depth
    capacity = depth + 2
    await harness.reset(2)

    # Continuous traffic, no output backpressure.
    continuous_count = max(12, 2 * depth + 8)
    continuous_outcomes = []
    for index in range(continuous_count):
        harness.driver.offer(unique_word(index))
        outcome = await harness.step(out_ready=True)
        continuous_outcomes.append(outcome)
        _require(
            outcome.accepted is not None,
            "continuous input was not accepted on every cycle",
            cycle=outcome.cycle,
            index=index,
        )
    continuous_outcomes.extend(await harness.drain(limit=64))
    accepted_edges = [
        outcome.accepted.accepted_cycle
        for outcome in continuous_outcomes
        if outcome.accepted is not None
    ]
    output_edges = [
        outcome.completed.completed_cycle
        for outcome in continuous_outcomes
        if outcome.completed is not None
    ]
    completed_continuous = [
        outcome.completed
        for outcome in continuous_outcomes
        if outcome.completed is not None
    ]
    _require(
        len(completed_continuous) == continuous_count,
        "continuous phase lost or duplicated transactions",
    )
    _require(
        all(
            right == left + 1
            for left, right in zip(accepted_edges, accepted_edges[1:])
        ),
        "continuous input acceptance was not II=1",
    )
    _require(
        all(
            right == left + 1
            for left, right in zip(output_edges, output_edges[1:])
        ),
        "continuous output acceptance was not II=1",
    )
    _require(
        all(item.latency_cycles == 3 for item in completed_continuous),
        "continuous stream handshake latency was not 3 cycles",
    )

    # Deliberate input bubbles between accepted inputs.
    bubble_gaps = (2, 1, 3, 2, 4, 1)
    for index, gap in enumerate(bubble_gaps):
        harness.driver.offer(unique_word(100 + index))
        accepted = await harness.step(out_ready=True)
        _require(accepted.accepted is not None, "input before bubble was not accepted")
        for _ in range(gap):
            bubble = await harness.step(out_ready=True)
            _require(
                bubble.accepted is None,
                "bubble cycle accepted an input",
                cycle=bubble.cycle,
            )
    await harness.drain(limit=64)

    # Explicitly isolate a one-cycle output stall and recovery.
    prime_last = None
    for index in range(4):
        harness.driver.offer(unique_word(150 + index))
        prime_last = await harness.step(out_ready=True)
        _require(
            prime_last.accepted is not None,
            "single-cycle backpressure prime input was not accepted",
        )
    _require(
        prime_last is not None
        and prime_last.post.out_valid == 1
        and not prime_last.pre.output_stalled,
        "single-cycle backpressure prime did not leave a newly valid output",
    )
    single_stall = await harness.step(out_ready=False)
    _require(
        single_stall.pre.output_stalled and single_stall.accepted is None,
        "one-cycle backpressure edge did not hold a valid output",
        cycle=single_stall.cycle,
    )
    single_release = await harness.step(out_ready=True)
    _require(
        not single_release.pre.output_stalled
        and single_release.completed is not None
        and single_release.accepted is None,
        "one-cycle backpressure did not recover on the immediately following edge",
        cycle=single_release.cycle,
    )
    await harness.drain(limit=64)

    # Periodic output backpressure while the source keeps presenting traffic.
    words = [unique_word(200 + index) for index in range(14)]
    ready_pattern = (True, False, True, True, False, True, False, True)
    alternating_outcomes = []
    pattern_index = 0
    while words or harness.driver.pending is not None:
        if harness.driver.pending is None and words:
            harness.driver.offer(words.pop(0))
        outcome = await harness.step(
            out_ready=ready_pattern[pattern_index % len(ready_pattern)]
        )
        alternating_outcomes.append(outcome)
        pattern_index += 1
        if pattern_index > 300:
            raise VerificationTimeoutError(
                "periodic backpressure phase exceeded its cycle bound",
                cycle=harness.cycle,
            )
    alternating_outcomes.extend(await harness.drain(limit=64))
    _require(
        any(outcome.pre.output_stalled for outcome in alternating_outcomes),
        "periodic ready pattern did not create any observed output stall",
    )

    # Fill FIFO + both compute stages with out_ready low; hold, then release.
    fill_count = 0
    last_fill_outcome = None
    while harness.scoreboard.outstanding < capacity:
        if harness.driver.pending is None:
            harness.driver.offer(unique_word(300 + fill_count))
            fill_count += 1
        outcome = await harness.step(out_ready=False)
        last_fill_outcome = outcome
        _require(
            outcome.accepted is not None,
            "capacity fill did not accept the next input",
            outstanding=harness.scoreboard.outstanding,
            cycle=outcome.cycle,
        )
        _require(
            outcome.completed is None,
            "output completed while out_ready was low during fill",
            cycle=outcome.cycle,
        )
    _require(harness.driver.pending is None, "fill ended with a pending offer")
    _require(
        harness.scoreboard.max_outstanding == capacity,
        "maximum observed outstanding did not reach FIFO_DEPTH + 2",
        maximum=harness.scoreboard.max_outstanding,
        capacity=capacity,
    )
    _require(
        last_fill_outcome is not None and last_fill_outcome.post.out_valid == 1,
        "full pipeline did not present out_valid while downstream was not ready",
    )
    harness.driver.offer(unique_word(400))
    stall_outcomes = []
    for _ in range(10):
        stalled = await harness.step(out_ready=False)
        stall_outcomes.append(stalled)
        _require(
            stalled.accepted is None,
            "full pipeline accepted an input with no FIFO pop",
            cycle=stalled.cycle,
        )
        _require(
            stalled.pre.output_stalled,
            "expected stalled output during extended backpressure",
            cycle=stalled.cycle,
        )
    _require(
        harness.driver.pending is not None,
        "source did not keep the held offer pending during stall",
    )
    release = await harness.step(out_ready=True)
    _require(
        release.accepted is not None and release.completed is not None,
        "release edge did not accept both held input and stalled output",
        cycle=release.cycle,
    )
    _require(
        harness.driver.pending is None,
        "held input was not consumed on release",
    )
    after_release = [release]
    after_release.extend(await harness.drain(limit=64))
    recovery_edges = [
        outcome.completed.completed_cycle
        for outcome in after_release
        if outcome.completed is not None
    ]
    _require(
        len(recovery_edges) == capacity + 1,
        "fill/release/drain did not deliver every accepted transaction",
        delivered=len(recovery_edges),
        expected=capacity + 1,
    )
    _require(
        recovery_edges[0] == release.cycle,
        "stalled head was not accepted on the release edge",
    )
    _require(
        all(
            right == left + 1
            for left, right in zip(recovery_edges, recovery_edges[1:])
        ),
        "output throughput did not recover to one result per cycle after release",
    )

    harness.test_metrics["streaming"] = {
        "continuous_transactions": continuous_count,
        "bubble_gaps": list(bubble_gaps),
        "single_cycle_backpressure_observed": True,
        "periodic_ready_pattern": [int(value) for value in ready_pattern],
        "capacity_fifo_depth_plus_two": capacity,
        "extended_stall_cycles": len(stall_outcomes),
        "post_stall_recovery_edges": recovery_edges,
    }


async def _expect_quiet_after_reset(harness: CocotbHarness, label: str) -> None:
    outcome = await harness.step(out_ready=True)
    _require(
        outcome.completed is None,
        f"stale output appeared after reset case {label}",
        cycle=outcome.cycle,
    )
    _require(
        harness.scoreboard.outstanding == 0,
        f"outstanding transactions survived reset case {label}",
    )


async def _directed_reset_body(harness: CocotbHarness) -> None:
    depth = harness.fifo_depth
    capacity = depth + 2
    cases: list[str] = []
    await harness.reset(2)
    cases.append("idle")

    # Reset with only stage 1 valid.
    harness.driver.offer(unique_word(10))
    outcome = await harness.step(out_ready=True)
    _require(outcome.accepted is not None, "stage-1 reset setup was not accepted")
    await harness.reset(1)
    cases.append("stage1_valid")
    await _expect_quiet_after_reset(harness, "stage1_valid")
    await send_and_drain(harness, unique_word(11))

    # Reset with only stage 2 valid.
    harness.driver.offer(unique_word(20))
    await harness.step(out_ready=True)
    outcome = await harness.step(out_ready=False)
    _require(
        outcome.post_internal.stage1_valid == 0
        and outcome.post_internal.stage2_valid == 1
        and outcome.post_internal.fifo_count == 0,
        "stage-2 reset setup did not isolate a valid stage 2",
        post_internal=outcome.post_internal.to_dict(),
    )
    await harness.reset(1)
    cases.append("stage2_valid")
    await _expect_quiet_after_reset(harness, "stage2_valid")
    await send_and_drain(harness, unique_word(21))

    # Reset with FIFO occupancy only.
    harness.driver.offer(unique_word(30))
    await harness.step(out_ready=True)
    await harness.step(out_ready=False)
    outcome = await harness.step(out_ready=False)
    _require(
        outcome.post_internal.fifo_count == 1
        and outcome.post_internal.stage1_valid == 0
        and outcome.post_internal.stage2_valid == 0,
        "FIFO-occupied reset setup did not isolate the FIFO",
        post_internal=outcome.post_internal.to_dict(),
    )
    await harness.reset(1)
    cases.append("fifo_occupied")
    await _expect_quiet_after_reset(harness, "fifo_occupied")
    await send_and_drain(harness, unique_word(31))

    # Reset while a valid output is stalled.
    harness.driver.offer(unique_word(40))
    await harness.step(out_ready=True)
    await harness.step(out_ready=False)
    outcome = await harness.step(out_ready=False)
    _require(outcome.post.out_valid == 1, "stalled-reset setup did not produce out_valid")
    stall = await harness.step(out_ready=False)
    _require(
        stall.pre.output_stalled,
        "stalled-reset setup did not observe a stalled output",
        cycle=stall.cycle,
    )
    await harness.reset(1)
    cases.append("output_stall")
    await _expect_quiet_after_reset(harness, "output_stall")
    await send_and_drain(harness, unique_word(41))

    # Reset with FIFO + both compute stages at full capacity.
    fill_index = 600
    while harness.scoreboard.outstanding < capacity:
        if harness.driver.pending is None:
            harness.driver.offer(unique_word(fill_index))
            fill_index += 1
        outcome = await harness.step(out_ready=False)
        _require(
            outcome.accepted is not None,
            "full-capacity reset fill did not accept the offered input",
            outstanding=harness.scoreboard.outstanding,
        )
    harness.driver.offer(unique_word(700))
    blocked = await harness.step(out_ready=False)
    _require(
        blocked.accepted is None and blocked.outstanding_before == capacity,
        "full-capacity setup did not block the extra offer at capacity",
        outstanding_before=blocked.outstanding_before,
    )
    _require(
        blocked.pre_internal.fifo_count == depth
        and blocked.pre_internal.stage1_valid == 1
        and blocked.pre_internal.stage2_valid == 1,
        "full-capacity setup did not have full FIFO and both stages valid",
        pre_internal=blocked.pre_internal.to_dict(),
    )
    reset_outcomes = await harness.reset(1)
    cases.append("full_capacity")
    _require(
        reset_outcomes[0].outstanding_before == capacity
        and len(reset_outcomes[0].flushed) == capacity,
        "full-capacity reset did not flush FIFO_DEPTH + 2 transactions",
        outcome_outstanding_before=reset_outcomes[0].outstanding_before,
        flushed=len(reset_outcomes[0].flushed),
    )
    _require(harness.driver.pending is None, "reset did not abort the held offer")
    await _expect_quiet_after_reset(harness, "full_capacity")
    await send_and_drain(harness, unique_word(42))

    # Repeated reset episodes are already present; explicitly verify recovery
    # happened after more than one episode.
    _require(
        len(harness.reset_history) >= 7,
        "repeated reset scenarios did not record the expected reset edges",
        reset_edges=len(harness.reset_history),
    )
    _require(
        harness.scoreboard.accounting.completed >= 5,
        "no post-reset recovery transactions completed",
        completed=harness.scoreboard.accounting.completed,
    )
    harness.test_metrics["reset_cases"] = cases
    harness.test_metrics["reset_episodes"] = len(
        {entry["cycle"] for entry in harness.reset_history}
    )


def _persistent_state(sample: InternalSample) -> tuple[Any, ...]:
    return (
        sample.stage1_valid,
        sample.stage2_valid,
        sample.fifo_count,
        sample.fifo_read_ptr,
        sample.fifo_write_ptr,
        sample.product0_q,
        sample.product1_q,
        sample.product2_q,
        sample.product3_q,
        sample.sum_q,
    )


async def _short_reset_pulse_body(harness: CocotbHarness) -> None:
    dut = harness.dut
    await harness.reset(2)
    harness.driver.offer(unique_word(800))
    accepted = await harness.step(out_ready=True)
    _require(accepted.accepted is not None, "short-pulse setup input was not accepted")
    await harness.step(out_ready=False)
    await harness.step(out_ready=False)
    stall = await harness.step(out_ready=False)
    _require(stall.pre.output_stalled, "short-pulse setup did not stall a valid output")
    pre_pulse_external: ExternalSample = sample_external(dut)
    pre_pulse_internal: InternalSample = sample_internal(dut)
    reset_edges_before = len(harness.reset_history)
    flushed_before = harness.scoreboard.accounting.flushed

    # Assert and release rst_n entirely between two rising edges. This is a
    # combinational handshake mask only; no synchronous flush edge occurs.
    await Timer(1, unit="ns")
    dut.rst_n.value = 0
    await ReadOnly()
    masked_external = sample_external(dut)
    masked_internal = sample_internal(dut)
    _require(
        masked_external.in_ready == 0 and masked_external.out_valid == 0,
        "sub-cycle reset pulse did not mask handshake outputs",
        sample=masked_external.to_dict(),
    )
    _require(
        _persistent_state(masked_internal) == _persistent_state(pre_pulse_internal),
        "sub-cycle reset pulse changed state without a rising edge",
    )
    await Timer(1, unit="ns")
    dut.rst_n.value = 1
    await ReadOnly()
    restored_external = sample_external(dut)
    restored_internal = sample_internal(dut)
    _require(
        restored_external == pre_pulse_external,
        "state/visibility was not restored after the short reset pulse",
        before=pre_pulse_external.to_dict(),
        after=restored_external.to_dict(),
    )
    _require(
        _persistent_state(restored_internal) == _persistent_state(pre_pulse_internal),
        "short reset pulse flushed synchronous state",
    )
    harness.coverage.record_event("reset.short_pulse_mask_only")

    completion = await harness.step(out_ready=True)
    _require(
        completion.completed is not None,
        "pre-pulse transaction did not complete after a non-flushing reset pulse",
        cycle=completion.cycle,
    )
    await harness.drain(limit=8)
    _require(
        len(harness.reset_history) == reset_edges_before,
        "short reset pulse was incorrectly recorded as a synchronous reset edge",
    )
    _require(
        harness.scoreboard.accounting.flushed == flushed_before,
        "short reset pulse incorrectly flushed scoreboard transactions",
    )
    harness.test_metrics["short_reset_pulse"] = {
        "masked_handshake_while_low": True,
        "no_synchronous_flush_edge": True,
        "transaction_completed_after_release": True,
    }


async def _performance_body(harness: CocotbHarness) -> None:
    depth = harness.fifo_depth
    capacity = depth + 2
    await harness.reset(2)

    # One transaction from empty: first-valid presentation and handshake latency.
    harness.driver.offer(pack_input((1, 2, 3, 4), (5, 6, 7, 8)))
    single_outcomes = []
    for _ in range(20):
        outcome = await harness.step(out_ready=True)
        single_outcomes.append(outcome)
        if outcome.completed is not None:
            break
    completed_values = [
        outcome.completed for outcome in single_outcomes if outcome.completed is not None
    ]
    _require(len(completed_values) == 1, "single latency probe did not complete once")
    single_completed = completed_values[0]
    accepted_values = [
        outcome.accepted for outcome in single_outcomes if outcome.accepted is not None
    ]
    _require(len(accepted_values) == 1, "single latency probe accepted more than once")
    single_accepted = accepted_values[0]
    first_valid_cycle = next(
        outcome.cycle for outcome in single_outcomes if outcome.post.out_valid == 1
    )
    _require(
        first_valid_cycle - single_accepted.accepted_cycle == 2,
        "out_valid did not first appear two cycles after input acceptance",
        accepted=single_accepted.accepted_cycle,
        first_valid=first_valid_cycle,
    )
    _require(
        single_completed.completed_cycle - single_accepted.accepted_cycle == 3,
        "single-transaction handshake latency was not three cycles",
        accepted=single_accepted.accepted_cycle,
        completed=single_completed.completed_cycle,
    )
    await harness.drain(limit=8)

    # Continuous traffic: input II, output II, and latency per transaction.
    await harness.reset(2)
    continuous_count = max(12, 2 * depth + 4)
    continuous_outcomes = []
    for index in range(continuous_count):
        harness.driver.offer(unique_word(index))
        outcome = await harness.step(out_ready=True)
        continuous_outcomes.append(outcome)
        _require(outcome.accepted is not None, "continuous performance input was not accepted")
    continuous_outcomes.extend(await harness.drain(limit=64))
    accepted_cycles = [
        outcome.accepted.accepted_cycle
        for outcome in continuous_outcomes
        if outcome.accepted is not None
    ]
    completed_continuous = [
        outcome.completed
        for outcome in continuous_outcomes
        if outcome.completed is not None
    ]
    output_cycles = [item.completed_cycle for item in completed_continuous]
    _require(len(completed_continuous) == continuous_count, "continuous latency probe lost outputs")
    _require(
        accepted_cycles
        == list(range(accepted_cycles[0], accepted_cycles[0] + continuous_count)),
        "continuous input II was not one cycle",
    )
    _require(
        all(item.latency_cycles == 3 for item in completed_continuous),
        "continuous no-backpressure latency was not three cycles for every transaction",
    )
    _require(
        all(right == left + 1 for left, right in zip(output_cycles, output_cycles[1:])),
        "continuous output acceptance was not II=1",
    )

    # Fill to the bound; hold stall; release and check immediate recovery.
    fill_index = 100
    while harness.scoreboard.outstanding < capacity:
        if harness.driver.pending is None:
            harness.driver.offer(unique_word(fill_index))
            fill_index += 1
        outcome = await harness.step(out_ready=False)
        _require(outcome.accepted is not None, "performance fill failed to accept an input")
    _require(
        harness.scoreboard.max_outstanding == capacity,
        "maximum outstanding did not equal FIFO_DEPTH + 2",
        maximum=harness.scoreboard.max_outstanding,
        capacity=capacity,
    )
    harness.driver.offer(unique_word(fill_index))
    stall_cycles = 0
    for _ in range(10):
        outcome = await harness.step(out_ready=False)
        _require(outcome.accepted is None, "full pipeline accepted without a pop")
        _require(outcome.pre.output_stalled, "expected output stall did not persist")
        stall_cycles += 1
    release = await harness.step(out_ready=True)
    _require(
        release.accepted is not None and release.completed is not None,
        "backpressure release did not accept held input and output together",
    )
    _require(harness.driver.pending is None, "held input still pending after release")
    after_release = [release]
    after_release.extend(await harness.drain(limit=64))
    recovery_edges = [
        outcome.completed.completed_cycle
        for outcome in after_release
        if outcome.completed is not None
    ]
    _require(
        recovery_edges[0] == release.cycle,
        "stalled output was not accepted on the first ready edge",
    )
    _require(
        all(right == left + 1 for left, right in zip(recovery_edges, recovery_edges[1:])),
        "throughput did not resume at one result per cycle after backpressure",
    )
    _require(
        len(recovery_edges) == capacity + 1,
        "backpressure recovery did not complete every accepted transaction",
    )

    harness.test_metrics["performance"] = {
        "single_input_acceptance_cycle": single_accepted.accepted_cycle,
        "first_out_valid_cycle": first_valid_cycle,
        "single_output_acceptance_cycle": single_completed.completed_cycle,
        "first_out_valid_latency_cycles": first_valid_cycle - single_accepted.accepted_cycle,
        "handshake_latency_cycles": single_completed.completed_cycle - single_accepted.accepted_cycle,
        "continuous_transactions": continuous_count,
        "continuous_input_ii_cycles": 1,
        "continuous_output_ii_cycles": 1,
        "continuous_latency_cycles_all": 3,
        "max_outstanding": harness.scoreboard.max_outstanding,
        "stall_duration_cycles": stall_cycles,
        "post_stall_recovery_first_edge": release.cycle,
        "post_stall_recovery_output_edges": recovery_edges,
        "post_stall_recovery_ii_cycles": 1,
    }


@cocotb.test()
async def test_directed_arithmetic(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="directed-arithmetic", body=_directed_arithmetic_body
    )


@cocotb.test()
async def test_directed_streaming(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="directed-streaming", body=_directed_streaming_body
    )


@cocotb.test()
async def test_directed_reset(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="directed-reset", body=_directed_reset_body
    )


@cocotb.test()
async def test_short_reset_pulse(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="short-reset-pulse", body=_short_reset_pulse_body
    )


@cocotb.test()
async def test_performance_contract(dut) -> None:
    await execute_cocotb_test(
        dut, scenario="performance", body=_performance_body
    )
