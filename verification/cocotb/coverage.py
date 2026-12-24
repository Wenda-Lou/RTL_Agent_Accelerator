"""Explicit functional coverage bins for Phase 2.

The bins below are fixed before the final regression. They are functional
coverage, not RTL code coverage. Black-box and white-box bins are kept in
separate groups and are only incremented from observed samples/transactions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import TestbenchInfrastructureError
from .sampling import CycleOutcome


@dataclass(frozen=True)
class CoverageSpec:
    name: str
    group: str
    description: str
    required: bool = True


@dataclass
class CoverageBin:
    name: str
    group: str
    description: str
    required: bool
    hits: int = 0


def _spec(name: str, group: str, description: str) -> CoverageSpec:
    return CoverageSpec(name=name, group=group, description=description)


SPECS: tuple[CoverageSpec, ...] = (
    # Test configuration bins.
    _spec("config.fifo_depth_1", "config", "FIFO depth 1 configuration exercised"),
    _spec("config.fifo_depth_3", "config", "FIFO depth 3 configuration exercised"),
    _spec("config.fifo_depth_4", "config", "FIFO depth 4 configuration exercised"),
    # Arithmetic coverage from accepted inputs and completed results.
    _spec("arithmetic.operand_negative", "arithmetic", "At least one operand is negative"),
    _spec("arithmetic.operand_zero", "arithmetic", "At least one operand is zero"),
    _spec("arithmetic.operand_positive", "arithmetic", "At least one operand is positive"),
    _spec("arithmetic.boundary_-128", "arithmetic", "Operand value -128 observed"),
    _spec("arithmetic.boundary_-127", "arithmetic", "Operand value -127 observed"),
    _spec("arithmetic.boundary_-1", "arithmetic", "Operand value -1 observed"),
    _spec("arithmetic.boundary_0", "arithmetic", "Operand value 0 observed"),
    _spec("arithmetic.boundary_1", "arithmetic", "Operand value 1 observed"),
    _spec("arithmetic.boundary_126", "arithmetic", "Operand value 126 observed"),
    _spec("arithmetic.boundary_127", "arithmetic", "Operand value 127 observed"),
    _spec("arithmetic.sign_negative_negative", "arithmetic", "x negative, w negative pairing"),
    _spec("arithmetic.sign_negative_zero", "arithmetic", "x negative, w zero pairing"),
    _spec("arithmetic.sign_negative_positive", "arithmetic", "x negative, w positive pairing"),
    _spec("arithmetic.sign_zero_negative", "arithmetic", "x zero, w negative pairing"),
    _spec("arithmetic.sign_zero_zero", "arithmetic", "x zero, w zero pairing"),
    _spec("arithmetic.sign_zero_positive", "arithmetic", "x zero, w positive pairing"),
    _spec("arithmetic.sign_positive_negative", "arithmetic", "x positive, w negative pairing"),
    _spec("arithmetic.sign_positive_zero", "arithmetic", "x positive, w zero pairing"),
    _spec("arithmetic.sign_positive_positive", "arithmetic", "x positive, w positive pairing"),
    _spec("arithmetic.lane0_nonzero_pair", "arithmetic", "Lane 0 has nonzero x and w in an accepted input"),
    _spec("arithmetic.lane1_nonzero_pair", "arithmetic", "Lane 1 has nonzero x and w in an accepted input"),
    _spec("arithmetic.lane2_nonzero_pair", "arithmetic", "Lane 2 has nonzero x and w in an accepted input"),
    _spec("arithmetic.lane3_nonzero_pair", "arithmetic", "Lane 3 has nonzero x and w in an accepted input"),
    _spec("arithmetic.result_positive", "arithmetic", "Completed result > 0"),
    _spec("arithmetic.result_negative", "arithmetic", "Completed result < 0"),
    _spec("arithmetic.result_zero", "arithmetic", "Completed result == 0"),
    _spec("arithmetic.result_max_65536", "arithmetic", "Completed result == 65536"),
    _spec("arithmetic.result_min_-65024", "arithmetic", "Completed result == -65024"),
    _spec("arithmetic.result_cancellation_nonzero_products", "arithmetic", "Zero result from nonzero lane products"),
    _spec(
        "arithmetic.pair_sum_max_32768",
        "arithmetic",
        "Either lane pair (0+1 or 2+3) reaches the maximum pair sum 32768",
    ),
    _spec(
        "arithmetic.pair_sum_min_-32512",
        "arithmetic",
        "Either lane pair (0+1 or 2+3) reaches the minimum pair sum -32512",
    ),
    # Black-box protocol coverage (observable pins only).
    _spec(
        "protocol.blackbox.input_accepted",
        "protocol_blackbox",
        "Accepted input transaction: in_valid=1 and in_ready=1 on a non-reset cycle",
    ),
    _spec(
        "protocol.blackbox.source_bubble",
        "protocol_blackbox",
        "Source bubble: a non-reset cycle with sampled in_valid=0",
    ),
    _spec(
        "protocol.blackbox.continuous_input",
        "protocol_blackbox",
        "Consecutive accepted inputs on adjacent non-reset cycles (sampled in_valid and in_ready both 1)",
    ),
    _spec("protocol.blackbox.output_backpressure", "protocol_blackbox", "out_valid=1 and out_ready=0 observed"),
    _spec("protocol.blackbox.short_backpressure", "protocol_blackbox", "A completed output stall run of 1..3 cycles"),
    _spec("protocol.blackbox.long_backpressure", "protocol_blackbox", "At least eight contiguous output stall cycles"),
    _spec("protocol.blackbox.post_stall_recovery", "protocol_blackbox", "Output accepted after a stall episode"),
    _spec("protocol.blackbox.continuous_output", "protocol_blackbox", "Consecutive output handshakes one cycle apart"),
    _spec(
        "protocol.blackbox.input_blocked_by_dut",
        "protocol_blackbox",
        "DUT input backpressure: sampled in_valid=1 and in_ready=0",
    ),
    # White-box protocol coverage (from observed internal RTL signals).
    _spec("protocol.whitebox.fifo_empty", "protocol_whitebox", "FIFO occupancy was zero pre-edge"),
    _spec("protocol.whitebox.fifo_full", "protocol_whitebox", "FIFO occupancy was FIFO_DEPTH pre-edge"),
    _spec("protocol.whitebox.fifo_push", "protocol_whitebox", "Internal FIFO push occurred"),
    _spec("protocol.whitebox.fifo_pop", "protocol_whitebox", "Internal FIFO pop occurred"),
    _spec("protocol.whitebox.simultaneous_push_pop", "protocol_whitebox", "Internal FIFO push and pop on one edge"),
    _spec("protocol.whitebox.full_simultaneous_push_pop", "protocol_whitebox", "Push and pop at full FIFO on one edge"),
    _spec("protocol.whitebox.pointer_wraparound", "protocol_whitebox", "A read/write pointer wrapped from last to zero"),
    _spec("protocol.whitebox.pipeline_stall", "protocol_whitebox", "Global advance was zero while stage 2 was valid"),
    _spec("protocol.whitebox.stage1_valid", "protocol_whitebox", "Stage-1 valid observed"),
    _spec("protocol.whitebox.stage2_valid", "protocol_whitebox", "Stage-2 valid observed"),
    # Cross coverage, seeded by FIFO depth.
    _spec("cross.depth_1.full_simultaneous_push_pop", "cross", "Depth 1 x full simultaneous push/pop"),
    _spec("cross.depth_1.pointer_wraparound", "cross", "Depth 1 x pointer wraparound"),
    _spec("cross.depth_1.reset_while_stalled", "cross", "Depth 1 x reset while output stalled"),
    _spec("cross.depth_1.extended_backpressure", "cross", "Depth 1 x extended backpressure"),
    _spec("cross.depth_3.full_simultaneous_push_pop", "cross", "Depth 3 x full simultaneous push/pop"),
    _spec("cross.depth_3.pointer_wraparound", "cross", "Depth 3 x pointer wraparound"),
    _spec("cross.depth_3.reset_while_stalled", "cross", "Depth 3 x reset while output stalled"),
    _spec("cross.depth_3.extended_backpressure", "cross", "Depth 3 x extended backpressure"),
    _spec("cross.depth_4.full_simultaneous_push_pop", "cross", "Depth 4 x full simultaneous push/pop"),
    _spec("cross.depth_4.pointer_wraparound", "cross", "Depth 4 x pointer wraparound"),
    _spec("cross.depth_4.reset_while_stalled", "cross", "Depth 4 x reset while output stalled"),
    _spec("cross.depth_4.extended_backpressure", "cross", "Depth 4 x extended backpressure"),
    # Reset coverage.
    _spec("reset.idle", "reset", "Reset edge with no outstanding work"),
    _spec("reset.pipeline_activity", "reset", "Reset edge with a valid compute-stage bit"),
    _spec("reset.fifo_occupied", "reset", "Reset edge with FIFO occupancy > 0"),
    _spec("reset.output_stall", "reset", "Reset edge while output was stalled"),
    _spec("reset.full_capacity", "reset", "Reset edge at FIFO_DEPTH + 2 outstanding"),
    _spec("reset.repeated", "reset", "At least two reset episodes in one test"),
    _spec("reset.post_reset_recovery", "reset", "A new transaction completed after reset"),
    _spec("reset.short_pulse_mask_only", "reset", "Sub-cycle reset pulse masked pins without a flush edge"),
)

SPECS_BY_NAME: dict[str, CoverageSpec] = {spec.name: spec for spec in SPECS}
REQUIRED_BIN_NAMES: tuple[str, ...] = tuple(
    spec.name for spec in SPECS if spec.required
)


class CoverageCollector:
    """Collect functional coverage for one simulation run."""

    def __init__(self, fifo_depth: int, *, collect_whitebox: bool = True) -> None:
        depth_bin = f"config.fifo_depth_{fifo_depth}"
        if depth_bin not in SPECS_BY_NAME:
            raise ValueError(f"Phase 2 coverage does not define FIFO depth {fifo_depth}")
        self.fifo_depth = fifo_depth
        self.collect_whitebox = collect_whitebox
        self.bins: dict[str, CoverageBin] = {
            spec.name: CoverageBin(
                name=spec.name,
                group=spec.group,
                description=spec.description,
                required=spec.required,
            )
            for spec in SPECS
        }
        self._hit(depth_bin)

        self._previous_cycle_accepted = False
        self._last_output_cycle: int | None = None
        self._stall_run = 0
        self._stall_recovery_waiting = False
        self._last_active_pre = None
        self._reset_episode_active = False
        self._reset_episodes = 0
        self._reset_recovery_waiting = False
        self._reset_input_seen = False

    def _hit(self, name: str) -> None:
        if name not in self.bins:
            raise KeyError(f"unknown coverage bin: {name}")
        self.bins[name].hits += 1

    def record_event(self, name: str) -> None:
        """Record an explicitly observed event (used for the sub-cycle pulse check)."""
        self._hit(name)

    def record_input(self, transaction: Any) -> None:
        """Update operand and pair-sum coverage from an actually accepted input."""
        activations = transaction.activations
        weights = transaction.weights
        for x_value, w_value in zip(activations, weights):
            for value in (x_value, w_value):
                if value < 0:
                    self._hit("arithmetic.operand_negative")
                elif value == 0:
                    self._hit("arithmetic.operand_zero")
                else:
                    self._hit("arithmetic.operand_positive")
                boundary = f"arithmetic.boundary_{value}"
                if boundary in self.bins:
                    self._hit(boundary)

            x_sign = "negative" if x_value < 0 else ("zero" if x_value == 0 else "positive")
            w_sign = "negative" if w_value < 0 else ("zero" if w_value == 0 else "positive")
            self._hit(f"arithmetic.sign_{x_sign}_{w_sign}")

        for lane in range(4):
            if activations[lane] != 0 and weights[lane] != 0:
                self._hit(f"arithmetic.lane{lane}_nonzero_pair")

        products = [activations[i] * weights[i] for i in range(4)]
        pair_sums = (products[0] + products[1], products[2] + products[3])
        if any(value == 32768 for value in pair_sums):
            self._hit("arithmetic.pair_sum_max_32768")
        if any(value == -32512 for value in pair_sums):
            self._hit("arithmetic.pair_sum_min_-32512")

    def record_completed(self, completed: Any) -> None:
        """Update result coverage from an actual completed output transaction."""
        result = completed.actual
        if result > 0:
            self._hit("arithmetic.result_positive")
        elif result < 0:
            self._hit("arithmetic.result_negative")
        else:
            self._hit("arithmetic.result_zero")
        if result == 65536:
            self._hit("arithmetic.result_max_65536")
        if result == -65024:
            self._hit("arithmetic.result_min_-65024")
        products = [
            completed.transaction.activations[i] * completed.transaction.weights[i]
            for i in range(4)
        ]
        if result == 0 and any(product != 0 for product in products):
            self._hit("arithmetic.result_cancellation_nonzero_products")

    def observe_cycle(self, outcome: CycleOutcome, scoreboard: Any) -> None:
        """Update coverage from observed pre/post samples and scoreboard state."""
        pre = outcome.pre
        pre_i = outcome.pre_internal
        cycle = outcome.cycle
        if self.collect_whitebox and pre_i is None:
            raise TestbenchInfrastructureError(
                "white-box coverage requires an internal sample",
                cycle=cycle,
            )

        if outcome.reset_edge:
            if self.collect_whitebox:
                if outcome.outstanding_before == 0:
                    self._hit("reset.idle")
                if pre_i.stage1_valid or pre_i.stage2_valid:
                    self._hit("reset.pipeline_activity")
                if pre_i.fifo_count > 0:
                    self._hit("reset.fifo_occupied")
                stalled_before = (
                    self._last_active_pre is not None
                    and self._last_active_pre.out_valid == 1
                    and self._last_active_pre.out_ready == 0
                )
                if stalled_before:
                    self._hit("reset.output_stall")
                    self._hit(f"cross.depth_{self.fifo_depth}.reset_while_stalled")
                if outcome.outstanding_before == self.fifo_depth + 2:
                    self._hit("reset.full_capacity")
                if not self._reset_episode_active:
                    self._reset_episode_active = True
                    self._reset_episodes += 1
                    if self._reset_episodes >= 2:
                        self._hit("reset.repeated")
                self._reset_recovery_waiting = True
                self._reset_input_seen = False
            self._last_output_cycle = None
            self._stall_recovery_waiting = False
            self._previous_cycle_accepted = False
            self._stall_run = 0
            self._last_active_pre = None
            return

        self._reset_episode_active = False
        self._last_active_pre = pre

        input_accepted = pre.input_accepted
        if input_accepted:
            self._hit("protocol.blackbox.input_accepted")
            if self._previous_cycle_accepted:
                self._hit("protocol.blackbox.continuous_input")
            self._reset_input_seen = True
        if not pre.in_valid:
            self._hit("protocol.blackbox.source_bubble")
        if pre.in_valid and not pre.in_ready:
            self._hit("protocol.blackbox.input_blocked_by_dut")
        self._previous_cycle_accepted = input_accepted

        if pre.out_valid and not pre.out_ready:
            self._hit("protocol.blackbox.output_backpressure")
            self._stall_run += 1
            self._stall_recovery_waiting = True
            if self._stall_run >= 8:
                self._hit("protocol.blackbox.long_backpressure")
                self._hit(f"cross.depth_{self.fifo_depth}.extended_backpressure")
        else:
            if 1 <= self._stall_run <= 3:
                self._hit("protocol.blackbox.short_backpressure")
            self._stall_run = 0

        if outcome.completed is not None:
            if self._last_output_cycle is not None and cycle == self._last_output_cycle + 1:
                self._hit("protocol.blackbox.continuous_output")
            self._last_output_cycle = cycle
            if self._stall_recovery_waiting:
                self._hit("protocol.blackbox.post_stall_recovery")
                self._stall_recovery_waiting = False
            if self._reset_recovery_waiting and self._reset_input_seen:
                self._hit("reset.post_reset_recovery")
                self._reset_recovery_waiting = False
        elif self._stall_run == 0 and self._last_active_pre is not None:
            # A stall run can end on an edge that is itself an output accept;
            # if it ended on a non-accepting edge, close the short-run bin here.
            pass

        if self.collect_whitebox:
            push = bool(pre_i.fifo_push)
            pop = bool(pre_i.fifo_pop)
            if pre_i.stage1_valid:
                self._hit("protocol.whitebox.stage1_valid")
            if pre_i.stage2_valid:
                self._hit("protocol.whitebox.stage2_valid")
            if pre_i.fifo_count == 0:
                self._hit("protocol.whitebox.fifo_empty")
            if pre_i.fifo_count == self.fifo_depth:
                self._hit("protocol.whitebox.fifo_full")
            if push:
                self._hit("protocol.whitebox.fifo_push")
            if pop:
                self._hit("protocol.whitebox.fifo_pop")
            if push and pop:
                self._hit("protocol.whitebox.simultaneous_push_pop")
                if pre_i.fifo_count == self.fifo_depth:
                    self._hit("protocol.whitebox.full_simultaneous_push_pop")
                    self._hit(
                        f"cross.depth_{self.fifo_depth}.full_simultaneous_push_pop"
                    )
            if (
                push and pre_i.fifo_write_ptr == self.fifo_depth - 1
            ) or (pop and pre_i.fifo_read_ptr == self.fifo_depth - 1):
                self._hit("protocol.whitebox.pointer_wraparound")
                self._hit(f"cross.depth_{self.fifo_depth}.pointer_wraparound")
            if pre_i.advance == 0 and pre_i.stage2_valid:
                self._hit("protocol.whitebox.pipeline_stall")

    def snapshot(self) -> dict[str, Any]:
        return {
            "fifo_depth": self.fifo_depth,
            "whitebox_enabled": self.collect_whitebox,
            "bins": {
                name: {"hits": value.hits}
                for name, value in sorted(self.bins.items())
            },
        }

    def hit_names(self) -> list[str]:
        return [name for name, value in self.bins.items() if value.hits > 0]


def coverage_specs_as_dicts() -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "group": spec.group,
            "description": spec.description,
            "required": spec.required,
        }
        for spec in SPECS
    ]
