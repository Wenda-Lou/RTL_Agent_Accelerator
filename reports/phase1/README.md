# Phase 1 evidence

**Date:** 2026-12-23

**Result:** **PASS for the listed directed bring-up checks.** This is not
Phase 2 randomized verification closure, formal proof, coverage closure, or
timing signoff.

The normative behavior is [docs/SPEC.md](../../docs/SPEC.md); the detailed
handoff and lessons are in [docs/PHASE1_REPORT.md](../../docs/PHASE1_REPORT.md).

## Reproduce

```powershell
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
```

The second command needs no manual shell activation of `.tools/` on Windows.
On Linux/WSL, put the pinned OSS CAD Suite tools on `PATH` and run
`python scripts/run_phase1_tests.py`. Per-check logs, build products, and
`summary.json` are written to ignored `reports/generated/phase1/`; this
runner reports **26 checks passed**.

## Tools observed

| Tool | Version |
| --- | --- |
| Python | 3.12.14 |
| OSS CAD Suite snapshot | 2026-12-23 (Windows x64) |
| Verilator | 5.055 devel, `v5.054-687-gcb98c223d` |
| Icarus Verilog | 14.0 devel, `s20260301-1708-geb2f75a2a-dirty` |
| Yosys | 0.72+113, git `9e486d9dc` |

The persistent checks include Verilator `--lint-only -Wall` for top-level
FIFO depths 1, 3, and 4, and Yosys `hierarchy`/`proc`/`opt`/`synth`/`check
-assert` for the default depth. The Yosys check produced a generic netlist
and is not presented as a PPA result. No OpenSTA or timing result exists.

## Directed simulation matrix

### Reusable FIFO

Run at four parameter combinations. Counts are cumulative scoreboard
transactions for each run and include the deliberate reset-discard scenario.

| Test | Depth | Width | Pushes | Pops | Discarded | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `fifo_depth_1_width_18` | 1 | 18 | 18 | 17 | 1 | PASS |
| `fifo_depth_3_width_18` | 3 | 18 | 28 | 27 | 1 | PASS |
| `fifo_depth_4_width_18` | 4 | 18 | 33 | 32 | 1 | PASS |
| `fifo_depth_3_width_7` | 3 | 7 | 28 | 27 | 1 | PASS |

The FIFO scoreboard checks the occupancy-driven ready rule, full-FIFO
push rejection, full-FIFO simultaneous push/pop, empty-pop rejection,
sustained pointer wrap, output stability during a stall, reset discard, and
push/pop/discard conservation.

### Arithmetic datapath module check

`tb_arithmetic_datapath` checks the combinational multiply lanes and adder
tree directly. It reports `ARITHMETIC PASS words=75 products_checked=300` for
the 11 explicit boundary vectors plus 64 structured patterns.

### Top-level accelerator

Run at FIFO depths 1, 3, and 4. Counts cover arithmetic cases, 24-transaction
continuous traffic, bubble traffic, fill/drain/stall traffic, reset scenarios,
and post-reset traffic. They are **not** the future Phase 2 threshold of 1,000
randomized accepted transactions.

| Test | Depth | Accepted | Delivered | Discarded by reset | Handshake latency | Continuous II | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `top_depth_1` | 1 | 58 | 53 | 5 | 3 cycles | 1 cycle | PASS |
| `top_depth_3` | 3 | 62 | 55 | 7 | 3 cycles | 1 cycle | PASS |
| `top_depth_4` | 4 | 64 | 56 | 8 | 3 cycles | 1 cycle | PASS |

For every depth, `accepted = delivered + discarded`. The top scoreboard checks
output data and ordering, no lost or unexpected transactions, output
stability during stalls, arithmetic boundary cases, and latency/II using
rising-edge timestamps. The arithmetic boundary cases include zero, mixed
positive/negative operands, all-`-128` operands giving `65536`, and
`-128 * 127` in every lane giving `-65024`.

The measured handshake latency is **3 rising-edge cycles**: `out_valid` is
first present just after the second edge following input acceptance, and the
consumer can accept the result at the third edge. With continuous input and
`out_ready` high, successive inputs and outputs are accepted one cycle apart.

## Invalid-parameter checks

Two generated elaboration wrappers instantiate `sync_fifo` with `DEPTH=0`
and `DATA_WIDTH=0`. Both fail elaboration with the named
`fifo_illegal_parameter` guard; these are expected failures and are recorded
as passes in the runner.

## Waveform evidence

Two short self-checking traces come from `tb_phase1_waveforms` at the default
FIFO depth 4:

- [normal.vcd](waveforms/normal.vcd) — six consecutive accepted inputs with
  `out_ready=1`; input handshakes at 35, 45, 55, 65, 75, and 85 ns, output
  handshakes at 65, 75, 85, 95, 105, and 115 ns.
- [stalled.vcd](waveforms/stalled.vcd) — six accepted inputs fill the FIFO
  and both compute stages while `out_ready=0`; a seventh offered input is
  held stable and rejected at the stated boundary until 135 ns. The stalled
  head output is accepted at 135 ns together with the held input.

The trace timescale is 1 ps and the stated times are nanoseconds. See
[waveforms/README.md](waveforms/README.md) for signal details and the
reproduction command.
