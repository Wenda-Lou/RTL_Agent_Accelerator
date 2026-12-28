"""Fail-closed validation for Phase 3B mutation-benchmark results.

The validator trusts no aggregate or kill flag: it recomputes eligibility,
kill credit, denominators and hashes from declared results and curated files.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BASE_COMMIT = "2dc1f950c42d9aad678e45a9f6e58f10607776d3"
FROZEN_RTL_SHA256 = {
    "rtl/sync_fifo.sv": "7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b",
    "rtl/int8_multiply_lanes.sv": "d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620",
    "rtl/dot_product_add_tree.sv": "14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72",
    "rtl/dot_product_top.sv": "d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c",
}
IMMUTABLE_TAGS = {
    "v0.1.0-rtl-baseline": ("86de572482104ba4edc400ace473f568332ae4a3", "6f0c747687567446040885524c32b017dd200eb4"),
    "v0.2.0-functional-dv": ("4a4ce95c29c7189c10a89664d78be3bc877f98fd", "ec04fafbc98006e872ac620d6e71b259bbe251b6"),
    "v0.3.0-formal": ("3868f763737e7fcfa24528d8fdc203a3b5fc10a6", BASE_COMMIT),
}
CLASSIFICATIONS = {"eligible", "equivalent", "invalid"}
SIM_KILL_CATEGORIES = {
    "arithmetic_mismatch",
    "protocol_violation",
    "transaction_conservation_failure",
    "coverage_failure",
}
FORMAL_RESULTS = {"PASS", "FAIL_WITH_CEX", "TIMEOUT", "ERROR", "UNKNOWN"}
SIM_RESULTS = {"PASS", "FAIL", "TIMEOUT", "ERROR", "UNKNOWN"}
ASSERTION_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected JSON object")
    return value


def frozen_rtl_errors(root: Path = ROOT) -> list[str]:
    errors = []
    for relative, expected in FROZEN_RTL_SHA256.items():
        path = root / relative
        if not path.is_file():
            errors.append(f"missing frozen RTL {relative}")
        else:
            actual = sha256_file(path)
            if actual != expected:
                errors.append(f"frozen RTL changed: {relative}: expected {expected}, got {actual}")
    return errors


def validate_catalog(catalog: dict[str, Any], root: Path = ROOT) -> list[str]:
    """Validate catalog metadata, patch hashes, unique anchors and forbidden paths."""
    errors: list[str] = []
    if catalog.get("schema") != 2:
        errors.append("catalog schema must be 2")
    if catalog.get("baseline_commit") != BASE_COMMIT:
        errors.append("catalog baseline_commit is not the frozen Stage B baseline")
    mutants = catalog.get("mutants")
    if not isinstance(mutants, list) or not mutants:
        return errors + ["catalog mutants must be a non-empty list"]
    seen: set[str] = set()
    for m in mutants:
        if not isinstance(m, dict):
            errors.append("catalog mutant entry is not an object")
            continue
        mid = m.get("id")
        if not isinstance(mid, str) or not mid or mid in seen:
            errors.append(f"invalid or duplicate mutant id: {mid!r}")
            continue
        seen.add(mid)
        if m.get("classification") not in CLASSIFICATIONS:
            errors.append(f"{mid}: invalid classification")
        if m.get("classification") == "equivalent" and not m.get("equivalence_reason"):
            errors.append(f"{mid}: equivalent control needs equivalence_reason")
        target = m.get("file")
        if target not in FROZEN_RTL_SHA256:
            errors.append(f"{mid}: mutant targets non-frozen or foreign file {target!r}")
        patch_rel = m.get("patch")
        if not isinstance(patch_rel, str) or Path(patch_rel).is_absolute() or ".." in Path(patch_rel).parts:
            errors.append(f"{mid}: unsafe or missing patch path")
            continue
        patch = root / "benchmarks" / "mutants" / patch_rel
        if not patch.is_file():
            errors.append(f"{mid}: missing patch {patch_rel}")
            continue
        if sha256_file(patch) != m.get("patch_sha256"):
            errors.append(f"{mid}: patch SHA-256 does not match catalog")
        old = m.get("old")
        if not isinstance(old, str) or not old:
            errors.append(f"{mid}: missing mutation anchor")
            continue
        if hashlib.sha256(old.encode("utf-8")).hexdigest() != m.get("anchor_sha256"):
            errors.append(f"{mid}: anchor hash does not match catalog")
        source_path = root / str(target) if isinstance(target, str) else None
        if source_path is not None and source_path.is_file():
            source = source_path.read_text(encoding="utf-8")
            if source.count(old) != 1:
                errors.append(f"{mid}: patch anchor matches {source.count(old)} times (expected one)")
            new = m.get("new")
            if not isinstance(new, str) or not new or new == old:
                errors.append(f"{mid}: mutation replacement is empty or a no-op")
        # No absolute/private paths belong in a public curated catalog.
        raw = json.dumps(m)
        if re.search(r"[A-Za-z]:\\\\|[A-Za-z]:/|/home/|/Users/", raw):
            errors.append(f"{mid}: absolute local path in catalog entry")
    return errors


def _assertion_step(entry: dict[str, Any]) -> tuple[bool, bool]:
    step = entry.get("cex_step")
    return isinstance(step, int) and not isinstance(step, bool) and step >= 0, bool(entry.get("failed_assertions"))


def _validate_formal_evidence(
    mid: str, entry: dict[str, Any], curated: Path, errors: list[str]
) -> tuple[bool, int, bool]:
    """Return (is a CEX status, validated VCD size, evidence bundle is valid)."""
    errors_before = len(errors)
    status = entry.get("status")
    if status not in FORMAL_RESULTS:
        errors.append(f"{mid}: invalid formal status {status!r}")
        return False, 0, False
    assertions = entry.get("failed_assertions")
    step_ok, assertions_ok = _assertion_step(entry)
    is_cex = status == "FAIL_WITH_CEX"
    if assertions is not None and not isinstance(assertions, list):
        errors.append(f"{mid}: failed_assertions must be a list")
        assertions = []
    assertions = assertions or []
    if any(not isinstance(x, str) or not ASSERTION_RE.fullmatch(x) for x in assertions):
        errors.append(f"{mid}: malformed or nameless assertion id")
    if is_cex:
        if not assertions:
            errors.append(f"{mid}: FAIL_WITH_CEX requires at least one named failed assertion")
        if not step_ok:
            errors.append(f"{mid}: FAIL_WITH_CEX requires a nonnegative integer CEX step")
    elif assertions or entry.get("cex_step") is not None:
        errors.append(f"{mid}: non-CEX formal result must not carry assertion/step evidence")
    rel = entry.get("cex_vcd")
    if not is_cex:
        if rel is not None or entry.get("cex_vcd_sha256") is not None or entry.get("cex_vcd_size") is not None:
            errors.append(f"{mid}: non-CEX formal result must not name a curated VCD")
        return False, 0, False
    if not isinstance(rel, str) or Path(rel).is_absolute() or ".." in Path(rel).parts:
        errors.append(f"{mid}: CEX VCD path is missing or unsafe")
        return True, 0, False
    if Path(rel).as_posix() != f"witnesses/{mid}.vcd":
        errors.append(f"{mid}: CEX VCD path must be witnesses/{mid}.vcd")
    path = curated / rel
    if not path.is_file():
        errors.append(f"{mid}: curated CEX VCD is missing: {rel}")
        return True, 0, False
    size = path.stat().st_size
    if size <= 0:
        errors.append(f"{mid}: curated CEX VCD is empty")
    vcd_prefix = path.read_bytes().lstrip()
    if not vcd_prefix.startswith((b"$version", b"$date", b"$timescale")) or b"$enddefinitions $end" not in vcd_prefix:
        errors.append(f"{mid}: CEX VCD lacks a VCD header/definition section")
    if size != entry.get("cex_vcd_size"):
        errors.append(f"{mid}: CEX VCD size mismatch")
    if sha256_file(path) != entry.get("cex_vcd_sha256"):
        errors.append(f"{mid}: CEX VCD SHA-256 mismatch")
    return True, size, len(errors) == errors_before


def validate_summary(summary: dict[str, Any], root: Path = ROOT) -> list[str]:
    """Recompute all kill credit, rates and curated evidence relationships."""
    errors: list[str] = []
    curated = root / "reports" / "phase3b"
    if summary.get("schema") != 1 or summary.get("stage") != "Phase3B Stage B":
        errors.append("summary schema/stage is not Phase3B Stage B")
    baseline = summary.get("baseline") or {}
    if baseline.get("base_commit") != BASE_COMMIT:
        errors.append("baseline commit does not match the frozen Stage B base")
    if not isinstance(baseline.get("head"), str) or not re.fullmatch(r"[0-9a-f]{40}", baseline["head"]):
        errors.append("baseline head is not a full Git commit SHA")
    if baseline.get("baseline_is_ancestor") is not True:
        errors.append("baseline is not recorded as an ancestor of the run HEAD")
    if baseline.get("frozen_rtl_sha256") != FROZEN_RTL_SHA256:
        errors.append("baseline frozen RTL hash record differs from the immutable expected set")
    errors.extend(frozen_rtl_errors(root))
    catalog_path = root / "benchmarks" / "mutants" / "catalog.json"
    if not catalog_path.is_file():
        return errors + ["catalog.json is missing"]
    if sha256_file(catalog_path) != (summary.get("catalog") or {}).get("sha256"):
        errors.append("catalog SHA-256 differs from summary")
    try:
        catalog = load_json(catalog_path)
    except Exception as exc:  # pragma: no cover - defensive
        return errors + [f"catalog cannot be loaded: {exc}"]
    errors.extend(validate_catalog(catalog, root))
    by_id = {m["id"]: m for m in catalog.get("mutants", []) if isinstance(m, dict) and "id" in m}
    stated = summary.get("mutants")
    if not isinstance(stated, dict):
        return errors + ["summary mutants must be an object"]
    if set(stated) != set(by_id):
        errors.append("summary mutant ids differ from catalog")
    expected_sim_kills: set[str] = set()
    expected_formal_kills: set[str] = set()
    cex_ids: set[str] = set()
    vcd_sizes: dict[str, int] = {}
    for mid, definition in by_id.items():
        e = stated.get(mid)
        if not isinstance(e, dict):
            errors.append(f"{mid}: missing summary record")
            continue
        cls = definition.get("classification")
        if e.get("classification") != cls or e.get("id") != mid:
            errors.append(f"{mid}: classification/id differs from catalog")
        if e.get("target_file") != definition.get("file"):
            errors.append(f"{mid}: target file differs from catalog")
        if e.get("patch_sha256") != definition.get("patch_sha256"):
            errors.append(f"{mid}: patch hash differs from catalog")
        if e.get("original_rtl_unchanged_before") is not True or e.get("original_rtl_unchanged_after") is not True:
            errors.append(f"{mid}: frozen-RTL before/after check was not PASS")
        included = e.get("included_in_kill_rate_denominator")
        if included is not (cls == "eligible"):
            errors.append(f"{mid}: denominator inclusion contradicts classification")
        compile_result = e.get("compile") or {}
        if compile_result.get("status") not in {"PASS", "FAIL"}:
            errors.append(f"{mid}: invalid compile status")
        runs = compile_result.get("runs")
        if not isinstance(runs, list) or len(runs) != 3 or sorted(r.get("depth") for r in runs) != [1, 3, 4]:
            errors.append(f"{mid}: compile must cover depths 1, 3, 4")
        elif any(r.get("status") != "PASS" and r.get("returncode") != 0 for r in runs):
            errors.append(f"{mid}: compile-log status contradiction")
        if cls in {"eligible", "equivalent"} and compile_result.get("status") != "PASS":
            errors.append(f"{mid}: {cls} mutant must compile cleanly")
        if cls == "invalid" and compile_result.get("status") != "FAIL":
            errors.append(f"{mid}: invalid mutant must record compile failure")
        sim = e.get("simulation") or {}
        sim_status = sim.get("status")
        if sim_status not in SIM_RESULTS:
            errors.append(f"{mid}: invalid simulation status {sim_status!r}")
        category = sim.get("failure_category")
        first = sim.get("first_failure")
        sim_credit = (
            cls == "eligible"
            and sim_status == "FAIL"
            and category in SIM_KILL_CATEGORIES
            and isinstance(first, dict)
            and first.get("error_category") == category
            and isinstance(first.get("message"), str)
            and bool(first["message"].strip())
        )
        if sim_credit:
            expected_sim_kills.add(mid)
        if sim.get("kill_credit") is not sim_credit:
            errors.append(f"{mid}: simulation kill credit contradicts validated evidence")
        if sim_status == "FAIL" and not (isinstance(first, dict) and first.get("message")):
            errors.append(f"{mid}: simulation FAIL requires a real failing test/mismatch message")
        if sim_status != "FAIL" and first is not None:
            errors.append(f"{mid}: non-FAIL simulation must not carry mismatch evidence")
        formal = e.get("formal") or {}
        formal_cex, vcd_size, formal_evidence_valid = _validate_formal_evidence(mid, formal, curated, errors)
        formal_credit = cls == "eligible" and formal_evidence_valid
        if formal.get("kill_credit") is not formal_credit:
            errors.append(f"{mid}: formal kill credit contradicts validated CEX evidence")
        if formal_credit:
            expected_formal_kills.add(mid)
        if cls == "equivalent":
            if sim_status != "PASS" or formal.get("status") != "PASS":
                errors.append(f"{mid}: equivalent control must pass both simulation and targeted formal proof")
        if formal_cex:
            cex_ids.add(mid)
            vcd_sizes[mid] = vcd_size
    aggregates = summary.get("aggregates") or {}
    eligible = {mid for mid, m in by_id.items() if m.get("classification") == "eligible"}
    excluded = set(by_id) - eligible
    if set(aggregates.get("eligible_ids", [])) != eligible or aggregates.get("eligible_ids") != sorted(eligible):
        errors.append("aggregate eligible_ids contradicts catalog classification")
    if set(aggregates.get("excluded_ids", [])) != excluded or aggregates.get("excluded_ids") != sorted(excluded):
        errors.append("aggregate excluded_ids contradicts non-eligible classification")
    if len(eligible) != 10:
        errors.append(f"expected 10 eligible mutants, found {len(eligible)}")
    for label, killed, kind in (
        ("simulation", expected_sim_kills, "simulation"),
        ("formal", expected_formal_kills, "formal"),
        ("combined", expected_sim_kills | expected_formal_kills, "combined"),
    ):
        block = aggregates.get(label) or {}
        ids = block.get("killed_ids")
        numerator = block.get("numerator")
        denominator = block.get("denominator")
        rate = block.get("rate_percent")
        if ids != sorted(killed):
            errors.append(f"{label}: killed_ids contradict recomputed eligible kill credit")
        if numerator != len(killed) or denominator != len(eligible):
            errors.append(f"{label}: numerator/denominator contradiction")
        expected_rate = round(100.0 * len(killed) / len(eligible), 1) if eligible else 0.0
        if not isinstance(rate, (int, float)) or isinstance(rate, bool) or abs(float(rate) - expected_rate) > 1e-9:
            errors.append(f"{label}: kill-rate arithmetic contradiction")
        if any(not isinstance(x, str) for x in (ids or [])):
            errors.append(f"{label}: malformed killed_ids")
    # Curated files: every witness must be referenced, manifest covers exactly
    # all files except itself with correct digests.
    witness_dir = curated / "witnesses"
    witness_files = sorted(p for p in witness_dir.rglob("*") if p.is_file()) if witness_dir.is_dir() else []
    actual_witnesses = {p.name for p in witness_files}
    if actual_witnesses != {f"{mid}.vcd" for mid in cex_ids}:
        errors.append("curated witness set does not equal referenced formal CEX ids")
    evidence = summary.get("evidence") or {}
    if evidence.get("vcd_count") != len(witness_files):
        errors.append("evidence VCD count contradiction")
    if evidence.get("total_vcd_bytes") != sum(vcd_sizes.values()):
        errors.append("evidence VCD byte total contradiction")
    if evidence.get("unique_vcd_sha256_count") != len({sha256_file(p) for p in witness_files}):
        errors.append("evidence unique VCD hash count contradiction")
    manifest = curated / "SHA256SUMS.txt"
    if not manifest.is_file():
        errors.append("curated SHA256SUMS.txt is missing")
    else:
        entries: dict[str, str] = {}
        for number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
            match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
            if not match or "\\" in match.group(2) or match.group(2).startswith("/") or ".." in Path(match.group(2)).parts:
                errors.append(f"manifest line {number}: malformed/unsafe entry")
                continue
            rel, digest = match.group(2), match.group(1)
            if rel in entries:
                errors.append(f"manifest duplicate entry: {rel}")
            entries[rel] = digest
        actual = {
            p.relative_to(curated).as_posix()
            for p in curated.rglob("*")
            if p.is_file() and p != manifest
        }
        if set(entries) != actual:
            errors.append("manifest coverage differs from curated files")
        if evidence.get("curated_manifest_entries") != len(entries):
            errors.append("evidence manifest entry count contradiction")
        for rel, digest in entries.items():
            path = curated / rel
            if path.is_file() and sha256_file(path) != digest:
                errors.append(f"manifest SHA-256 mismatch: {rel}")
    return errors


def load_and_validate(root: Path = ROOT) -> tuple[dict[str, Any] | None, list[str]]:
    curated = root / "reports" / "phase3b"
    try:
        summary = load_json(curated / "results.json")
    except Exception as exc:
        return None, [f"cannot load curated results: {exc}"]
    return summary, validate_summary(summary, root)
