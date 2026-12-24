"""Seeded constrained-random traffic planning for Phase 2 tests.

The plan separates operand generation, input-gap generation, and ready-pattern
generation into independent deterministic random streams. It never observes RTL
state; the cocotb driver decides acceptance only from actual handshakes.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from typing import Any

from reference.siliconpilot_ref import pack_input

BOUNDARY_OPERANDS = (-128, -127, -1, 0, 1, 126, 127)
INPUT_MODES = ("continuous", "mixed", "short_bubbles", "long_bubbles")
READY_MODES = ("always", "sparse", "short_bursts", "long_stalls")


@dataclass(frozen=True)
class PhaseConfig:
    input_mode: str
    ready_mode: str
    cycles: int
    input_probability: float | None = None
    ready_probability: float | None = None
    low_burst: tuple[int, int] | None = None
    high_burst: tuple[int, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("low_burst", "high_burst"):
            if data[key] is not None:
                data[key] = list(data[key])
        return data


class ConstrainedRandomStimulus:
    """Stateful deterministic plan for one random regression run."""

    def __init__(
        self,
        fifo_depth: int,
        seed: int,
        accepted_target: int = 1000,
        *,
        max_cycles: int | None = None,
    ) -> None:
        self.fifo_depth = fifo_depth
        self.seed = seed
        self.accepted_target = accepted_target
        self.max_cycles = max_cycles or (accepted_target * 20 + 500)

        self.rng_plan = random.Random(seed)
        self.rng_words = random.Random(seed ^ 0x51_8A_9D_2B)
        self.rng_input = random.Random(seed ^ 0x2F_6C_11_07)
        self.rng_ready = random.Random(seed ^ 0x7A_33_C9_4D)

        self.boundary_bias = round(self.rng_plan.uniform(0.28, 0.62), 4)
        self.special_vector_probability = round(self.rng_plan.uniform(0.04, 0.12), 4)
        self._input_mode_order = self._shuffled_cycle(INPUT_MODES, 3, seed)
        self._ready_mode_order = self._shuffled_cycle(READY_MODES, 3, seed)
        self._input_order_index = 0
        self._ready_order_index = 0
        self.phases: list[PhaseConfig] = []
        self._add_phase_batch()
        self.phase_index = 0
        self._phase_remaining = self.phases[0].cycles
        self._configure_ready_for_phase()
        self.gap_remaining = 0

        self.cycles_planned = 0
        self.words_generated = 0
        self.accepted_events = 0

    @staticmethod
    def _shuffled_cycle(
        values: tuple[str, ...], repeats: int, seed: int
    ) -> list[str]:
        items = list(values) * repeats
        random.Random(0xC0_FF_EE ^ seed ^ sum(ord(c) for c in "".join(values))).shuffle(
            items
        )
        return items

    def _new_phase(self) -> PhaseConfig:
        input_mode = self._input_mode_order[self._input_order_index]
        ready_mode = self._ready_mode_order[self._ready_order_index]
        self._input_order_index = (self._input_order_index + 1) % len(
            self._input_mode_order
        )
        self._ready_order_index = (self._ready_order_index + 1) % len(
            self._ready_mode_order
        )
        cycles = self.rng_plan.randint(60, 160)
        input_probability = (
            round(self.rng_plan.uniform(0.45, 0.90), 4)
            if input_mode == "mixed"
            else None
        )
        ready_probability = (
            round(self.rng_plan.uniform(0.40, 0.85), 4)
            if ready_mode == "sparse"
            else None
        )
        if ready_mode == "short_bursts":
            low_burst = (1, 3)
            high_burst = (3, 8)
        elif ready_mode == "long_stalls":
            low_burst = (10, 24)
            high_burst = (4, 10)
        else:
            low_burst = None
            high_burst = None
        return PhaseConfig(
            input_mode=input_mode,
            ready_mode=ready_mode,
            cycles=cycles,
            input_probability=input_probability,
            ready_probability=ready_probability,
            low_burst=low_burst,
            high_burst=high_burst,
        )

    def _add_phase_batch(self) -> None:
        for _ in range(12):
            self.phases.append(self._new_phase())

    def _configure_ready_for_phase(self) -> None:
        self._ready_value = False
        self._ready_countdown = 0

    def _advance_phase(self) -> None:
        self.phase_index += 1
        if self.phase_index >= len(self.phases):
            self._add_phase_batch()
        self._phase_remaining = self.phases[self.phase_index].cycles
        self._configure_ready_for_phase()

    @property
    def current_phase(self) -> PhaseConfig:
        return self.phases[self.phase_index]

    def _next_ready(self) -> bool:
        phase = self.current_phase
        if phase.ready_mode == "always":
            return True
        if phase.ready_mode == "sparse":
            return self.rng_ready.random() < float(phase.ready_probability)
        if self._ready_countdown <= 0:
            if self._ready_value:
                self._ready_value = False
                low_min, low_max = phase.low_burst or (1, 3)
                self._ready_countdown = self.rng_ready.randint(low_min, low_max)
            else:
                self._ready_value = True
                high_min, high_max = phase.high_burst or (3, 8)
                self._ready_countdown = self.rng_ready.randint(high_min, high_max)
        self._ready_countdown -= 1
        return self._ready_value

    def _next_operand(self) -> int:
        if self.rng_words.random() < self.boundary_bias:
            return self.rng_words.choice(BOUNDARY_OPERANDS)
        return self.rng_words.randint(-128, 127)

    def _next_word(self) -> int:
        self.words_generated += 1
        if self.rng_words.random() < self.special_vector_probability:
            specials = [
                ([0, 0, 0, 0], [0, 0, 0, 0]),
                ([-128, -128, -128, -128], [-128, -128, -128, -128]),
                ([-128, -128, -128, -128], [127, 127, 127, 127]),
                ([127, 127, 127, 127], [127, 127, 127, 127]),
                ([1, -1, 1, -1], [1, 1, 1, 1]),
                ([-128, -128, -128, -128], [-128, -128, 127, 127]),
            ]
            activations, weights = self.rng_words.choice(specials)
            return pack_input(activations, weights)
        activations = [self._next_operand() for _ in range(4)]
        weights = [self._next_operand() for _ in range(4)]
        return pack_input(activations, weights)

    def begin_cycle(self, driver_has_pending: bool) -> tuple[int | None, bool]:
        """Advance one cycle and return ``(new_offer_or_none, out_ready)``."""
        if self._phase_remaining <= 0:
            self._advance_phase()
        self._phase_remaining -= 1
        self.cycles_planned += 1
        out_ready = self._next_ready()

        if driver_has_pending:
            return None, out_ready
        if self.gap_remaining > 0:
            self.gap_remaining -= 1
            return None, out_ready
        return self._next_word(), out_ready

    def on_input_accepted(self) -> None:
        """Choose the input-bubble length following a real input handshake."""
        self.accepted_events += 1
        phase = self.current_phase
        if phase.input_mode == "continuous":
            self.gap_remaining = 0
        elif phase.input_mode == "short_bubbles":
            self.gap_remaining = self.rng_input.randint(1, 3)
        elif phase.input_mode == "long_bubbles":
            self.gap_remaining = self.rng_input.randint(4, 12)
        else:
            if self.rng_input.random() < float(phase.input_probability):
                self.gap_remaining = 0
            else:
                self.gap_remaining = self.rng_input.randint(1, 8)

    def on_reset(self) -> None:
        """After a reset aborts a pending offer, allow a fresh offer next cycle."""
        self.gap_remaining = 0

    def snapshot(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "accepted_target": self.accepted_target,
            "max_cycles": self.max_cycles,
            "boundary_bias": self.boundary_bias,
            "special_vector_probability": self.special_vector_probability,
            "phases_generated": [phase.to_dict() for phase in self.phases],
            "phase_index_at_result": self.phase_index,
            "cycles_planned": self.cycles_planned,
            "words_generated": self.words_generated,
            "input_accept_events_notified": self.accepted_events,
        }
