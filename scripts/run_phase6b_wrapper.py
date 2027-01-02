#!/usr/bin/env python3
"""Validate the curated Phase 6B wrapper DV and formal evidence.

The real simulations and formal runs are performed locally by
``scripts/run_phase6b_wrapper_dv.py`` and
``scripts/run_phase6b_wrapper_formal.py``.  This host-side entry point performs
the fail-closed validation of the curated evidence and never runs a simulator,
a formal engine, cloud ASIC hardening, or an edit to RTL.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from asic import phase6b_results as vr  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate reports/asic/phase6b curated evidence (fail closed)",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="print the validated headline summary as JSON",
    )
    args = parser.parse_args()
    if not args.validate_only:
        parser.error("this validator supports --validate-only")

    errors = vr.validate_curated()
    if errors:
        print(f"Phase 6B wrapper validation FAILED: {len(errors)} errors")
        for error in errors:
            print(f" - {error}")
        return 1

    results = vr.load_json(ROOT / "reports" / "asic" / "phase6b" / "results.json")
    dv = results["dv"]
    formal = results["formal"]
    print(
        "Phase 6B wrapper validation: PASS (0 errors); "
        f"random completed frames: {dv['random']['completed_total']}; "
        f"directed cases: {len(dv['directed'])}; "
        f"seed count: {len(dv['random']['seeds'])}"
    )
    print(
        "Formal tasks: "
        + ", ".join(
            f"{name}={task['status']}" for name, task in sorted(formal["tasks"].items())
        )
        + f"; assertions: {len(formal['required_assertions'])}; "
        f"covers witnessed: {len(formal['witnesses'])}/"
        f"{len(formal['required_covers'])}; "
        f"D-09 status: {results['decision']['D-09']['decision']} "
        f"({results['decision']['D-09']['status']}); "
        f"D-10 status: {results['decision']['D-10']['status']}"
    )
    if args.summary:
        payload = {
            "status": results["status"],
            "decision": results["decision"],
            "contract": {
                "wrapper_sha256": results["contract"]["wrapper"]["sha256"],
                "fifo_depth": results["contract"]["fifo_depth"],
                "six_frame_limit": results["contract"]["six_frame_saturation_limit"],
                "saturation_shape": results["contract"]["saturation_shape"],
            },
            "dv_totals": dv["totals"],
            "formal": {
                "proof_summary": formal["proof_summary"],
                "coverage_summary": formal["coverage_summary"],
                "task_statuses": {
                    name: task["status"] for name, task in formal["tasks"].items()
                },
            },
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
