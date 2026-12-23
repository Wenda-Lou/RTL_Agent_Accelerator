# Synthesis and timing

Reserved for synthesis scripts, target-library assumptions, timing
constraints, and analysis for the approved accelerator.

**Current state:** no synthesis scripts, constraints, libraries, or reports
exist. This directory contains only this README. No area, delay, clock
frequency, slack, or power result has been produced.

The Phase 1 runner does execute a generic Yosys synthesis/elaboration check
of the RTL to establish synthesizability at the tool level. That is not a
technology-mapped PPA result and no files are kept here from it.

Phase 5 will use Yosys for synthesis and OpenSTA for static timing analysis
once a target technology/library, clock period, I/O delays, clock uncertainty,
and any other relevant assumptions are approved and documented (decision
D-08). Results must identify whether they are pre-layout estimates and which
library and constraints were used.

See [DEVELOPMENT.md](../docs/DEVELOPMENT.md) for the current toolchain gap:
OpenSTA was not installed during the Phase 0 audit, so only tool discovery,
not timing analysis, is currently exercised.
