"""Independent output-ready driver and lightweight drive statistics."""


class OutputReadyController:
    """Drive the DUT's ``out_ready`` input without knowing transaction data."""

    def __init__(self, dut) -> None:
        self.dut = dut
        self.current_value: bool | None = None
        self.cycles_low = 0
        self.cycles_high = 0

    def drive(self, ready: bool) -> None:
        value = bool(ready)
        self.dut.out_ready.value = int(value)
        self.current_value = value
        if value:
            self.cycles_high += 1
        else:
            self.cycles_low += 1

    def snapshot(self) -> dict[str, int | bool | None]:
        return {
            "current_value": self.current_value,
            "cycles_low": self.cycles_low,
            "cycles_high": self.cycles_high,
        }
