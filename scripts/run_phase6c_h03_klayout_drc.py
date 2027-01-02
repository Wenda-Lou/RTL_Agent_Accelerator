#!/usr/bin/env python3
"""Run the official H-03 IHP SG13G2 KLayout DRC deck and parse its results.

The runner is intended to execute *inside* the pinned LibreLane container
(``ghcr.io/librelane/librelane:3.1.0``), which provides KLayout 0.30.14.  It
never invokes LibreLane and never edits the frozen GDS.

The invocation mirrors LibreLane 3.1.0's IHP ``KLayout.DRC`` step:

    klayout -b -zz -r <ihp-sg13g2.drc> \
        -rd input=<GDS> -rd topcell=<top> -rd report=<lyrdb> \
        -rd no_recommended=true -rd run_mode=deep -rd threads=<CPU count>

The IHP config also sets ``KLAYOUT_DRC_RUNSET`` to the top-level
``ihp-sg13g2.drc`` and leaves the density and antenna runsets to separate
``KLayout.Density`` and ``KLayout.Antenna`` steps.  This runner therefore does
not silently add those decks.  One extra output-only switch, ``log=<path>``,
is passed so the rule deck's own log is retained alongside captured stdout.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
for candidate in (str(ROOT), str(SCRIPTS_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

H03_RUN_ID = "53237875009"
H03_ARTIFACT_ID = "18441940908"
H03_ARTIFACT_NAME = "phase6a-B-02-ihp-sg13g2-raw"
H03_GDS_SHA256 = (
    "0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a"
)
IHP_PDK_COMMIT = "e73adb4045731ddec21634146d536380057f6a26"
IHP_DECK_SHA256 = (
    "fe5dfdb174f1e7b70f46ef366831c3a7d2ef44bc90981f13a430d78c55426dd3"
)
IHP_TECH_DEFAULT_SHA256 = (
    "07930b016cdffe14c2cb82b47fbec193643347607db6d44aa1abfdece056cd2f"
)
IHP_TECH_MOD_SHA256 = (
    "66351b861f2e1dc3616f7da4622449329fc0fb847acf1d13b51e2d2cff9ca994"
)
DECK_REL = Path("ihp-sg13g2/libs.tech/klayout/tech/drc/ihp-sg13g2.drc")
DENSITY_DECK_REL = Path(
    "ihp-sg13g2/libs.tech/klayout/tech/drc/rule_decks/density.drc"
)
ANTENNA_DECK_REL = Path(
    "ihp-sg13g2/libs.tech/klayout/tech/drc/rule_decks/antenna.drc"
)
DENSITY_DECK_SHA256 = (
    "cc2f1457cbc6334f8ec726466d470fc7d0bbcf77836510e53b26ea19b401a1ac"
)
ANTENNA_DECK_SHA256 = (
    "e3e925d918d2d4e2067751326122fd1a9be9bc3cb4fa10a8aca2fc9349975362"
)
TECH_DEFAULT_REL = Path(
    "ihp-sg13g2/libs.tech/klayout/tech/drc/rule_decks/sg13g2_tech_default.json"
)
TECH_MOD_REL = Path(
    "ihp-sg13g2/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json"
)
TOPCELL = "tt_um_wenda_siliconpilot"
KLAYOUT_RUN_MODE = "deep"
KLAYOUT_NO_RECOMMENDED = "true"
GEOMETRY_PREFIXES = ("polygon:", "box:", "edge:", "edge-pair:", "path:", "point:")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise SystemExit(f"missing {label}: {path}")


def _read_json(path: Path) -> Any:
    _require_file(path, "JSON file")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _combined_log(stdout: str | bytes | None, stderr: str | bytes | None) -> str:
    stdout_text = _text(stdout)
    stderr_text = _text(stderr)
    return stdout_text + ("\n--- stderr ---\n" if stderr_text else "") + stderr_text


def _verify_artifact(artifact_dir: Path) -> dict[str, Any]:
    artifact_dir = artifact_dir.resolve()
    build_info = _read_json(artifact_dir / "phase6a_build_info.json")
    errors: list[str] = []
    if build_info.get("run_label") != "H-03":
        errors.append("phase6a_build_info.json run_label is not H-03")
    if str(build_info.get("workflow_run_id")) != H03_RUN_ID:
        errors.append(
            "phase6a_build_info.json workflow_run_id is not H-03 run 53237875009"
        )
    if build_info.get("pdk") != "ihp-sg13g2":
        errors.append("phase6a_build_info.json pdk is not ihp-sg13g2")
    if build_info.get("clock_period_ns") != 20:
        errors.append("phase6a_build_info.json clock_period_ns is not 20")
    if build_info.get("postroute_artifact_name") != H03_ARTIFACT_NAME:
        errors.append(
            "phase6a_build_info.json postroute_artifact_name is not "
            + H03_ARTIFACT_NAME
        )
    gds = artifact_dir / "runs" / "wokwi" / "final" / "gds" / f"{TOPCELL}.gds"
    if not gds.is_file():
        raise SystemExit(f"missing H-03 final GDS: {gds}")
    gds_sha = _sha256(gds)
    if gds_sha != H03_GDS_SHA256:
        errors.append(
            f"H-03 GDS SHA-256 mismatch: actual={gds_sha}, expected={H03_GDS_SHA256}"
        )
    sha_record = artifact_dir / "phase6a_gds_sha256.txt"
    if not sha_record.is_file():
        errors.append("missing H-03 GDS SHA record phase6a_gds_sha256.txt")
    else:
        record_text = sha_record.read_text(encoding="utf-8", errors="replace")
        if H03_GDS_SHA256 not in record_text:
            errors.append("phase6a_gds_sha256.txt does not record the expected H-03 GDS digest")
    if errors:
        raise SystemExit("H-03 provenance verification FAILED: " + "; ".join(errors))
    return {
        "artifact_dir": str(artifact_dir),
        "artifact_name": H03_ARTIFACT_NAME,
        "artifact_id": H03_ARTIFACT_ID,
        "hardening_run_id": H03_RUN_ID,
        "gds_path": str(gds),
        "gds_sha256": gds_sha,
        "gds_bytes": gds.stat().st_size,
        "build_info": {
            key: build_info.get(key)
            for key in (
                "run_label",
                "pdk",
                "tile",
                "clock_period_ns",
                "clock_hz",
                "workflow_run_id",
                "workflow_commit_sha",
                "workflow_ref",
                "tt_template_commit",
                "tt_support_tools_commit",
            )
        },
    }


def _included_files(
    main_deck: Path, pdk_root: Path
) -> list[dict[str, Any]]:
    pdk_root = pdk_root.resolve()
    queue: list[Path] = [main_deck.resolve()]
    seen: set[Path] = set()
    result: list[dict[str, Any]] = []
    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        try:
            current.relative_to(pdk_root)
        except ValueError as error:
            raise SystemExit(
                f"DRC deck include escapes the pinned PDK root: {current}"
            ) from error
        if not current.is_file():
            raise SystemExit(f"missing DRC include: {current}")
        text = current.read_text(encoding="utf-8", errors="replace")
        result.append(
            {
                "path": current.relative_to(pdk_root).as_posix(),
                "sha256": _sha256(current),
                "bytes": current.stat().st_size,
            }
        )
        for line in text.splitlines():
            match = re.match(r"^\s*#\s*%include\s+(.+?)\s*$", line)
            if not match:
                continue
            include = match.group(1).strip().strip("'\"")
            if not include:
                continue
            candidate = (current.parent / include).resolve()
            if candidate not in seen:
                queue.append(candidate)
    return sorted(result, key=lambda item: item["path"])


def _verify_pdk(pdk_root: Path) -> dict[str, Any]:
    pdk_root = pdk_root.resolve()
    if IHP_PDK_COMMIT not in pdk_root.parts:
        raise SystemExit(
            f"PDK root does not resolve under versions/{IHP_PDK_COMMIT}: {pdk_root}"
        )
    deck = pdk_root / DECK_REL
    tech_default = pdk_root / TECH_DEFAULT_REL
    tech_mod = pdk_root / TECH_MOD_REL
    expected = {
        deck: IHP_DECK_SHA256,
        tech_default: IHP_TECH_DEFAULT_SHA256,
        tech_mod: IHP_TECH_MOD_SHA256,
    }
    errors: list[str] = []
    for path, expected_sha in expected.items():
        if not path.is_file():
            errors.append(f"missing PDK DRC file: {path}")
            continue
        actual = _sha256(path)
        if actual != expected_sha:
            errors.append(
                f"PDK DRC file SHA-256 mismatch: {path.relative_to(pdk_root)} "
                f"actual={actual} expected={expected_sha}"
            )
    if errors:
        raise SystemExit("IHP DRC deck verification FAILED: " + "; ".join(errors))
    ruleset_files = _included_files(deck, pdk_root)
    # The deck reads these two JSON files at runtime in addition to its
    # %include files.  Include them in the canonical ruleset manifest.
    by_path = {item["path"]: item for item in ruleset_files}
    for path in (tech_default, tech_mod):
        rel = path.relative_to(pdk_root).as_posix()
        by_path[rel] = {
            "path": rel,
            "sha256": _sha256(path),
            "bytes": path.stat().st_size,
        }
    canonical = [
        {"path": by_path[key]["path"], "sha256": by_path[key]["sha256"]}
        for key in sorted(by_path)
    ]
    manifest_sha = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "pdk_commit": IHP_PDK_COMMIT,
        "pdk_root": str(pdk_root),
        "main_deck": {
            "path": str(deck),
            "relative_path": DECK_REL.as_posix(),
            "sha256": _sha256(deck),
            "bytes": deck.stat().st_size,
        },
        "tech_default_json": {
            "path": str(tech_default),
            "sha256": _sha256(tech_default),
        },
        "tech_mod_json": {
            "path": str(tech_mod),
            "sha256": _sha256(tech_mod),
        },
        "ruleset_manifest_sha256": manifest_sha,
        "ruleset_file_count": len(by_path),
        "ruleset_files": [by_path[key] for key in sorted(by_path)],
        "librelane_step_constants": {
            "KLAYOUT_DRC_RUNSET": DECK_REL.as_posix(),
            "KLAYOUT_DRC_DEFINES": {
                "no_recommended": KLAYOUT_NO_RECOMMENDED,
                "run_mode": KLAYOUT_RUN_MODE,
            },
            "density_and_antenna": (
                "separate LibreLane KLayout.Density / KLayout.Antenna steps; "
                "not part of KLayout.DRC"
            ),
        },
    }


def _split_category_path(raw: str) -> tuple[str, ...]:
    """Split a KLayout category path, respecting single/double quoted parts."""
    parts: list[str] = []
    buffer: list[str] = []
    quote: str | None = None
    for char in raw.strip():
        if quote is not None:
            if char == quote:
                quote = None
            else:
                buffer.append(char)
        elif char in ("'", '"'):
            quote = char
        elif char == ".":
            parts.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
    parts.append("".join(buffer))
    return tuple(part for part in parts if part != "")


def _category_tree(
    root: ElementTree.Element,
) -> tuple[dict[tuple[str, ...], str], dict[str, tuple[str, ...]]]:
    descriptions: dict[tuple[str, ...], str] = {}
    raw_lookup: dict[str, tuple[str, ...]] = {}

    def walk(container: ElementTree.Element, prefix: tuple[str, ...]) -> None:
        for category in container.findall("category"):
            name = (category.findtext("name") or "").strip()
            description = (category.findtext("description") or "").strip()
            path = prefix + (name,)
            descriptions[path] = description
            raw_lookup[".".join(path)] = path
            # KLayout may quote components containing dots.
            raw_lookup[
                ".".join(
                    f"'{component}'" if "." in component else component
                    for component in path
                )
            ] = path
            children = category.find("categories")
            if children is not None:
                walk(children, path)

    categories = root.find("categories")
    if categories is not None:
        walk(categories, ())
    return descriptions, raw_lookup


def _geometry_bbox(values: list[str]) -> list[float] | None:
    for value in values:
        stripped = value.strip()
        if not stripped.startswith(GEOMETRY_PREFIXES):
            continue
        pairs = re.findall(
            r"(-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
            r"\s*,\s*"
            r"(-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)",
            stripped,
        )
        if not pairs:
            continue
        xs = [float(pair[0]) for pair in pairs]
        ys = [float(pair[1]) for pair in pairs]
        return [min(xs), min(ys), max(xs), max(ys)]
    return None


def _parse_lyrdb(path: Path) -> dict[str, Any]:
    root = ElementTree.parse(path).getroot()
    if root.tag != "report-database":
        raise SystemExit(f"unexpected .lyrdb root element: {root.tag!r}")
    descriptions, raw_lookup = _category_tree(root)
    item_counts: dict[tuple[str, ...], int] = {}
    multiplicity_totals: dict[tuple[str, ...], int] = {}
    samples: dict[tuple[str, ...], dict[str, Any]] = {}
    unknown_categories: set[str] = set()

    items = root.find("items")
    if items is not None:
        for item in items.findall("item"):
            raw_category = (item.findtext("category") or "").strip()
            parsed = _split_category_path(raw_category)
            if parsed in descriptions:
                key = parsed
            elif raw_category in raw_lookup:
                key = raw_lookup[raw_category]
            else:
                key = parsed
                unknown_categories.add(raw_category)
            item_counts[key] = item_counts.get(key, 0) + 1
            multiplicity_text = (item.findtext("multiplicity") or "1").strip()
            try:
                multiplicity = int(multiplicity_text)
            except ValueError:
                multiplicity = 1
            multiplicity_totals[key] = (
                multiplicity_totals.get(key, 0) + multiplicity
            )
            if key not in samples:
                values = [
                    (value.text or "").strip()
                    for value in item.findall("./values/value")
                ]
                samples[key] = {
                    "cell": (item.findtext("cell") or "").strip() or None,
                    "multiplicity": multiplicity,
                    "values": values,
                    "bbox": _geometry_bbox(values),
                }
    all_paths = set(descriptions) | set(item_counts)
    categories: list[dict[str, Any]] = []
    for key in sorted(all_paths):
        count = item_counts.get(key, 0)
        categories.append(
            {
                "path": ".".join(key),
                "category": key[0] if len(key) == 1 else ".".join(key),
                "description": descriptions.get(key, ""),
                "item_count": count,
                "multiplicity_total": multiplicity_totals.get(key, 0),
                "sample": samples.get(key) if count else None,
            }
        )
    total_items = sum(item_counts.values())
    total_multiplicity = sum(multiplicity_totals.values())
    nonzero = [item for item in categories if item["item_count"] > 0]
    return {
        "total_items": total_items,
        "total_multiplicity": total_multiplicity,
        "declared_category_count": len(descriptions),
        "category_count_with_items": len(nonzero),
        "unknown_categories": sorted(unknown_categories),
        "categories": categories,
        "nonzero_categories": nonzero,
    }


def _write_violation_csv(path: Path, parsed: dict[str, Any]) -> None:
    rows = parsed["nonzero_categories"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "category",
                "item_count",
                "multiplicity_total",
                "sample_cell",
                "sample_bbox",
                "description",
            ]
        )
        for row in rows:
            sample = row.get("sample") or {}
            writer.writerow(
                [
                    row["path"],
                    row["item_count"],
                    row["multiplicity_total"],
                    sample.get("cell") or "",
                    json.dumps(sample.get("bbox")),
                    row.get("description") or "",
                ]
            )


def _run_supplemental_check(
    *,
    klayout: str,
    klayout_version: str,
    check_name: str,
    step_name: str,
    deck_rel: Path,
    deck_sha256: str,
    pdk_root: Path,
    pdk: dict[str, Any],
    artifact: dict[str, Any],
    topcell: str,
    out_dir: Path,
    threads: int,
    timeout: int,
    code_defines: list[tuple[str, str]],
    thread_define: tuple[str, str] | None,
    note: str,
) -> tuple[dict[str, Any], bool]:
    """Run one separate LibreLane KLayout check and parse its report."""
    started = time.monotonic()
    started_utc = datetime.now(timezone.utc).isoformat()
    deck = pdk_root / deck_rel
    if not deck.is_file():
        raise SystemExit(f"missing {step_name} deck: {deck}")
    actual_sha = _sha256(deck)
    if actual_sha != deck_sha256:
        raise SystemExit(
            f"{step_name} deck SHA-256 mismatch: {deck_rel.as_posix()} "
            f"actual={actual_sha} expected={deck_sha256}"
        )
    slug = check_name.lower()
    check_dir = out_dir / slug
    check_dir.mkdir(parents=True, exist_ok=True)
    lyrdb = check_dir / f"{slug}.klayout.lyrdb"
    deck_log = check_dir / f"{slug}.klayout.log"
    stdout_log = check_dir / "klayout_run.log"
    csv_path = check_dir / "violation_counts.csv"
    summary_path = check_dir / "summary.json"
    for stale in (lyrdb, deck_log, stdout_log, csv_path, summary_path):
        if stale.exists():
            stale.unlink()

    command = [
        klayout,
        "-b",
        "-zz",
        "-r",
        str(deck),
        "-rd",
        f"input={artifact['gds_path']}",
        "-rd",
        f"topcell={topcell}",
        "-rd",
        f"report={lyrdb}",
        "-rd",
        f"log={deck_log}",
    ]
    for key, value in code_defines:
        command.extend(["-rd", f"{key}={value}"])
    if thread_define is not None:
        command.extend(["-rd", f"{thread_define[0]}={thread_define[1]}"])

    print(f"{step_name}: {deck}  sha256={actual_sha}")
    print(f"Invocation: {shlex.join(command)}")
    subprocess_result: subprocess.CompletedProcess[str] | None = None
    tool_error: str | None = None
    try:
        subprocess_result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
            cwd=check_dir,
        )
    except subprocess.TimeoutExpired as error:
        stdout_log.write_text(
            _combined_log(error.stdout, error.stderr), encoding="utf-8"
        )
        tool_error = f"{step_name} timed out after {timeout} seconds"
    except OSError as error:
        stdout_log.write_text(
            f"failed to launch KLayout: {type(error).__name__}: {error}\n",
            encoding="utf-8",
        )
        tool_error = f"failed to launch KLayout: {type(error).__name__}: {error}"
    if subprocess_result is not None:
        stdout_log.write_text(
            _combined_log(subprocess_result.stdout, subprocess_result.stderr),
            encoding="utf-8",
        )
    returncode = subprocess_result.returncode if subprocess_result is not None else None
    run_ok = (
        returncode == 0
        and tool_error is None
        and lyrdb.is_file()
        and lyrdb.stat().st_size > 0
    )
    parsed: dict[str, Any] = {
        "total_items": 0,
        "total_multiplicity": 0,
        "declared_category_count": 0,
        "category_count_with_items": 0,
        "unknown_categories": [],
        "categories": [],
        "nonzero_categories": [],
    }
    parse_error: str | None = None
    if lyrdb.is_file() and lyrdb.stat().st_size > 0:
        try:
            parsed = _parse_lyrdb(lyrdb)
        except BaseException as error:
            parse_error = f"{type(error).__name__}: {error}"
            run_ok = False
    elif run_ok:
        parse_error = (
            f"{step_name} returned success but did not produce a usable .lyrdb report"
        )
        run_ok = False
    if parsed["nonzero_categories"]:
        _write_violation_csv(csv_path, parsed)

    status = (
        "DRC_COMPLETED"
        if run_ok and parse_error is None and tool_error is None
        else "DRC_FAILED"
    )
    clean_pass = run_ok and parse_error is None and parsed["total_items"] == 0
    verdict = (
        "CLEAN_PASS"
        if clean_pass
        else ("DRC_FAILED" if status == "DRC_FAILED" else "FINDINGS_REQUIRE_TRIAGE")
    )
    summary: dict[str, Any] = {
        "schema": 1,
        "phase": "Phase 6C H-03 KLayout DRC supplemental",
        "check_name": check_name,
        "step_name": step_name,
        "status": status,
        "verdict": verdict,
        "started_utc": started_utc,
        "wall_seconds": round(time.monotonic() - started, 6),
        "tool": {
            "name": "KLayout",
            "version": klayout_version,
            "executable": klayout,
            "returncode": returncode,
            "command": command,
            "command_shell": shlex.join(command),
            "requested_threads": threads,
            "thread_option": (
                f"{thread_define[0]}={thread_define[1]}"
                if thread_define is not None
                else None
            ),
        },
        "input": {
            "h03_run_id": artifact["hardening_run_id"],
            "artifact_name": artifact["artifact_name"],
            "artifact_id": artifact["artifact_id"],
            "gds_path": artifact["gds_path"],
            "gds_sha256": artifact["gds_sha256"],
            "gds_bytes": artifact["gds_bytes"],
            "topcell": topcell,
        },
        "pdk": {
            "pdk_commit": IHP_PDK_COMMIT,
            "pdk_root": str(pdk_root),
            "deck": {
                "path": str(deck),
                "relative_path": deck_rel.as_posix(),
                "sha256": actual_sha,
                "bytes": deck.stat().st_size,
            },
            "tech_default_json": pdk["tech_default_json"],
            "tech_mod_json": pdk["tech_mod_json"],
        },
        "librelane_step": {
            "step": step_name,
            "runset": deck_rel.as_posix(),
            "defines": {key: value for key, value in code_defines},
            "thread_option": (
                f"{thread_define[0]}={thread_define[1]}"
                if thread_define is not None
                else None
            ),
            "note": note,
        },
        "outputs": {
            "lyrdb": str(lyrdb),
            "lyrdb_sha256": _sha256(lyrdb) if lyrdb.is_file() else None,
            "deck_log": str(deck_log),
            "deck_log_sha256": _sha256(deck_log) if deck_log.is_file() else None,
            "stdout_log": str(stdout_log),
            "stdout_log_sha256": _sha256(stdout_log) if stdout_log.is_file() else None,
            "violation_csv": str(csv_path) if csv_path.is_file() else None,
            "parse_error": parse_error,
            "tool_error": tool_error,
        },
        "violations": parsed,
    }
    _write_json(summary_path, summary)
    print(
        f"{step_name}: {verdict}  total_items={parsed['total_items']}  "
        f"total_multiplicity={parsed['total_multiplicity']}  "
        f"nonzero_categories={parsed['category_count_with_items']}"
    )
    if parse_error:
        print(f"  parse error: {parse_error}", file=sys.stderr)
    if tool_error:
        print(f"  tool error: {tool_error}", file=sys.stderr)
    return summary, run_ok and parse_error is None


def _run_supplemental_suite(
    args: argparse.Namespace,
    klayout: str,
    klayout_version: str,
    artifact: dict[str, Any],
    pdk: dict[str, Any],
    out_dir: Path,
    threads: int,
) -> bool:
    started = time.monotonic()
    started_utc = datetime.now(timezone.utc).isoformat()
    pdk_root = Path(pdk["pdk_root"])
    checks: list[dict[str, Any]] = []
    all_ok = True
    if args.with_density:
        summary, ok = _run_supplemental_check(
            klayout=klayout,
            klayout_version=klayout_version,
            check_name="density",
            step_name="KLayout.Density",
            deck_rel=DENSITY_DECK_REL,
            deck_sha256=DENSITY_DECK_SHA256,
            pdk_root=pdk_root,
            pdk=pdk,
            artifact=artifact,
            topcell=args.topcell,
            out_dir=out_dir,
            threads=threads,
            timeout=args.timeout,
            code_defines=[],
            thread_define=("thr", str(threads)) if threads != 1 else None,
            note=(
                "Mirrors LibreLane 3.1.0 KLayout.Density for ihp-sg13g2: "
                "density.drc, no defines, and -rd thr=<threads> when threads "
                "!= 1. The deck reads $threads (not $thr), so the switch is "
                "passed for parity and the deck otherwise uses "
                "Etc.nprocessors; the deck log records the effective worker "
                "count. An output-only log=<path> switch was added."
            ),
        )
        checks.append(summary)
        all_ok = all_ok and ok
    if args.with_antenna:
        summary, ok = _run_supplemental_check(
            klayout=klayout,
            klayout_version=klayout_version,
            check_name="antenna",
            step_name="KLayout.Antenna",
            deck_rel=ANTENNA_DECK_REL,
            deck_sha256=ANTENNA_DECK_SHA256,
            pdk_root=pdk_root,
            pdk=pdk,
            artifact=artifact,
            topcell=args.topcell,
            out_dir=out_dir,
            threads=threads,
            timeout=args.timeout,
            code_defines=[],
            thread_define=None,
            note=(
                "Mirrors LibreLane 3.1.0 KLayout.Antenna for ihp-sg13g2: "
                "antenna.drc, no defines, and no thread option. The deck "
                "defaults to deep mode and Etc.nprocessors. An output-only "
                "log=<path> switch was added."
            ),
        )
        checks.append(summary)
        all_ok = all_ok and ok

    any_findings = any(check["violations"]["total_items"] > 0 for check in checks)
    status = "DRC_COMPLETED" if all_ok else "DRC_FAILED"
    verdict = (
        "DRC_FAILED"
        if not all_ok
        else ("FINDINGS_REQUIRE_TRIAGE" if any_findings else "CLEAN_PASS")
    )
    combined = {
        "schema": 1,
        "phase": "Phase 6C H-03 KLayout DRC supplemental",
        "status": status,
        "verdict": verdict,
        "started_utc": started_utc,
        "wall_seconds": round(time.monotonic() - started, 6),
        "note": (
            "Separate IHP KLayout.Density and KLayout.Antenna checks on the "
            "same verified H-03 GDS and pinned PDK. They are distinct from the "
            "primary KLayout.DRC step and are reported separately. Raw item "
            "and multiplicity counts are recorded without filtering or "
            "suppression; this is not a full-chip tapeout signoff."
        ),
        "checks": checks,
    }
    combined_path = out_dir / "supplemental_summary.json"
    _write_json(combined_path, combined)
    print(
        f"Supplemental KLayout checks: {verdict}  "
        f"checks={len(checks)}  summary={combined_path}"
    )
    for check in checks:
        print(
            f"  {check['step_name']}: {check['verdict']}  "
            f"total_items={check['violations']['total_items']}  "
            f"total_multiplicity={check['violations']['total_multiplicity']}  "
            f"nonzero_categories={check['violations']['category_count_with_items']}"
        )
    return all_ok


def run(args: argparse.Namespace) -> int:
    started = time.monotonic()
    started_utc = datetime.now(timezone.utc).isoformat()
    artifact = _verify_artifact(args.artifact_dir)
    pdk = _verify_pdk(args.pdk_root)
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    klayout = shutil.which("klayout")
    if klayout is None:
        raise SystemExit("klayout executable was not found in PATH")
    version_result = subprocess.run(
        [klayout, "-b", "-v"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
        check=False,
    )
    klayout_version = (version_result.stdout + version_result.stderr).strip()

    deck = Path(pdk["main_deck"]["path"])
    gds = Path(artifact["gds_path"])
    lyrdb = out_dir / "drc.klayout.lyrdb"
    deck_log = out_dir / "drc.klayout.log"
    stdout_log = out_dir / "klayout_run.log"
    summary_path = out_dir / "drc_summary.json"
    csv_path = out_dir / "violation_counts.csv"
    for stale in (lyrdb, deck_log, stdout_log, summary_path, csv_path):
        if stale.exists():
            stale.unlink()

    threads = int(args.threads) if args.threads else (os.cpu_count() or 1)
    command = [
        klayout,
        "-b",
        "-zz",
        "-r",
        str(deck),
        "-rd",
        f"input={gds}",
        "-rd",
        f"topcell={args.topcell}",
        "-rd",
        f"report={lyrdb}",
        "-rd",
        f"log={deck_log}",
        "-rd",
        f"no_recommended={KLAYOUT_NO_RECOMMENDED}",
        "-rd",
        f"run_mode={KLAYOUT_RUN_MODE}",
    ]
    if threads != 1:
        command.extend(["-rd", f"threads={threads}"])

    print(f"KLayout: {klayout_version.splitlines()[0] if klayout_version else 'unknown'}")
    print(f"GDS: {gds}  sha256={artifact['gds_sha256']}")
    print(f"DRC deck: {deck}  sha256={pdk['main_deck']['sha256']}")
    print(f"Invocation: {shlex.join(command)}")
    subprocess_result: subprocess.CompletedProcess[str] | None = None
    tool_error: str | None = None
    try:
        subprocess_result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=args.timeout,
            check=False,
            cwd=out_dir,
        )
    except subprocess.TimeoutExpired as error:
        stdout_log.write_text(
            _combined_log(error.stdout, error.stderr), encoding="utf-8"
        )
        tool_error = f"KLayout DRC timed out after {args.timeout} seconds"
    except OSError as error:
        stdout_log.write_text(
            f"failed to launch KLayout: {type(error).__name__}: {error}\n",
            encoding="utf-8",
        )
        tool_error = f"failed to launch KLayout: {type(error).__name__}: {error}"
    if subprocess_result is not None:
        stdout_log.write_text(
            _combined_log(subprocess_result.stdout, subprocess_result.stderr),
            encoding="utf-8",
        )
    returncode = subprocess_result.returncode if subprocess_result is not None else None
    run_ok = (
        returncode == 0
        and tool_error is None
        and lyrdb.is_file()
        and lyrdb.stat().st_size > 0
    )
    parsed: dict[str, Any] = {
        "total_items": 0,
        "total_multiplicity": 0,
        "declared_category_count": 0,
        "category_count_with_items": 0,
        "unknown_categories": [],
        "categories": [],
        "nonzero_categories": [],
    }
    parse_error: str | None = None
    if lyrdb.is_file() and lyrdb.stat().st_size > 0:
        try:
            parsed = _parse_lyrdb(lyrdb)
        except BaseException as error:
            parse_error = f"{type(error).__name__}: {error}"
            run_ok = False
    elif run_ok:
        parse_error = "KLayout returned success but did not produce a usable .lyrdb report"
        run_ok = False

    if parsed["nonzero_categories"]:
        _write_violation_csv(csv_path, parsed)

    status = (
        "DRC_COMPLETED"
        if run_ok and parse_error is None and tool_error is None
        else "DRC_FAILED"
    )
    clean_pass = run_ok and parse_error is None and parsed["total_items"] == 0
    verdict = (
        "CLEAN_PASS"
        if clean_pass
        else ("DRC_FAILED" if status == "DRC_FAILED" else "FINDINGS_REQUIRE_TRIAGE")
    )
    summary: dict[str, Any] = {
        "schema": 1,
        "phase": "Phase 6C H-03 KLayout DRC",
        "status": status,
        "verdict": verdict,
        "started_utc": started_utc,
        "wall_seconds": round(time.monotonic() - started, 6),
        "tool": {
            "name": "KLayout",
            "version": klayout_version,
            "executable": klayout,
            "returncode": returncode,
            "command": command,
            "command_shell": shlex.join(command),
            "threads": threads,
        },
        "input": {
            "h03_run_id": artifact["hardening_run_id"],
            "artifact_name": artifact["artifact_name"],
            "artifact_id": artifact["artifact_id"],
            "gds_path": artifact["gds_path"],
            "gds_sha256": artifact["gds_sha256"],
            "gds_bytes": artifact["gds_bytes"],
            "topcell": args.topcell,
            "build_info": artifact["build_info"],
        },
        "pdk": pdk,
        "librelane_k_layout_drc_parameters": {
            "runset": DECK_REL.as_posix(),
            "defines": {
                "no_recommended": KLAYOUT_NO_RECOMMENDED,
                "run_mode": KLAYOUT_RUN_MODE,
            },
            "note": (
                "Matches LibreLane 3.1.0 KLayout.DRC for ihp-sg13g2, which uses "
                "ihp-sg13g2.drc and the IHP config define values. The deck's "
                "default tables=main applies. KLayout.Density and KLayout.Antenna "
                "are separate steps/runsets, not part of KLayout.DRC, and are "
                "not included in this primary KLayout.DRC summary. An "
                "output-only log=<path> switch was added to retain the deck's "
                "own log."
            ),
        },
        "outputs": {
            "lyrdb": str(lyrdb),
            "lyrdb_sha256": _sha256(lyrdb) if lyrdb.is_file() else None,
            "deck_log": str(deck_log),
            "deck_log_sha256": _sha256(deck_log) if deck_log.is_file() else None,
            "stdout_log": str(stdout_log),
            "stdout_log_sha256": _sha256(stdout_log) if stdout_log.is_file() else None,
            "violation_csv": str(csv_path) if csv_path.is_file() else None,
            "parse_error": parse_error,
            "tool_error": tool_error,
        },
        "violations": parsed,
    }
    _write_json(summary_path, summary)
    print(
        f"KLayout DRC: {verdict}  total_items={parsed['total_items']}  "
        f"total_multiplicity={parsed['total_multiplicity']}  "
        f"nonzero_categories={parsed['category_count_with_items']}"
    )
    if parsed["nonzero_categories"]:
        printed = 0
        for category in sorted(
            parsed["nonzero_categories"],
            key=lambda item: (-item["item_count"], item["path"]),
        ):
            print(
                f"  {category['path']}: {category['item_count']} "
                f"(multiplicity {category['multiplicity_total']})"
            )
            printed += 1
            if printed >= 40:
                print("  ... see drc_summary.json for the complete category table")
                break
    if parse_error:
        print(f"  parse error: {parse_error}", file=sys.stderr)
    if tool_error:
        print(f"  tool error: {tool_error}", file=sys.stderr)
    supplemental_ok = True
    if args.with_density or args.with_antenna:
        if run_ok and parse_error is None:
            supplemental_ok = _run_supplemental_suite(
                args, klayout, klayout_version, artifact, pdk, out_dir, threads
            )
        else:
            supplemental_ok = False
    return 0 if run_ok and parse_error is None and supplemental_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="run KLayout DRC")
    run_parser.add_argument("--artifact-dir", type=Path, required=True)
    run_parser.add_argument("--pdk-root", type=Path, required=True)
    run_parser.add_argument("--out-dir", type=Path, required=True)
    run_parser.add_argument("--topcell", default=TOPCELL)
    run_parser.add_argument("--threads", type=int)
    run_parser.add_argument("--timeout", type=int, default=3600)
    run_parser.add_argument(
        "--with-density",
        action="store_true",
        help=(
            "Also run the separate LibreLane KLayout.Density step as "
            "supplemental evidence (not part of KLayout.DRC)"
        ),
    )
    run_parser.add_argument(
        "--with-antenna",
        action="store_true",
        help=(
            "Also run the separate LibreLane KLayout.Antenna step as "
            "supplemental evidence (not part of KLayout.DRC)"
        ),
    )
    run_parser.set_defaults(func=run)
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
