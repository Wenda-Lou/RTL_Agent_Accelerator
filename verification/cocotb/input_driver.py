"""Ready/valid input driver that holds valid and payload until transfer."""

from __future__ import annotations

from reference.siliconpilot_ref import unpack_input

from .errors import TestbenchInfrastructureError
from .sampling import ExternalSample


class InputDriver:
    """Own the offered input transaction; read handshake feedback on each edge."""

    def __init__(self, dut) -> None:
        self.dut = dut
        self.pending: int | None = None
        self.attempted = 0
        self.accepted = 0
        self.aborted_offers = 0

    def offer(self, word: int) -> None:
        if self.pending is not None:
            raise TestbenchInfrastructureError(
                "driver.offer called while a previous input is still pending"
            )
        unpack_input(word)  # range/shape validation; raises TypeError/ValueError if invalid
        self.pending = word
        self.attempted += 1

    def drive(self, rst_n: bool) -> None:
        """Set input pins before the upcoming rising edge."""
        if not rst_n:
            if self.pending is not None:
                self.pending = None
                self.aborted_offers += 1
            self.dut.in_valid.value = 0
            self.dut.in_data.value = 0
        elif self.pending is not None:
            self.dut.in_valid.value = 1
            self.dut.in_data.value = self.pending
        else:
            self.dut.in_valid.value = 0
            self.dut.in_data.value = 0

    def observe_edge(self, sample: ExternalSample) -> bool:
        """Update driver state from the pre-edge handshake sample."""
        accepted = sample.input_accepted
        if accepted:
            if self.pending is None:
                raise TestbenchInfrastructureError(
                    "DUT accepted an input while the driver had no pending offer"
                )
            if sample.in_data != self.pending:
                raise TestbenchInfrastructureError(
                    "accepted input data differs from the driver's pending word",
                    driven_data=self.pending,
                    sampled_data=sample.in_data,
                )
            self.pending = None
            self.accepted += 1
        elif sample.rst_n:
            if self.pending is None:
                if sample.in_valid != 0:
                    raise TestbenchInfrastructureError(
                        "DUT saw in_valid high while driver had no pending offer"
                    )
            else:
                if sample.in_valid != 1:
                    raise TestbenchInfrastructureError(
                        "driver dropped in_valid before the pending input was accepted"
                    )
                if sample.in_data != self.pending:
                    raise TestbenchInfrastructureError(
                        "input data changed while the driver was stalled"
                    )
        return accepted

    def snapshot(self) -> dict[str, int | bool]:
        return {
            "attempted": self.attempted,
            "accepted": self.accepted,
            "aborted_offers_by_reset": self.aborted_offers,
            "has_pending_offer": self.pending is not None,
        }

    def check_accounting(self) -> None:
        if self.pending is not None:
            raise TestbenchInfrastructureError(
                "test ended with an unaccepted pending driver offer"
            )
        if self.attempted != self.accepted + self.aborted_offers:
            raise TestbenchInfrastructureError(
                "driver attempted != accepted + reset-aborted offers",
                **self.snapshot(),
            )
