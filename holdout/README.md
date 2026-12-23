# Independent holdout tests

Reserved for evaluation tests that are independent of the accelerator
verification suite and the AI repair loop.

**Current state:** no holdout tests exist. This directory contains only this
README.

Phase 2 will define the holdout boundary and custody. During Phase 4
evaluation, the repair agent must not see the holdout tests or modify the
expected behavior, test oracle, mutation manifest, or acceptance rule to make
a candidate pass. Holdout outcomes will be reported separately from debugging
test results. See [ROADMAP.md](../docs/ROADMAP.md).
