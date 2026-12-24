"""Transfer monitors: observe accepted handshakes, not attempted stimulus."""

from __future__ import annotations

from dataclasses import dataclass

from .sampling import ExternalSample


@dataclass(frozen=True)
class InputTransfer:
    cycle: int
    raw_data: int


@dataclass(frozen=True)
class OutputTransfer:
    cycle: int
    raw_data: int


class InputMonitor:
    """Sample actual accepted input handshakes from the pre-edge snapshot."""

    def __init__(self) -> None:
        self.count = 0
        self.last_transfer: InputTransfer | None = None

    def observe(self, sample: ExternalSample, cycle: int) -> InputTransfer | None:
        if not sample.input_accepted:
            return None
        transfer = InputTransfer(cycle=cycle, raw_data=sample.in_data)
        self.count += 1
        self.last_transfer = transfer
        return transfer


class OutputMonitor:
    """Sample actual accepted output handshakes from the pre-edge snapshot."""

    def __init__(self) -> None:
        self.count = 0
        self.last_transfer: OutputTransfer | None = None

    def observe(self, sample: ExternalSample, cycle: int) -> OutputTransfer | None:
        if not sample.output_accepted:
            return None
        transfer = OutputTransfer(cycle=cycle, raw_data=sample.out_data)
        self.count += 1
        self.last_transfer = transfer
        return transfer
