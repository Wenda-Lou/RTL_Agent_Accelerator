"""Stdlib-only DeepSeek (OpenAI-compatible) backend for Phase 4.

Credentials come only from DEEPSEEK_API_KEY. They are sent only in the
Authorization header and are never returned in ModelResponse/telemetry.
Default prices in the rate table are planning estimates, not a vendor quote,
and can be overridden through the CLI/configuration.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import socket
import time
from typing import Any
import urllib.error
import urllib.request

from . import feedback
from .backends import ModelBackend, ModelRequest, ModelResponse

DEFAULT_BASE_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-chat"
ENV_VAR = "DEEPSEEK_API_KEY"

# Planning estimates in USD per one million tokens. These are deliberately
# marked estimated and can be overridden by CLI/config; they are not a vendor
# quote. Actual billing is controlled by the provider.
DEFAULT_RATES_PER_MILLION_USD = {
    "deepseek-chat": {"input": 0.30, "output": 1.20},
    "deepseek-reasoner": {"input": 0.60, "output": 2.40},
}


class DeepSeekConfigurationError(RuntimeError):
    """Non-secret configuration failure (for example missing environment key)."""


@dataclass
class CostBudget:
    """Shared estimated-cost budget across arms; provider billing is authoritative."""

    max_usd: float = 2.0
    spent_usd: float = 0.0

    def __post_init__(self) -> None:
        if self.max_usd < 0:
            raise ValueError("max_usd must be nonnegative")

    @property
    def exhausted(self) -> bool:
        return self.spent_usd >= self.max_usd

    def charge(self, estimated_cost_usd: float) -> None:
        if estimated_cost_usd < 0:
            raise ValueError("cost cannot be negative")
        self.spent_usd += estimated_cost_usd


def estimate_cost_usd(prompt_tokens: int, completion_tokens: int, rates_per_million: dict[str, float]) -> float:
    return round(
        prompt_tokens * float(rates_per_million["input"]) / 1_000_000.0
        + completion_tokens * float(rates_per_million["output"]) / 1_000_000.0,
        9,
    )


class DeepSeekBackend(ModelBackend):
    """urllib-based chat-completions adapter with a shared hard cost budget."""

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 120.0,
        budget: CostBudget | None = None,
        max_cost_usd: float = 2.0,
        rates_per_million: dict[str, dict[str, float]] | None = None,
        max_output_tokens: int | None = None,
    ) -> None:
        api_key = os.environ.get(ENV_VAR)
        if not api_key:
            raise DeepSeekConfigurationError(
                f"{ENV_VAR} is not set; no API request was sent. Export it locally, never paste it into chat."
            )
        self._api_key = api_key
        self.model = model
        self.base_url = base_url
        self.timeout_seconds = float(timeout_seconds)
        self.budget = budget if budget is not None else CostBudget(max_cost_usd)
        self.max_output_tokens = max_output_tokens
        self.rates = rates_per_million or DEFAULT_RATES_PER_MILLION_USD
        if model not in self.rates:
            raise DeepSeekConfigurationError(
                f"no estimated rate configured for model {model!r}; supply rates explicitly"
            )
        self.wire_model = model
        # Convenience read-only telemetry values; never the credential itself.
        self.request_count = 0

    def _safe(self, value: Any) -> str:
        text = str(value).replace(self._api_key, "<redacted-secret>")
        return feedback.sanitize(text, max_chars=360)

    def _response(self, **kwargs: Any) -> ModelResponse:
        return ModelResponse(
            model_id=self.model, provider="deepseek_api",
            model_version=kwargs.pop("model_version", None),
            synthetic=False, **kwargs,
        )

    def complete(self, request: ModelRequest) -> ModelResponse:
        if self.budget.exhausted:
            return self._response(
                text=None, api_error="estimated cost budget exhausted; no request sent",
                budget_exhausted=True, generation_wall_seconds=0.0,
            )
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "stream": False,
        }
        if self.max_output_tokens is not None:
            payload["max_tokens"] = int(self.max_output_tokens)
        body = json.dumps(payload).encode("utf-8")
        http_request = urllib.request.Request(
            self.base_url, data=body, method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._api_key}"},
        )
        self.request_count += 1
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                raw = response.read(4 * 1024 * 1024)
        except urllib.error.HTTPError as error:
            # Never include response body or request headers here: error bodies
            # could echo credentials or untrusted diagnostic content.
            return self._response(
                text=None,
                api_error=f"DeepSeek API HTTP {int(error.code)}; no response body logged",
                generation_wall_seconds=round(time.perf_counter() - started, 3),
            )
        except (socket.timeout, TimeoutError):
            return self._response(text=None, api_error="DeepSeek API request timed out", timed_out=True, generation_wall_seconds=round(time.perf_counter() - started, 3))
        except urllib.error.URLError as error:
            reason = error.reason
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                return self._response(text=None, api_error="DeepSeek API request timed out", timed_out=True, generation_wall_seconds=round(time.perf_counter() - started, 3))
            return self._response(text=None, api_error="DeepSeek network error: " + self._safe(reason), generation_wall_seconds=round(time.perf_counter() - started, 3))
        except Exception as error:
            # JSON/shape errors can include response text, so report only type.
            return self._response(text=None, api_error=f"DeepSeek response error: {type(error).__name__}", generation_wall_seconds=round(time.perf_counter() - started, 3))
        try:
            data = json.loads(raw.decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            prompt_tokens = int(usage["prompt_tokens"])
            completion_tokens = int(usage["completion_tokens"])
            if not isinstance(content, str) or (not content.strip() and content != "NO_CHANGE"):
                raise ValueError("empty/malformed content")
        except Exception as error:
            return self._response(text=None, api_error=f"DeepSeek invalid response payload: {type(error).__name__}", generation_wall_seconds=round(time.perf_counter() - started, 3))
        returned_model = data.get("model")
        if not isinstance(returned_model, str) or not returned_model:
            returned_model = self.model
        estimated = estimate_cost_usd(prompt_tokens, completion_tokens, self.rates[self.model])
        self.budget.charge(estimated)
        return self._response(
            text=content, model_version=returned_model,
            input_tokens=prompt_tokens, output_tokens=completion_tokens,
            estimated_cost_usd=estimated,
            generation_wall_seconds=round(time.perf_counter() - started, 3),
        )
