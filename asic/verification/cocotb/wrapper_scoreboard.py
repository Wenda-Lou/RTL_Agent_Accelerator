"""Pin-level queue scoreboard for the Tiny Tapeout wrapper (Phase 6B).

Expected results are derived only from the eight host bytes of a completed
write frame using the independent pure-Python reference model.  No RTL
internal state is used by this scoreboard.

The queue accepts a frame at the pin-level completion of its eighth write
byte.  That is one step earlier than the Phase 2 core scoreboard (which
accepts at the core's ``in_valid && in_ready`` handshake), because the wrapper
holds the complete frame in its registered input buffer before offering it to
the core.  The host-reachable saturation capacity at ``FIFO_DEPTH=4`` is six
frames: four in the core output FIFO, one in core stage 2 and one in the
wrapper input holding buffer; core stage 1 is empty at that state.  A seventh
simultaneously accepted frame is therefore a protocol/capacity failure.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from reference.siliconpilot_ref import dot_product, unpack_input
from verification.cocotb.accounting import Accounting
from verification.cocotb.errors import (
    AccountingError,
    ArithmeticMismatchError,
    CapacityBoundError,
    MissingOutputError,
    TestbenchInfrastructureError,
    UnexpectedOutputError,
)
from verification.cocotb.scoreboard import (
    CompletedTransaction,
    ExpectedTransaction,
)

INT24_MASK = (1 << 24) - 1
INT24_SIGN = 1 << 23


def decode_int24(bits: int) -> int:
    """Decode the wrapper's three read bytes as a signed sign-extended int24."""
    if isinstance(bits, bool) or not isinstance(bits, int):
        raise TypeError(f"int24 pattern must be an int, not {type(bits).__name__}")
    if not 0 <= bits <= INT24_MASK:
        raise ValueError(f"int24 pattern {bits} is outside [0, {INT24_MASK}]")
    return bits - (1 << 24) if bits & INT24_SIGN else bits


def encode_int24(value: int) -> int:
    """Encode a signed result as the exact 24-bit two's-complement read stream."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"int24 value must be an int, not {type(value).__name__}")
    if value < -(1 << 23) or value >= (1 << 23):
        raise ValueError(f"value {value} does not fit in signed int24")
    return value & INT24_MASK


def int24_bytes(value: int) -> list[int]:
    """Return the three read bytes, least-significant byte first."""
    raw = encode_int24(value)
    return [(raw >> (8 * index)) & 0xFF for index in range(3)]


class WrapperScoreboard:
    """Queue-based golden-result scoreboard for wrapper frames."""

    def __init__(self, fifo_depth: int) -> None:
        if fifo_depth < 1:
            raise ValueError("fifo_depth must be positive")
        self.fifo_depth = fifo_depth
        # Input holding buffer (1) + core stage 2 (1) + core FIFO (fifo_depth).
        # At serial-host saturation core stage 1 is empty, so the host-reachable
        # maximum is fifo_depth + 2.  The input-buffer resident is included in
        # this pin-level outstanding count because frames are enqueued when the
        # eighth host byte is accepted.
        self.input_buffer_capacity = 1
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
                f"outstanding {self.accounting.outstanding} exceeds the "
                f"host-reachable six-frame limit FIFO_DEPTH + 2 = "
                f"{self.capacity_limit}",
                fifo_depth=self.fifo_depth,
                input_buffer_capacity=self.input_buffer_capacity,
                capacity_limit=self.capacity_limit,
                **self.accounting.snapshot(),
            )

    def accept_frame(self, input_word: int, cycle: int) -> ExpectedTransaction:
        """Enqueue the expected result when the host completes a frame."""
        try:
            activations, weights = unpack_input(input_word)
            expected = dot_product(activations, weights)
        except (TypeError, ValueError) as error:
            raise TestbenchInfrastructureError(
                f"accepted frame is not a valid packed word: {error}",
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

    def complete_read(self, raw_int24: int, cycle: int) -> CompletedTransaction:
        """Match a completed three-byte read against the oldest expected frame."""
        if not self.pending:
            raise UnexpectedOutputError(
                "a three-byte read completed with no accepted frame pending",
                raw_int24=raw_int24,
                decoded_int24=None,
                cycle=cycle,
                accounting=self.accounting.snapshot(),
            )

        try:
            actual = decode_int24(raw_int24)
        except (TypeError, ValueError) as error:
            raise TestbenchInfrastructureError(
                f"completed read is not a valid 24-bit pattern: {error}",
                raw_int24=raw_int24,
                cycle=cycle,
            ) from error

        expected = self.pending[0]
        if actual != expected.expected:
            raise ArithmeticMismatchError(
                f"read frame mismatch for transaction {expected.tx_id}: "
                f"expected {expected.expected}, got {actual}",
                tx_id=expected.tx_id,
                input_word=expected.input_word,
                activations=list(expected.activations),
                weights=list(expected.weights),
                expected=expected.expected,
                actual=actual,
                raw_int24=raw_int24,
                expected_int24_hex=f"0x{encode_int24(expected.expected):06x}",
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
        """Discard all outstanding frames at a synchronous wrapper reset edge."""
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
        """Raise if any host-accepted frame was neither read nor reset-flushed."""
        self._validate_accounting()
        if self.pending or self.accounting.outstanding != 0:
            pending = [transaction.to_dict() for transaction in self.pending]
            raise MissingOutputError(
                "host-accepted frames remain outstanding at end of test",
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
            "input_buffer_capacity": self.input_buffer_capacity,
            "capacity_limit": self.capacity_limit,
            "saturation_limit_frames": self.capacity_limit,
            "next_tx_id": self._next_tx_id,
            "max_outstanding": self.max_outstanding,
            "queue_length": len(self.pending),
            **self.accounting.snapshot(),
        }

    def history(self) -> list[dict[str, Any]]:
        return [transaction.to_dict() for transaction in self.records]
