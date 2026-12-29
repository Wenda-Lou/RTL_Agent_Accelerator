"""Model-backend protocol and an offline, deterministic, oracle-free mock.

Stage A has no live backend. API credentials must only ever come from the
environment of a future backend adapter and must never enter telemetry.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class ModelRequest:
    task_id: str
    arm: str
    attempt_index: int
    max_attempts: int
    prompt: str
    prompt_sha256: str


@dataclass(frozen=True)
class ModelResponse:
    text: str | None
    model_id: str
    provider: str
    model_version: str | None = None
    synthetic: bool = False
    api_error: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    timed_out: bool = False
    budget_exhausted: bool = False
    generation_wall_seconds: float | None = None


class ModelBackend(ABC):
    """Minimal synchronous interface a future live provider adapter must meet."""

    @abstractmethod
    def complete(self, request: ModelRequest) -> ModelResponse:
        raise NotImplementedError


class OfflineOracleFreeMockBackend(ModelBackend):
    """Scripted candidates only; never reads the oracle or calls a network.

    Responses are supplied by the test/dry-run caller. They are not model
    outputs and are explicitly labelled synthetic. Token counts and cost stay
    None rather than being fabricated.
    """

    def __init__(self, responses: dict[str, Sequence[str]]):
        self._responses = {task: list(items) for task, items in responses.items()}

    def complete(self, request: ModelRequest) -> ModelResponse:
        queue = self._responses.get(request.task_id, [])
        if not queue:
            return ModelResponse(
                text=None,
                model_id="offline-oracle-free-mock",
                provider="offline_synthetic",
                model_version="scripted-fixture-v1",
                synthetic=True,
                api_error="offline scripted response queue exhausted",
            )
        text = queue.pop(0)
        return ModelResponse(
            text=text,
            model_id="offline-oracle-free-mock",
            provider="offline_synthetic",
            model_version="scripted-fixture-v1",
            synthetic=True,
            input_tokens=None,
            output_tokens=None,
            estimated_cost_usd=None,
        )
