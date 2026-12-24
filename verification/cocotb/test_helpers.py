"""Small reusable stimulus helpers for directed cocotb tests."""

from __future__ import annotations

from reference.siliconpilot_ref import pack_input

from .errors import TestbenchInfrastructureError, VerificationTimeoutError
from .harness import CocotbHarness
from .sampling import CycleOutcome


def unique_word(index: int) -> int:
    """A valid packed word with a distinguishable result for small indexes."""
    x0 = ((index * 7) % 251) - 125
    x1 = ((index * 13 + 5) % 243) - 121
    w0 = 1
    w1 = 1
    return pack_input([x0, x1, 0, 0], [w0, w1, 0, 0])


async def offer_and_wait_for_acceptance(
    harness: CocotbHarness,
    word: int,
    *,
    out_ready: bool = True,
    limit: int = 64,
) -> list[CycleOutcome]:
    """Offer one word and step until it is accepted, then stop offering."""
    if harness.driver.pending is not None:
        raise TestbenchInfrastructureError(
            "offer_and_wait_for_acceptance requires an idle driver"
        )
    harness.driver.offer(word)
    outcomes: list[CycleOutcome] = []
    for _ in range(limit):
        outcome = await harness.step(out_ready=out_ready)
        outcomes.append(outcome)
        if outcome.accepted is not None:
            return outcomes
    raise VerificationTimeoutError(
        "input was not accepted within the bound",
        cycle=harness.cycle,
        word=word,
        driver=harness.driver.snapshot(),
        accounting=harness.scoreboard.accounting.snapshot(),
    )


async def send_and_drain(
    harness: CocotbHarness,
    word: int,
    *,
    limit: int = 64,
) -> list[CycleOutcome]:
    """Send one word with downstream ready, then drain to quiescence."""
    outcomes = await offer_and_wait_for_acceptance(
        harness, word, out_ready=True, limit=limit
    )
    outcomes.extend(await harness.drain(limit=limit))
    return outcomes


async def idle_cycles(
    harness: CocotbHarness, count: int, *, out_ready: bool = True
) -> list[CycleOutcome]:
    if harness.driver.pending is not None:
        raise TestbenchInfrastructureError("idle_cycles requires no pending offer")
    return [await harness.step(out_ready=out_ready) for _ in range(count)]
