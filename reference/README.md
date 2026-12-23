# Reference model

Reserved for the bit-accurate Python model of the approved accelerator.

**Current state:** not implemented; this directory contains only this README.

In Phase 2 the model will be derived from the arithmetic and interface
specification, not from RTL internals. It will use exact integer arithmetic
to compute the full-precision signed 18-bit dot product and will expose a
small, testable interface for individual transactions. It must remain
independent of the RTL implementation so a shared arithmetic bug cannot make
the model and implementation agree on a wrong answer.

The reference model, oracles, and holdout tests become protected artifacts
once the repair work begins. See [ROADMAP.md](../docs/ROADMAP.md) for the
Phase 2 acceptance evidence.
