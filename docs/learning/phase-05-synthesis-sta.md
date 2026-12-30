# Learning note — what a real timing result taught us about constraints

## The short version

Real Nangate45 synthesis gave us physical area. Real OpenSTA 3.2.0 gave us
slack. The most surprising timing result is that the worst path at every
tested period is not an internal multiplier path: it is the combinational
input-to-output path **`rst_n` → `in_ready`**. That happens because the
provisional SDC charges a large fraction of every clock period to external I/O
and uncertainty.

## Area: generic cells are not library area

Stage A counted Yosys generic internal cells; Stage B mapped them to actual
Nangate45 library cells and looked up area in the Liberty. Top area is:

| FIFO_DEPTH | Area µm² | GE at NAND2_X1=0.798 µm² | Flip-flops |
| ---: | ---: | ---: | ---: |
| 1 | 2,697.506 | 3,380.333 | 103 |
| 3 | 3,059.532 | 3,834.000 | 146 |
| 4 | 3,238.550 | 4,058.333 | 165 |

GE is only a normalization convention. The four multiplier lanes dominate:
isolated `int8_multiply_lanes` is 1,788.318 µm². The 84 non-FIFO pipeline
flip-flops stay fixed while the FIFO's storage grows with depth.

## Timing: why the external path wins

For a path from an input port to an output port, the approved assumptions are:

```text
input delay   = 0.20*T
output delay  = 0.20*T
uncertainty   = 0.05*T
arrival       = 0.20*T + d_internal
required      = T - 0.05*T - 0.20*T = 0.75*T
slack         = required - arrival = 0.55*T - d_internal
```

The measured worst slack follows that exact slope: decrease T by 1 ns and slack
falls by 0.55 ns. For example depth 1 goes 4.558108 → 3.458108 → 2.358108 ns
at T = 10 → 8 → 6 ns. From the 10 ns results, the `rst_n` → `in_ready` internal
delay is **0.941892 / 0.915247 / 0.944458 ns** for FIFO_DEPTH 1/3/4, about
0.92–0.94 ns.

The worst path has **7 / 8 / 8 mapped library-cell stages** (not counting the
input/output port rows). The runner's `depth` field is 9/10/10 because it also
counts those two port rows. Both should be labelled; a node count is still not
a picosecond delay.

At T = 10 ns, slack is positive for all three depths: 4.558108 / 4.584753 /
4.555542 ns. All pass at 2.0 ns. At 1.5 ns all fail (WNS −0.116892 / −0.090247
/ −0.119458 ns); at 1.0 ns TNS is −19.962816 / −18.836760 / −21.467747 ns.
So the measured sweep bracket is **500 MHz ≤ Fmax < 666.667 MHz**. Setting the
linear model to zero would put the crossing around 1.66–1.72 ns (~582–601 MHz),
but that is an interpolation, not a measured Fmax.

### WNS is not worst slack when timing passes

OpenSTA's `report_wns` reports worst **negative** slack and clamps a positive
margin to zero. That is why passing rows show WNS = 0.000000 and TNS =
0.000000 while actual worst slack is positive. Always read `report_worst_slack`
to see the real positive margin. Our curated artifact therefore keeps both.

## The engineering tradeoff

The SDC only leaves `0.55*T` for this I/O-to-I/O path because I/O delays plus
uncertainty consume 45% of the period. This is why a small combinational reset
to ready path appears slower than internal arithmetic: the comparison is
budgeted at different fractions of the clock. If the external delays were
reduced, or inputs/outputs were registered, internal register-to-register
arithmetic paths would become tighter and could dominate. That would need a
new timing run; the current worst-path report does not measure their slack.

## Honest limits

This is pre-layout analysis. Nangate45 is an open academic library, and no
placement/routing, extracted wire RC, CTS/skew, SI, hold, multi-corner, or
power model is included. Area is standard-cell area only. WNS/TNS/slack are
real reports from the stated `.lib` and provisional SDC, not signoff numbers.

## Quick self-check

1. Why does a larger clock period reduce worst slack by exactly 0.55 ns?
2. At 2.0 ns, why is WNS zero even though worst slack is positive?
3. If IO delays were reduced or registered, why might the critical path move?
4. Which result is a measurement: the 500–666.667 MHz bracket, or the
   1.66–1.72 ns zero-slack crossing from the linear model?
