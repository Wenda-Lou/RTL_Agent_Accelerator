# Phase 4 holdout isolation metadata (no holdout cases)

This directory is **not** an oracle and contains no H01–H04 patches, stimuli,
properties, traces or expected answers. Stage A only records how a future
independent holdout must be isolated.

## Reserved structure

- Slots `H01`–`H04` are reserved for three or four single-edit unseen RTL
  faults that an independent custodian authors after approval.
- Actual holdout content lives outside this repository checkout in an
  access-controlled evaluation store. The repair agent's prompt, tools,
  working directory, logs and feedback path cannot read it.
- Public metadata may list only opaque slot identifiers and aggregate
  evaluation status. It must not contain bug descriptions, diff hunks,
  expected signals, property names, stimuli or counterexamples.

## Access and use policy

1. The holdout custodian is independent of the repair-loop implementation and
   documents a frozen snapshot before comparisons begin.
2. The repair loop never receives holdout data or holdout-derived diagnostics.
   It receives only public M01–M10/E01 information and public verifier
   feedback.
3. The holdout evaluator receives only the finalized candidate patch after
   public acceptance. It runs once in a fresh isolated environment and returns
   pass/fail; no failure artifact returns to the repair loop.
4. Holdout results are reported separately and cannot be used to revise the
   same candidate. Passing public gates is not holdout acceptance.
5. No actual holdout content may enter git, a review ZIP, telemetry, prompts,
   or this document.

Stage A creates no actual holdout cases. Creation requires explicit human
approval; see [PHASE4_REPAIR_PLAN.md](../docs/PHASE4_REPAIR_PLAN.md).
