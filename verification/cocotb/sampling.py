"""Snapshot types and safe sampling helpers used around cocotb ReadOnly phases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import UnknownSignalError


@dataclass(frozen=True)
class ExternalSample:
    """Stable values of the externally visible interface at one phase point."""

    rst_n: int
    in_valid: int
    in_ready: int
    in_data: int
    out_valid: int
    out_ready: int
    out_data: int | None

    @property
    def input_accepted(self) -> bool:
        return bool(self.rst_n and self.in_valid and self.in_ready)

    @property
    def output_accepted(self) -> bool:
        return bool(self.rst_n and self.out_valid and self.out_ready)

    @property
    def output_stalled(self) -> bool:
        return bool(self.rst_n and self.out_valid and not self.out_ready)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rst_n": self.rst_n,
            "in_valid": self.in_valid,
            "in_ready": self.in_ready,
            "in_data_hex": f"0x{self.in_data:016x}",
            "out_valid": self.out_valid,
            "out_ready": self.out_ready,
            "out_data_hex": _optional_hex(self.out_data, 5),
        }


@dataclass(frozen=True)
class InternalSample:
    """Values of white-box pipeline/FIFO state at one phase point."""

    stage1_valid: int
    stage2_valid: int
    advance: int
    fifo_in_valid: int
    fifo_in_ready: int
    fifo_count: int
    fifo_read_ptr: int
    fifo_write_ptr: int
    fifo_push: int
    fifo_pop: int
    product0_q: int | None
    product1_q: int | None
    product2_q: int | None
    product3_q: int | None
    sum_q: int | None
    sum01: int | None
    sum23: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage1_valid": self.stage1_valid,
            "stage2_valid": self.stage2_valid,
            "advance": self.advance,
            "fifo_in_valid": self.fifo_in_valid,
            "fifo_in_ready": self.fifo_in_ready,
            "fifo_count": self.fifo_count,
            "fifo_read_ptr": self.fifo_read_ptr,
            "fifo_write_ptr": self.fifo_write_ptr,
            "fifo_push": self.fifo_push,
            "fifo_pop": self.fifo_pop,
            "product0_q_hex": _optional_hex(self.product0_q, 4),
            "product1_q_hex": _optional_hex(self.product1_q, 4),
            "product2_q_hex": _optional_hex(self.product2_q, 4),
            "product3_q_hex": _optional_hex(self.product3_q, 4),
            "sum_q_hex": _optional_hex(self.sum_q, 5),
            "sum01_hex": _optional_hex(self.sum01, 5),
            "sum23_hex": _optional_hex(self.sum23, 5),
        }


@dataclass
class CycleOutcome:
    """Everything observed for one rising clock edge."""

    cycle: int
    pre: ExternalSample
    post: ExternalSample
    pre_internal: InternalSample | None
    post_internal: InternalSample | None
    previous_pre: ExternalSample | None
    previous_post: ExternalSample | None
    previous_post_internal: InternalSample | None
    reset_edge: bool
    outstanding_before: int
    outstanding_after: int
    flushed: tuple[Any, ...]
    accepted: Any | None
    completed: Any | None


def _read_uint(handle: Any, name: str) -> int:
    try:
        value = handle.value
        is_resolvable = getattr(value, "is_resolvable", True)
        if callable(is_resolvable):
            is_resolvable = is_resolvable()
        if not is_resolvable:
            raise ValueError(f"contains X/Z bits: {value!r}")
        return int(value)
    except (AttributeError, TypeError, ValueError) as error:
        raise UnknownSignalError(
            f"could not sample {name} as a resolved 0/1 value: {error}",
            signal=name,
        ) from error


def _optional_hex(value: int | None, width: int) -> str:
    return "x" if value is None else f"0x{value:0{width}x}"


def _read_uint_or_none(handle: Any, name: str) -> int | None:
    """Read invalid-bubble data registers that may legally contain X."""
    try:
        value = handle.value
        is_resolvable = getattr(value, "is_resolvable", True)
        if callable(is_resolvable):
            is_resolvable = is_resolvable()
        if not is_resolvable:
            return None
        return int(value)
    except (AttributeError, TypeError, ValueError):
        return None


def sample_external(dut: Any) -> ExternalSample:
    """Read all top-level port values. Call only in a ReadOnly phase."""
    return ExternalSample(
        rst_n=_read_uint(dut.rst_n, "rst_n"),
        in_valid=_read_uint(dut.in_valid, "in_valid"),
        in_ready=_read_uint(dut.in_ready, "in_ready"),
        in_data=_read_uint(dut.in_data, "in_data"),
        out_valid=_read_uint(dut.out_valid, "out_valid"),
        out_ready=_read_uint(dut.out_ready, "out_ready"),
        out_data=_read_uint_or_none(dut.out_data, "out_data"),
    )


def sample_internal(dut: Any) -> InternalSample:
    """Read pipeline/FIFO internals. Call only in a ReadOnly phase."""
    fifo = dut.u_output_fifo
    add_tree = dut.u_add_tree
    return InternalSample(
        stage1_valid=_read_uint(dut.stage1_valid, "stage1_valid"),
        stage2_valid=_read_uint(dut.stage2_valid, "stage2_valid"),
        advance=_read_uint(dut.advance, "advance"),
        fifo_in_valid=_read_uint(dut.fifo_in_valid, "fifo_in_valid"),
        fifo_in_ready=_read_uint(dut.fifo_in_ready, "fifo_in_ready"),
        fifo_count=_read_uint(fifo.count, "u_output_fifo.count"),
        fifo_read_ptr=_read_uint(fifo.read_ptr, "u_output_fifo.read_ptr"),
        fifo_write_ptr=_read_uint(fifo.write_ptr, "u_output_fifo.write_ptr"),
        fifo_push=_read_uint(fifo.push, "u_output_fifo.push"),
        fifo_pop=_read_uint(fifo.pop, "u_output_fifo.pop"),
        product0_q=_read_uint_or_none(dut.product0_q, "product0_q"),
        product1_q=_read_uint_or_none(dut.product1_q, "product1_q"),
        product2_q=_read_uint_or_none(dut.product2_q, "product2_q"),
        product3_q=_read_uint_or_none(dut.product3_q, "product3_q"),
        sum_q=_read_uint_or_none(dut.sum_q, "sum_q"),
        sum01=_read_uint_or_none(add_tree.sum01, "u_add_tree.sum01"),
        sum23=_read_uint_or_none(add_tree.sum23, "u_add_tree.sum23"),
    )


def as_signed(bits: int, width: int) -> int:
    """Interpret an unsigned ``width``-bit value as two's-complement signed."""
    sign = 1 << (width - 1)
    return bits - (1 << width) if bits & sign else bits
