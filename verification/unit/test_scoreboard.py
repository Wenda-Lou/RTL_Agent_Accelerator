"""Verification-infrastructure self-tests for scoreboard failure detection.

These tests use synthetic Python transaction streams only. They deliberately
inject verification-side faults; they are not Phase 3 RTL mutations.
"""

from __future__ import annotations

import pytest

from reference.siliconpilot_ref import encode_int18, pack_input
from verification.cocotb.accounting import Accounting
from verification.cocotb.errors import (
    AccountingError,
    ArithmeticMismatchError,
    CapacityBoundError,
    MissingOutputError,
    UnexpectedOutputError,
)
from verification.cocotb.scoreboard import Scoreboard


def make_word(x0: int, w0: int) -> int:
    return pack_input([x0, 0, 0, 0], [w0, 0, 0, 0])


def test_scoreboard_accepts_correct_ordered_stream() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    first = scoreboard.accept_input(make_word(2, 3), cycle=10)
    second = scoreboard.accept_input(make_word(-4, 5), cycle=11)
    assert first.tx_id == 1
    assert second.tx_id == 2
    assert scoreboard.outstanding == 2
    completed_first = scoreboard.complete_output(encode_int18(6), cycle=13)
    completed_second = scoreboard.complete_output(encode_int18(-20), cycle=14)
    assert completed_first.latency_cycles == 3
    assert completed_second.transaction.tx_id == 2
    scoreboard.finalize_drained()
    assert scoreboard.accounting.snapshot() == {
        "accepted": 2,
        "completed": 2,
        "flushed": 0,
        "outstanding": 0,
    }


def test_detects_incorrect_numerical_output() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    transaction = scoreboard.accept_input(make_word(6, 7), cycle=0)
    with pytest.raises(ArithmeticMismatchError) as caught:
        scoreboard.complete_output(encode_int18(41), cycle=3)
    assert caught.value.category == "arithmetic_mismatch"
    assert caught.value.details["tx_id"] == transaction.tx_id
    assert caught.value.details["expected"] == 42
    assert caught.value.details["actual"] == 41


def test_detects_unexpected_output() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    with pytest.raises(UnexpectedOutputError) as caught:
        scoreboard.complete_output(encode_int18(0), cycle=3)
    assert caught.value.category == "transaction_conservation_failure"
    assert caught.value.details["raw_output"] == 0


def test_detects_missing_output() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    scoreboard.accept_input(make_word(1, 1), cycle=0)
    with pytest.raises(MissingOutputError) as caught:
        scoreboard.finalize_drained()
    assert caught.value.category == "timeout"
    assert caught.value.details["outstanding"] == 1


def test_detects_reordered_distinguishable_outputs() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    scoreboard.accept_input(make_word(1, 1), cycle=0)
    scoreboard.accept_input(make_word(2, 2), cycle=1)
    # Return transaction 2's distinguishable result before transaction 1's.
    with pytest.raises(ArithmeticMismatchError) as caught:
        scoreboard.complete_output(encode_int18(4), cycle=3)
    assert caught.value.details["expected"] == 1
    assert caught.value.details["actual"] == 4


def test_detects_duplicate_distinguishable_output() -> None:
    scoreboard = Scoreboard(fifo_depth=4)
    scoreboard.accept_input(make_word(9, 9), cycle=0)
    scoreboard.complete_output(encode_int18(81), cycle=3)
    with pytest.raises(UnexpectedOutputError):
        scoreboard.complete_output(encode_int18(81), cycle=4)
    scoreboard.finalize_drained()


def test_detects_incorrect_reset_accounting() -> None:
    corrupt = Accounting(accepted=3, completed=1, flushed=1, outstanding=2)
    with pytest.raises(AccountingError) as caught:
        corrupt.validate()
    assert caught.value.category == "transaction_conservation_failure"
    assert caught.value.details["expected_outstanding"] == 1

    scoreboard = Scoreboard(fifo_depth=4)
    scoreboard.accept_input(make_word(1, 1), cycle=0)
    scoreboard.accept_input(make_word(2, 2), cycle=1)
    flushed = scoreboard.flush(cycle=2)
    assert len(flushed) == 2
    assert scoreboard.accounting.snapshot() == {
        "accepted": 2,
        "completed": 0,
        "flushed": 2,
        "outstanding": 0,
    }
    scoreboard.finalize_drained()
    # A post-reset stale output from a flushed transaction is unexpected.
    with pytest.raises(UnexpectedOutputError):
        scoreboard.complete_output(encode_int18(1), cycle=5)


def test_detects_outstanding_transaction_overflow() -> None:
    scoreboard = Scoreboard(fifo_depth=1)
    scoreboard.accept_input(make_word(1, 1), cycle=0)
    scoreboard.accept_input(make_word(2, 2), cycle=1)
    scoreboard.accept_input(make_word(3, 3), cycle=2)
    with pytest.raises(CapacityBoundError) as caught:
        scoreboard.accept_input(make_word(4, 4), cycle=3)
    assert caught.value.category == "transaction_conservation_failure"
    assert caught.value.details["outstanding"] == 4
    assert caught.value.details["capacity_limit"] == 3
    assert scoreboard.max_outstanding == 4


def test_simultaneous_completion_then_accept_does_not_false_overload() -> None:
    scoreboard = Scoreboard(fifo_depth=1)
    scoreboard.accept_input(make_word(1, 1), cycle=0)
    scoreboard.accept_input(make_word(2, 2), cycle=1)
    scoreboard.accept_input(make_word(3, 3), cycle=2)
    scoreboard.complete_output(encode_int18(1), cycle=4)
    scoreboard.accept_input(make_word(4, 4), cycle=4)
    assert scoreboard.max_outstanding == 3
    assert scoreboard.outstanding == 3


def test_flush_and_post_reset_transactions_are_accounted() -> None:
    scoreboard = Scoreboard(fifo_depth=3)
    scoreboard.accept_input(make_word(5, 5), cycle=0)
    scoreboard.accept_input(make_word(6, 6), cycle=1)
    scoreboard.flush(cycle=2)
    scoreboard.accept_input(make_word(7, 7), cycle=4)
    scoreboard.complete_output(encode_int18(49), cycle=7)
    scoreboard.finalize_drained()
    assert scoreboard.accounting.snapshot() == {
        "accepted": 3,
        "completed": 1,
        "flushed": 2,
        "outstanding": 0,
    }
    assert [record.status for record in scoreboard.records] == [
        "flushed",
        "flushed",
        "completed",
    ]
