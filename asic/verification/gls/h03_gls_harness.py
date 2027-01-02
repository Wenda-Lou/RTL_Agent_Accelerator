"""Pure pin-level cocotb harness for the frozen H-03 post-route netlist.

Every observation made here is one of the wrapper's top-level 24-pin contract
signals (``clk``, ``ena``, ``rst_n``, ``ui_in``, ``uio_in``, ``uo_out``,
``uio_out``, ``uio_oe``).  No hierarchical DUT probe is read.  Arithmetic and
frame-order expectations come from the independent reference model in
``reference/siliconpilot_ref``.

The timing methodology deliberately drives inputs on the falling edge and
samples all outputs 0.5 ns before the following rising edge.  This gives the
annotated post-route paths almost a full 20 ns cycle to settle while still
holding inputs stable for 9.5 ns before the capture edge.  It avoids
simultaneous input and clock edge changes in the SDF simulation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

from asic.verification.cocotb.wrapper_scoreboard import WrapperScoreboard, int24_bytes

CLOCK_PERIOD_NS = 20.0
INPUT_DRIVE_NS = CLOCK_PERIOD_NS / 2.0
SAMPLE_DELAY_NS = INPUT_DRIVE_NS - 0.5
UIO_OE_EXPECTED = 0xFC
FIFO_DEPTH = 4
CAPACITY_LIMIT = FIFO_DEPTH + 2


class GlsError(AssertionError):
    """Base class for GLS testbench failures."""


class GlsXError(GlsError):
    """An output carried X/Z in a strict 4-state check."""


class GlsProtocolError(GlsError):
    """A pin-level protocol invariant was violated."""


class GlsArithmeticError(GlsError):
    """A result byte disagreed with the independent reference model."""


class GlsTimeoutError(GlsError):
    """A bounded pin-level wait timed out."""


@dataclass(frozen=True)
class GlsPins:
    """Resolved top-level wrapper pins at one sampling point."""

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
    def in_buf_valid_diag(self) -> int:
        return (self.uio_out >> 7) & 0x01

    def to_dict(self) -> dict[str, Any]:
        return {
            "rst_n": self.rst_n,
            "ena": self.ena,
            "ui_in": f"0x{self.ui_in:02x}",
            "uio_in": f"0x{self.uio_in:02x}",
            "uo_out": f"0x{self.uo_out:02x}",
            "uio_out": f"0x{self.uio_out:02x}",
            "uio_oe": f"0x{self.uio_oe:02x}",
        }


@dataclass(frozen=True)
class GlsCycleOutcome:
    cycle: int
    pins: GlsPins
    rst_n: int
    ena: int
    wr_en: int
    rd_en: int
    write_fire: bool
    read_fire: bool
    write_byte: int | None
    read_byte: int | None
    busy_write_attempt: bool
    reset_edge: bool
    accepted: Any | None
    completed: dict[str, Any] | None


def _is_resolvable(value: Any) -> bool:
    flag = getattr(value, "is_resolvable", None)
    if flag is None:
        return True
    return bool(flag() if callable(flag) else flag)


def word_bytes(word: int) -> list[int]:
    return [(int(word) >> (8 * index)) & 0xFF for index in range(8)]


class H03GlsHarness:
    """Cycle-accurate, black-box pin harness for the H-03 gate-level netlist."""

    def __init__(self, dut: Any) -> None:
        self.dut = dut
        self.cycle = 0
        self._started = False
        self._at_falling = False
        self._clock_task: Any = None
        self.scoreboard = WrapperScoreboard(FIFO_DEPTH)

        self.write_index = 0
        self.frame_bytes: list[int] = []
        self.read_index = 0
        self.result_bytes: list[int] = []
        self.last_completion: dict[str, Any] | None = None
        self.last_completion_sequence = 0

        self.xz_errors = 0
        self.xz_failures: list[dict[str, Any]] = []
        self.startup_pre_reset: dict[str, Any] = {}
        self.startup_reset_locked: dict[str, Any] = {}
        self.startup_reset_release: dict[str, Any] = {}

        self.counters: dict[str, int] = {
            "cycles": 0,
            "write_offer_cycles": 0,
            "read_offer_cycles": 0,
            "write_transfers": 0,
            "read_transfers": 0,
            "frames_accepted": 0,
            "frames_completed": 0,
            "read_bubble_cycles": 0,
            "read_stall_cycles": 0,
            "busy_write_attempts": 0,
            "write_bubble_cycles": 0,
            "ena_low_cycles": 0,
            "reserved_nonzero_cycles": 0,
            "reset_edges": 0,
            "reset_aborted_write_bytes": 0,
            "reset_aborted_read_bytes": 0,
            "reset_flushed_frames": 0,
        }
        self.checks: dict[str, int] = {
            "resolved_output_samples": 0,
            "constant_output_checks": 0,
            "status_pin_checks": 0,
            "read_byte_checks": 0,
            "masked_zero_checks": 0,
            "reset_locked_checks": 0,
            "pre_reset_constant_checks": 0,
        }

    # ------------------------------------------------------------------
    # Pin access helpers
    # ------------------------------------------------------------------
    def _drive(
        self,
        *,
        rst_n: bool,
        ena: bool,
        wr_en: bool,
        rd_en: bool,
        ui_in: int,
        reserved: int,
    ) -> None:
        self.dut.rst_n.value = int(bool(rst_n))
        self.dut.ena.value = int(bool(ena))
        self.dut.ui_in.value = int(ui_in) & 0xFF
        self.dut.uio_in.value = (
            ((int(reserved) & 0x3F) << 2)
            | (int(bool(rd_en)) << 1)
            | int(bool(wr_en))
        )

    def _output_handle(self, name: str) -> Any:
        return getattr(self.dut, name)

    def _read_resolved_output(self, name: str) -> int:
        handle = self._output_handle(name)
        value = handle.value
        if not _is_resolvable(value):
            self.xz_errors += 1
            self.xz_failures.append(
                {"signal": name, "value": str(value), "phase": "output-sample"}
            )
            raise GlsXError(f"{name} contains X/Z: {value}")
        try:
            return int(value)
        except (TypeError, ValueError) as error:
            self.xz_errors += 1
            self.xz_failures.append(
                {"signal": name, "value": str(value), "phase": "output-sample"}
            )
            raise GlsXError(f"{name} could not be sampled as 0/1: {value}") from error

    def _sample_outputs(self) -> tuple[int, int, int]:
        uo_out = self._read_resolved_output("uo_out")
        uio_out = self._read_resolved_output("uio_out")
        uio_oe = self._read_resolved_output("uio_oe")
        self.checks["resolved_output_samples"] += 1
        return uo_out, uio_out, uio_oe

    def _sample_resolved(self) -> GlsPins:
        uo_out, uio_out, uio_oe = self._sample_outputs()
        return GlsPins(
            rst_n=int(self.dut.rst_n.value),
            ena=int(self.dut.ena.value),
            ui_in=int(self.dut.ui_in.value),
            uio_in=int(self.dut.uio_in.value),
            uo_out=uo_out,
            uio_out=uio_out,
            uio_oe=uio_oe,
        )

    def _raw_outputs(self) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for name in ("uo_out", "uio_out", "uio_oe"):
            value = getattr(self.dut, name).value
            result[name] = {
                "value": str(value),
                "resolvable": _is_resolvable(value),
            }
        return result

    def _check_change_constants(self, uio_out: int, uio_oe: int, phase: str) -> None:
        self.checks["constant_output_checks"] += 1
        if uio_oe != UIO_OE_EXPECTED:
            raise GlsProtocolError(
                f"{phase}: uio_oe is 0x{uio_oe:02x}, expected 0xfc"
            )
        if uio_out & 0x03:
            raise GlsProtocolError(
                f"{phase}: uio_out[1:0] is not constant zero (uio_out=0x{uio_out:02x})"
            )

    # ------------------------------------------------------------------
    # Startup and reset
    # ------------------------------------------------------------------
    def _capture_initial_power_on(self) -> None:
        raw = self._raw_outputs()
        oe = self._read_resolved_output("uio_oe")
        uio_out_value = self._output_handle("uio_out").value
        low_bits = uio_out_value[1:0]
        if not _is_resolvable(low_bits):
            self.xz_errors += 1
            self.xz_failures.append(
                {
                    "signal": "uio_out[1:0]",
                    "value": str(uio_out_value),
                    "phase": "power-on-pre-reset",
                }
            )
            raise GlsXError(
                f"uio_out[1:0] contains X/Z before reset: {uio_out_value}"
            )
        low_bits_int = int(low_bits)
        self.checks["constant_output_checks"] += 1
        if oe != UIO_OE_EXPECTED:
            raise GlsProtocolError(
                f"power-on-pre-reset: uio_oe is 0x{oe:02x}, expected 0xfc"
            )
        if low_bits_int != 0:
            raise GlsProtocolError(
                "power-on-pre-reset: uio_out[1:0] is not constant zero "
                f"(uio_out={uio_out_value})"
            )
        self.checks["pre_reset_constant_checks"] += 1
        self.startup_pre_reset = {
            "description": (
                "Power-on sample 2 ns after clock start and before the first "
                "synchronous reset edge. Only constant-output safety is required "
                "here; state-dependent outputs may be X until reset."
            ),
            "raw_outputs": raw,
            "uio_oe": f"0x{oe:02x}",
            "uio_out_low_bits": low_bits_int,
            "constant_checks_passed": True,
            "unresolved_signals": sorted(
                name for name, item in raw.items() if not item["resolvable"]
            ),
        }

    def _capture_reset_locked(self) -> None:
        pins = self._sample_resolved()
        self.checks["reset_locked_checks"] += 1
        self._check_change_constants(pins.uio_out, pins.uio_oe, "reset-locked")
        if pins.uo_out != 0 or pins.uio_out != 0:
            raise GlsProtocolError(
                "reset-locked outputs are not quiescent: "
                f"uo_out=0x{pins.uo_out:02x}, uio_out=0x{pins.uio_out:02x}"
            )
        for name, value in (
            ("wr_ready", pins.wr_ready),
            ("rd_valid", pins.rd_valid),
            ("in_frame_start", pins.in_frame_start),
            ("out_byte0", pins.out_byte0),
        ):
            if value != 0:
                raise GlsProtocolError(
                    f"reset-locked {name} is {value}, expected 0"
                )
        self.startup_reset_locked = {
            "pins": pins.to_dict(),
            "all_outputs_resolved": True,
            "quiescent": True,
        }

    async def start(self) -> None:
        """Start the 20 ns clock, assert reset through two edges, then release."""
        if self._started:
            raise GlsError("harness.start() called twice")
        self._drive(
            rst_n=0, ena=0, wr_en=False, rd_en=False, ui_in=0, reserved=0
        )
        self._clock_task = cocotb.start_soon(
            Clock(self.dut.clk, CLOCK_PERIOD_NS, unit="ns").start(start_high=False)
        )
        await Timer(2.0, unit="ns")
        await ReadOnly()
        self._capture_initial_power_on()

        # First synchronous reset edge, then keep reset asserted for a second
        # edge so that the locked-output check has more than a half-cycle of
        # settle time even at the slow corner.
        await RisingEdge(self.dut.clk)
        await FallingEdge(self.dut.clk)
        self._drive(
            rst_n=0, ena=1, wr_en=False, rd_en=False, ui_in=0, reserved=0
        )
        await Timer(SAMPLE_DELAY_NS, unit="ns")
        await ReadOnly()
        self._capture_reset_locked()
        await RisingEdge(self.dut.clk)
        self.counters["reset_edges"] += 2
        await FallingEdge(self.dut.clk)

        self.scoreboard = WrapperScoreboard(FIFO_DEPTH)
        self._started = True
        self._at_falling = True
        outcome = await self.step(
            rst_n=1,
            ena=0,
            wr_en=False,
            rd_en=False,
            ui_in=0,
            reserved=0,
            phase="reset-release",
        )
        self.startup_reset_release = {
            "pins": outcome.pins.to_dict(),
            "all_outputs_resolved": True,
        }

    async def begin_scenario(self, *, name: str) -> None:
        """Reset the design, flush any old scoreboard, and start a fresh queue."""
        if not self._started:
            raise GlsError("begin_scenario() called before start()")
        await self.step(
            rst_n=0,
            ena=1,
            wr_en=False,
            rd_en=False,
            ui_in=0,
            reserved=0,
            phase=f"{name}:pre-reset",
        )
        await self.step(
            rst_n=1,
            ena=1,
            wr_en=False,
            rd_en=False,
            ui_in=0,
            reserved=0,
            phase=f"{name}:reset-release",
        )
        self.scoreboard = WrapperScoreboard(FIFO_DEPTH)
        self.write_index = 0
        self.frame_bytes = []
        self.read_index = 0
        self.result_bytes = []
        self.last_completion = None

    # ------------------------------------------------------------------
    # Cycle step and pin-level protocol checks
    # ------------------------------------------------------------------
    def _validate_pre_edge(
        self,
        pins: GlsPins,
        *,
        wr_en: bool,
        rd_en: bool,
        phase: str,
    ) -> None:
        self._check_change_constants(pins.uio_out, pins.uio_oe, phase)
        self.checks["status_pin_checks"] += 1

        expected_in_frame_start = int(bool(pins.wr_ready and self.write_index == 0))
        if pins.in_frame_start != expected_in_frame_start:
            raise GlsProtocolError(
                f"{phase}: in_frame_start={pins.in_frame_start}, expected "
                f"{expected_in_frame_start} (wr_ready={pins.wr_ready}, "
                f"write_index={self.write_index})"
            )
        expected_out_byte0 = int(bool(pins.rd_valid and self.read_index == 0))
        if pins.out_byte0 != expected_out_byte0:
            raise GlsProtocolError(
                f"{phase}: out_byte0={pins.out_byte0}, expected "
                f"{expected_out_byte0} (rd_valid={pins.rd_valid}, "
                f"read_index={self.read_index})"
            )

        if not pins.rst_n or not pins.ena:
            if pins.wr_ready or pins.rd_valid:
                raise GlsProtocolError(
                    f"{phase}: ready/valid not masked while "
                    f"rst_n={pins.rst_n}, ena={pins.ena}"
                )
        if pins.rd_valid and self.scoreboard.outstanding == 0:
            raise GlsProtocolError(
                f"{phase}: rd_valid is high with no accepted frame pending"
            )

        if pins.rd_valid:
            expected = int24_bytes(self.scoreboard.pending[0].expected)
            if self.read_index >= len(expected):
                raise GlsProtocolError(
                    f"{phase}: read_index {self.read_index} outside 0..2"
                )
            if pins.uo_out != expected[self.read_index]:
                raise GlsArithmeticError(
                    f"{phase}: uo_out=0x{pins.uo_out:02x}, expected "
                    f"0x{expected[self.read_index]:02x} for read byte "
                    f"{self.read_index} of tx "
                    f"{self.scoreboard.pending[0].tx_id}"
                )
            self.checks["read_byte_checks"] += 1
        elif pins.rst_n and pins.ena:
            # With reset and ena asserted, rd_valid is exactly core_out_valid.
            # A zero core_out_valid must mask the unreset FIFO data to zero.
            if pins.uo_out != 0:
                raise GlsProtocolError(
                    f"{phase}: uo_out=0x{pins.uo_out:02x} while rd_valid is low"
                )
            self.checks["masked_zero_checks"] += 1

        if wr_en and not pins.wr_ready and pins.rst_n and pins.ena:
            self.counters["busy_write_attempts"] += 1
        if pins.rd_valid and not rd_en:
            self.counters["read_stall_cycles"] += 1
        if rd_en and not pins.rd_valid and pins.rst_n and pins.ena:
            self.counters["read_bubble_cycles"] += 1

    async def step(
        self,
        *,
        rst_n: bool = True,
        ena: bool = True,
        wr_en: bool = False,
        rd_en: bool = False,
        ui_in: int = 0,
        reserved: int = 0,
        phase: str = "cycle",
    ) -> GlsCycleOutcome:
        """Drive one full cycle, check pins before the capture edge, then update."""
        if not self._started:
            raise GlsError("step() called before start()")

        if not self._at_falling:
            await FallingEdge(self.dut.clk)
        self._at_falling = False

        self._drive(
            rst_n=rst_n,
            ena=ena,
            wr_en=wr_en,
            rd_en=rd_en,
            ui_in=ui_in,
            reserved=reserved,
        )
        if wr_en:
            self.counters["write_offer_cycles"] += 1
        if rd_en:
            self.counters["read_offer_cycles"] += 1
        if not ena:
            self.counters["ena_low_cycles"] += 1
        if int(reserved) & 0x3F:
            self.counters["reserved_nonzero_cycles"] += 1
        if not wr_en and self.write_index > 0:
            self.counters["write_bubble_cycles"] += 1

        await Timer(SAMPLE_DELAY_NS, unit="ns")
        await ReadOnly()
        pins = self._sample_resolved()
        self._validate_pre_edge(pins, wr_en=wr_en, rd_en=rd_en, phase=phase)

        write_fire = bool(wr_en and pins.wr_ready)
        read_fire = bool(rd_en and pins.rd_valid)
        accepted = None
        completed: dict[str, Any] | None = None
        write_byte = pins.ui_in if write_fire else None
        read_byte = pins.uo_out if read_fire else None
        reset_edge = not bool(rst_n)

        await RisingEdge(self.dut.clk)
        self.cycle += 1
        cycle = self.cycle
        self.counters["cycles"] += 1

        if reset_edge:
            abandoned_write = self.write_index
            abandoned_read = self.read_index
            flushed = self.scoreboard.flush(cycle, reason="reset")
            self.counters["reset_edges"] += 1
            self.counters["reset_aborted_write_bytes"] += abandoned_write
            self.counters["reset_aborted_read_bytes"] += abandoned_read
            self.counters["reset_flushed_frames"] += len(flushed)
            self.write_index = 0
            self.frame_bytes = []
            self.read_index = 0
            self.result_bytes = []
        else:
            if read_fire:
                self.result_bytes.append(pins.uo_out)
                self.read_index += 1
                self.counters["read_transfers"] += 1
                if self.read_index == 3:
                    raw_int24 = (
                        self.result_bytes[0]
                        | (self.result_bytes[1] << 8)
                        | (self.result_bytes[2] << 16)
                    )
                    completed_tx = self.scoreboard.complete_read(raw_int24, cycle)
                    self.counters["frames_completed"] += 1
                    self.last_completion_sequence += 1
                    completed = {
                        "tx_id": completed_tx.transaction.tx_id,
                        "input_word": f"0x{completed_tx.transaction.input_word:016x}",
                        "expected": completed_tx.transaction.expected,
                        "actual": completed_tx.actual,
                        "raw_int24": f"0x{raw_int24:06x}",
                        "read_bytes": list(self.result_bytes),
                        "latency_cycles": completed_tx.latency_cycles,
                        "cycle": cycle,
                    }
                    self.last_completion = completed
                    self.read_index = 0
                    self.result_bytes = []

            if write_fire:
                self.frame_bytes.append(pins.ui_in)
                self.write_index += 1
                self.counters["write_transfers"] += 1
                if self.write_index == 8:
                    word = 0
                    for index, byte in enumerate(self.frame_bytes):
                        word |= int(byte) << (8 * index)
                    accepted = self.scoreboard.accept_frame(word, cycle)
                    self.counters["frames_accepted"] += 1
                    self.write_index = 0
                    self.frame_bytes = []

        return GlsCycleOutcome(
            cycle=cycle,
            pins=pins,
            rst_n=int(bool(rst_n)),
            ena=int(bool(ena)),
            wr_en=int(bool(wr_en)),
            rd_en=int(bool(rd_en)),
            write_fire=write_fire,
            read_fire=read_fire,
            write_byte=write_byte,
            read_byte=read_byte,
            busy_write_attempt=bool(
                wr_en and not pins.wr_ready and rst_n and ena
            ),
            reset_edge=reset_edge,
            accepted=accepted,
            completed=completed,
        )

    # ------------------------------------------------------------------
    # Pin-level transfer helpers
    # ------------------------------------------------------------------
    async def write_bytes(
        self,
        data: list[int] | tuple[int, ...],
        *,
        reserved: int = 0,
        ena: bool = True,
        limit: int = 512,
        phase: str = "write",
    ) -> list[int]:
        accepted_bytes: list[int] = []
        for byte in data:
            for _ in range(limit):
                outcome = await self.step(
                    rst_n=True,
                    ena=ena,
                    wr_en=True,
                    rd_en=False,
                    ui_in=int(byte) & 0xFF,
                    reserved=reserved,
                    phase=phase,
                )
                if outcome.write_fire:
                    accepted_bytes.append(int(byte) & 0xFF)
                    break
            else:
                raise GlsTimeoutError(
                    f"{phase}: byte 0x{int(byte) & 0xFF:02x} was not accepted "
                    f"within {limit} cycles"
                )
        return accepted_bytes

    async def write_frame(
        self,
        word: int,
        *,
        reserved: int = 0,
        phase: str = "write-frame",
    ) -> list[int]:
        if self.write_index != 0:
            raise GlsError(
                f"write_frame requires a fresh byte phase; write_index={self.write_index}"
            )
        return await self.write_bytes(
            word_bytes(word), reserved=reserved, phase=phase
        )

    async def read_bytes(
        self, count: int, *, limit: int = 1024, phase: str = "read"
    ) -> list[int]:
        bytes_read: list[int] = []
        for _ in range(count):
            for _ in range(limit):
                outcome = await self.step(
                    rst_n=True,
                    ena=True,
                    wr_en=False,
                    rd_en=True,
                    ui_in=0,
                    reserved=0,
                    phase=phase,
                )
                if outcome.read_fire:
                    bytes_read.append(outcome.pins.uo_out)
                    break
            else:
                raise GlsTimeoutError(
                    f"{phase}: result byte was not accepted within {limit} cycles"
                )
        return bytes_read

    async def read_frame(
        self, *, limit: int = 1024, phase: str = "read-frame"
    ) -> dict[str, Any]:
        if self.read_index != 0:
            raise GlsError(
                f"read_frame requires a fresh read phase; read_index={self.read_index}"
            )
        await self.read_bytes(3, limit=limit, phase=phase)
        if self.last_completion is None:
            raise GlsError("read_frame finished without a completion record")
        return self.last_completion

    async def wait_for_rd_valid(
        self, *, limit: int = 1024, phase: str = "wait-valid"
    ) -> GlsCycleOutcome:
        for _ in range(limit):
            outcome = await self.step(
                rst_n=True,
                ena=True,
                wr_en=False,
                rd_en=False,
                ui_in=0,
                reserved=0,
                phase=phase,
            )
            if outcome.pins.rd_valid:
                return outcome
        raise GlsTimeoutError(
            f"{phase}: rd_valid was not observed within {limit} cycles"
        )

    async def drain_and_check(self, *, phase: str = "drain") -> GlsCycleOutcome:
        while self.scoreboard.outstanding > 0:
            await self.read_frame(phase=phase)
        outcome = await self.step(
            rst_n=True,
            ena=True,
            wr_en=False,
            rd_en=True,
            ui_in=0,
            reserved=0,
            phase=f"{phase}:quiescent",
        )
        if outcome.pins.rd_valid or outcome.pins.uo_out != 0:
            raise GlsProtocolError(
                f"{phase}: ghost output after drain: "
                f"rd_valid={outcome.pins.rd_valid}, uo_out=0x{outcome.pins.uo_out:02x}"
            )
        return outcome

    def counters_snapshot(self) -> dict[str, int]:
        return dict(self.counters)

    def evidence(self) -> dict[str, Any]:
        return {
            "interface": (
                "chip top pins only: clk, ena, rst_n, ui_in, uio_in, "
                "uo_out, uio_out, uio_oe; no hierarchical internal probes"
            ),
            "clock_period_ns": CLOCK_PERIOD_NS,
            "input_drive_phase": "falling edge",
            "output_sample_phase": "0.5 ns before the following rising edge",
            "counter_snapshot": dict(self.counters),
            "check_counts": dict(self.checks),
            "xz_error_count": self.xz_errors,
            "xz_failures": list(self.xz_failures),
            "startup_pre_reset": dict(self.startup_pre_reset),
            "startup_reset_locked": dict(self.startup_reset_locked),
            "startup_reset_release": dict(self.startup_reset_release),
            "max_host_reachable_frames": CAPACITY_LIMIT,
        }
