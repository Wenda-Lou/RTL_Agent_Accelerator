"""Offline-only Phase 4 Stage A tests: no API clients, no network calls."""
from __future__ import annotations

import json
from pathlib import Path
import shutil

import pytest

from agent import backends, feedback, harness, policy
from benchmarks.mutants import mutation_results as mr

ROOT = Path(__file__).resolve().parents[1]


def _diff(path: str, old: str = "old\n", new: str = "new\n") -> str:
    return (
        f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n"
        + "".join("-" + line + "\n" for line in old.splitlines())
        + "".join("+" + line + "\n" for line in new.splitlines())
    )


@pytest.mark.parametrize(
    "path",
    [
        "formal/top/top_formal.sv",
        "reference/siliconpilot_ref/model.py",
        "verification/cocotb/harness.py",
        "holdout/answers/M99.sv",
        "benchmarks/mutants/catalog.json",
        "scripts/run_phase3b_mutations.py",
        "../escape.sv",
        "rtl/../escape.sv",
        "rtl\\..\\escape.sv",
        "C:\\escape.sv",
        "README.md",
        "rtl/new_helper.sv",
    ],
)
def test_policy_rejects_protected_host_and_non_rtl_paths(path: str) -> None:
    result = policy.validate_unified_diff(_diff(path))
    assert result.allowed is False
    assert result.reasons


def test_policy_accepts_clean_single_file_rtl_patch() -> None:
    bad, revert = harness.synthetic_candidate_patches("M01")
    assert policy.validate_unified_diff(bad).allowed is True
    result = policy.validate_unified_diff(revert)
    assert result.allowed is True
    assert result.changed_paths == ("rtl/int8_multiply_lanes.sv",)
    assert result.reasons == ()


def test_policy_rejects_forbidden_system_task_added_line() -> None:
    patch = _diff("rtl/int8_multiply_lanes.sv", new="$system(\"echo escaped\");\n")
    result = policy.validate_unified_diff(patch)
    assert result.allowed is False
    assert any("system-task" in reason for reason in result.reasons)


def test_policy_validates_whole_file_overrides() -> None:
    assert policy.validate_file_overrides({"rtl/dot_product_add_tree.sv": "module m; endmodule\n"}).allowed is True
    rejected = policy.validate_file_overrides({"holdout/answer.sv": "module m; endmodule\n"})
    assert rejected.allowed is False
    assert any("protected" in reason for reason in rejected.reasons)


def test_feedback_from_phase3b_record_is_compact_and_host_path_free() -> None:
    record = json.loads((ROOT / "reports" / "phase3b" / "results.json").read_text(encoding="utf-8"))["mutants"]["M01"]
    diagnostic = feedback.from_phase3b_record(record)
    assert diagnostic is not None
    assert diagnostic.stage == "simulation"
    assert diagnostic.category == "arithmetic_mismatch"
    assert diagnostic.scenario == "directed-arithmetic"
    text = feedback.format_feedback(diagnostic, root=ROOT)
    assert "[VERIFIER_FEEDBACK]" in text
    assert "expected 70, got -2490" in text
    assert str(ROOT) not in text
    assert "C:\\Users" not in text
    assert "holdout" not in text.lower()


def test_feedback_sanitizes_host_paths_protected_paths_and_live_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-test-secret-value-must-never-appear"
    monkeypatch.setenv("PHASE4_UNIT_TEST_API_KEY", secret)
    diagnostic = feedback.Diagnostic(
        "compile",
        "compile_failed",
        f"bad read at C:\\Users\\Private\\case\\rtl.sv; token {secret}; holdout/answers/M99.sv",
    )
    text = feedback.format_feedback(diagnostic, root=ROOT)
    assert secret not in text
    assert "C:\\Users" not in text
    assert "holdout/answers" not in text
    assert "<redacted-secret>" in text
    assert "<redacted-host-path>" in text
    assert "<redacted-protected-path>" in text


def test_feedback_rejects_unlisted_holdout_stage_and_malformed_assertion() -> None:
    with pytest.raises(ValueError, match="not allow-listed"):
        feedback.format_feedback(feedback.Diagnostic("holdout", "hidden", "must not pass"))
    with pytest.raises(ValueError, match="assertion id is malformed"):
        feedback.format_feedback(
            feedback.Diagnostic("formal", "FAIL_WITH_CEX", "bad", failed_assertions=("bad name!",), cex_step=1)
        )


def test_formal_feedback_includes_named_assertion_and_cex_step() -> None:
    diagnostic = feedback.Diagnostic(
        "formal", "FAIL_WITH_CEX", "counterexample found",
        failed_assertions=("C_T01_lane_product0_matches_ref",), cex_step=0,
    )
    text = feedback.format_feedback(diagnostic, root=ROOT)
    assert "failed_assertions: C_T01_lane_product0_matches_ref" in text
    assert "cex_step: 0" in text


def test_mock_backend_is_synthetic_and_does_not_fabricate_usage() -> None:
    backend = backends.OfflineOracleFreeMockBackend({"M01": ["candidate-a", "candidate-b"]})
    request = backends.ModelRequest("M01", "one_shot", 0, 1, "offline prompt", "hash")
    first = backend.complete(request)
    assert first.text == "candidate-a"
    assert first.synthetic is True
    assert first.provider == "offline_synthetic"
    assert first.input_tokens is None and first.output_tokens is None
    assert first.estimated_cost_usd is None
    assert backend.complete(request).text == "candidate-b"
    exhausted = backend.complete(request)
    assert exhausted.text is None
    assert exhausted.api_error
    assert exhausted.synthetic is True


@pytest.fixture(scope="module")
def offline_session() -> dict:
    if shutil.which("yosys") is None or shutil.which("sby") is None:
        pytest.skip("real EDA-backed dry-run fixture requires yosys and sby on PATH")
    bad, revert = harness.synthetic_candidate_patches("M01")
    backend = backends.OfflineOracleFreeMockBackend({"M01": [bad, revert]})
    return harness.run_backend_session(
        mutant_id="M01", backend=backend,
        arm="feedback_iterative_offline_dry_run", max_attempts=2,
        initial_prompt="OFFLINE_DRY_RUN synthetic test prompt; no real model; no holdout.",
        run_id="pytest-stagea-offline-session",
    )


def test_offline_dry_run_bad_mock_candidate_is_rejected_by_simulation(offline_session: dict) -> None:
    assert offline_session["mode"] == "offline_dry_run"
    assert offline_session["synthetic"] is True
    bad = offline_session["attempts"][0]
    assert bad["final_outcome"] == "sim_failed"
    assert bad["policy"]["allowed"] is True
    assert bad["compile"]["status"] == "PASS"
    assert bad["simulation"]["status"] == "FAIL"
    assert bad["simulation"]["failure_category"] == "arithmetic_mismatch"
    assert "formal" not in bad
    assert bad["input_tokens"] is None and bad["output_tokens"] is None and bad["estimated_cost_usd"] is None
    assert "simulation" in (bad.get("feedback_prompt") or "")


def test_offline_dry_run_revert_is_accepted_as_paired_repair_only(offline_session: dict) -> None:
    good = offline_session["attempts"][1]
    assert good["final_outcome"] == "repaired_verified"
    assert good["compile"]["status"] == "PASS"
    assert good["simulation"]["status"] == "PASS"
    assert good["formal"]["status"] == "PASS"
    assert good["original_rtl_unchanged_before"] is True
    assert good["original_rtl_unchanged_after"] is True
    assert good["holdout_status"] == "not_evaluated_stage_a"
    assert good["verification_scope"] == "public_dev_checks_only"
    assert good["mode"] == "offline_dry_run" and good["synthetic"] is True
    assert offline_session["final_outcome"] == "repaired_verified"
    assert offline_session["holdout_status"] == "not_evaluated_stage_a"


def test_offline_session_telemetry_and_feedback_are_safe_and_complete(offline_session: dict) -> None:
    assert offline_session["final_outcome"] == "repaired_verified"
    assert len(offline_session["attempts"]) == 2
    assert all(attempt["synthetic"] is True for attempt in offline_session["attempts"])
    assert all(attempt["provider"] == "offline_synthetic" for attempt in offline_session["attempts"])
    assert all(attempt["input_tokens"] is None for attempt in offline_session["attempts"])
    assert all("raw_patch_diff" in attempt and attempt["patch_sha256"] for attempt in offline_session["attempts"])
    assert all(str(ROOT) not in (attempt.get("feedback_prompt") or "") for attempt in offline_session["attempts"])
    assert all("holdout/" not in (attempt.get("feedback_prompt") or "") for attempt in offline_session["attempts"])
    for attempt in offline_session["attempts"]:
        telemetry_path = ROOT / attempt["telemetry_path"]
        assert telemetry_path.is_file()
        on_disk = json.loads(telemetry_path.read_text(encoding="utf-8"))
        assert on_disk["final_outcome"] == attempt["final_outcome"]


def test_policy_violation_is_terminal_and_does_not_touch_original() -> None:
    record = harness.evaluate_candidate(
        "M01", _diff("formal/top/top_formal.sv"),
        run_id="pytest-stagea-policy", attempt_index=0, arm="offline_dry_run",
    )
    assert record["final_outcome"] == "policy_violation"
    assert record["failure_stage"] == "policy"
    assert record["policy"]["allowed"] is False
    assert record["original_rtl_unchanged_before"] is True
    assert record["original_rtl_unchanged_after"] is True
    assert mr.frozen_rtl_errors(ROOT) == []
    assert "compile" not in record and "simulation" not in record and "formal" not in record


def test_real_original_rtl_hashes_are_unchanged_after_offline_runs() -> None:
    assert mr.frozen_rtl_errors(ROOT) == []
    for relative in mr.FROZEN_RTL_SHA256:
        assert mr.sha256_file(ROOT / relative) == mr.FROZEN_RTL_SHA256[relative]


def test_holdout_hook_rejects_a_manifest_inside_the_repository() -> None:
    result = harness.run_holdout_hook(
        ROOT / "reports" / "phase3b" / "results.json", [], run_id="pytest-stagea-holdout-policy"
    )
    assert result["status"] == "policy_violation"
    assert "outside the repository" in result["reason"]


def test_apply_patch_adds_missing_trailing_newline_and_applies_cleanly(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "rtl").mkdir(parents=True)
    target = workspace / "rtl" / "int8_multiply_lanes.sv"
    target.write_text("original\n", encoding="utf-8", newline="\n")
    patch = (
        "--- a/rtl/int8_multiply_lanes.sv\n"
        "+++ b/rtl/int8_multiply_lanes.sv\n"
        "@@ -1 +1 @@\n"
        "-original\n"
        "+replacement"
    )
    assert not patch.endswith("\n")
    applied, reason = harness._apply_patch(workspace, patch, tmp_path)
    assert applied is True
    assert reason == ""
    assert target.read_text(encoding="utf-8") == "replacement\n"
    assert (tmp_path / "candidate.patch").read_bytes().endswith(b"\n")


def test_policy_violation_stays_terminal_and_never_retries() -> None:
    _bad, revert = harness.synthetic_candidate_patches("M01")
    forbidden = _diff("formal/top/top_formal.sv")
    backend = backends.OfflineOracleFreeMockBackend({"M01": [forbidden, revert]})
    session = harness.run_backend_session(
        mutant_id="M01", backend=backend, arm="iterative", max_attempts=3,
        initial_prompt="public only", run_id="pytest-stageb-terminal-policy",
        acceptance_level="fast",
    )
    assert session["final_outcome"] == "policy_violation"
    assert len(session["attempts"]) == 1
    assert session["attempts"][0]["final_outcome"] == "policy_violation"
    assert session["attempts"][0]["policy"]["allowed"] is False
    assert "feedback_prompt" in session["attempts"][0]
    assert session["attempts"][0]["feedback_prompt"] is None


def _unapplicable_but_policy_allowed_patch() -> str:
    patch = _diff(
        "rtl/int8_multiply_lanes.sv",
        old="this line is not present in the frozen or mutant source\n",
        new="replacement\n",
    )
    result = policy.validate_unified_diff(patch)
    assert result.allowed is True
    return patch


def test_malformed_or_unapplicable_diff_reports_patch_apply_failed() -> None:
    record = harness.evaluate_candidate(
        "M01", _unapplicable_but_policy_allowed_patch(),
        run_id="pytest-stageb-apply-failed", attempt_index=0, arm="one_shot",
        acceptance_level="fast",
    )
    assert record["policy"]["allowed"] is True
    assert record["final_outcome"] == "patch_apply_failed"
    assert record["failure_stage"] == "patch_apply"
    assert record["failure_category"] == "patch_apply_failed"
    assert record["patch_apply_error"]
    assert record["original_rtl_unchanged_before"] is True
    assert record["original_rtl_unchanged_after"] is True
    assert "compile" not in record and "simulation" not in record and "formal" not in record


def test_patch_apply_failure_can_receive_feedback_then_policy_is_terminal() -> None:
    forbidden = _diff("formal/top/top_formal.sv")
    backend = backends.OfflineOracleFreeMockBackend(
        {"M01": [_unapplicable_but_policy_allowed_patch(), forbidden]}
    )
    session = harness.run_backend_session(
        mutant_id="M01", backend=backend, arm="iterative", max_attempts=3,
        initial_prompt="public only", run_id="pytest-stageb-apply-retry",
        acceptance_level="fast",
    )
    assert len(session["attempts"]) == 2
    first = session["attempts"][0]
    assert first["final_outcome"] == "patch_apply_failed"
    assert first["policy"]["allowed"] is True
    assert "stage: patch_apply" in (first["feedback_prompt"] or "")
    assert "category: patch_apply_failed" in first["feedback_prompt"]
    assert session["attempts"][1]["final_outcome"] == "policy_violation"
    assert session["final_outcome"] == "policy_violation"
