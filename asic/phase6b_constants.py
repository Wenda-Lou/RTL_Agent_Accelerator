"""Shared frozen constants for the Phase 6B wrapper DV and formal evidence."""

from __future__ import annotations

from verification.cocotb.metadata import BASELINE_RTL_SHA256

PHASE6B_SCHEMA = 1
PHASE6B_STAGE = "Phase 6B wrapper pin-level DV and wrapper formal"
D09_DECISION = "D-09-A4"
D10_STATUS = "OPEN"
FIFO_DEPTH = 4
UIO_OE_HEX = 0xFC
UIO_OE_LITERAL = "8'b1111_1100"
SIX_FRAME_LIMIT = 6

WRAPPER_SOURCE = "asic/phase6a/tt_um_wenda_siliconpilot.sv"
WRAPPER_PROMOTED = "asic/rtl/tt_um_wenda_siliconpilot.sv"
WRAPPER_SHA256 = "3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b"
WRAPPER_SIZE_BYTES = 7098

FROZEN_RTL_SHA256 = dict(BASELINE_RTL_SHA256)
FROZEN_RTL_FILES = tuple(sorted(FROZEN_RTL_SHA256))

DIRECTED_CASES = (
    "arithmetic",
    "midframe-reset",
    "busy-write-rejection",
    "ena-isolation",
    "six-frame-saturation",
)
RANDOM_CASE = "random"

# Full regression: four deterministic seeds, 2,600 completed frames per seed.
DV_SEEDS = (6101, 6203, 6301, 6407)
DV_TARGET_PER_SEED = 2600
DV_TOTAL_COMPLETED_TARGET = sum([DV_TARGET_PER_SEED] * len(DV_SEEDS))

# Quick smoke used during development/CI only; never used for curated evidence.
QUICK_SEED = 6101
QUICK_TARGET_FRAMES = 200

FORMAL_TASKS = ("bmc", "prove", "cover")
FORMAL_SUITE_NAME = "tt_wrapper"
FORMAL_MODULE = "tt_wrapper_formal"
FORMAL_SBY_FILE = "asic/formal/tt_wrapper.sby"
