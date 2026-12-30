# Phase 4 learning note — real LLM repair, controls, and honest failure categories

## What the benchmark asks

Can an LLM propose a small repair to a public mutated RTL module that independent compile, simulation and formal gates accept? The LLM is not the judge. Its text is a candidate unified diff; the harness applies it only in ignored scratch, checks the original hashes before/after, and accepts only full public verification. No holdout source, stimuli, properties or answers are exposed to the model. Stage 4 has not yet evaluated the reserved unseen holdout set.

## Oracle and policy isolation

The public benchmark is the frozen M01–M10 catalog plus E01. A candidate may edit only the four frozen `rtl/*.sv` files. Path traversal, protected trees, host tasks, DPI, force/release, preprocessor tricks and credential-like content are rejected before execution. This is why a runaway third M04 response whose diff ended in the truncated path `rtl/dot_product_top.s` is a real `policy_violation`: the guard is meant to fail closed, not guess and repair the path for the model.

The environment credential is never placed in a prompt, trace, report or summary. Cost is estimated from API usage times a configurable planning rate; it is not a vendor invoice.

## Diff formatting is a real failure mode

One-shot repaired 6/10. The four eligible misses (M02, M04, M05, M08) and E01 all ended `patch_apply_failed`: policy accepted the touched paths, but the patch did not apply (corrupt patch or a hunk without a header). None reached compile/sim/formal. So this was a delivery/formatting failure of the proposed change, not evidence that the model picked the wrong RTL bug. The benchmark should still count these as failures of the arm because no repair was accepted. A missing final newline in a model patch was a harness bug; appending it before `git apply` is a narrow normalization. An unapplicable patch is not a security violation and must be distinguished so it can receive feedback; real policy violations stay terminal.

## Feedback helps—and the evidence has limits

Iterative repaired 9/10. M05, M07 and M10 failed to apply on their first attempt, then succeeded on the next after sanitized `stage: patch_apply` feedback. E01 needed two feedback rounds before a perturbed but passing edit. M02 and M08 also succeeded on their first iterative attempt although they failed one-shot, so sampling variation contributed; this single run cannot attribute the whole 60→90 gap to feedback causally. Baselines (zero-edit) were 0/10, establishing the floor. Full acceptance was enabled; model generation took 46.462 s in total while the whole run took 1,404.285 s because verification is the expensive part.

## Runaway truncation and cost

M04's third iterative attempt hit the 8,192-token ceiling. Its response degenerated into repeated malformed `/dev/null` hunks and ended mid-path `rtl/dot_product_top.s` (missing final `v`). Policy correctly rejected it as a non-allow-listed target. That one response consumed 8,192 of 15,970 iterative output tokens (51.3%) and $0.0101706, 42% of iterative estimated cost. Unbounded generation is a reliability and cost issue even when policy protects the artifact tree. Cap output, record usage per attempt, and treat truncated candidates fail-closed rather than auto-repairing them.

## Equivalent controls expose over-editing

E01 is semantically equivalent to golden and already passes. Baseline left it unchanged (`unchanged_and_passed`). Neither LLM arm returned clean `NO_CHANGE`; one-shot produced malformed content, and iterative eventually edited the adder tree yet passed full acceptance (`perturbed_and_passed`). E01 must stay out of the repair-success denominator: passing after perturbing a no-bug control is not a repair. The absence of a clean abstention is a separate behavioural signal that should be reported alongside the 6/10 and 9/10 rates.

## Limits to remember

One run, one returned model snapshot (`deepseek-flash`, though `deepseek-chat` was requested), ten hand-picked public single-hunk mutants, one easy equivalent control, no unseen holdout (H01–H04) evaluated, estimated rather than invoiced cost, and no repeated-seed confidence intervals. These numbers are an honest first result, not evidence of general repair capability. The next phase is synthesis, STA and PPA; this note should not be promoted into a headline claim beyond the measured single run.
