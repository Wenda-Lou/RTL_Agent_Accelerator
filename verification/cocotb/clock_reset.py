"""Clock and reset helpers for cocotb tests."""

from __future__ import annotations

from typing import Any

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge


def initialize_idle_signals(dut: Any) -> None:
    """Set an inactive reset and idle stream controls before starting the clock."""
    dut.rst_n.value = 0
    dut.in_valid.value = 0
    dut.in_data.value = 0
    dut.out_ready.value = 0


def start_clock(dut: Any, period_ns: float = 10) -> cocotb.task.Task[None]:
    """Start the single clock used by all Phase 2 tests."""
    return cocotb.start_soon(Clock(dut.clk, period_ns, unit="ns").start())


async def wait_for_initial_reset_edge(dut: Any) -> None:
    """Wait for the first clock edge so synchronous state becomes defined."""
    await RisingEdge(dut.clk)
    await ReadOnly()
