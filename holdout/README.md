# Independent holdout tests

Reserved for evaluation tests that are independent of the accelerator
verification suite and the AI repair loop.

**Current state:** no holdout tests exist. This directory contains only this
README. Phase 2 does not claim independent holdout evaluation.

## Policy for later AI repair evaluation

Phase 2 defines the boundary and reserves actual holdout cases for the later
AI repair benchmark:

- The holdout suite is a future, separately controlled evaluation artifact,
  not part of the agent-visible debugging tests or prompt context.
- A repair agent must not see, edit, or infer holdout cases from its supplied
  context. The holdout oracle, expected behavior, mutation manifest, and
  acceptance rule are protected from candidate patches.
- Provisional holdout authors/custodians must be independent of repair-loop
  implementation. Any holdout creation, freeze, access, and evaluation must be
  documented before Phase 4 comparisons begin.
- Holdout outcomes will be reported separately from debugging-test results;
  passing debugging tests is not holdout acceptance.
- Phase 2 directed and randomized tests are **not** holdout tests. They are
  public development evidence.

See [ROADMAP.md](../docs/ROADMAP.md) and
[docs/PHASE2_REPORT.md](../docs/PHASE2_REPORT.md).
