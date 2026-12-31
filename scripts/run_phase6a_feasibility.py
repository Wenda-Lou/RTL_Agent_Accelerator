#!/usr/bin/env python3
"""Validate the curated Phase 6A Stage B post-P&R evidence.

The real hardening is performed by the opt-in GitHub Actions workflow
`.github/workflows/asic-feasibility.yml`, using the official Tiny Tapeout
tt-support-tools and Dockerized LibreLane.  This host-side harness performs
the fail-closed validation of the curated results and never edits RTL.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asic import phase6a_results as vr  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate reports/asic/phase6a curated evidence (fail closed)",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="print the validated headline summary as JSON",
    )
    args = parser.parse_args()
    if not args.validate_only:
        parser.error("this Stage B harness supports --validate-only")

    errors = vr.validate_curated()
    if errors:
        print(f"Phase 6A Stage B validation FAILED: {len(errors)} errors")
        for error in errors:
            print(f" - {error}")
        return 1

    results = vr.load_json(ROOT / vr.CURATED_REL / "results.json")
    print(
        "Phase 6A Stage B feasibility validation: PASS (0 errors); "
        f"workflow run {results['workflow']['run_id']} "
        f"({results['workflow']['conclusion']}); "
        f"targets: {', '.join(results['targets'])}"
    )
    print(
        "Hardening budget used: "
        f"{results['workflow']['hardening_runs_used']} of "
        f"{results['workflow']['hardening_run_cap']} runs; "
        f"40 ns fallback used: {results['workflow']['fallback_40ns_used']}"
    )
    if args.summary:
        payload = {
            "workflow": results["workflow"],
            "candidate": results["candidate"],
            "headline": {
                pdk: {
                    "open_dp_util_pct": t["implementation"]["open_dp_util_pct"],
                    "final_instance_utilization_pct": t["implementation"]["final_instance_utilization_pct"],
                    "pure_logic_area_um2": t["area"]["pure_logic_area_um2"],
                    "sequential_ff_count": t["area"]["sequential_ff_count"],
                    "setup_worst_slack_ns": t["timing"]["overall"]["setup_worst_slack_ns"],
                    "hold_worst_slack_ns": t["timing"]["overall"]["hold_worst_slack_ns"],
                    "corner_count": t["timing"]["corner_count"],
                    "max_slew_violation_count": t["timing"]["overall"]["max_slew_violation_count"],
                    "magic_drc_violation_count": t["signoff"]["magic_drc_violation_count"],
                    "lvs_status": t["signoff"]["lvs_status"],
                    "antenna_violation_count": t["signoff"]["antenna_violation_count"],
                    "gds_bytes": t["signoff"]["gds_bytes"],
                    "gds_sha256": t["signoff"]["gds_sha256"],
                }
                for pdk, t in results["targets"].items()
            },
        }
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
