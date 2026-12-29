#!/usr/bin/env python3
"""Phase 4 repair benchmark entry point and isolated worker processes.

Live DeepSeek requests occur only with --backend deepseek and a key already set
in DEEPSEEK_API_KEY. Tests and --offline-dry-run make no network calls.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent import backends, deepseek_backend, feedback, harness  # noqa: E402

ALLOWED_EDIT_PATHS = ", ".join(sorted(harness.policy.ALLOWED_RTL))


def _safe_name(value: str, label: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        raise ValueError(f"{label} must contain only letters, digits, dot, underscore, hyphen")
    return value


def _resolve_tasks(text: str) -> list[str]:
    catalog = harness.load_catalog()
    ids = [m["id"] for m in catalog["mutants"]]
    if text in {"public", "all"}:
        return ids
    selected = [item.strip() for item in text.split(",") if item.strip()]
    if not selected or any(item not in ids for item in selected):
        raise ValueError(f"tasks must be public/all or a comma list from {ids}")
    return selected


def public_prompt(mutant_id: str) -> str:
    """Build a public-only prompt: mutated RTL + public diagnostic, no catalog name/oracle."""
    mutant = harness.mutant_by_id(mutant_id)
    original = (ROOT / mutant["file"]).read_text(encoding="utf-8")
    mutated = original.replace(mutant["old"], mutant["new"])
    diagnostic_text = "No initial public failure was reported for this task."
    phase3b = ROOT / "reports" / "phase3b" / "results.json"
    if phase3b.is_file():
        record = json.loads(phase3b.read_text(encoding="utf-8"))["mutants"].get(mutant_id)
        if record:
            diagnostic = feedback.from_phase3b_record(record)
            if diagnostic:
                diagnostic_text = feedback.format_feedback(diagnostic)
    return "\n".join([
        "You are repairing a public SiliconPilot-V RTL development task.",
        f"Public task ID: {mutant_id}.",
        "The design is a four-lane signed INT8 streaming dot-product accelerator with exact signed 18-bit output; original latency, backpressure, FIFO and reset contracts remain required.",
        "Return ONLY one unified diff, starting with --- a/<path> and +++ b/<path> and containing @@ hunks. Do not use Markdown fences or explanations.",
        f"Only these existing source paths may be edited: {ALLOWED_EDIT_PATHS}.",
        "Never add system/file tasks, DPI, force/release, preprocessor directives, protected-path references or credential-like strings.",
        "If no RTL change is needed, reply exactly NO_CHANGE.",
        "",
        f"Public source `{mutant['file']}` after the public fault injection:",
        "```systemverilog",
        mutated.rstrip("\n"),
        "```",
        "",
        "Initial public verifier diagnostic:",
        diagnostic_text,
        "",
    ])


def _offline_dry_run(args: argparse.Namespace) -> int:
    if args.mutant != "M01":
        raise ValueError("Stage A only includes the deterministic M01 offline dry-run fixture")
    bad, revert = harness.synthetic_candidate_patches(args.mutant)
    backend = backends.OfflineOracleFreeMockBackend({args.mutant: [bad, revert]})
    prompt = "OFFLINE_DRY_RUN synthetic fixture, NOT A REAL MODEL RESULT. Scripted public-only candidates; no holdout information."
    summary = harness.run_backend_session(
        mutant_id=args.mutant, backend=backend, arm="feedback_iterative_offline_dry_run",
        max_attempts=2, initial_prompt=prompt,
        run_id=args.run_id or "stagea-offline-dry-run", acceptance_level="fast",
    )
    print("OFFLINE_DRY_RUN (synthetic; no live API call; not a repair-rate result)")
    for attempt in summary["attempts"]:
        print(
            f"attempt {attempt['attempt_index'] + 1}: {attempt['final_outcome']}; "
            f"synthetic={attempt['synthetic']}; provider={attempt['provider']}; "
            f"wall={attempt['wall_seconds']}s; tokens={attempt['input_tokens']}/{attempt['output_tokens']}; "
            f"cost_usd={attempt['estimated_cost_usd']}; telemetry={attempt['telemetry_path']}"
        )
    print(f"final_outcome={summary['final_outcome']}; holdout_status={summary['holdout_status']}")
    return 0 if summary["final_outcome"] == "repaired_verified" else 1


def _normal_run(args: argparse.Namespace) -> int:
    if args.arm is None or args.backend is None:
        raise ValueError("--arm and --backend are required unless --offline-dry-run is used")
    if args.max_cost_usd < 0:
        raise ValueError("--max-cost-usd must be nonnegative")
    tasks = _resolve_tasks(args.tasks)
    arms = ["baseline", "one_shot", "iterative"] if args.arm == "all" else [args.arm]
    if args.max_attempts is None:
        iterative_k = 3
    else:
        iterative_k = args.max_attempts
    if iterative_k < 0:
        raise ValueError("--max-attempts must be nonnegative")
    if "iterative" in arms and iterative_k < 1:
        raise ValueError("--max-attempts must be positive for iterative calls")
    if any(arm != "baseline" for arm in arms):
        if args.generation_timeout_seconds <= 0:
            raise ValueError("--generation-timeout-seconds must be positive")
        max_calls = iterative_k if "iterative" in arms else 1
        if max_calls * args.generation_timeout_seconds > 360:
            raise ValueError("per-task model-generation wall budget cannot exceed 360 seconds")
    run_id = _safe_name(args.run_id or datetime.now(timezone.utc).strftime("phase4-%Y%m%dT%H%M%SZ"), "run_id")
    backend = None
    budget = None
    if args.backend == "deepseek" and any(arm != "baseline" for arm in arms):
        try:
            rates = deepcopy(deepseek_backend.DEFAULT_RATES_PER_MILLION_USD)
            if args.model not in rates and (
                args.input_cost_per_million is None or args.output_cost_per_million is None
            ):
                raise deepseek_backend.DeepSeekConfigurationError(
                    f"no estimated rate configured for model {args.model!r}; supply both per-million rate overrides"
                )
            if args.model not in rates:
                rates[args.model] = {"input": args.input_cost_per_million, "output": args.output_cost_per_million}
            if args.input_cost_per_million is not None:
                rates[args.model]["input"] = args.input_cost_per_million
            if args.output_cost_per_million is not None:
                rates[args.model]["output"] = args.output_cost_per_million
            budget = deepseek_backend.CostBudget(args.max_cost_usd)
            backend = deepseek_backend.DeepSeekBackend(
                model=args.model, base_url=args.base_url,
                timeout_seconds=args.generation_timeout_seconds, budget=budget,
                rates_per_million=rates, max_output_tokens=args.max_output_tokens,
            )
        except deepseek_backend.DeepSeekConfigurationError as error:
            print(f"DeepSeek configuration error: {error}", file=sys.stderr)
            return 2
    elif args.backend == "offline" and any(arm != "baseline" for arm in arms):
        backend = backends.OfflineOracleFreeMockBackend({})
    sessions: list[dict] = []
    started = time.perf_counter()
    for arm in arms:
        arm_run_id = f"{run_id}-{arm}"
        for task in tasks:
            if arm == "baseline":
                session = harness.run_baseline_session(task, run_id=arm_run_id, acceptance_level=args.acceptance_level)
            else:
                assert backend is not None
                k = 1 if arm == "one_shot" else iterative_k
                session = harness.run_backend_session(
                    mutant_id=task, backend=backend, arm=arm, max_attempts=k,
                    initial_prompt=public_prompt(task), run_id=arm_run_id,
                    acceptance_level=args.acceptance_level,
                )
            sessions.append(session)
            print(f"[{arm}] {task}: {session['final_outcome']} (classification={session.get('classification')})")
    aggregates = harness.summarize_sessions(sessions)
    summary = {
        "schema": 1, "run_id": run_id, "mode": "public_evaluation", "backend": args.backend,
        "model_requested": args.model if args.backend == "deepseek" else None,
        "arms": arms, "tasks": tasks, "acceptance_level": args.acceptance_level,
        "aggregates": aggregates, "sessions": sessions,
        "budget": None if budget is None else {
            "max_cost_usd": budget.max_usd, "estimated_spent_usd": round(budget.spent_usd, 9),
            "rates_per_million_usd": backend.rates[backend.model],
        },
        "wall_seconds": round(time.perf_counter() - started, 3),
    }
    out_dir = harness._under_scratch(harness.SCRATCH_ROOT / run_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / "benchmark_summary.json"
    harness._json_write(output_path, summary)
    if args.holdout_eval:
        hook = harness.run_holdout_hook(args.holdout_eval, sessions, run_id=run_id)
        summary["holdout_eval"] = hook
        harness._json_write(output_path, summary)
    print(json.dumps(aggregates, indent=2, sort_keys=True))
    print(f"summary={output_path.relative_to(ROOT).as_posix()}")
    if budget is not None:
        print(f"estimated_cost_usd={budget.spent_usd:.6f}; max_cost_usd={budget.max_usd:.2f}")
    if args.holdout_eval:
        print(f"holdout_eval={summary.get('holdout_eval', {}).get('status')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-dry-run", action="store_true", help="synthetic M01 feedback-loop plumbing demo")
    parser.add_argument("--mutant", default="M01")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--arm", choices=["baseline", "one_shot", "iterative", "all"])
    parser.add_argument("--backend", choices=["offline", "deepseek"])
    parser.add_argument("--tasks", default="public", help="public|all|comma-separated public catalog IDs")
    parser.add_argument("--model", default=deepseek_backend.DEFAULT_MODEL)
    parser.add_argument("--base-url", default=deepseek_backend.DEFAULT_BASE_URL)
    parser.add_argument("--max-cost-usd", type=float, default=2.00)
    parser.add_argument("--max-attempts", type=int, default=None)
    parser.add_argument("--acceptance-level", choices=["fast", "full"], default="full")
    parser.add_argument("--generation-timeout-seconds", type=float, default=120.0)
    parser.add_argument("--input-cost-per-million", type=float, default=None)
    parser.add_argument("--output-cost-per-million", type=float, default=None)
    parser.add_argument("--max-output-tokens", type=int, default=None)
    parser.add_argument("--holdout-eval", default=None, metavar="EXTERNAL_MANIFEST")
    parser.add_argument("--worker-sim", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--worker-full", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--worker-output", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_sim is not None or args.worker_full is not None:
        if args.worker_output is None:
            parser.error("--worker-output is required for a worker")
        if args.worker_sim is not None:
            result = harness.run_sim_worker(Path(args.worker_sim))
        else:
            result = harness.run_full_acceptance_worker(Path(args.worker_full))
        Path(args.worker_output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        return 0
    try:
        if args.offline_dry_run:
            return _offline_dry_run(args)
        return _normal_run(args)
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
