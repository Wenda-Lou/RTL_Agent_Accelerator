"""Offline Phase 5 mapped-synthesis and STA evidence parser/validator tests."""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

from synthesis import phase5_results as vr

ROOT = Path(__file__).resolve().parents[1]


def _load_runner():
    name = "_phase5_synthesis_runner_for_tests"
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "run_phase5_synthesis.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def summary() -> dict:
    return vr.load_json(ROOT / "reports" / "phase5" / "results.json")


def test_real_curated_phase5_results_validate() -> None:
    s = vr.load_json(ROOT / "reports" / "phase5" / "results.json")
    assert vr.validate_results(s, ROOT, require_local_library=False) == []
    assert len(s["mapped"]["targets"]) == 8
    assert s["timing"]["status"] == "AVAILABLE"
    assert s["timing"]["tool_version"] == "3.2.0"
    assert len(s["timing"]["sweep"]) == 30
    assert s["timing"]["fmax_lower_bound_mhz"] == 500.0
    assert s["timing"]["fmax_upper_bound_mhz"] == pytest.approx(666.666667)
    assert s["timing"]["tool_executable"] == ".tools/opensta/bin/sta"


def test_parse_liberty_areas_finds_units_and_nand2_area() -> None:
    text = """
library (fixture) {
  time_unit : "1ns";
  cell (NAND2_X1) { area : 0.798; }
  cell (DFF_X1) { area : 4.522; }
  cell (INV_X1) { area : 0.532; }
}
"""
    areas = vr.parse_liberty_areas(text)
    assert areas["NAND2_X1"] == pytest.approx(0.798)
    assert areas["DFF_X1"] == pytest.approx(4.522)
    assert areas["INV_X1"] == pytest.approx(0.532)
    assert "DFF_X1" in areas


def test_real_yosys_stat_json_matches_curated_target() -> None:
    log = """Yosys log
{
   "creator": "Yosys 0.72+113",
   "modules": {"\\\\dot_product_top": {}},
   "design": {"num_cells": 2055, "area": 2697.506, "num_cells_by_type": {"DFF_X1": 103}}
}
End of script"""
    parsed = vr.parse_yosys_stat_json(log)
    assert parsed["design"]["area"] == pytest.approx(2697.506)
    assert parsed["design"]["num_cells"] == 2055
    assert parsed["design"]["num_cells_by_type"]["DFF_X1"] == 103


def test_ge_and_area_metrics_for_top_d4_are_real_mapped_values(summary: dict) -> None:
    t = summary["mapped"]["targets"]["top_d4"]
    assert t["area_um2"] == pytest.approx(3238.55)
    assert t["area_ge"] == pytest.approx(3238.55 / 0.798)
    assert t["sequential_cells"] == 165
    assert t["combinational_cells"] == 2107
    assert sum(t["cell_types"].values()) == t["total_cells"] == 2272
    assert not any(name.startswith("$") for name in t["cell_types"])


def test_unmapped_generic_cell_is_rejected() -> None:
    stat = {"design": {"num_cells": 1, "area": 1.0, "num_cells_by_type": {"$_AND_": 1}, "sequential_area": 0.0}}
    with pytest.raises(ValueError, match="unmapped/unknown"):
        vr.summarize_mapped(stat, {"NAND2_X1": 0.798})


def test_unknown_library_cell_is_rejected() -> None:
    stat = {"design": {"num_cells": 1, "area": 1.0, "num_cells_by_type": {"MYSTERY_CELL": 1}, "sequential_area": 0.0}}
    with pytest.raises(ValueError, match="unmapped/unknown"):
        vr.summarize_mapped(stat, {"NAND2_X1": 0.798})


def test_parse_opensta_report_checks_extracts_first_critical_path() -> None:
    report = """Startpoint: u_mid/a_reg
Endpoint: u_mid/b_reg/D
Path Group: clk
Path Type: max

  Delay    Time   Description
   0.02    0.02 ^ a_reg/Q (DFF_X1)
   0.05    0.07 v u_mid/a_reg/D (NAND2_X1)
           4.00   slack (MET)
"""
    parsed = vr.parse_opensta_checks(report)
    assert parsed == {"startpoint": "u_mid/a_reg", "endpoint": "u_mid/b_reg/D", "slack_ns": 4.0, "depth": 2}


def test_parse_opensta_negative_slack_path() -> None:
    report = "Startpoint: reg_a/Q\nEndpoint: reg_b/D\n  delay\n          -0.325   slack (VIOLATED)\n"
    parsed = vr.parse_opensta_checks(report)
    assert parsed["slack_ns"] == pytest.approx(-0.325)


def test_parse_opensta_metrics_accepts_wns_tns_report_forms() -> None:
    assert vr.parse_opensta_metric("wns max -0.1234\n", "wns") == pytest.approx(-0.1234)
    assert vr.parse_opensta_metric("wns: 0.000\n", "wns") == 0.0
    assert vr.parse_opensta_metric("tns max -1.2300\n", "tns") == pytest.approx(-1.23)
    assert vr.parse_opensta_metric("worst slack max 1.234500\n", "worst slack") == pytest.approx(1.2345)
    with pytest.raises(ValueError):
        vr.parse_opensta_checks("Startpoint: a\nEndpoint: b\n")


def test_unavailable_timing_requires_empty_sweep_and_null_numbers(summary: dict) -> None:
    timing = {
        "status": "UNAVAILABLE_TOOL_MISSING", "sweep": [], "reason": "fixture: sta unavailable",
        "wns_ns": None, "tns_ns": None, "fmax_mhz": None, "critical_startpoint": None,
        "critical_endpoint": None,
    }
    assert vr.validate_timing(timing) == []
    bad = deepcopy(timing)
    bad["wns_ns"] = 0.0
    assert any("must not state wns_ns" in e for e in vr.validate_timing(bad))
    bad = deepcopy(timing)
    bad["sweep"] = [{"period_ns": 10.0}]
    assert any("empty sweep" in e for e in vr.validate_timing(bad))


def test_available_timing_requires_complete_metric_points() -> None:
    timing = {
        "status": "AVAILABLE",
        "sweep": [{"period_ns": 10.0, "wns_ns": 0.0, "tns_ns": 0.0, "worst_slack_ns": 1.234, "startpoint": "a", "endpoint": "b", "depth": 3}],
        "max_measured_fmax_mhz": 100.0,
        "fmax_lower_bound_mhz": 100.0,
        "fmax_upper_bound_mhz": None,
        "meets_10ns_target": True,
    }
    assert vr.validate_timing(timing) == []
    timing["sweep"][0]["wns_ns"] = None
    assert any("numeric wns_ns" in e for e in vr.validate_timing(timing))


def test_missing_opensta_raises_tool_unavailable(monkeypatch: pytest.MonkeyPatch, summary: dict) -> None:
    run = _load_runner()
    monkeypatch.setattr(run.shutil, "which", lambda _name: None)
    with pytest.raises(run.ToolUnavailable) as caught:
        run.run_sta(summary["mapped"])
    assert "no timing was run" in str(caught.value)


def test_frozen_rtl_hash_mismatch_is_detected_in_temporary_root(tmp_path: Path) -> None:
    for relative in vr.FROZEN_RTL:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    assert vr.frozen_rtl_errors(tmp_path) == []
    target = tmp_path / "rtl" / "sync_fifo.sv"
    target.write_bytes(target.read_bytes() + b"\n// tampered\n")
    assert any("sync_fifo.sv" in e for e in vr.frozen_rtl_errors(tmp_path))


def test_summary_rejects_tampered_frozen_hash_record(summary: dict) -> None:
    bad = deepcopy(summary)
    bad["original_rtl_sha256"]["rtl/sync_fifo.sv"] = "0" * 64
    assert any("original RTL hashes differ" in e for e in vr.validate_results(bad, ROOT, require_local_library=False))


def test_summary_rejects_mismatched_ge_arithmetic(summary: dict) -> None:
    bad = deepcopy(summary)
    bad["mapped"]["targets"]["top_d4"]["area_ge"] += 1.0
    assert any("GE arithmetic mismatch" in e for e in vr.validate_results(bad, ROOT, require_local_library=False))


def test_manifest_integrity_tampering_is_rejected(summary: dict, tmp_path: Path) -> None:
    # Minimal root for offline evidence/provenance validation; physical
    # ignored-library provisioning is checked separately by --validate-only.
    for relative in vr.FROZEN_RTL:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    (tmp_path / "synthesis").mkdir()
    shutil.copyfile(ROOT / "synthesis" / "library_provenance.json", tmp_path / "synthesis" / "library_provenance.json")
    shutil.copytree(ROOT / "reports" / "phase5", tmp_path / "reports" / "phase5")
    assert vr.validate_results(summary, tmp_path, require_local_library=False) == []
    (tmp_path / "reports" / "phase5" / "extra.txt").write_text("unlisted\n", encoding="utf-8")
    assert any("coverage mismatch" in e for e in vr.validate_results(summary, tmp_path, require_local_library=False))
    (tmp_path / "reports" / "phase5" / "SHA256SUMS.txt").write_text("0" * 64 + "  results.json\n", encoding="utf-8")
    assert any("manifest" in e for e in vr.validate_results(summary, tmp_path, require_local_library=False))


def test_provenance_units_nand_license_and_opensta_blocker(summary: dict) -> None:
    prov = vr.load_json(ROOT / "synthesis" / "library_provenance.json")
    assert vr.validate_provenance(prov, ROOT, require_local_library=False) == []
    assert prov["library"]["nand2_x1"]["area_um2"] == 0.798
    assert prov["library"]["liberty_units"]["time"] == "1ns"
    assert prov["library"]["liberty_units"]["capacitive_load"] == "1ff (1 fF)"
    assert prov["library"]["license"]["spdx_id"] == "Apache-2.0"
    assert "not_installed_native_windows" in prov["opensta"]["status"]
    assert prov["opensta"]["official_master_commit_at_probe"] == "f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3"
    assert prov["opensta"]["source_archive_sha256"] == "56d20f68dc527e738c971105210509ac46bc1ad6caf7e605a30656b57d745342"
    assert summary["timing"]["status"] == "AVAILABLE"
    assert summary["timing"]["max_measured_fmax_mhz"] == 500.0
    assert summary["timing"]["raw_artifact_fmax_upper_bound_mhz"] == 1000.0


def test_real_curated_timing_matches_measured_boundaries(summary: dict) -> None:
    sweep = summary["timing"]["sweep"]
    passing = [r for r in sweep if r["status"] == "PASS"]
    failing = [r for r in sweep if r["status"] == "NEGATIVE_SLACK"]
    assert min(r["period_ns"] for r in passing) == 2.0
    assert min(r["period_ns"] for r in failing) == 1.0
    assert max(r["period_ns"] for r in failing) == 1.5
    assert all(r["wns_ns"] == 0.0 and r["tns_ns"] == 0.0 for r in passing)
    assert all(r["wns_ns"] < 0.0 for r in failing)
    assert all(r["startpoint"] == "rst_n" and r["endpoint"] == "in_ready" for r in sweep)
    assert {r["target"]: r["depth"] for r in sweep if r["period_ns"] == 10.0} == {
        "top_d1": 9, "top_d3": 10, "top_d4": 10,
    }


def test_opensta_tcl_and_workflow_manual_contract() -> None:
    tcl = (ROOT / "synthesis" / "opensta.tcl").read_text(encoding="utf-8")
    for command in ("read_liberty", "read_verilog", "link_design", "read_sdc", "report_checks", "report_wns", "report_tns", "report_worst_slack"):
        assert command in tcl
    workflow = (ROOT / ".github" / "workflows" / "synthesis-sta.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow and "\n  push:" not in workflow and "\n  pull_request:" not in workflow
    assert "actions/cache@v4" in workflow and "actions/upload-artifact@v4" in workflow
    assert "runs-on: ubuntu-latest" in workflow and "timeout-minutes: 45" in workflow
    assert "persist-credentials: false" in workflow and "fetch-depth: 0" in workflow
    assert "sha256sum --check --strict" in workflow
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License\n\nCopyright (c) 2026 Wenda Lou\n")
