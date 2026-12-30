# Phase 5 Stage B — Synthesis and OpenSTA Evidence

**Status:** Complete, final curated evidence from real Linux OpenSTA Run #5 ([workflow run](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52833461019)). Pre-layout only; final release curation.

* Yosys `0.72+113` + ABC 1.01 mapped to pinned Nangate45 typical; OpenSTA runtime `3.2.0` (pinned source commit `f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3`).
* Artifact SHA-256 `4a73a19c619e152e63f2d7df7741ca193f71bcef093166968478b556ffac7b4d`; runner host path was removed from `timing.tool_executable`.
* The sweep ran all three top configurations at 10.0, 8.0, 6.0, 5.0, 4.0, 3.0, 2.5, 2.0, 1.5, and 1.0 ns.

## Mapped area (Nangate45 pre-layout)

| Target | FIFO_DEPTH | Mapped cells | Seq | Comb | Area µm² | GE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dot_product_top` | 1 | 2055 | 103 | 1952 | 2697.506 | 3380.333 |
| `dot_product_top` | 3 | 2193 | 146 | 2047 | 3059.532 | 3834.000 |
| `dot_product_top` | 4 | 2272 | 165 | 2107 | 3238.550 | 4058.333 |
| `int8_multiply_lanes` | n/a | 1571 | 0 | 1571 | 1788.318 | 2241.000 |
| `dot_product_add_tree` | n/a | 221 | 0 | 221 | 266.798 | 334.333 |
| `sync_fifo` | 1 | 46 | 19 | 27 | 128.744 | 161.333 |
| `sync_fifo` | 3 | 189 | 62 | 127 | 485.982 | 609.000 |
| `sync_fifo` | 4 | 255 | 81 | 174 | 650.902 | 815.667 |

GE = mapped area / NAND2_X1 area 0.798 µm². These are real standard-cell areas before P&R and without wire parasitics.

## Measured timing and Fmax

* All three top depths meet the **10.0 ns (100 MHz)** target: actual worst slack is 4.558108 / 4.584753 / 4.555542 ns for d1/d3/d4. `report_wns` reports 0 for passing periods because it reports worst **negative** slack; actual positive margin is in the worst-slack column.
* The critical path is `rst_n` → `in_ready` at every tested period, with **7 / 8 / 8 library-cell stages** for d1/d3/d4 (runner cell-row count including port rows: 9 / 10 / 10).
* All depths pass at 2.0 ns and fail at 1.5 ns. Highest passing tested frequency is **500 MHz**; first failing tested period is **1.5 ns = 666.667 MHz**. **Measured sweep bracket: 500 MHz ≤ Fmax < 666.667 MHz.** The raw artifact upper bound of 1000.0 MHz used the lowest tested failing period (1.0 ns); `results.json` records that raw value and the tightened reviewed bound. No interpolation is claimed.
* Full timing values are in [results.json](results.json); the actual 10 ns `report_checks` text is [timing_10ns.txt](timing_10ns.txt); area/mapped-cell breakdown is [area_breakdown.txt](area_breakdown.txt).

Limitations: pre-layout only; no P&R, extracted RC, CTS/skew, SI, hold, multi-corner signoff, dynamic/leakage power, or silicon-readiness claim. Project license: MIT.
