# AI-assisted diagnosis and repair

Reserved for the Phase 4 AI diagnosis and repair work. It is secondary to the
hardware and verification foundation.

**Current state:** no agent exists. This directory contains only this README.
No model-provider SDK or agent framework has been added to the repository.

When this phase begins, the agent may inspect RTL and structured EDA feedback,
propose patches, and trigger deterministic checks in an isolated copy. It may
not override failed compilation, tests, formal checks, or holdout gates, or
edit protected verification and benchmark artifacts. The previous
`src/siliconpilot` agent/reference placeholders were removed during Phase 0
so that the early code layout does not pre-commit this design.

The primary MVP objective remains the conventional hardware engineering
demonstrated by the accelerator, not the complexity of the agent.
