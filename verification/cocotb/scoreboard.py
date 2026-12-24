"""Queue-based transaction scoreboard for the independent golden model."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from reference.siliconpilot_ref import (
    decode_int18,
    dot_product,
    unpack_input,
)

from .accounting import Accounting
from .errors import (
    AccountingError,
    ArithmeticMismatchError,
    CapacityBoundError,
    MissingOutputError,
    TestbenchInfrastructureError,
    UnexpectedOutputError,
)


@dataclass
class ExpectedTransaction:
    """Verification-side metadata and expected result for one accepted input."""

    tx_id: int
    input_word: int
    activations: tuple[int, ...]
    weights: tuple[int, ...]
    expected: int
    accepted_cycle: int
    status: str = "outstanding"
    completed_cycle: int | None = None
    actual: int | None = None
    latency_cycles: int | None = None
    flushed_cycle: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "input_word_hex": f"0x{self.input_word:016x}",
            "activations": list(self.activations),
            "weights": list(self.weights),
            "expected": self.expected,
            "accepted_cycle": self.accepted_cycle,
            "status": self.status,
            "completed_cycle": self.completed_cycle,
            "actual": self.actual,
            "latency_cycles": self.latency_cycles,
            "flushed_cycle": self.flushed_cycle,
        }


@dataclass(frozen=True)
class CompletedTransaction:
    """A completed output matched to its expected transaction."""

    transaction: ExpectedTransaction
    actual: int
    completed_cycle: int
    latency_cycles: int


class Scoreboard:
    """Black-box, queue-based golden-result scoreboard.

    Expected values are derived only from accepted input handshakes using the
    independent Python model. No RTL internal state is used.
    """

    def __init__(self, fifo_depth: int) -> None:
        if fifo_depth < 1:
            raise ValueError("fifo_depth must be positive")
        self.fifo_depth = fifo_depth
        self.capacity_limit = fifo_depth + 2
        self.pending: deque[ExpectedTransaction] = deque()
        self.records: list[ExpectedTransaction] = []
        self.completed_records: list[CompletedTransaction] = []
        self.flushed_records: list[ExpectedTransaction] = []
        self.accounting = Accounting()
        self._next_tx_id = 1
        self.max_outstanding = 0
        self.accepted_this_test = 0
        self.completed_this_test = 0

    @property
    def outstanding(self) -> int:
        return self.accounting.outstanding

    def _validate_accounting(self) -> None:
        self.accounting.validate()
        if self.accounting.outstanding != len(self.pending):
            raise AccountingError(
                "ledger outstanding does not equal scoreboard queue length",
                queue_length=len(self.pending),
                **self.accounting.snapshot(),
            )

    def _check_capacity(self) -> None:
        if self.accounting.outstanding > self.capacity_limit:
            raise CapacityBoundError(
                f"outstanding {self.accounting.outstanding} exceeds "
                f"FIFO_DEPTH + 2 = {self.capacity_limit}",
                fifo_depth=self.fifo_depth,
                capacity_limit=self.capacity_limit,
                **self.accounting.snapshot(),
            )

    def accept_input(self, input_word: int, cycle: int) -> ExpectedTransaction:
        """Derive and enqueue the expected result for an actually accepted input."""
        try:
            activations, weights = unpack_input(input_word)
            expected = dot_product(activations, weights)
        except (TypeError, ValueError) as error:
            raise TestbenchInfrastructureError(
                f"accepted input is not a valid packed word: {error}",
                input_word=input_word,
                cycle=cycle,
            ) from error

        transaction = ExpectedTransaction(
            tx_id=self._next_tx_id,
            input_word=input_word,
            activations=activations,
            weights=weights,
            expected=expected,
            accepted_cycle=cycle,
        )
        self._next_tx_id += 1
        self.pending.append(transaction)
        self.records.append(transaction)
        self.accepted_this_test += 1
        self.accounting.accepted += 1
        self.accounting.outstanding += 1
        self.max_outstanding = max(self.max_outstanding, self.accounting.outstanding)
        self._validate_accounting()
        self._check_capacity()
        return transaction

    def complete_output(self, raw_output: int, cycle: int) -> CompletedTransaction:
        """Match an accepted output handshake against the oldest expected result."""
        if not self.pending:
            raise UnexpectedOutputError(
                "output handshake occurred with no expected transaction pending",
                raw_output=raw_output,
                decoded_output_signed=None,
                cycle=cycle,
                accounting=self.accounting.snapshot(),
            )

        try:
            actual = decode_int18(raw_output)
        except (TypeError, ValueError) as error:
            raise TestbenchInfrastructureError(
                f"accepted output is not a valid 18-bit pattern: {error}",
                raw_output=raw_output,
                cycle=cycle,
            ) from error

        expected = self.pending[0]
        if actual != expected.expected:
            raise ArithmeticMismatchError(
                f"output mismatch for transaction {expected.tx_id}: "
                f"expected {expected.expected}, got {actual}",
                tx_id=expected.tx_id,
                input_word=expected.input_word,
                activations=list(expected.activations),
                weights=list(expected.weights),
                expected=expected.expected,
                actual=actual,
                raw_output=raw_output,
                accepted_cycle=expected.accepted_cycle,
                observed_cycle=cycle,
                outstanding=len(self.pending),
            )

        latency = cycle - expected.accepted_cycle
        if latency < 0:
            raise TestbenchInfrastructureError(
                "completion cycle is earlier than acceptance cycle",
                accepted_cycle=expected.accepted_cycle,
                completed_cycle=cycle,
            )

        self.pending.popleft()
        expected.status = "completed"
        expected.completed_cycle = cycle
        expected.actual = actual
        expected.latency_cycles = latency
        self.accounting.completed += 1
        self.accounting.outstanding -= 1
        self.completed_this_test += 1
        completed = CompletedTransaction(
            transaction=expected,
            actual=actual,
            completed_cycle=cycle,
            latency_cycles=latency,
        )
        self.completed_records.append(completed)
        self._validate_accounting()
        return completed

    def flush(self, cycle: int, reason: str = "reset") -> tuple[ExpectedTransaction, ...]:
        """Discard all outstanding expected transactions at a reset edge."""
        if not self.pending:
            self._validate_accounting()
            return ()
        flushed = tuple(self.pending)
        self.pending.clear()
        for transaction in flushed:
            transaction.status = "flushed"
            transaction.flushed_cycle = cycle
        self.flushed_records.extend(flushed)
        self.accounting.flushed += len(flushed)
        self.accounting.outstanding -= len(flushed)
        self._validate_accounting()
        return flushed

    def finalize_drained(self) -> None:
        """Raise if any accepted transaction was neither completed nor flushed."""
        self._validate_accounting()
        if self.pending or self.accounting.outstanding != 0:
            pending = [transaction.to_dict() for transaction in self.pending]
            raise MissingOutputError(
                "accepted transactions remain outstanding at end of test",
                outstanding=len(self.pending),
                pending=pending,
                accounting=self.accounting.snapshot(),
            )
        if self.accounting.accepted != (
            self.accounting.completed + self.accounting.flushed
        ):
            raise AccountingError(
                "accepted != completed + flushed at end of drained test",
                **self.accounting.snapshot(),
            )

    def snapshot(self) -> dict[str, Any]:
        return {
            "fifo_depth": self.fifo_depth,
            "capacity_limit": self.capacity_limit,
            "next_tx_id": self._next_tx_id,
            "max_outstanding": self.max_outstanding,
            "queue_length": len(self.pending),
            **self.accounting.snapshot(),
        }

    def history(self) -> list[dict[str, Any]]:
        return [transaction.to_dict() for transaction in self.records]
