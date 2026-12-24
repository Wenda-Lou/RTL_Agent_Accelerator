"""White-box cycle invariants, kept separate from the black-box scoreboard."""

from __future__ import annotations

from typing import Any

from .errors import InvariantViolationError
from .sampling import CycleOutcome


def _fail(cycle: int, message: str, **details: Any) -> None:
    raise InvariantViolationError(message, cycle=cycle, **details)


class WhiteBoxInvariants:
    """Check internal occupancy, bounds, reset state, and hold behavior."""

    def __init__(self, fifo_depth: int) -> None:
        if fifo_depth < 1:
            raise ValueError("fifo_depth must be positive")
        self.fifo_depth = fifo_depth
        self.checks = 0

    def check(self, outcome: CycleOutcome, scoreboard: Any) -> None:
        cycle = outcome.cycle
        pre = outcome.pre
        post = outcome.post
        pre_i = outcome.pre_internal
        post_i = outcome.post_internal
        outstanding = scoreboard.outstanding

        if pre.rst_n == 0:
            # Synchronous reset edge: all required valid/occupancy state clears.
            if outcome.accepted is not None or outcome.completed is not None:
                _fail(cycle, "a handshake was recorded on a reset edge")
            if post_i.stage1_valid != 0 or post_i.stage2_valid != 0:
                _fail(cycle, "pipeline valid bits were not cleared by reset", post=post_i.to_dict())
            if post_i.fifo_count != 0 or post_i.fifo_read_ptr != 0 or post_i.fifo_write_ptr != 0:
                _fail(cycle, "FIFO occupancy/pointers were not cleared by reset", post=post_i.to_dict())
            if post.out_valid != 0 or post.in_ready != 0:
                _fail(cycle, "handshakes were not masked after a reset edge", post=post.to_dict())
            if outstanding != 0:
                _fail(
                    cycle,
                    "scoreboard still reports outstanding transactions after reset",
                    outstanding=outstanding,
                )
            self.checks += 4
            return

        if pre_i.stage1_valid and any(
            value is None
            for value in (
                pre_i.product0_q,
                pre_i.product1_q,
                pre_i.product2_q,
                pre_i.product3_q,
            )
        ):
            _fail(cycle, "valid stage 1 has unresolved product data", pre_internal=pre_i.to_dict())
        if pre_i.stage2_valid and pre_i.sum_q is None:
            _fail(cycle, "valid stage 2 has an unresolved sum", pre_internal=pre_i.to_dict())
        if post_i.stage1_valid and any(
            value is None
            for value in (
                post_i.product0_q,
                post_i.product1_q,
                post_i.product2_q,
                post_i.product3_q,
            )
        ):
            _fail(cycle, "post-edge valid stage 1 has unresolved product data", post_internal=post_i.to_dict())
        if post_i.stage2_valid and post_i.sum_q is None:
            _fail(cycle, "post-edge valid stage 2 has an unresolved sum", post_internal=post_i.to_dict())

        # Pre-edge combinational contract checks.
        if pre_i.fifo_in_valid != pre_i.stage2_valid:
            _fail(cycle, "fifo_in_valid did not equal stage2_valid", pre_internal=pre_i.to_dict())
        if pre_i.fifo_in_ready != int(
            pre_i.fifo_count < self.fifo_depth
            or (pre_i.fifo_count > 0 and pre.out_ready)
        ):
            _fail(cycle, "fifo_in_ready did not match occupancy/pop rule", pre_internal=pre_i.to_dict())
        expected_advance = int((not pre_i.stage2_valid) or bool(pre_i.fifo_in_ready))
        if pre_i.advance != expected_advance:
            _fail(cycle, "advance did not match !stage2_valid || fifo_in_ready", pre_internal=pre_i.to_dict())
        if pre.in_ready != pre_i.advance:
            _fail(cycle, "in_ready did not equal active advance", pre=pre.to_dict(), pre_internal=pre_i.to_dict())
        if pre.out_valid != int(pre_i.fifo_count > 0):
            _fail(cycle, "out_valid did not equal FIFO nonempty", pre=pre.to_dict(), pre_internal=pre_i.to_dict())
        if pre_i.fifo_push != int(bool(pre_i.fifo_in_valid) and bool(pre_i.fifo_in_ready)):
            _fail(cycle, "FIFO push qualification was inconsistent", pre_internal=pre_i.to_dict())
        if pre_i.fifo_pop != int(bool(pre.out_valid) and bool(pre.out_ready)):
            _fail(cycle, "FIFO pop qualification was inconsistent", pre_internal=pre_i.to_dict())

        # FIFO bounds and occupancy.
        if not 0 <= post_i.fifo_count <= self.fifo_depth:
            _fail(cycle, "FIFO occupancy is outside 0..FIFO_DEPTH", post_internal=post_i.to_dict())
        if not 0 <= post_i.fifo_read_ptr < self.fifo_depth:
            _fail(cycle, "FIFO read pointer is outside its legal range", post_internal=post_i.to_dict())
        if not 0 <= post_i.fifo_write_ptr < self.fifo_depth:
            _fail(cycle, "FIFO write pointer is outside its legal range", post_internal=post_i.to_dict())

        # Global-stall hold: pre-edge advance=0 must leave compute-stage state intact.
        if pre_i.advance == 0:
            fields = (
                "stage1_valid",
                "stage2_valid",
                "product0_q",
                "product1_q",
                "product2_q",
                "product3_q",
                "sum_q",
            )
            for field in fields:
                if getattr(post_i, field) != getattr(pre_i, field):
                    _fail(
                        cycle,
                        f"compute-stage {field} changed while the global pipeline was stalled",
                        pre_internal=pre_i.to_dict(),
                        post_internal=post_i.to_dict(),
                    )

        # Post-edge state and transaction conservation.
        expected_outstanding = (
            post_i.fifo_count + post_i.stage1_valid + post_i.stage2_valid
        )
        if outstanding != expected_outstanding:
            _fail(
                cycle,
                "scoreboard outstanding != FIFO count + stage1_valid + stage2_valid",
                outstanding=outstanding,
                pipeline_plus_fifo=expected_outstanding,
                post_internal=post_i.to_dict(),
                accounting=scoreboard.accounting.snapshot(),
            )
        if not 0 <= outstanding <= self.fifo_depth + 2:
            _fail(
                cycle,
                "outstanding exceeds FIFO_DEPTH + 2",
                outstanding=outstanding,
                capacity_limit=self.fifo_depth + 2,
            )
        if post.out_valid != int(post_i.fifo_count > 0):
            _fail(
                cycle,
                "post-edge out_valid did not match FIFO nonempty",
                post=post.to_dict(),
                post_internal=post_i.to_dict(),
            )
        if post.in_ready != int(
            (not post_i.stage2_valid) or bool(post_i.fifo_in_ready)
        ):
            _fail(
                cycle,
                "post-edge in_ready did not match the advance equation",
                post=post.to_dict(),
                post_internal=post_i.to_dict(),
            )
        self.checks += 1
