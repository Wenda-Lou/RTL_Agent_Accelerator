"""Pin-level cocotb harness for the Tiny Tapeout wrapper (Phase 6B).

All stimulus and checking uses the 24-pin wrapper interface.  The harness
drives on ``FallingEdge`` and samples on ``ReadOnly`` exactly like the Phase 2
cocotb framework.  Internal wrapper/core signals are sampled only for the
explicit white-box saturation/reset diagnostics requested by the Phase 6B
directed tests; acceptance, ordering, byte values and arithmetic checking are
purely pin-level and use the independent reference model.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import platform
from typing import Any, Awaitable, Callable

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from verification.cocotb.errors import (
    InvariantViolationError,
    ProtocolViolationError,
    TestbenchInfrastructureError,
    UnexpectedOutputError,
    UnknownSignalError,
    VerificationTimeoutError,
)
from verification.cocotb.reporting import (
    error_category,
    error_details,
    write_json,
)
from verification.cocotb.scoreboard import CompletedTransaction, ExpectedTransaction

from .wrapper_scoreboard import (
    INT24_MASK,
    WrapperScoreboard,
    int24_bytes,
)

UIO_OE_EXPECTED = 0xF0 | 0x0C  # 8'b1111_1100
CLOCK_PERIOD_NS = 10


def word_bytes(word: int) -> list[int]:
    """Return the eight host write bytes, least-significant byte first."""
    if isinstance(word, bool) or not isinstance(word, int):
        raise TypeError(f"word must be an int, not {type(word).__name__}")
    if not 0 <= word <= (1 << 64) - 1:
        raise ValueError(f"word {word} is outside 64-bit unsigned range")
    return [(word >> (8 * index)) & 0xFF for index in range(8)]


def _resolvable_int(handle: Any, name: str) -> int:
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


def _optional_int(handle: Any) -> int | None:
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


@dataclass(frozen=True)
class WrapperPins:
    """Resolved values of the wrapper interface at one phase point."""

    rst_n: int
    ena: int
    ui_in: int
    uio_in: int
    uo_out: int
    uio_out: int
    uio_oe: int

    @property
    def wr_en(self) -> int:
        return self.uio_in & 0x01

    @property
    def rd_en(self) -> int:
        return (self.uio_in >> 1) & 0x01

    @property
    def wr_ready(self) -> int:
        return (self.uio_out >> 2) & 0x01

    @property
    def rd_valid(self) -> int:
        return (self.uio_out >> 3) & 0x01

    @property
    def in_frame_start(self) -> int:
        return (self.uio_out >> 4) & 0x01

    @property
    def out_byte0(self) -> int:
        return (self.uio_out >> 5) & 0x01

    @property
    def core_in_ready_diag(self) -> int:
        return (self.uio_out >> 6) & 0x01

    @property
    def in_buf_valid_diag(self) -> int:
        return (self.uio_out >> 7) & 0x01

    @property
    def write_fire(self) -> bool:
        return bool(self.rst_n and self.ena and self.wr_en and self.wr_ready)

    @property
    def read_fire(self) -> bool:
        return bool(self.rst_n and self.ena and self.rd_en and self.rd_valid)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rst_n": self.rst_n,
            "ena": self.ena,
            "ui_in_hex": f"0x{self.ui_in:02x}",
            "uio_in_hex": f"0x{self.uio_in:02x}",
            "uo_out_hex": f"0x{self.uo_out:02x}",
            "uio_out_hex": f"0x{self.uio_out:02x}",
            "uio_oe_hex": f"0x{self.uio_oe:02x}",
        }


@dataclass(frozen=True)
class WrapperInternal:
    """White-box diagnostics used only by the directed wrapper tests."""

    wr_idx_q: int
    rd_idx_q: int
    in_buf_valid_q: int
    in_buf_q: int | None
    core_in_valid: int
    core_in_ready: int
    core_out_valid: int
    core_out_ready: int
    core_out_data: int | None
    core_stage1_valid: int
    core_stage2_valid: int
    core_advance: int
    core_fifo_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "wr_idx_q": self.wr_idx_q,
            "rd_idx_q": self.rd_idx_q,
            "in_buf_valid_q": self.in_buf_valid_q,
            "in_buf_q_hex": (
                "x" if self.in_buf_q is None else f"0x{self.in_buf_q:016x}"
            ),
            "core_in_valid": self.core_in_valid,
            "core_in_ready": self.core_in_ready,
            "core_out_valid": self.core_out_valid,
            "core_out_ready": self.core_out_ready,
            "core_out_data_hex": (
                "x" if self.core_out_data is None else f"0x{self.core_out_data:05x}"
            ),
            "core_stage1_valid": self.core_stage1_valid,
            "core_stage2_valid": self.core_stage2_valid,
            "core_advance": self.core_advance,
            "core_fifo_count": self.core_fifo_count,
        }


@dataclass
class WrapperCycleOutcome:
    cycle: int
    pre: WrapperPins
    post: WrapperPins
    pre_internal: WrapperInternal | None
    post_internal: WrapperInternal | None
    reset_edge: bool
    write_fire: bool
    write_byte: int
    read_fire: bool
    read_byte: int | None
    accepted: ExpectedTransaction | None
    completed: CompletedTransaction | None
    busy_write_attempt: bool


def sample_pins(dut: Any) -> WrapperPins:
    """Read the complete resolved 24-pin wrapper interface."""
    return WrapperPins(
        rst_n=_resolvable_int(dut.rst_n, "rst_n"),
        ena=_resolvable_int(dut.ena, "ena"),
        ui_in=_resolvable_int(dut.ui_in, "ui_in"),
        uio_in=_resolvable_int(dut.uio_in, "uio_in"),
        uo_out=_resolvable_int(dut.uo_out, "uo_out"),
        uio_out=_resolvable_int(dut.uio_out, "uio_out"),
        uio_oe=_resolvable_int(dut.uio_oe, "uio_oe"),
    )


def sample_internal(dut: Any) -> WrapperInternal:
    """Read the wrapper/core control signals and unreset data for diagnostics."""
    core = dut.u_core
    return WrapperInternal(
        wr_idx_q=_resolvable_int(dut.wr_idx_q, "wr_idx_q"),
        rd_idx_q=_resolvable_int(dut.rd_idx_q, "rd_idx_q"),
        in_buf_valid_q=_resolvable_int(dut.in_buf_valid_q, "in_buf_valid_q"),
        in_buf_q=_optional_int(dut.in_buf_q),
        core_in_valid=_resolvable_int(dut.core_in_valid, "core_in_valid"),
        core_in_ready=_resolvable_int(dut.core_in_ready, "core_in_ready"),
        core_out_valid=_resolvable_int(core.out_valid, "u_core.out_valid"),
        core_out_ready=_resolvable_int(dut.core_out_ready, "core_out_ready"),
        core_out_data=_optional_int(core.out_data),
        core_stage1_valid=_resolvable_int(core.stage1_valid, "u_core.stage1_valid"),
        core_stage2_valid=_resolvable_int(core.stage2_valid, "u_core.stage2_valid"),
        core_advance=_resolvable_int(core.advance, "u_core.advance"),
        core_fifo_count=_resolvable_int(
            core.u_output_fifo.count, "u_core.u_output_fifo.count"
        ),
    )


def runtime_info() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "cocotb": cocotb.__version__,
        "simulator": os.environ.get("PHASE6B_SIMULATOR", "icarus"),
        "simulator_version": os.environ.get("PHASE6B_SIMULATOR_VERSION", "unknown"),
    }


class WrapperHarness:
    """Cycle harness and pin-level protocol/scoreboard checks for the wrapper."""

    def __init__(
        self,
        dut: Any,
        fifo_depth: int = 4,
        *,
        scenario: str,
        seed: int | None = None,
        target_frames: int | None = None,
        observe_internal: bool = False,
        include_completion_history: bool = False,
    ) -> None:
        self.dut = dut
        self.fifo_depth = fifo_depth
        self.scenario = scenario
        self.seed = seed
        self.target_frames = target_frames
        self.observe_internal = observe_internal
        self.include_completion_history = include_completion_history
        self.scoreboard = WrapperScoreboard(fifo_depth)
        self.cycle = 0
        self.clock_task: Any = None
        self._started = False

        # Host-side byte phase, mirroring the wrapper pins by observed transfers.
        self.write_index = 0
        self.frame_bytes: list[int] = []
        self.read_index = 0
        self.result_bytes: list[int] = []

        self.reset_history: list[dict[str, Any]] = []
        self.completion_history: list[dict[str, Any]] = []
        self.completion_digest = hashlib.sha256()
        self.counters: dict[str, int] = {
            "write_offer_cycles": 0,
            "write_transfers": 0,
            "busy_write_attempts": 0,
            "read_offer_cycles": 0,
            "read_transfers": 0,
            "read_stall_cycles": 0,
            "read_bubble_cycles": 0,
            "ena_low_cycles": 0,
            "reset_edges": 0,
            "frames_accepted": 0,
            "frames_completed": 0,
            "reset_aborted_write_bytes": 0,
            "reset_aborted_read_bytes": 0,
        }
        self.checks: dict[str, int] = {
            "pin_contract_samples": 0,
            "uio_oe_constant_checks": 0,
            "output_x_state_samples": 0,
            "read_byte_value_checks": 0,
            "completed_frame_checks": 0,
        }
        self.test_metrics: dict[str, Any] = {}
        self._previous_post: WrapperPins | None = None

    # ------------------------------------------------------------------
    # Cycle infrastructure
    # ------------------------------------------------------------------
    async def start(self) -> None:
        if self._started:
            raise TestbenchInfrastructureError("harness.start called more than once")
        self.dut.rst_n.value = 0
        self.dut.ena.value = 0
        self.dut.ui_in.value = 0
        self.dut.uio_in.value = 0
        self.clock_task = cocotb.start_soon(
            Clock(self.dut.clk, CLOCK_PERIOD_NS, unit="ns").start()
        )
        await RisingEdge(self.dut.clk)
        await ReadOnly()
        pins = sample_pins(self.dut)
        self._check_sample_contract(pins, 0, 0, "initial-reset")
        if pins.uo_out != 0 or pins.uio_out != 0:
            raise InvariantViolationError(
                "initial reset did not leave the wrapper idle and masked",
                initial=pins.to_dict(),
            )
        self._started = True
        self._previous_post = pins

    def _check_sample_contract(
        self, pins: WrapperPins, write_index: int, read_index: int, phase: str
    ) -> None:
        self.checks["pin_contract_samples"] += 1
        if pins.uio_oe != UIO_OE_EXPECTED:
            raise ProtocolViolationError(
                "uio_oe is not the frozen constant 8'b1111_1100",
                phase=phase,
                cycle=self.cycle,
                pins=pins.to_dict(),
            )
        self.checks["uio_oe_constant_checks"] += 1
        if pins.uio_out & 0x03:
            raise ProtocolViolationError(
                "uio_out[1:0] are not constant zero",
                phase=phase,
                cycle=self.cycle,
                pins=pins.to_dict(),
            )
        expected_wr_ready = int(
            bool(pins.rst_n and pins.ena and not pins.in_buf_valid_diag)
        )
        if pins.wr_ready != expected_wr_ready:
            raise ProtocolViolationError(
                "wr_ready does not equal rst_n && ena && !in_buf_valid",
                phase=phase,
                cycle=self.cycle,
                pins=pins.to_dict(),
            )
        if not (pins.rst_n and pins.ena):
            if pins.wr_ready or pins.rd_valid:
                raise ProtocolViolationError(
                    "ready/valid pins are not masked while ena or rst_n is low",
                    phase=phase,
                    cycle=self.cycle,
                    pins=pins.to_dict(),
                )
            if pins.in_frame_start or pins.out_byte0:
                raise ProtocolViolationError(
                    "frame/byte status pins are not masked while ena or rst_n is low",
                    phase=phase,
                    cycle=self.cycle,
                    pins=pins.to_dict(),
                )
        if pins.in_frame_start != int(bool(pins.wr_ready and write_index == 0)):
            raise ProtocolViolationError(
                "in_frame_start does not match wr_ready and write byte phase",
                phase=phase,
                cycle=self.cycle,
                write_index=write_index,
                pins=pins.to_dict(),
            )
        if pins.out_byte0 != int(bool(pins.rd_valid and read_index == 0)):
            raise ProtocolViolationError(
                "out_byte0 does not match rd_valid and read byte phase",
                phase=phase,
                cycle=self.cycle,
                read_index=read_index,
                pins=pins.to_dict(),
            )

    def _check_read_byte(
        self, pins: WrapperPins, read_index: int, cycle: int, phase: str
    ) -> None:
        if not pins.rd_valid:
            return
        if not self.scoreboard.pending:
            raise UnexpectedOutputError(
                "rd_valid is high with no accepted frame pending",
                phase=phase,
                cycle=cycle,
                pins=pins.to_dict(),
                accounting=self.scoreboard.accounting.snapshot(),
            )
        transaction = self.scoreboard.pending[0]
        expected_bytes = int24_bytes(transaction.expected)
        if read_index not in (0, 1, 2):
            raise TestbenchInfrastructureError(
                "read byte phase is outside 0..2", read_index=read_index, cycle=cycle
            )
        expected_byte = expected_bytes[read_index]
        if pins.uo_out != expected_byte:
            raise ProtocolViolationError(
                "exposed result byte is not the expected reference-model byte",
                phase=phase,
                cycle=cycle,
                read_index=read_index,
                expected_byte=expected_byte,
                observed_byte=pins.uo_out,
                tx_id=transaction.tx_id,
                expected_result=transaction.expected,
                pins=pins.to_dict(),
            )
        self.checks["read_byte_value_checks"] += 1

    async def step(
        self,
        *,
        ena: bool = True,
        rst_n: bool = True,
        wr_en: bool = False,
        ui_in: int = 0,
        rd_en: bool = False,
        reserved_uio: int = 0,
        observe_internal: bool | None = None,
    ) -> WrapperCycleOutcome:
        """Drive on the falling edge, transfer on the rising edge, sample both."""
        if not self._started:
            raise TestbenchInfrastructureError("harness.step called before start")
        internal = self.observe_internal if observe_internal is None else observe_internal

        await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = int(bool(rst_n))
        self.dut.ena.value = int(bool(ena))
        self.dut.ui_in.value = int(ui_in) & 0xFF
        self.dut.uio_in.value = (
            ((int(reserved_uio) & 0x3F) << 2)
            | (int(bool(rd_en)) << 1)
            | int(bool(wr_en))
        )

        await ReadOnly()
        pre = sample_pins(self.dut)
        pre_internal = sample_internal(self.dut) if internal else None

        await RisingEdge(self.dut.clk)
        await ReadOnly()
        post = sample_pins(self.dut)
        post_internal = sample_internal(self.dut) if internal else None

        self.cycle += 1
        cycle = self.cycle
        self._check_sample_contract(pre, self.write_index, self.read_index, "pre")
        self._check_read_byte(pre, self.read_index, cycle, "pre")
        self.checks["output_x_state_samples"] += 1

        write_fire = pre.write_fire
        read_fire = pre.read_fire
        write_byte = pre.ui_in
        read_byte: int | None = pre.uo_out if read_fire else None
        accepted: ExpectedTransaction | None = None
        completed: CompletedTransaction | None = None
        reset_edge = pre.rst_n == 0
        if pre.wr_en:
            self.counters["write_offer_cycles"] += 1
        if pre.rd_en:
            self.counters["read_offer_cycles"] += 1
        if pre.ena == 0:
            self.counters["ena_low_cycles"] += 1

        if reset_edge:
            outstanding_before = self.scoreboard.outstanding
            flushed = self.scoreboard.flush(cycle)
            bytes_before = self.write_index
            read_before = self.read_index
            self.counters["reset_edges"] += 1
            self.counters["reset_aborted_write_bytes"] += bytes_before
            self.counters["reset_aborted_read_bytes"] += read_before
            self.reset_history.append(
                {
                    "cycle": cycle,
                    "bytes_written_before_reset": bytes_before,
                    "read_bytes_before_reset": read_before,
                    "outstanding_before": outstanding_before,
                    "flushed_frames": len(flushed),
                }
            )
            self.write_index = 0
            self.frame_bytes = []
            self.read_index = 0
            self.result_bytes = []
        else:
            if pre.rd_en and not pre.rd_valid:
                self.counters["read_bubble_cycles"] += 1
            if pre.rd_valid and not pre.rd_en:
                self.counters["read_stall_cycles"] += 1
            if pre.wr_en and not pre.wr_ready:
                self.counters["busy_write_attempts"] += 1

            if read_fire:
                self.result_bytes.append(pre.uo_out)
                self.read_index += 1
                self.counters["read_transfers"] += 1
                if self.read_index == 3:
                    raw_int24 = (
                        self.result_bytes[0]
                        | (self.result_bytes[1] << 8)
                        | (self.result_bytes[2] << 16)
                    )
                    completed = self.scoreboard.complete_read(raw_int24, cycle)
                    self.counters["frames_completed"] += 1
                    self.checks["completed_frame_checks"] += 1
                    expected_hex = f"0x{completed.transaction.expected & ((1 << 24) - 1):06x}"
                    raw_hex = f"0x{raw_int24:06x}"
                    record = {
                        "tx_id": completed.transaction.tx_id,
                        "input_word_hex": f"0x{completed.transaction.input_word:016x}",
                        "expected": completed.transaction.expected,
                        "actual": completed.actual,
                        "read_bytes_hex": [f"0x{value:02x}" for value in self.result_bytes],
                        "raw_int24_hex": raw_hex,
                        "expected_int24_hex": expected_hex,
                        "accepted_cycle": completed.transaction.accepted_cycle,
                        "completed_cycle": completed.completed_cycle,
                        "latency_cycles": completed.latency_cycles,
                    }
                    self.completion_history.append(record)
                    self.completion_digest.update(
                        (
                            f"{record['tx_id']}:{record['input_word_hex']}:"
                            f"{record['expected']}:{record['actual']}:{raw_hex}\n"
                        ).encode("ascii")
                    )
                    self.read_index = 0
                    self.result_bytes = []

            if write_fire:
                self.frame_bytes.append(write_byte)
                self.write_index += 1
                self.counters["write_transfers"] += 1
                if self.write_index == 8:
                    word = 0
                    for index, byte in enumerate(self.frame_bytes):
                        word |= byte << (8 * index)
                    accepted = self.scoreboard.accept_frame(word, cycle)
                    self.counters["frames_accepted"] += 1
                    self.write_index = 0
                    self.frame_bytes = []

        # The post-edge pins must satisfy the same combinational contract using
        # the state reached after the sampled edge.
        self._check_sample_contract(post, self.write_index, self.read_index, "post")
        self._check_read_byte(post, self.read_index, cycle, "post")
        self.checks["output_x_state_samples"] += 1

        if reset_edge:
            if post.uio_out != 0 or post.uo_out != 0:
                raise InvariantViolationError(
                    "post-reset wrapper pins are not completely quiescent",
                    cycle=cycle,
                    post=post.to_dict(),
                )

        outcome = WrapperCycleOutcome(
            cycle=cycle,
            pre=pre,
            post=post,
            pre_internal=pre_internal,
            post_internal=post_internal,
            reset_edge=reset_edge,
            write_fire=write_fire,
            write_byte=write_byte,
            read_fire=read_fire,
            read_byte=read_byte,
            accepted=accepted,
            completed=completed,
            busy_write_attempt=bool(pre.wr_en and not pre.wr_ready),
        )
        self._previous_post = post
        return outcome

    def finalize(self) -> None:
        """Require complete drain, clean host byte phases and account equality."""
        self.scoreboard.finalize_drained()
        if self.write_index != 0 or self.read_index != 0:
            raise InvariantViolationError(
                "test ended with an incomplete host write or read phase",
                write_index=self.write_index,
                read_index=self.read_index,
            )
        if self.scoreboard.accounting.accepted != self.counters["frames_accepted"]:
            raise TestbenchInfrastructureError(
                "frame acceptance accounting disagrees with scoreboard",
                scoreboard=self.scoreboard.snapshot(),
                counters=dict(self.counters),
            )
        if self.scoreboard.accounting.completed != self.counters["frames_completed"]:
            raise TestbenchInfrastructureError(
                "frame completion accounting disagrees with scoreboard",
                scoreboard=self.scoreboard.snapshot(),
                counters=dict(self.counters),
            )

    # ------------------------------------------------------------------
    # Result payloads
    # ------------------------------------------------------------------
    def _base_payload(self, status: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": 1,
            "phase": "Phase 6B wrapper DV",
            "scenario": self.scenario,
            "status": status,
            "fifo_depth": self.fifo_depth,
            "seed": self.seed,
            "target_frames": self.target_frames,
            "cycles": self.cycle,
            "scoreboard": self.scoreboard.snapshot(),
            "counters": dict(self.counters),
            "checks": dict(self.checks),
            "reset_events": self.reset_history,
            "completion_count": len(self.completion_history),
            "completion_sequence_sha256": self.completion_digest.hexdigest(),
            "test_metrics": self.test_metrics,
            "runtime": runtime_info(),
        }
        if self.include_completion_history:
            payload["completion_history"] = self.completion_history
        return payload

    def result_payload(self, status: str) -> dict[str, Any]:
        payload = self._base_payload(status)
        if status == "PASS":
            payload["error_counts"] = {
                "arithmetic": 0,
                "ordering": 0,
                "protocol": 0,
                "x_state": 0,
                "simulation": 0,
            }
        return payload

    def state_snapshot(self) -> dict[str, Any]:
        return {
            "cycle": self.cycle,
            "scoreboard": self.scoreboard.snapshot(),
            "counters": dict(self.counters),
            "checks": dict(self.checks),
            "write_index": self.write_index,
            "read_index": self.read_index,
            "frame_bytes_hex": [f"0x{value:02x}" for value in self.frame_bytes],
            "result_bytes_hex": [f"0x{value:02x}" for value in self.result_bytes],
            "last_post": (
                self._previous_post.to_dict() if self._previous_post is not None else None
            ),
            "reset_history": self.reset_history,
            "test_metrics": self.test_metrics,
        }


async def execute_wrapper_test(
    dut: Any,
    *,
    scenario: str,
    body: Callable[[WrapperHarness], Awaitable[None]],
    observe_internal: bool = False,
    include_completion_history: bool = False,
) -> WrapperHarness:
    """Create, run, record, and re-raise errors from one wrapper cocotb test."""
    depth = int(os.environ.get("PHASE6B_FIFO_DEPTH", "4"))
    seed_text = os.environ.get("PHASE6B_SEED")
    seed = int(seed_text) if seed_text is not None else None
    target_text = os.environ.get("PHASE6B_TARGET_FRAMES")
    target = int(target_text) if target_text is not None else None
    result_path = os.environ.get("PHASE6B_RESULT_FILE")
    failure_path = os.environ.get("PHASE6B_FAILURE_FILE")

    harness = WrapperHarness(
        dut,
        depth,
        scenario=scenario,
        seed=seed,
        target_frames=target,
        observe_internal=observe_internal,
        include_completion_history=include_completion_history,
    )

    try:
        await harness.start()
        await body(harness)
        harness.finalize()
    except Exception as error:
        if result_path:
            payload = harness._base_payload("FAIL")
            payload["error_category"] = error_category(error)
            payload["error"] = error_details(error)
            write_json(result_path, payload)
        if failure_path:
            write_json(
                failure_path,
                {
                    "schema": 1,
                    "status": "FAIL",
                    "scenario": scenario,
                    "fifo_depth": depth,
                    "seed": seed,
                    "target_frames": target,
                    "error_category": error_category(error),
                    "error": error_details(error),
                    "harness_state": harness.state_snapshot(),
                },
            )
        raise
    else:
        if result_path:
            write_json(result_path, harness.result_payload("PASS"))
        return harness
