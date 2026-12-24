"""Transaction accounting primitives independent of cocotb and RTL."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import AccountingError


@dataclass
class Accounting:
    """Cumulative transaction ledger.

    ``outstanding`` is carried explicitly so an inconsistent update is
    detectable rather than being hidden by a derived property.
    """

    accepted: int = 0
    completed: int = 0
    flushed: int = 0
    outstanding: int = 0

    def validate(self) -> None:
        for name in ("accepted", "completed", "flushed", "outstanding"):
            value = getattr(self, name)
            if value < 0:
                raise AccountingError(
                    f"{name} must be non-negative; got {value}",
                    accepted=self.accepted,
                    completed=self.completed,
                    flushed=self.flushed,
                    outstanding=self.outstanding,
                )
        entered = self.accepted - self.completed - self.flushed
        if entered != self.outstanding:
            raise AccountingError(
                "accepted - completed - flushed != outstanding",
                accepted=self.accepted,
                completed=self.completed,
                flushed=self.flushed,
                outstanding=self.outstanding,
                expected_outstanding=entered,
            )

    def snapshot(self) -> dict[str, int]:
        return {
            "accepted": self.accepted,
            "completed": self.completed,
            "flushed": self.flushed,
            "outstanding": self.outstanding,
        }
