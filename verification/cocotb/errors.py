"""Exception taxonomy for Phase 2 verification failures."""

from __future__ import annotations

from typing import Any


class Phase2Error(Exception):
    """Base error carrying a stable machine-readable category and context."""

    category = "testbench_infrastructure_error"

    def __init__(self, message: str, **details: Any) -> None:
        super().__init__(message)
        self.details = details


class ArithmeticMismatchError(Phase2Error):
    category = "arithmetic_mismatch"


class UnexpectedOutputError(Phase2Error):
    category = "transaction_conservation_failure"


class AccountingError(Phase2Error):
    category = "transaction_conservation_failure"


class CapacityBoundError(Phase2Error):
    category = "transaction_conservation_failure"


class MissingOutputError(Phase2Error):
    category = "timeout"


class ProtocolViolationError(Phase2Error):
    category = "protocol_violation"


class InvariantViolationError(Phase2Error):
    category = "protocol_violation"


class VerificationTimeoutError(Phase2Error):
    category = "timeout"


class CoverageFailureError(Phase2Error):
    category = "coverage_failure"


class ToolchainError(Phase2Error):
    category = "simulator_toolchain_error"


class TestbenchInfrastructureError(Phase2Error):
    category = "testbench_infrastructure_error"


class UnknownSignalError(TestbenchInfrastructureError):
    """A sampled controller signal contained X/Z or was otherwise unreadable."""
