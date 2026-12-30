# Phase 5 Stage B Synthesis and STA Evidence

**Status:** mapped synthesis evidence with timing status `UNAVAILABLE_TOOL_MISSING`.

Baseline commit: `4350e20c75944861532c3e1fb113828c2696cbd7`. Library: pinned Nangate45 typical, Liberty SHA-256 `8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`; NAND2_X1 area 0.798 um²; units 1 ns / 1 fF.

## Mapped area

| Target | Depth | Total cells | Seq cells | Comb cells | Area µm² | GE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| top_d1 | 1 | 2055 | 103 | 1952 | 2697.506000 | 3380.333333 |
| top_d3 | 3 | 2193 | 146 | 2047 | 3059.532000 | 3834.000000 |
| top_d4 | 4 | 2272 | 165 | 2107 | 3238.550000 | 4058.333333 |
| int8_multiply_lanes | — | 1571 | 0 | 1571 | 1788.318000 | 2241.000000 |
| dot_product_add_tree | — | 221 | 0 | 221 | 266.798000 | 334.333333 |
| sync_fifo_d1 | 1 | 46 | 19 | 27 | 128.744000 | 161.333333 |
| sync_fifo_d3 | 3 | 189 | 62 | 127 | 485.982000 | 609.000000 |
| sync_fifo_d4 | 4 | 255 | 81 | 174 | 650.902000 | 815.666667 |

These are real Nangate45 mapped library cell areas from Yosys/ABC pre-layout synthesis, **not** generic cell counts. They exclude wires/parasitics, P&R, CTS, SI, hold analysis and power.

## Timing

Status: **UNAVAILABLE_TOOL_MISSING**. No STA was run natively because OpenSTA is not installed. No slack/WNS/TNS/Fmax is claimed. See [timing_10ns.txt](timing_10ns.txt), [area_breakdown.txt](area_breakdown.txt), and [results.json](results.json). The opt-in Linux workflow and `synthesis/opensta.tcl` are prepared for a real OpenSTA run only.

Limitations: pre-layout only; no P&R, real extracted RC, CTS/skew, SI, hold/multi-corner signoff, or power claims. No D-08 target closure is claimed without genuine OpenSTA timing. Project license: MIT (see repository LICENSE).
