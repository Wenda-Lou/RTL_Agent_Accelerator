"""Offline-only DeepSeek adapter tests: urllib.request.urlopen is always mocked."""
from __future__ import annotations

import io
import json

import pytest
import urllib.error

from agent import backends, deepseek_backend, harness


KEY = "sk-test-phase4-never-a-real-key"


class FakeHttpResponse:
    def __init__(self, payload: dict):
        self.data = json.dumps(payload).encode("utf-8")

    def read(self, _limit: int = -1) -> bytes:
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def request(text: str = "fix this public task") -> backends.ModelRequest:
    return backends.ModelRequest("M01", "one_shot", 0, 1, text, "prompt-hash")


def success_payload(*, content="--- a/rtl/int8_multiply_lanes.sv\n+++ b/rtl/int8_multiply_lanes.sv\n@@ -1 +1 @@\n-x\n+y\n"):
    return {
        "model": "deepseek-chat-returned-snapshot",
        "choices": [{"message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
    }


def test_missing_api_key_fails_closed_without_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    called = []
    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", lambda *a, **k: called.append(1))
    with pytest.raises(deepseek_backend.DeepSeekConfigurationError) as caught:
        deepseek_backend.DeepSeekBackend()
    message = str(caught.value)
    assert "DEEPSEEK_API_KEY" in message
    assert "no API request was sent" in message
    assert "sk-" not in message
    assert called == []


def test_success_parses_content_model_snapshot_usage_and_estimated_cost(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)
    captured = []

    def fake_urlopen(req, timeout):
        captured.append((req.full_url, timeout, json.loads(req.data.decode("utf-8")), req.get_header("Authorization")))
        return FakeHttpResponse(success_payload())

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    budget = deepseek_backend.CostBudget(2.0)
    backend = deepseek_backend.DeepSeekBackend(
        model="deepseek-chat", timeout_seconds=120, budget=budget,
        rates_per_million={"deepseek-chat": {"input": 1.0, "output": 2.0}},
    )
    response = backend.complete(request())
    assert response.text.startswith("--- a/rtl/int8_multiply_lanes.sv")
    assert response.model_id == "deepseek-chat"
    assert response.model_version == "deepseek-chat-returned-snapshot"
    assert response.provider == "deepseek_api"
    assert response.synthetic is False
    assert response.input_tokens == 1000
    assert response.output_tokens == 500
    assert response.estimated_cost_usd == pytest.approx(0.002)
    assert budget.spent_usd == pytest.approx(0.002)
    assert captured[0][0] == deepseek_backend.DEFAULT_BASE_URL
    assert captured[0][1] == 120.0
    assert captured[0][2]["model"] == "deepseek-chat"
    assert captured[0][2]["messages"][0]["role"] == "user"
    assert captured[0][3] == "Bearer " + KEY
    # Only the explicit authentication header carries the credential.
    assert KEY not in str(response)
    assert KEY not in json.dumps(captured[0][2])


def test_custom_base_url_and_reasoner_model_are_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)
    captured = []

    def fake_urlopen(req, timeout):
        captured.append((req.full_url, json.loads(req.data.decode("utf-8"))["model"]))
        return FakeHttpResponse(success_payload())

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    backend = deepseek_backend.DeepSeekBackend(model="deepseek-reasoner", base_url="https://proxy.example.invalid/chat/completions")
    response = backend.complete(request())
    assert response.text.startswith("--- a/")
    assert captured == [("https://proxy.example.invalid/chat/completions", "deepseek-reasoner")]
    assert backend.budget.spent_usd > 0


@pytest.mark.parametrize("code", [401, 429, 500])
def test_http_errors_are_sanitized_api_errors_without_body_or_key(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)

    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, code, "SECRET BODY " + KEY, {}, io.BytesIO(("echo " + KEY).encode()))

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    backend = deepseek_backend.DeepSeekBackend()
    response = backend.complete(request())
    assert response.text is None
    assert response.api_error is not None and f"HTTP {code}" in response.api_error
    assert response.timed_out is False and response.budget_exhausted is False
    assert KEY not in response.api_error
    assert "SECRET BODY" not in response.api_error
    assert response.estimated_cost_usd is None
    assert backend.budget.spent_usd == 0


def test_timeout_maps_to_timed_out_non_secret_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)

    def fake_urlopen(req, timeout):
        raise TimeoutError("timed out with " + KEY)

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    response = deepseek_backend.DeepSeekBackend(timeout_seconds=120).complete(request())
    assert response.text is None
    assert response.timed_out is True
    assert response.api_error == "DeepSeek API request timed out"
    assert KEY not in response.api_error
    assert response.estimated_cost_usd is None


def test_network_error_is_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)

    def fake_urlopen(req, timeout):
        raise urllib.error.URLError("proxy failed for " + KEY)

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    response = deepseek_backend.DeepSeekBackend().complete(request())
    assert response.text is None and response.api_error.startswith("DeepSeek network error:")
    assert KEY not in response.api_error
    assert response.timed_out is False


def test_hard_cost_budget_stops_before_another_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(1)
        return FakeHttpResponse(success_payload())

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    budget = deepseek_backend.CostBudget(max_usd=0.001)
    backend = deepseek_backend.DeepSeekBackend(
        budget=budget, rates_per_million={"deepseek-chat": {"input": 0.0, "output": 2.0}},
    )
    first = backend.complete(request())
    assert first.text is not None
    assert first.estimated_cost_usd == pytest.approx(0.001)
    assert budget.exhausted is True
    second = backend.complete(request())
    assert len(calls) == 1
    assert second.text is None
    assert second.budget_exhausted is True
    assert second.api_error is not None and "budget exhausted" in second.api_error
    assert budget.spent_usd == pytest.approx(0.001)


def test_shared_budget_is_used_across_two_backend_instances(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", KEY)
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(1)
        return FakeHttpResponse(success_payload())

    monkeypatch.setattr(deepseek_backend.urllib.request, "urlopen", fake_urlopen)
    budget = deepseek_backend.CostBudget(max_usd=0.001)
    first = deepseek_backend.DeepSeekBackend(budget=budget, rates_per_million={"deepseek-chat": {"input": 0.0, "output": 2.0}})
    second = deepseek_backend.DeepSeekBackend(budget=budget, rates_per_million={"deepseek-chat": {"input": 0.0, "output": 2.0}})
    assert first.complete(request()).text is not None
    blocked = second.complete(request())
    assert blocked.budget_exhausted is True
    assert len(calls) == 1


def test_default_rates_are_marked_estimates_and_cover_both_models() -> None:
    assert "estimated" in deepseek_backend.__doc__.lower() or "estimates" in deepseek_backend.__doc__.lower()
    assert deepseek_backend.DEFAULT_MODEL == "deepseek-chat"
    assert {"deepseek-chat", "deepseek-reasoner"} <= set(deepseek_backend.DEFAULT_RATES_PER_MILLION_USD)
    assert all(set(v) == {"input", "output"} for v in deepseek_backend.DEFAULT_RATES_PER_MILLION_USD.values())


def test_e01_control_is_excluded_from_repair_success_denominator() -> None:
    sessions = [
        {"arm": "one_shot", "mutant_id": "M01", "classification": "eligible", "final_outcome": "repaired_verified", "attempts": [{"input_tokens": None, "output_tokens": None, "estimated_cost_usd": None}]},
        {"arm": "one_shot", "mutant_id": "E01", "classification": "equivalent", "final_outcome": "repaired_verified", "attempts": [{"zero_edit_candidate": True, "input_tokens": None, "output_tokens": None, "estimated_cost_usd": None}]},
    ]
    summary = harness.summarize_sessions(sessions)
    arm = summary["arms"]["one_shot"]
    assert arm["eligible_denominator"] == 1
    assert arm["repaired_ids"] == ["M01"]
    assert arm["repair_success_rate_percent"] == 100.0
    assert arm["controls"] == [{"id": "E01", "status": "unchanged_and_passed", "final_outcome": "repaired_verified", "included_in_repair_denominator": False}]


class _TerminalBackend(backends.ModelBackend):
    def __init__(self, **flags):
        self.flags = flags

    def complete(self, _request):
        flags = dict(self.flags)
        error = flags.pop("api_error", "sanitized terminal response")
        return backends.ModelResponse(
            text=None, model_id="mocked-deepseek", model_version="mock-v1",
            provider="deepseek_api", synthetic=False,
            api_error=error, **flags,
        )


def test_timeout_backend_flag_maps_to_terminal_timeout_without_candidate() -> None:
    session = harness.run_backend_session(
        mutant_id="E01", backend=_TerminalBackend(timed_out=True), arm="one_shot",
        max_attempts=1, initial_prompt="public only", run_id="pytest-stageb-timeout", acceptance_level="fast",
    )
    assert session["final_outcome"] == "timeout"
    assert len(session["attempts"]) == 1
    assert session["attempts"][0]["raw_patch_diff"] is None
    assert session["attempts"][0]["failure_stage"] == "generation"


def test_api_error_backend_flag_maps_to_api_error_without_candidate() -> None:
    session = harness.run_backend_session(
        mutant_id="E01", backend=_TerminalBackend(api_error="DeepSeek API HTTP 401; sanitized"),
        arm="one_shot", max_attempts=1, initial_prompt="public only",
        run_id="pytest-stageb-api-error", acceptance_level="fast",
    )
    assert session["final_outcome"] == "api_error"
    assert len(session["attempts"]) == 1
    assert session["attempts"][0]["raw_patch_diff"] is None


def test_perturbed_but_passing_e01_is_reported_separately() -> None:
    sessions = [{
        "arm": "one_shot", "mutant_id": "E01", "classification": "equivalent", "final_outcome": "repaired_verified",
        "attempts": [{"zero_edit_candidate": False, "raw_patch_diff": "some allowed patch", "input_tokens": None, "output_tokens": None, "estimated_cost_usd": None}],
    }]
    summary = harness.summarize_sessions(sessions)
    arm = summary["arms"]["one_shot"]
    assert arm["eligible_denominator"] == 0
    assert arm["repaired_numerator"] == 0
    assert arm["controls"][0]["status"] == "perturbed_and_passed"
