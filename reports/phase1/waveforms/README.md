# Phase 1 waveform evidence

These VCDs are curated evidence from the self-checking
[`tb_phase1_waveforms.sv`](../../../verification/directed/tb_phase1_waveforms.sv),
run at default `FIFO_DEPTH = 4`. Timescale is 1 ps; times below are in ns.
`out_data` is only meaningful while `out_valid` is high.

Reproduce both files from the repository root after setting up the pinned
tools:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
```

The runner invokes Icarus Verilog (`iverilog -g2012`) and `vvp`; the manual
compile definitions are `STALLED_WAVE` for the stalled variant and none for
normal. Open the `.vcd` files in GTKWave, Surfer, or another VCD viewer. Key
signals: `clk`, `rst_n`, `in_valid`, `in_ready`, `in_data`, `out_valid`,
`out_ready`, `out_data`; internal pipeline controls `dut.stage1_valid`,
`dut.stage2_valid`, `dut.advance`, `dut.fifo_in_ready`, and the FIFO count are
also captured under `dut`.

## Normal stream — [normal.vcd](normal.vcd)

- Six transactions are offered back-to-back, `out_ready` held high. The
  scenario reports `WAVEFORM PASS mode=normal depth=4 accepted=6 delivered=6`.
- Rising-edge input handshakes: `35, 45, 55, 65, 75, 85 ns`.
- Rising-edge output handshakes: `65, 75, 85, 95, 105, 115 ns`.
- First input-to-output handshake interval: `65 - 35 = 30 ns = 3` clock
  cycles (10 ns period). Subsequent handshakes are 10 ns apart: II = 1.
- The first output (`0`) is visible after the edge at 55 ns, two cycles after
  its input was accepted at 35 ns; it is accepted at 65 ns.

## Stalled output and full FIFO — [stalled.vcd](stalled.vcd)

- `out_ready` is low while six inputs are accepted at 35, 45, 55, 65, 75, and
  85 ns. The FIFO fills and the offered seventh input is held unchanged.
- At rising edges 95, 105, 115, and 125 ns, the trace shows
  `in_valid=1`, `in_ready=0`, `out_valid=1`, `out_ready=0`, with stable
  stalled head data. The scenario reports
  `WAVEFORM PASS mode=stalled depth=4 accepted=7 delivered=7`.
- At 135 ns, `out_ready` is high: the held seventh input is accepted and the
  stalled head output is accepted on the same edge. Output handshakes then
  occur at 135, 145, 155, 165, 175, 185, and 195 ns.

These short traces are illustrative waveform evidence, not a replacement for
the scoreboard checks in the full directed testbenches. No waveform is claimed
to show formal proof, randomized coverage, or timing margins.
