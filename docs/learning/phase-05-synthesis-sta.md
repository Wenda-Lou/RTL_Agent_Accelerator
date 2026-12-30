# Learning note — mapped area is real, topological depth is not timing

## What this phase is trying to teach

Synthesis turns RTL behavior into a gate-level structure. A technology-mapped
flow binds that structure to a standard-cell library so area has physical units
and timing tools can calculate delays. Those are different claims from a
generic gate count or a graph path length.

### Generic cells versus mapped cells

Stage A used Yosys generic internal cells (`$_AND_`, `$_DFFE_PP_`, `$_NAND_`,
etc.). They are useful for comparing RTL structure before choosing a library,
but they have no standard-cell area or characterized delay. In Stage B,
`dfflibmap -liberty` maps flip-flops and `abc -liberty` maps combinational
logic to actual Nangate45 cells such as `DFF_X1`, `NAND2_X1`, `AOI21_X1` and
`XOR2_X1`.

The mapped top depth-4 netlist has **2,272 cells and 3,238.550 µm²** of
standard-cell area. Dividing by NAND2_X1's 0.798 µm² gives **4,058.333 GE**.
The raw total cell count grew relative to Stage A's 2,088 generic cells, but
that is not a regression: a library maps logic into many AOI/OAI/XOR gates.
The 165 flip-flops stayed exactly equal, which is a useful structural check.

### What area does and does not say

The depth-1 to depth-4 area rise is real mapped cell area (2,697.506 → 3,238.550
µm²). Most of the area is combinational, dominated by the four multiplier
lanes. However, this is still pre-layout. No wire capacitance/resistance,
placement/routing, buffers, CTS, SI, hold checks or power model is included.
A small cell area is not proof of timing closure or low energy.

### Why a longest topological path is not a clock period

Yosys `ltp` reports a count of nodes along a graph path. It does not know each
cell's characterized delay, input slew, output load, clock uncertainty, or
launch/capture time. Raw `ltp` on a sequential netlist also follows feedback
and emits loop warnings. `ltp -noff` removes FF arcs and is a useful structural
diagnostic, but its 39 nodes still cannot be converted to ns. OpenSTA would
need to read the library timing tables and SDC constraints to calculate actual
arrival/required times and slack. We did not have OpenSTA locally, so the only
honest timing result is **unavailable, not measured**.

### Constraints are assumptions

The approved SDC assumes an ideal clock and an IO environment: uncertainty
5% of period, input/output delays 20% of period, 0.05 ns input transition and
0.05 pF output load. Nangate's Liberty uses 1 ns and 1 fF, so 0.05 pF must be
written as 50 fF to the tool. Those values are assumptions, not measurements.

### Provenance and failed tools are findings

The pinned library file has a SHA-256, explicit commit and recorded units.
Its upstream platform license is Apache-2.0 but the legacy Liberty header still
claims proprietary restrictions; both are disclosed rather than silently
choosing a convenient label. An absent OpenSTA binary is also a finding: no
WNS/TNS/Fmax table is invented, and the next step is a separately approved
Linux STA run. Fail-closed evidence—null metrics and a clear reason—is more
useful than plausible-looking numbers from the wrong tool.

## Quick self-check

1. Why is 2,272 mapped cells not directly comparable with 2,088 generic cells?
2. Which measurement is real here: top depth-4 area or WNS? Explain why.
3. Why must `set_load 0.05 pF` become `50.0` for this library?
4. What additional structures and signoff checks are needed beyond pre-layout
   cell area before an Fmax or power claim?
