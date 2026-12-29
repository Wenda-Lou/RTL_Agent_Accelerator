"""Phase 3A.1 repository hygiene and tool-discovery checks.

These tests do not run or verify accelerator hardware; the RTL cocotb runner is
scripts/run_phase2_tests.py, and scripts/run_phase1_tests.py remains the
independent SystemVerilog bring-up regression.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run_script(script: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_repository_layout_and_phase2_artifacts() -> None:
    result = _run_script("check_repository.py")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "not a substitute for accelerator verification" in result.stdout


def test_frozen_rtl_matches_the_approved_phase1_baseline() -> None:
    from verification.cocotb.metadata import verify_frozen_rtl_hashes

    assert verify_frozen_rtl_hashes() == []


def test_rtl_area_contains_the_approved_phase1_modules() -> None:
    modules = {
        "sync_fifo.sv",
        "int8_multiply_lanes.sv",
        "dot_product_add_tree.sv",
        "dot_product_top.sv",
    }
    actual = {path.name for path in (ROOT / "rtl").glob("*.sv")}
    assert actual == modules
    assert all((ROOT / "rtl" / name).stat().st_size > 0 for name in modules)


def test_agent_area_contains_only_reviewed_phase4_modules() -> None:
    expected = {
        "README.md", "__init__.py", "backends.py", "deepseek_backend.py",
        "feedback.py", "harness.py", "policy.py",
    }
    actual = {
        path.name for path in (ROOT / "agent").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert actual == expected


def test_python_tool_profile_works_without_hardware_tools() -> None:
    result = _run_script("check_toolchain.py", "--require", "python")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Required profiles satisfied: python" in result.stdout


def test_toolchain_report_is_machine_readable() -> None:
    result = _run_script("check_toolchain.py", "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    tools = {tool["name"]: tool for tool in report["tools"]}
    assert tools["python"]["available"] is True
    assert tools["pytest"]["available"] is True
    assert tools["cocotb"]["available"] is True


def test_missing_required_tool_is_reported() -> None:
    # A deliberately impossible profile makes the failure path explicit
    # without depending on what happens to be installed on this machine.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'scripts'); "
                "import check_toolchain as ct; "
                "ct._find_executable = lambda name: None; "
                "sys.argv = ['check_toolchain.py', '--require', 'synthesis']; "
                "raise SystemExit(ct.main())"
            ),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "Required tools missing:" in result.stderr
