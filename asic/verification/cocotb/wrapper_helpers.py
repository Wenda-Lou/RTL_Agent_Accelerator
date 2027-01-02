"""Host-side byte helpers and deterministic stimulus for Phase 6B wrapper DV."""

from __future__ import annotations

import random

from reference.siliconpilot_ref import pack_input
from verification.cocotb.errors import (
    UnexpectedOutputError,
    VerificationTimeoutError,
)

from .wrapper_harness import WrapperCycleOutcome, WrapperHarness, word_bytes

BOUNDARY_OPERANDS = (-128, -127, -1, 0, 1, 126, 127)

# The six-frame saturation fill.  All results are distinct, and the set includes
# both arithmetic extremes, so ordering and bit-exactness are easy to inspect.
SIX_FRAME_WORDS = (
    pack_input((1, 2, 3, 4), (5, 6, 7, 8)),              # 70
    pack_input((-1, -2, -3, -4), (5, -6, 7, -8)),        # 18
    pack_input((-128, -128, -128, -128), (127, 127, 127, 127)),   # -65024
    pack_input((-128, -128, -128, -128), (-128, -128, -128, -128)),  # 65536
    pack_input((0, 0, 0, 1), (0, 0, 0, -128)),           # -128
    pack_input((127, 0, 0, 0), (127, 0, 0, 0)),          # 16129
)
SIX_FRAME_LABELS = (
    "70",
    "18",
    "-65024",
    "65536",
    "-128",
    "16129",
)
RECOVERY_WORD = pack_input((1, -1, 1, -1), (1, 1, 1, 1))  # 0


async def write_frame(
    harness: WrapperHarness,
    word: int,
    *,
    start_byte: int = 0,
    limit: int = 128,
    reserved_uio: int = 0,
) -> WrapperCycleOutcome:
    """Offer bytes from ``start_byte`` onward, holding each until accepted."""
    if not 0 <= start_byte < 8:
        raise ValueError(f"start_byte must be in 0..7, got {start_byte}")
    last: WrapperCycleOutcome | None = None
    for byte in word_bytes(word)[start_byte:]:
        accepted = False
        for _ in range(limit):
            outcome = await harness.step(
                ena=True,
                wr_en=True,
                ui_in=byte,
                rd_en=False,
                reserved_uio=reserved_uio,
            )
            last = outcome
            if outcome.write_fire:
                accepted = True
                break
        if not accepted:
            raise VerificationTimeoutError(
                "wrapper write byte was not accepted within its bound",
                cycle=harness.cycle,
                word=word,
                byte=byte,
                write_index=harness.write_index,
                pins=outcome.pre.to_dict(),
            )
    if last is None:
        raise ValueError("write_frame requires at least one offered byte")
    return last


async def write_partial_bytes(
    harness: WrapperHarness,
    word: int,
    count: int,
    *,
    limit: int = 128,
    reserved_uio: int = 0,
) -> WrapperCycleOutcome | None:
    """Offer exactly ``count`` leading frame bytes, holding each until accepted."""
    if not 0 <= count <= 8:
        raise ValueError(f"count must be in 0..8, got {count}")
    if count == 0:
        return None
    last: WrapperCycleOutcome | None = None
    for byte in word_bytes(word)[:count]:
        accepted = False
        for _ in range(limit):
            outcome = await harness.step(
                ena=True,
                wr_en=True,
                ui_in=byte,
                rd_en=False,
                reserved_uio=reserved_uio,
            )
            last = outcome
            if outcome.write_fire:
                accepted = True
                break
        if not accepted:
            raise VerificationTimeoutError(
                "wrapper partial-frame byte was not accepted within its bound",
                cycle=harness.cycle,
                word=word,
                count=count,
                byte=byte,
                write_index=harness.write_index,
                pins=outcome.pre.to_dict(),
            )
    return last


async def read_frame(
    harness: WrapperHarness, *, limit: int = 512
) -> WrapperCycleOutcome:
    """Drive rd_en until one complete three-byte result has been read."""
    for _ in range(limit):
        outcome = await harness.step(ena=True, wr_en=False, rd_en=True)
        if outcome.completed is not None:
            return outcome
    raise VerificationTimeoutError(
        "wrapper result frame was not completed within its bound",
        cycle=harness.cycle,
        read_index=harness.read_index,
        scoreboard=harness.scoreboard.snapshot(),
    )


async def read_until_drained(
    harness: WrapperHarness, *, limit: int = 2048
) -> list[WrapperCycleOutcome]:
    """Read until no accepted frame is outstanding, then check one quiet cycle."""
    outcomes: list[WrapperCycleOutcome] = []
    for _ in range(limit):
        if harness.scoreboard.outstanding == 0 and harness.read_index == 0:
            break
        outcomes.append(await harness.step(ena=True, wr_en=False, rd_en=True))
    else:
        raise VerificationTimeoutError(
            "wrapper did not drain within the bound",
            cycle=harness.cycle,
            scoreboard=harness.scoreboard.snapshot(),
        )
    quiescent = await harness.step(ena=True, wr_en=False, rd_en=True)
    if quiescent.completed is not None:
        raise UnexpectedOutputError(
            "an extra result frame completed after the wrapper was drained",
            cycle=harness.cycle,
            pins=quiescent.pre.to_dict(),
        )
    outcomes.append(quiescent)
    return outcomes


def random_frame_word(rng: random.Random) -> int:
    """Boundary-biased deterministic frame generator using the reference packer."""
    specials = (
        ((-128, -128, -128, -128), (127, 127, 127, 127)),
        ((-128, -128, -128, -128), (-128, -128, -128, -128)),
        ((127, 127, 127, 127), (127, 127, 127, 127)),
        ((0, 0, 0, 0), (0, 0, 0, 0)),
        ((-128, -128, -128, -128), (-128, -128, 127, 127)),
        ((1, -1, 1, -1), (1, 1, 1, 1)),
        ((-128, -127, -1, 0), (1, 126, 127, -128)),
    )
    draw = rng.random()
    if draw < 0.15:
        activations, weights = specials[rng.randrange(len(specials))]
        return pack_input(activations, weights)
    if draw < 0.35:
        return rng.getrandbits(64)

    def operand() -> int:
        if rng.random() < 0.35:
            return rng.choice(BOUNDARY_OPERANDS)
        return rng.randint(-128, 127)

    return pack_input(
        [operand() for _ in range(4)], [operand() for _ in range(4)]
    )
