"""Cocotb cycle harness that separates driving, sampling, checking, and scoring."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Awaitable, Callable

from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from .clock_reset import (
    initialize_idle_signals,
    start_clock,
    wait_for_initial_reset_edge,
)
from .coverage import CoverageCollector
from .errors import (
    InvariantViolationError,
    TestbenchInfrastructureError,
    VerificationTimeoutError,
)
from .input_driver import InputDriver
from .invariants import WhiteBoxInvariants
from .metadata import BASELINE_COMMIT, BASELINE_TAG
from .monitors import InputMonitor, OutputMonitor
from .output_ready import OutputReadyController
from .protocol import ProtocolChecker
from .reporting import (
    error_category,
    error_details,
    failure_record,
    runtime_versions,
    write_json,
)
from .sampling import (
    CycleOutcome,
    ExternalSample,
    InternalSample,
    sample_external,
    sample_internal,
)
from .scoreboard import Scoreboard


class CocotbHarness:
    """Cycle-level environment used by all Phase 2 cocotb tests.

    Inputs are driven at the falling edge. The pre-edge snapshot is taken
    after ``ReadOnly`` at the following high half-cycle; the rising edge then
    causes RTL nonblocking updates; a second ``ReadOnly`` produces the
    post-edge snapshot. Handshakes are scored from pre-edge values.

    ``mode="whitebox"`` additionally samples internal RTL state and runs the
    white-box invariants and coverage. ``mode="blackbox"`` never samples or
    requires internal signals; it keeps the independent pin-level scoreboard,
    protocol checks, driver/monitor accounting, and black-box coverage only.
    """

    def __init__(
        self,
        dut: Any,
        fifo_depth: int,
        *,
        scenario: str,
        seed: int | None = None,
        accepted_target: int | None = None,
        mode: str = "whitebox",
    ) -> None:
        if mode not in ("whitebox", "blackbox"):
            raise ValueError(f"unsupported harness mode: {mode!r}")
        self.dut = dut
        self.fifo_depth = fifo_depth
        self.scenario = scenario
        self.seed = seed
        self.accepted_target = accepted_target
        self.mode = mode
        self.whitebox_enabled = mode == "whitebox"

        self.driver = InputDriver(dut)
        self.ready_controller = OutputReadyController(dut)
        self.input_monitor = InputMonitor()
        self.output_monitor = OutputMonitor()
        self.protocol_checker = ProtocolChecker()
        self.scoreboard = Scoreboard(fifo_depth)
        self.invariants = (
            WhiteBoxInvariants(fifo_depth) if self.whitebox_enabled else None
        )
        self.coverage = CoverageCollector(
            fifo_depth, collect_whitebox=self.whitebox_enabled
        )

        self.cycle = 0
        self.reset_history: list[dict[str, Any]] = []
        self.test_metrics: dict[str, Any] = {}
        self.clock_task: Any = None
        self._started = False

        self._previous_pre: ExternalSample | None = None
        self._previous_post: ExternalSample | None = None
        self._previous_pre_internal: InternalSample | None = None
        self._previous_post_internal: InternalSample | None = None

    async def start(self) -> None:
        """Initialize signals, start the clock, and consume one reset edge."""
        if self._started:
            raise TestbenchInfrastructureError("harness.start called more than once")
        initialize_idle_signals(self.dut)
        self.clock_task = start_clock(self.dut)
        await wait_for_initial_reset_edge(self.dut)
        self._started = True
        # State is now known (synchronous reset committed on the first edge).
        if self.whitebox_enabled:
            initial_internal = sample_internal(self.dut)
            if (
                initial_internal.stage1_valid != 0
                or initial_internal.stage2_valid != 0
                or initial_internal.fifo_count != 0
            ):
                raise InvariantViolationError(
                    "initial reset edge did not clear pipeline/FIFO state",
                    cycle=0,
                    post_internal=initial_internal.to_dict(),
                )
        else:
            initial_external = sample_external(self.dut)
            if initial_external.out_valid != 0:
                raise InvariantViolationError(
                    "initial reset did not leave the external output idle",
                    cycle=0,
                    post=initial_external.to_dict(),
                )

    async def step(
        self, *, out_ready: bool, rst_n: bool = True
    ) -> CycleOutcome:
        """Run one falling-edge drive / rising-edge transfer / post-edge sample."""
        if not self._started:
            raise TestbenchInfrastructureError("harness.step called before start")

        await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = int(bool(rst_n))
        self.driver.drive(bool(rst_n))
        self.ready_controller.drive(bool(out_ready))

        await ReadOnly()
        pre = sample_external(self.dut)
        pre_internal = sample_internal(self.dut) if self.whitebox_enabled else None

        await RisingEdge(self.dut.clk)
        await ReadOnly()
        post = sample_external(self.dut)
        post_internal = sample_internal(self.dut) if self.whitebox_enabled else None

        self.cycle += 1
        cycle = self.cycle
        previous_pre = self._previous_pre
        previous_post = self._previous_post
        previous_post_internal = self._previous_post_internal
        outstanding_before = self.scoreboard.outstanding

        self.protocol_checker.observe(pre, cycle)
        driver_accepted = self.driver.observe_edge(pre)

        reset_edge = pre.rst_n == 0
        flushed: tuple[Any, ...] = ()
        accepted = None
        completed = None

        if reset_edge:
            flushed = self.scoreboard.flush(cycle)
            self.reset_history.append(
                {
                    "cycle": cycle,
                    "outstanding_before": outstanding_before,
                    "flushed": len(flushed),
                    "pre_internal": (
                        pre_internal.to_dict() if pre_internal is not None else None
                    ),
                    "previous_active_pre": (
                        previous_pre.to_dict() if previous_pre is not None else None
                    ),
                }
            )
        else:
            output_transfer = self.output_monitor.observe(pre, cycle)
            if output_transfer is not None:
                completed = self.scoreboard.complete_output(
                    output_transfer.raw_data, cycle
                )
                self.coverage.record_completed(completed)

            input_transfer = self.input_monitor.observe(pre, cycle)
            if input_transfer is not None:
                accepted = self.scoreboard.accept_input(input_transfer.raw_data, cycle)
                self.coverage.record_input(accepted)

            if driver_accepted != (input_transfer is not None):
                raise TestbenchInfrastructureError(
                    "driver and input monitor disagree about input acceptance",
                    driver_accepted=driver_accepted,
                    monitor_accepted=input_transfer is not None,
                    cycle=cycle,
                )

        outcome = CycleOutcome(
            cycle=cycle,
            pre=pre,
            post=post,
            pre_internal=pre_internal,
            post_internal=post_internal,
            previous_pre=previous_pre,
            previous_post=previous_post,
            previous_post_internal=previous_post_internal,
            reset_edge=reset_edge,
            outstanding_before=outstanding_before,
            outstanding_after=self.scoreboard.outstanding,
            flushed=flushed,
            accepted=accepted,
            completed=completed,
        )

        if self.invariants is not None:
            self.invariants.check(outcome, self.scoreboard)
        self.coverage.observe_cycle(outcome, self.scoreboard)

        self._previous_pre = pre
        self._previous_post = post
        self._previous_pre_internal = pre_internal
        self._previous_post_internal = post_internal
        return outcome

    async def reset(self, cycles: int = 2, *, out_ready: bool = False) -> list[CycleOutcome]:
        """Hold synchronous reset low for ``cycles`` rising edges.

        The reset is released only on the next call to ``step`` with its
        default ``rst_n=True``. A reset must span a rising edge to flush state.
        """
        if cycles < 1:
            raise ValueError("reset cycles must be at least one")
        return [
            await self.step(out_ready=out_ready, rst_n=False) for _ in range(cycles)
        ]

    async def drain(
        self, *, limit: int = 400
    ) -> list[CycleOutcome]:
        """Stop offering inputs, hold out_ready high, and require full drain."""
        if self.driver.pending is not None:
            raise TestbenchInfrastructureError(
                "drain() requires no pending driver offer"
            )
        outcomes: list[CycleOutcome] = []
        for _ in range(limit):
            if self.scoreboard.outstanding == 0:
                # One quiescent ready cycle catches delayed/duplicate outputs.
                outcomes.append(await self.step(out_ready=True))
                return outcomes
            outcomes.append(await self.step(out_ready=True))
        raise VerificationTimeoutError(
            "timed out waiting for all outstanding transactions to complete",
            cycle=self.cycle,
            outstanding=self.scoreboard.outstanding,
            limit=limit,
            accounting=self.scoreboard.accounting.snapshot(),
        )

    def finalize(self) -> None:
        """Verify complete drain, driver accounting, and quiescent internal state."""
        self.driver.check_accounting()
        self.scoreboard.finalize_drained()
        if self.driver.accepted != self.scoreboard.accounting.accepted:
            raise TestbenchInfrastructureError(
                "driver accepted count != scoreboard accepted count",
                driver=self.driver.snapshot(),
                scoreboard=self.scoreboard.snapshot(),
            )
        if self.whitebox_enabled:
            last = self._previous_post_internal
            if last is None:
                raise TestbenchInfrastructureError("test ended before any sampled cycle")
            if last.stage1_valid or last.stage2_valid or last.fifo_count:
                raise InvariantViolationError(
                    "final internal pipeline/FIFO state is not quiescent",
                    cycle=self.cycle,
                    post_internal=last.to_dict(),
                )
        else:
            last_external = self._previous_post
            if last_external is None:
                raise TestbenchInfrastructureError("test ended before any sampled cycle")
            if last_external.out_valid != 0:
                raise InvariantViolationError(
                    "final external out_valid is not quiescent in black-box mode",
                    cycle=self.cycle,
                    post=last_external.to_dict(),
                )

    def state_snapshot(self) -> dict[str, Any]:
        return {
            "cycle": self.cycle,
            "accounting": self.scoreboard.snapshot(),
            "driver": self.driver.snapshot(),
            "monitors": {
                "input_handshakes": self.input_monitor.count,
                "output_handshakes": self.output_monitor.count,
                "protocol_checks": self.protocol_checker.checks,
                "whitebox_checks": (
                    self.invariants.checks if self.invariants is not None else 0
                ),
            },
            "harness_mode": self.mode,
            "last_pre": self._previous_pre.to_dict() if self._previous_pre else None,
            "last_post": self._previous_post.to_dict() if self._previous_post else None,
            "last_pre_internal": (
                self._previous_pre_internal.to_dict()
                if self._previous_pre_internal
                else None
            ),
            "last_post_internal": (
                self._previous_post_internal.to_dict()
                if self._previous_post_internal
                else None
            ),
            "reset_history": self.reset_history,
            "accepted_transaction_history": self.scoreboard.history(),
            "test_metrics": self.test_metrics,
        }

    def result_payload(self, status: str) -> dict[str, Any]:
        return {
            "schema": 1,
            "harness_mode": self.mode,
            "scenario": self.scenario,
            "test_module": os.environ.get("PHASE2_TEST_MODULE"),
            "testcase": os.environ.get("PHASE2_TESTCASE"),
            "status": status,
            "fifo_depth": self.fifo_depth,
            "seed": self.seed,
            "accepted_target": self.accepted_target,
            "cycles": self.cycle,
            "driver": self.driver.snapshot(),
            "accounting": self.scoreboard.accounting.snapshot(),
            "scoreboard": self.scoreboard.snapshot(),
            "monitors": {
                "input_handshakes": self.input_monitor.count,
                "output_handshakes": self.output_monitor.count,
                "protocol_checks": self.protocol_checker.checks,
                "whitebox_checks": (
                    self.invariants.checks if self.invariants is not None else 0
                ),
            },
            "reset_events": self.reset_history,
            "test_metrics": self.test_metrics,
            "coverage": self.coverage.snapshot(),
            "runtime": runtime_versions(),
            "baseline_commit": BASELINE_COMMIT,
            "baseline_tag": BASELINE_TAG,
        }


async def execute_cocotb_test(
    dut: Any,
    *,
    scenario: str,
    body: Callable[[CocotbHarness], Awaitable[None]],
) -> CocotbHarness:
    """Create, run, record, and re-raise errors from one cocotb test body."""
    depth = int(os.environ.get("PHASE2_DEPTH", "4"))
    seed_text = os.environ.get("PHASE2_SEED")
    seed = int(seed_text) if seed_text is not None else None
    accepted_text = os.environ.get("PHASE2_ACCEPTED_TARGET")
    accepted_target = int(accepted_text) if accepted_text is not None else None
    mode = os.environ.get("PHASE2_HARNESS_MODE", "whitebox").strip().lower()
    result_path = os.environ.get("PHASE2_RESULT_FILE")
    failure_path = os.environ.get("PHASE2_FAILURE_FILE")

    if mode not in ("whitebox", "blackbox"):
        raise ValueError(f"unsupported PHASE2_HARNESS_MODE: {mode!r}")
    harness = CocotbHarness(
        dut,
        depth,
        scenario=scenario,
        seed=seed,
        accepted_target=accepted_target,
        mode=mode,
    )

    try:
        await harness.start()
        await body(harness)
        harness.finalize()
    except Exception as error:
        if result_path:
            payload = harness.result_payload("FAIL")
            payload["error_category"] = error_category(error)
            payload["error"] = error_details(error)
            write_json(result_path, payload)
        if failure_path:
            write_json(
                failure_path,
                failure_record(
                    scenario=scenario,
                    fifo_depth=depth,
                    seed=seed,
                    accepted_target=accepted_target,
                    error=error,
                    harness_state=harness.state_snapshot(),
                ),
            )
        raise
    else:
        if result_path:
            write_json(result_path, harness.result_payload("PASS"))
        return harness
