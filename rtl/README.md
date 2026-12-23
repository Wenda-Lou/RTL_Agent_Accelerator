# RTL

Reserved for the synthesizable SystemVerilog implementation of the approved
SiliconPilot-V accelerator.

**Current state:** no RTL exists. This directory contains only this README.
The zero-byte module placeholders from the provisional scaffold were removed
because they implied a module hierarchy that has not been approved.

Phase 1 will choose the final module boundaries from the approved
microarchitecture. RTL must match [SPEC.md](../docs/SPEC.md) and the decisions
recorded in [ARCHITECTURE.md](../docs/ARCHITECTURE.md). Testbenches and
simulation build products do not belong here. Trivial tool probes live under
[verification/smoke](../verification/smoke) and are not accelerator RTL.

Do not begin implementation while decisions D-01 through D-07 are pending.
