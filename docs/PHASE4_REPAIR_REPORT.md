# Phase 4 — AI-Assisted RTL Diagnosis and Repair Report

**Status:** first real live DeepSeek API benchmark completed locally; curated results under `reports/phase4/deepseek_chat/`; branch `phase4-results-report` from `main` `b2089bf12021b10dd8cfe5fe95468d7b74879d7e`. No commit or further API call is part of this curation. The three pending harness-fix files are included in this review and should be committed with this report.

## 1. Run identification and protocol

| Field | Value |
| --- | --- |
| Run ID | `phase4-deepseek-chat` |
| Backend/provider | DeepSeek API via `agent/deepseek_backend.py` |
| Model requested | `deepseek-chat` |
| Model snapshot returned | `deepseek-flash` on all 29 live responses |
| Arms | baseline (zero-edit), one_shot (K=1), iterative (K=3) |
| Public tasks | M01–M10 eligible plus E01 equivalent control |
| Acceptance | `full`: fast representative simulation, targeted formal, then full Phase 2 regression when earlier gates pass |
| Live API calls | 29 (0 baseline, 11 one-shot, 18 iterative) |
| Total tokens | 26,693 input / 21,528 output |
| Model-generation wall | 46.462 s sum across arms; 1,404.285 s whole-run wall (~23m24s) |
| Estimated cost | $0.0338415 of $2.00 cap (about 1.69%) |
| Holdout | **not evaluated**; no H01–H04 result in this run |

`acceptance_level=full` is recorded in the result. Every `repaired_verified` outcome is a public-development acceptance under that configuration; it is not an independent holdout acceptance. All baseline runs are deterministic zero-edit evaluations with no model calls. E01 is retained in the raw summary for audit but excluded from numerator and denominator.

## 2. Three-arm comparison

| Arm | API calls | Repaired / eligible | Rate | E01 control status | Input tokens | Output tokens | Generation wall (s) | Estimated cost USD |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| baseline (zero-edit) | 0 | 0 / 10 | 0.0% | `unchanged_and_passed` (excluded) | — | — | — | $0 |
| one_shot (K=1) | 11 | 6 / 10 | 60.0% | `not_passed` / `patch_apply_failed` (excluded) | 9,918 | 5,558 | 15.031 | 0.0096450 |
| iterative (K=3) | 18 | 9 / 10 | 90.0% | `perturbed_and_passed` (excluded) | 16,775 | 15,970 | 31.431 | 0.0241965 |

Total live usage is 29 calls, 26,693 input tokens, 21,528 output tokens, 46.462 s generation wall, and **$0.0338415 estimated**. Baseline cost is zero; it makes no API calls. Repair success is `repaired_verified` among M01–M10 only; E01 is not added to either side. One-shot success IDs: M01, M03, M06, M07, M09, M10. Iterative success IDs: M01, M02, M03, M05, M06, M07, M08, M09, M10 (only M04 remains unrepaired).

**Cost disclaimer:** the rate table ($0.30/M input, $1.20/M output) is a planning estimate configured in the harness, not a vendor quote or invoice. The figures are sum of API-reported token counts times those planning rates. Actual provider billing is authoritative. The $2.00 hard cap was not approached. The run wall includes verification, mostly full Phase 2 acceptance, and is much larger than the model generation total. This is one run, not a statistically powered estimate.

## 3. Per-mutant attempt breakdown

`attempt_index` below is zero-based from the telemetry. One-shot has one row per public task; iterative lists every proposal until success or terminal failure. A `repaired_verified` raw outcome for E01 is reported separately in the control column—it is not a repair success.

| Arm | Task | Attempt index | Outcome | Failure stage | Failure category | Input / output tokens | Estimated cost USD | Generation wall (s) |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | ---: |
| one_shot | M01 | 0 | repaired_verified | — | — | 791 / 136 | 0.0004005 | 0.638 |
| one_shot | M02 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 793 / 1,470 | 0.0020019 | 3.158 |
| one_shot | M03 | 0 | repaired_verified | — | — | 610 / 139 | 0.0003498 | 0.860 |
| one_shot | M04 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 1,060 / 250 | 0.0006180 | 0.849 |
| one_shot | M05 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 1,047 / 814 | 0.0012909 | 1.907 |
| one_shot | M06 | 0 | repaired_verified | — | — | 989 / 127 | 0.0004491 | 0.701 |
| one_shot | M07 | 0 | repaired_verified | — | — | 982 / 102 | 0.0004170 | 0.599 |
| one_shot | M08 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 970 / 432 | 0.0008094 | 1.854 |
| one_shot | M09 | 0 | repaired_verified | — | — | 1,052 / 200 | 0.0005556 | 0.740 |
| one_shot | M10 | 0 | repaired_verified | — | — | 1,058 / 120 | 0.0004614 | 0.615 |
| one_shot | E01 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 566 / 1,768 | 0.0022914 | 3.110 |
| iterative | M01 | 0 | repaired_verified | — | — | 791 / 136 | 0.0004005 | 0.692 |
| iterative | M02 | 0 | repaired_verified | — | — | 793 / 209 | 0.0004887 | 0.793 |
| iterative | M03 | 0 | repaired_verified | — | — | 610 / 139 | 0.0003498 | 0.623 |
| iterative | M04 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 1,060 / 170 | 0.0005220 | 0.729 |
| iterative | M04 | 1 | patch_apply_failed | patch_apply | patch_apply_failed | 1,134 / 157 | 0.0005286 | 0.758 |
| iterative | M04 | 2 | policy_violation | policy | policy_violation | 1,134 / 8,192 | 0.0101706 | 11.386 |
| iterative | M05 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 1,047 / 1,784 | 0.0024549 | 3.227 |
| iterative | M05 | 1 | repaired_verified | — | — | 1,121 / 131 | 0.0004935 | 0.606 |
| iterative | M06 | 0 | repaired_verified | — | — | 989 / 127 | 0.0004491 | 0.693 |
| iterative | M07 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 982 / 220 | 0.0005586 | 0.810 |
| iterative | M07 | 1 | repaired_verified | — | — | 1,056 / 102 | 0.0004392 | 0.635 |
| iterative | M08 | 0 | repaired_verified | — | — | 970 / 294 | 0.0006438 | 1.005 |
| iterative | M09 | 0 | repaired_verified | — | — | 1,052 / 192 | 0.0005460 | 0.731 |
| iterative | M10 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 1,058 / 272 | 0.0006438 | 0.941 |
| iterative | M10 | 1 | repaired_verified | — | — | 1,132 / 109 | 0.0004704 | 0.622 |
| iterative | E01 | 0 | patch_apply_failed | patch_apply | patch_apply_failed | 566 / 1,357 | 0.0017982 | 2.662 |
| iterative | E01 | 1 | patch_apply_failed | patch_apply | patch_apply_failed | 640 / 2,072 | 0.0026784 | 3.531 |
| iterative | E01 | 2 | repaired_verified | — | — | 640 / 307 | 0.0005604 | 0.987 |

Baseline (not an LLM attempt): M01–M10 each fail the unchanged simulation (simulation failures: 5 `protocol_violation`, 4 `arithmetic_mismatch`, 1 `testbench_infrastructure_error`), giving 0/10. E01 is unchanged and passes (`unchanged_and_passed`).

## 4. What actually failed and what recovered

### 4.1 One-shot: formatting/applicability, not a failed RTL verification verdict

M02, M04, M05 and M08 were the four eligible one-shot failures; E01 also failed. **All five terminal outcomes were `patch_apply_failed`**, after policy allowed the candidate. None reached compile, simulation or formal verification. Their candidate diffs were syntactically/applicably malformed: corrupt-patch errors at candidate-patch lines M02:34, M04:19, M08:11, E01:135, and M05 a fragment without a header at line 39. Therefore the measured limitation is patch delivery/format quality, not a formal assertion, simulation mismatch or compile rejection of the intended change. These outcomes are not successful repairs and do not earn credit.

### 4.2 Iterative: feedback-assisted recoveries

- **M05:** attempt 0 `patch_apply/patch_apply_failed` (multi-file corrupt patch at candidate line 27), then attempt 1 `repaired_verified` after the `stage: patch_apply` diagnostic. Output tokens: 1,784 → 131.
- **M07:** attempt 0 `patch_apply_failed` (line 16), then attempt 1 `repaired_verified`. Output: 220 → 102 tokens.
- **M10:** attempt 0 `patch_apply_failed` (line 27), then attempt 1 `repaired_verified`. Output: 272 → 109 tokens.
- **E01:** attempt 0 and attempt 1 `patch_apply_failed` (lines 45 and 135), then attempt 2 `repaired_verified` after two feedback rounds. This is a **perturbed and passed** equivalent control, not a repair success or clean no-change.
M02 and M08 also changed from one-shot failure to iterative success on attempt 0—without using a retry. Their first iterative completions differed from one-shot, so the cross-arm gain is not attributable only to feedback. This single run cannot isolate feedback’s causal effect from model sampling variability.

### 4.3 M04: runaway truncation and the correct policy stop

M04 one-shot failed at apply. In iterative, attempt indices 0 and 1 were `patch_apply_failed` (corrupt patch at lines 20 and 19). Attempt index 2 (the third attempt) returned exactly **8,192 output tokens** and a malformed repetitive diff containing `/dev/null` hunks and a final path truncated to **`rtl/dot_product_top.s`**, missing the final `v`. `agent/policy.py` correctly rejected this non-allow-listed path, recording `policy_violation` and making it terminal. This was a real policy guardrail hit, unlike the earlier formatting/apply failures.

That single truncated response consumed **8,192 / 15,970 = 51.3%** of all iterative output tokens and **$0.0101706 / $0.0241965 = 42.0%** of iterative estimated cost. It is the dominant cost/token outlier; the repaired iterative tasks mostly used 102–307 output tokens after their final retry. The output rate ceiling and hard policy boundary stopped the pathology from being counted as success or silently repaired.

### 4.4 Equivalent control: over-eagerness to edit

Baseline E01 was untouched and passed (`unchanged_and_passed`). Neither LLM arm returned a clean `NO_CHANGE`: zero of 29 live attempts produced the exact sentinel. One-shot E01 returned a large malformed patch and ended `patch_apply_failed`. Iterative E01 needed three attempts; the final candidate edited `rtl/dot_product_add_tree.sv` and still passed full acceptance, yielding **`perturbed_and_passed`**. Thus the model tended to make an edit when told to repair even when no bug was present. E01 remains outside the 10-task repair denominator; this is evidence about abstention/control behaviour, not a repair success.

### 4.5 What the aggregate does—and does not—show

The zero-edit floor is 0/10. One-shot verified 6/10; iterative verified 9/10. The one-shot misses are dominated by patch formatting rather than semantically failed repairs. Feedback let M05/M07/M10 and eventually E01 resubmit applicable diffs, and M04 ended at a genuine policy stop. No LLM failure reached effective final simulation/formal rejection in this run; compile/simulation hard gates still ran on every applicable candidate, and full Phase 2 acceptance was required at `acceptance_level=full` for the successful candidates.

## 5. Limitations and non-claims

- **Single live run.** There are no repetitions, confidence intervals, seed sweeps or independent operators. 6/10 vs 9/10 is descriptive of this run, not a general model ranking.
- **Single returned model snapshot.** All 29 responses reported `deepseek-flash`, while `deepseek-chat` was requested. Results are tied to that snapshot/alias and may not transfer to other models, versions, providers, prompts or settings.
- **Small hand-picked dev set.** M01–M10 are ten hand-authored single-hunk RTL faults from Phase 3B, not random/population samples. E01 is the only control.
- **No unseen holdout.** H01–H04 do not exist in this run and were not evaluated. Public acceptance is not holdout acceptance; `repaired_verified` labels here are public full-acceptance outcomes only.
- **Cost is estimated.** Planning rates and usage from API responses are recorded; no invoice or authoritative billing reconciliation was performed. Generation wall is not total run wall; much of 1,404 s was local full acceptance verification.
- **No causal isolation of feedback.** M02/M08 succeeded on first iterative attempt though failed one-shot, showing sampling variability across arms; cross-arm differences cannot be attributed solely to feedback.
- **Telemetry/raw model outputs.** The curated summary contains only public task data and model-produced candidate text/patch artifacts; no holdout inputs or proprietary material are present. No credential value, auth header, or private host path was found. No additional API calls were made to create this report.

## 6. Harness-fix context for the same commit (important)

The live run used the locally fixed harness that is still uncommitted on this branch:

- `agent/harness.py`: add missing trailing newline to candidate patch files before `git apply`; classify policy-passing unapplicable candidates as `patch_apply_failed` rather than `policy_violation`; emit a retryable `patch_apply` diagnostic while keeping genuine policy denials terminal.
- `agent/feedback.py`: allow-list the sanitized `patch_apply` diagnostic.
- `tests/test_phase4_harness.py`: four tests for newline normalization, terminal real-policy violations, malformed/unapplicable diff classification, and iterative feedback before a real policy stop.

**Recommendation:** include all three pending files in the same commit as this report and curated results. They are part of the exact runner used for the live run and are required for the observed `patch_apply_failed` behavior. Leaving them out would make the committed code inconsistent with the reported outcomes. They are already in the working tree; they are not staged or committed yet.

## 7. Artifacts and verification

- Curated JSON: [benchmark_summary.json](../reports/phase4/deepseek_chat/benchmark_summary.json) (byte-identical sanitized snapshot; SHA-256 `58428d9a8f1a52c78b4342c7774f7785ecb39f8d3022cc42d06e9a5fccb146ed`)
- Curated README and SHA256SUMS: [reports/phase4/deepseek_chat/README.md](../reports/phase4/deepseek_chat/README.md), [SHA256SUMS.txt](../reports/phase4/deepseek_chat/SHA256SUMS.txt)
- Harness, plan, policy, feedback, decision records: [PHASE4_REPAIR_PLAN.md](PHASE4_REPAIR_PLAN.md); [agent/README.md](../agent/README.md)
- Learning note: [phase-04-ai-repair.md](learning/phase-04-ai-repair.md)

No commit/push/tag/PR or additional API call is made by this curation. Stage 5 synthesis, STA and PPA have not started.
