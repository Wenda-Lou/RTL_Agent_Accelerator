# AI-assisted diagnosis and repair

**Current state: Phase 4 Stage B local implementation, uncommitted on
`phase4-ai-repair`.** A stdlib DeepSeek chat-completions adapter, shared cost
budget, three-arm runner, full public acceptance option and external holdout
hook are implemented. Tests mock `urllib.request.urlopen`; **no live API call,
paid cost, real model output or holdout evaluation has been performed.**
`DEEPSEEK_API_KEY` is read only from the environment and never logged.

The architecture and experimental protocol are in
[docs/PHASE4_REPAIR_PLAN.md](../docs/PHASE4_REPAIR_PLAN.md). The hardware and
verification foundation remains primary; this area is secondary.

## Offline modules

- [policy.py](policy.py) — fail-closed unified-diff/file-override guardrail.
  Only the four frozen `rtl/*.sv` paths are allowed. It rejects traversal,
  protected trees, binaries, non-RTL files, verification-subversion tasks,
  preprocessor directives, protected path references and credential-like
  additions.
- [feedback.py](feedback.py) — compact allow-listed compile/simulation/formal
  diagnostics with host-path, protected-path and secret scrubbing. Holdout is
  not an allowed feedback stage and no holdout data exists.
- [harness.py](harness.py) — fresh ignored scratch copy per candidate under
  `reports/generated/phase4/`, patch application, original RTL hash checks
  before/after, depth 1/3/4 compile, fast Phase 2 simulation in a child worker,
  targeted Sby check, process-tree timeouts, telemetry JSON and outcome
  classification. One candidate is one complete patch against the public
  mutant; feedback attempts use fresh copies.
- [backends.py](backends.py) — abstract `ModelBackend`/`ModelResponse`
  interface. `OfflineOracleFreeMockBackend` only replays scripted candidates
  supplied by a test/dry-run caller. It labels every response
  `offline_synthetic`, never reads an oracle or network, and leaves token/cost
  fields `null` rather than inventing usage.

The entry point [scripts/run_phase4_repair.py](../scripts/run_phase4_repair.py)
supports a synthetic `--offline-dry-run` on public M01. That dry run feeds a
deliberately bad no-op scripted patch and then the scripted revert, producing
`sim_failed` then `repaired_verified` under explicitly **offline dry-run /
public dev only / holdout not evaluated** labels. It is not a real LLM result.

```powershell
python scripts/run_phase4_repair.py --offline-dry-run --mutant M01 --run-id stagea-offline-dry-run
python -m pytest -q tests/test_phase4_harness.py
```


## Stage B additions

- [deepseek_backend.py](deepseek_backend.py) — OpenAI-compatible stdlib
  `urllib.request` adapter. Default endpoint is
  `https://api.deepseek.com/chat/completions`, default model `deepseek-chat`
  (`deepseek-reasoner` supported). Parses content, returned model snapshot,
  prompt/completion tokens and estimated cost. A shared `CostBudget` blocks
  further calls when its estimated cap is reached. Sanitized `api_error` /
  timeout outcomes never include credentials, headers or raw error bodies.
- The runner supports `--arm baseline|one_shot|iterative|all`,
  `--backend offline|deepseek`, `--tasks public|all|CSV`,
  `--acceptance-level fast|full`, `--max-cost-usd` (default 2.00),
  `--max-attempts` (iterative default 3; one-shot 1; baseline 0),
  `--model`, `--base-url`, `--generation-timeout-seconds` (default 120) and
  `--holdout-eval EXTERNAL_MANIFEST`. Full acceptance is the normal-run default
  and runs the complete Phase 2 regression on candidate scratch RTL after fast
  tests and targeted formal pass.
- Baseline sessions use a zero-edit candidate and zero model calls. E01 is
  reported separately as unchanged-and-passed or perturbed-and-passed and never
  enters the repair-success denominator.
- Tests: [test_phase4_deepseek_backend.py](../tests/test_phase4_deepseek_backend.py)
  mocks every HTTP operation; no pytest path makes a network call.

The existing [check_repository.py](../scripts/check_repository.py) now
explicitly allow-lists only `README.md`, `__init__.py`, `backends.py`,
`deepseek_backend.py`, `feedback.py`, `harness.py`, and `policy.py`, and the
legacy agent-empty test was changed to the same explicit allow-list. Every
other hygiene check remains active.

## Boundaries

- Candidate patches and mutants exist only in ignored scratch.
- Original `rtl/`, `formal/`, `reference/`, `verification/`,
  `benchmarks/mutants/`, prior reports/evidence, specs, CI and all tags are
  untouched. No holdout answers or prompts exist.
- All live-provider choices, API budget, attempt/time budgets, equivalent/
  holdout evaluation and milestone-tag decisions remain open for human
  approval. Do not add a paid backend or make a network call before approval.
