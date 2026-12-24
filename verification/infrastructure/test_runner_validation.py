"""Fail-closed runner-artifact validation tests using synthetic XML/JSON."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from verification.cocotb.metadata import BASELINE_COMMIT, BASELINE_TAG
from verification.cocotb.result_validation import (
    ExpectedRun,
    validate_case_artifacts,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPTS_DIR = str(_REPO_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
_RUNNER_SPEC = importlib.util.spec_from_file_location(
    "_phase2_runner_for_validation_tests", _REPO_ROOT / "scripts" / "run_phase2_tests.py"
)
assert _RUNNER_SPEC is not None and _RUNNER_SPEC.loader is not None
_RUNNER = importlib.util.module_from_spec(_RUNNER_SPEC)
sys.modules[_RUNNER_SPEC.name] = _RUNNER
_RUNNER_SPEC.loader.exec_module(_RUNNER)


def _whitebox_expected() -> ExpectedRun:
    return ExpectedRun(
        scenario="directed-arithmetic",
        test_module="test_directed",
        testcase="test_directed_arithmetic",
        fifo_depth=4,
        seed=None,
        accepted_target=None,
        harness_mode="whitebox",
    )


def _random_expected() -> ExpectedRun:
    return ExpectedRun(
        scenario="random-regression",
        test_module="test_random",
        testcase="test_random_regression",
        fifo_depth=4,
        seed=5519,
        accepted_target=1000,
        harness_mode="whitebox",
    )


def _blackbox_expected() -> ExpectedRun:
    return ExpectedRun(
        scenario="blackbox-streaming",
        test_module="test_blackbox",
        testcase="test_blackbox_streaming",
        fifo_depth=4,
        seed=None,
        accepted_target=None,
        harness_mode="blackbox",
    )


def _payload(expected: ExpectedRun) -> dict[str, Any]:
    whitebox = expected.harness_mode == "whitebox"
    return {
        "schema": 1,
        "harness_mode": expected.harness_mode,
        "scenario": expected.scenario,
        "test_module": expected.test_module,
        "testcase": expected.testcase,
        "status": "PASS",
        "fifo_depth": expected.fifo_depth,
        "seed": expected.seed,
        "accepted_target": expected.accepted_target,
        "cycles": 5,
        "driver": {"attempted": 1, "accepted": 1},
        "accounting": {"accepted": 1, "completed": 1, "flushed": 0, "outstanding": 0},
        "scoreboard": {},
        "monitors": {
            "input_handshakes": 1,
            "output_handshakes": 1,
            "protocol_checks": 2,
            "whitebox_checks": 1 if whitebox else 0,
        },
        "reset_events": [],
        "test_metrics": {},
        "coverage": {"whitebox_enabled": whitebox, "bins": {}},
        "runtime": {"python": "synthetic", "cocotb": "synthetic", "simulator": "icarus"},
        "baseline_commit": BASELINE_COMMIT,
        "baseline_tag": BASELINE_TAG,
    }


def _xml(
    expected: ExpectedRun,
    *,
    suite_tests: str = "1",
    suite_errors: str = "0",
    suite_failures: str = "0",
    suite_skipped: str = "0",
    suite_name: str | None = None,
    testcase_classname: str | None = None,
    testcase_name: str | None = None,
    testcase_children: str = "",
    extra_testcase: str = "",
) -> str:
    return (
        "<?xml version='1.0' encoding='utf-8'?>\n"
        '<testsuites name="synthetic">'
        f'<testsuite name="{suite_name or expected.test_module}" '
        f'errors="{suite_errors}" failures="{suite_failures}" '
        f'skipped="{suite_skipped}" tests="{suite_tests}">'
        f'<testcase classname="{testcase_classname or expected.test_module}" '
        f'name="{testcase_name or expected.testcase}">'
        f"{testcase_children}</testcase>{extra_testcase}"
        "</testsuite></testsuites>"
    )


def _validate(
    tmp_path: Path,
    expected: ExpectedRun,
    *,
    payload: dict[str, Any] | None = None,
    xml_text: str | None = None,
    returned: Path | str | None = "same",
    write_json: bool = True,
    write_xml: bool = True,
):
    xml_path = tmp_path / "results.xml"
    json_path = tmp_path / "result.json"
    if write_xml:
        xml_path.write_text(
            xml_text if xml_text is not None else _xml(expected), encoding="utf-8"
        )
    if write_json:
        json_path.write_text(
            json.dumps(payload if payload is not None else _payload(expected)),
            encoding="utf-8",
        )
    returned_path: Path | str | None
    if returned == "same":
        returned_path = xml_path
    else:
        returned_path = returned
    return validate_case_artifacts(
        xml_path,
        json_path,
        expected,
        runner_returned_path=returned_path,
    )


def test_valid_whitebox_artifacts_pass(tmp_path: Path) -> None:
    expected = _whitebox_expected()
    result = _validate(tmp_path, expected)
    assert result.ok, result.errors
    assert result.errors == ()
    assert result.executed_tests == ("test_directed.test_directed_arithmetic",)


def test_valid_blackbox_artifacts_pass(tmp_path: Path) -> None:
    expected = _blackbox_expected()
    result = _validate(tmp_path, expected)
    assert result.ok, result.errors
    assert result.executed_tests == ("test_blackbox.test_blackbox_streaming",)


def test_missing_runner_return_path_fails_closed(tmp_path: Path) -> None:
    result = _validate(tmp_path, _whitebox_expected(), returned=None)
    assert not result.ok
    assert any("runner" in error for error in result.errors)


def test_wrong_runner_return_path_fails_closed(tmp_path: Path) -> None:
    result = _validate(
        tmp_path,
        _whitebox_expected(),
        returned=tmp_path / "different-results.xml",
    )
    assert not result.ok
    assert any("runner returned" in error for error in result.errors)


def test_missing_junit_xml_fails_closed(tmp_path: Path) -> None:
    result = _validate(tmp_path, _whitebox_expected(), write_xml=False)
    assert not result.ok
    assert any("JUnit XML is missing" in error for error in result.errors)


def test_malformed_junit_xml_fails_closed(tmp_path: Path) -> None:
    result = _validate(
        tmp_path, _whitebox_expected(), xml_text="<testsuites><testsuite"
    )
    assert not result.ok
    assert any("JUnit XML is malformed" in error for error in result.errors)


def test_missing_custom_json_fails_closed(tmp_path: Path) -> None:
    result = _validate(tmp_path, _whitebox_expected(), write_json=False)
    assert not result.ok
    assert any("custom result JSON is missing" in error for error in result.errors)


@pytest.mark.parametrize("text", ["{not valid json", "[]"])
def test_malformed_custom_json_fails_closed(tmp_path: Path, text: str) -> None:
    xml_path = tmp_path / "results.xml"
    json_path = tmp_path / "result.json"
    xml_path.write_text(_xml(_whitebox_expected()), encoding="utf-8")
    json_path.write_text(text, encoding="utf-8")
    result = validate_case_artifacts(
        xml_path, json_path, _whitebox_expected(), runner_returned_path=xml_path
    )
    assert not result.ok
    assert any("custom result JSON" in error for error in result.errors)


@pytest.mark.parametrize(
    ("suite_errors", "suite_failures", "suite_skipped", "child", "needle"),
    [
        ("1", "0", "0", "<error message='boom'/>", "error"),
        ("0", "1", "0", "<failure message='boom'/>", "failure"),
        ("0", "0", "1", "<skipped/>", "skipped"),
    ],
)
def test_failed_errored_or_skipped_junit_test_fails_closed(
    tmp_path: Path,
    suite_errors: str,
    suite_failures: str,
    suite_skipped: str,
    child: str,
    needle: str,
) -> None:
    expected = _whitebox_expected()
    xml_text = _xml(
        expected,
        suite_errors=suite_errors,
        suite_failures=suite_failures,
        suite_skipped=suite_skipped,
        testcase_children=child,
    )
    result = _validate(tmp_path, expected, xml_text=xml_text)
    assert not result.ok
    assert any(needle in error for error in result.errors)


def test_wrong_junit_identity_fails_closed(tmp_path: Path) -> None:
    result = _validate(
        tmp_path,
        _whitebox_expected(),
        xml_text=_xml(_whitebox_expected(), testcase_name="test_other"),
    )
    assert not result.ok
    assert any("JUnit test identity" in error for error in result.errors)


def test_wrong_junit_test_count_fails_closed(tmp_path: Path) -> None:
    expected = _whitebox_expected()
    extra = (
        f'<testcase classname="{expected.test_module}" '
        f'name="{expected.testcase}"/>'
    )
    result = _validate(
        tmp_path,
        expected,
        xml_text=_xml(expected, suite_tests="2", extra_testcase=extra),
    )
    assert not result.ok
    assert any("executed 2 testcase" in error for error in result.errors)
    assert any("reports 2 tests" in error for error in result.errors)


def test_missing_junit_testcase_fails_closed(tmp_path: Path) -> None:
    expected = _whitebox_expected()
    empty = (
        '<testsuites><testsuite name="test_directed" tests="1" '
        'errors="0" failures="0" skipped="0"></testsuite></testsuites>'
    )
    result = _validate(tmp_path, expected, xml_text=empty)
    assert not result.ok
    assert any("executed 0 testcase" in error for error in result.errors)


def test_nonzero_junit_suite_count_without_child_fails_closed(tmp_path: Path) -> None:
    result = _validate(
        tmp_path,
        _whitebox_expected(),
        xml_text=_xml(_whitebox_expected(), suite_failures="1"),
    )
    assert not result.ok
    assert any("reports 1 failures" in error for error in result.errors)


def test_custom_status_fail_fails_closed(tmp_path: Path) -> None:
    payload = _payload(_whitebox_expected())
    payload["status"] = "FAIL"
    result = _validate(tmp_path, _whitebox_expected(), payload=payload)
    assert not result.ok
    assert any("status is 'FAIL'" in error for error in result.errors)


@pytest.mark.parametrize(
    "field",
    ["scenario", "test_module", "testcase", "fifo_depth", "seed", "accepted_target"],
)
def test_custom_metadata_mismatch_fails_closed(
    tmp_path: Path, field: str
) -> None:
    expected = _random_expected()
    payload = _payload(expected)
    payload[field] = "wrong" if field == "scenario" else 999
    result = _validate(tmp_path, expected, payload=payload)
    assert not result.ok
    assert any(field in error for error in result.errors)


@pytest.mark.parametrize(
    "field",
    ["coverage", "cycles", "harness_mode", "test_module", "testcase"],
)
def test_custom_result_missing_required_field_fails_closed(
    tmp_path: Path, field: str
) -> None:
    payload = _payload(_whitebox_expected())
    del payload[field]
    result = _validate(tmp_path, _whitebox_expected(), payload=payload)
    assert not result.ok
    assert any(field in error for error in result.errors)


def test_whitebox_run_with_zero_whitebox_checks_fails_closed(tmp_path: Path) -> None:
    payload = _payload(_whitebox_expected())
    payload["monitors"]["whitebox_checks"] = 0
    result = _validate(tmp_path, _whitebox_expected(), payload=payload)
    assert not result.ok
    assert any("no white-box checks" in error for error in result.errors)


def test_blackbox_run_with_whitebox_checks_fails_closed(tmp_path: Path) -> None:
    payload = _payload(_blackbox_expected())
    payload["monitors"]["whitebox_checks"] = 1
    result = _validate(tmp_path, _blackbox_expected(), payload=payload)
    assert not result.ok
    assert any("black-box-only run reports white-box checks" in error for error in result.errors)


def test_junit_failure_contradicts_custom_pass_fails_closed(tmp_path: Path) -> None:
    expected = _whitebox_expected()
    xml_text = _xml(
        expected,
        suite_failures="1",
        testcase_children="<failure message='mismatch'/>",
    )
    result = _validate(tmp_path, expected, xml_text=xml_text)
    assert not result.ok
    # Custom JSON says PASS, but the independent JUnit result says failure.
    assert payload_status(tmp_path) == "PASS"
    assert any("failure" in error for error in result.errors)


def payload_status(tmp_path: Path) -> str:
    return json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["status"]


class _FakeRunner:
    def __init__(self, callback):
        self.callback = callback

    def test(self, **kwargs):
        return self.callback(kwargs)


def _run_with_fake_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, callback
) -> tuple[dict[str, Any], dict[str, Any]]:
    base_dir = tmp_path / "runner_case"
    expected = _whitebox_expected()
    fake = _FakeRunner(callback)
    monkeypatch.setattr(
        _RUNNER,
        "_build_runner",
        lambda base_dir, depth, *, waves, cache: (fake, waves),
    )
    return _RUNNER._run_cocotb_case(
        base_dir, {}, "directed-arithmetic", 4
    )


def test_runner_accepts_only_validated_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = _whitebox_expected()

    def callback(kwargs):
        xml_path = Path(kwargs["results_xml"])
        json_path = Path(kwargs["extra_env"]["PHASE2_RESULT_FILE"])
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        xml_path.write_text(_xml(expected), encoding="utf-8")
        json_path.write_text(json.dumps(_payload(expected)), encoding="utf-8")
        assert kwargs["extra_env"]["PHASE2_HARNESS_MODE"] == "whitebox"
        return xml_path

    summary, coverage = _run_with_fake_runner(tmp_path, monkeypatch, callback)
    assert summary["status"] == "PASS"
    assert summary["validation"]["ok"] is True
    assert summary["validation"]["errors"] == ()
    assert summary["harness_mode"] == "whitebox"
    assert coverage == {"whitebox_enabled": True, "bins": {}}


def test_runner_fails_closed_when_junit_xml_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = _whitebox_expected()

    def callback(kwargs):
        json_path = Path(kwargs["extra_env"]["PHASE2_RESULT_FILE"])
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(_payload(expected)), encoding="utf-8")
        return Path(kwargs["results_xml"])

    summary, coverage = _run_with_fake_runner(tmp_path, monkeypatch, callback)
    assert summary["status"] == "FAIL"
    assert summary["validation"]["ok"] is False
    assert any("JUnit XML is missing" in error for error in summary["validation_errors"])
    assert "validation_file" in summary
    assert coverage == {}


def test_runner_fails_closed_when_runner_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def callback(kwargs):
        raise SystemExit(7)

    summary, coverage = _run_with_fake_runner(tmp_path, monkeypatch, callback)
    assert summary["status"] == "FAIL"
    assert summary["validation"]["ok"] is False
    assert summary["error_category"] == "simulator_toolchain_error"
    assert any("SystemExit" in error for error in summary["validation_errors"])
    assert coverage == {}
