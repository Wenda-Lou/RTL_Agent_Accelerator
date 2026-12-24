"""Black-box ready/valid protocol checker."""

from __future__ import annotations

from .errors import ProtocolViolationError
from .sampling import ExternalSample


class ProtocolChecker:
    """Check reset masking and source/sink stability across active edges."""

    def __init__(self) -> None:
        self._previous_active: ExternalSample | None = None
        self.checks = 0

    def observe(self, sample: ExternalSample, cycle: int) -> None:
        if sample.in_data < 0 or sample.in_data >= (1 << 64):
            raise ProtocolViolationError(
                "in_data is outside 64 bits", cycle=cycle, in_data=sample.in_data
            )
        if sample.out_data is not None and sample.out_data >= (1 << 18):
            raise ProtocolViolationError(
                "out_data is outside 18 bits", cycle=cycle, out_data=sample.out_data
            )

        if not sample.rst_n:
            if sample.in_ready != 0:
                raise ProtocolViolationError(
                    "in_ready must be masked low while rst_n is asserted",
                    cycle=cycle,
                    **sample.to_dict(),
                )
            if sample.out_valid != 0:
                raise ProtocolViolationError(
                    "out_valid must be masked low while rst_n is asserted",
                    cycle=cycle,
                    **sample.to_dict(),
                )
            self._previous_active = None
            self.checks += 1
            return

        previous = self._previous_active
        if sample.out_valid == 1 and sample.out_data is None:
            raise ProtocolViolationError(
                "out_data is unresolved while out_valid is asserted",
                cycle=cycle,
                **sample.to_dict(),
            )
        if previous is not None:
            self.checks += 1
            if previous.in_valid and not previous.in_ready:
                if sample.in_valid != 1:
                    raise ProtocolViolationError(
                        "in_valid was deasserted before the pending input transferred",
                        cycle=cycle,
                        previous=previous.to_dict(),
                        current=sample.to_dict(),
                    )
                if sample.in_data != previous.in_data:
                    raise ProtocolViolationError(
                        "in_data changed while the source was stalled",
                        cycle=cycle,
                        previous=previous.to_dict(),
                        current=sample.to_dict(),
                    )
            if previous.out_valid and not previous.out_ready:
                if sample.out_valid != 1:
                    raise ProtocolViolationError(
                        "out_valid was deasserted while the output was stalled",
                        cycle=cycle,
                        previous=previous.to_dict(),
                        current=sample.to_dict(),
                    )
                if sample.out_data != previous.out_data:
                    raise ProtocolViolationError(
                        "out_data changed while the output was stalled",
                        cycle=cycle,
                        previous=previous.to_dict(),
                        current=sample.to_dict(),
                    )

        self._previous_active = sample
