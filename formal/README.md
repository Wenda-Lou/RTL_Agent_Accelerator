# Formal verification

Reserved for formal properties, harnesses, assumptions, and reproducible
SymbiYosys configurations for the approved accelerator.

**Current state:** no accelerator properties have been written or proved.
This directory contains only this README.

Phase 3 targets at least six meaningful properties, such as FIFO bounds and
occupancy, output stability under backpressure, reset-state behavior, and
transaction conservation. Every proof must state its assumptions and scope;
bounded results, unbounded proofs, vacuously passing assertions, and solver
timeouts must be distinguished. See [SPEC.md](../docs/SPEC.md) and
[ROADMAP.md](../docs/ROADMAP.md).

The assertion in [verification/smoke/formal_probe.sv](../verification/smoke/formal_probe.sv)
is a one-property SymbiYosys installation probe only. It is not a property of
SiliconPilot-V hardware and does not count toward the future property target.
