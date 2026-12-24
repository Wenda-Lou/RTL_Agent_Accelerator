"""Unit tests for corrected functional-coverage semantics (DV-01, DV-02)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from verification.cocotb.coverage import CoverageCollector, SPECS_BY_NAME
from verification.cocotb.errors import (
    TestbenchInfrastructureError as InfrastructureError,
)
from verification.cocotb.sampling import (
    CycleOutcome,
    ExternalSample,
    InternalSample,
)


def _external(
    *,
    rst_n: int = 1,
    in_valid: int = 0,
    in_ready: int = 0,
    out_valid: int = 0,
    out_ready: int = 1,
) -> ExternalSample:
    return ExternalSample(
        rst_n=rst_n,
        in_valid=in_valid,
        in_ready=in_ready,
        in_data=0,
        out_valid=out_valid,
        out_ready=out_ready,
        out_data=0 if out_valid else None,
    )


def _internal() -> InternalSample:
    return InternalSample(
        stage1_valid=0,
        stage2_valid=0,
        advance=1,
        fifo_in_valid=0,
        fifo_in_ready=1,
        fifo_count=0,
        fifo_read_ptr=0,
        fifo_write_ptr=0,
        fifo_push=0,
        fifo_pop=0,
        product0_q=None,
        product1_q=None,
        product2_q=None,
        product3_q=None,
        sum_q=None,
        sum01=None,
        sum23=None,
    )


def _outcome(
    cycle: int,
    pre: ExternalSample,
    *,
    reset_edge: bool = False,
    pre_internal: InternalSample | None = None,
    include_internal: bool = True,
    accepted: Any | None = None,
    completed: Any | None = None,
) -> CycleOutcome:
    post = pre
    internal = _internal() if include_internal and pre_internal is None else pre_internal
    return CycleOutcome(
        cycle=cycle,
        pre=pre,
        post=post,
        pre_internal=internal,
        post_internal=internal,
        previous_pre=None,
        previous_post=None,
        previous_post_internal=None,
        reset_edge=reset_edge,
        outstanding_before=0,
        outstanding_after=0,
        flushed=(),
        accepted=accepted,
        completed=completed,
    )


def _transaction(activations: tuple[int, ...], weights: tuple[int, ...]) -> Any:
    return SimpleNamespace(activations=activations, weights=weights)


def _hits(collector: CoverageCollector, *names: str) -> list[int]:
    return [collector.bins[name].hits for name in names]


def test_coverage_specs_distinguish_four_input_events() -> None:
    for name in (
        "protocol.blackbox.input_accepted",
        "protocol.blackbox.source_bubble",
        "protocol.blackbox.input_blocked_by_dut",
        "protocol.blackbox.continuous_input",
    ):
        assert name in SPECS_BY_NAME
    assert "protocol.blackbox.input_bubble" not in SPECS_BY_NAME


def test_dut_backpressure_gap_is_not_a_source_bubble_or_continuous_input() -> None:
    collector = CoverageCollector(4)
    collector.observe_cycle(
        _outcome(1, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    collector.observe_cycle(
        _outcome(2, _external(in_valid=1, in_ready=0)), None
    )
    collector.observe_cycle(
        _outcome(3, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    assert _hits(
        collector,
        "protocol.blackbox.input_accepted",
        "protocol.blackbox.input_blocked_by_dut",
        "protocol.blackbox.source_bubble",
        "protocol.blackbox.continuous_input",
    ) == [2, 1, 0, 0]


def test_source_bubble_and_continuous_input_use_sampled_valid_ready() -> None:
    collector = CoverageCollector(4)
    collector.observe_cycle(
        _outcome(1, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    collector.observe_cycle(
        _outcome(2, _external(in_valid=0, in_ready=1)), None
    )
    collector.observe_cycle(
        _outcome(3, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    collector.observe_cycle(
        _outcome(4, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    assert _hits(
        collector,
        "protocol.blackbox.input_accepted",
        "protocol.blackbox.source_bubble",
        "protocol.blackbox.input_blocked_by_dut",
        "protocol.blackbox.continuous_input",
    ) == [3, 1, 0, 1]


def test_reset_clears_previous_accepted_cycle() -> None:
    collector = CoverageCollector(4)
    collector.observe_cycle(
        _outcome(1, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    collector.observe_cycle(
        _outcome(2, _external(rst_n=0, in_valid=0, in_ready=0), reset_edge=True),
        None,
    )
    collector.observe_cycle(
        _outcome(3, _external(in_valid=1, in_ready=1), accepted=object()), None
    )
    assert collector.bins["protocol.blackbox.input_accepted"].hits == 2
    assert collector.bins["protocol.blackbox.continuous_input"].hits == 0
    assert collector.bins["protocol.blackbox.source_bubble"].hits == 0


def test_blackbox_coverage_mode_does_not_require_internal_sample() -> None:
    collector = CoverageCollector(4, collect_whitebox=False)
    collector.observe_cycle(
        _outcome(
            1, _external(in_valid=1, in_ready=1), include_internal=False
        ),
        None,
    )
    collector.observe_cycle(
        _outcome(
            2, _external(in_valid=1, in_ready=0), include_internal=False
        ),
        None,
    )
    collector.observe_cycle(
        _outcome(
            3, _external(in_valid=0, in_ready=1), include_internal=False
        ),
        None,
    )
    collector.observe_cycle(
        _outcome(
            4, _external(in_valid=1, in_ready=1), include_internal=False
        ),
        None,
    )
    assert collector.snapshot()["whitebox_enabled"] is False
    assert collector.bins["protocol.blackbox.input_accepted"].hits == 2
    assert collector.bins["protocol.blackbox.input_blocked_by_dut"].hits == 1
    assert collector.bins["protocol.blackbox.source_bubble"].hits == 1
    assert all(
        value == 0
        for name, value in (
            (name, collector.bins[name].hits)
            for name in collector.bins
            if name.startswith(("protocol.whitebox.", "reset."))
        )
    )


def test_whitebox_coverage_does_not_silently_accept_missing_internal_sample() -> None:
    collector = CoverageCollector(4)
    with pytest.raises(InfrastructureError):
        collector.observe_cycle(
            _outcome(
                1,
                _external(in_valid=1, in_ready=1),
                include_internal=False,
            ),
            None,
        )


def test_pair_sum_maximum_is_checked_on_both_product_pairs() -> None:
    max_then_min = CoverageCollector(4)
    max_then_min.record_input(
        _transaction(
            (-128, -128, -128, -128),
            (-128, -128, 127, 127),
        )
    )
    assert max_then_min.bins["arithmetic.pair_sum_max_32768"].hits == 1
    assert max_then_min.bins["arithmetic.pair_sum_min_-32512"].hits == 1

    min_then_max = CoverageCollector(4)
    min_then_max.record_input(
        _transaction(
            (-128, -128, -128, -128),
            (127, 127, -128, -128),
        )
    )
    assert min_then_max.bins["arithmetic.pair_sum_max_32768"].hits == 1
    assert min_then_max.bins["arithmetic.pair_sum_min_-32512"].hits == 1


def test_pair_sum_boundary_bins_are_exact_not_approximate() -> None:
    collector = CoverageCollector(4)
    collector.record_input(
        _transaction(
            (127, 127, 127, 127),
            (127, 127, 127, 127),
        )
    )
    assert collector.bins["arithmetic.pair_sum_max_32768"].hits == 0
    assert collector.bins["arithmetic.pair_sum_min_-32512"].hits == 0
