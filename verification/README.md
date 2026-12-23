# Verification

This area contains verification infrastructure and tests for the accelerator.
Independent evaluation tests remain separate in
[`holdout/`](../holdout/README.md).

## Current status

Phase 1 directed bring-up tests are implemented and passing. They are
deliberately focused on the approved design and its listed boundaries, **not**
full verification closure. The independent Python reference model, randomized
cocotb regression, coverage goals, formal properties, mutation benchmarks, and
holdout tests are later-phase work.

### Directed tests

| File | Scope |
| --- | --- |
| `directed/tb_sync_fifo.sv` | FIFO scoreboard, fill and full behavior, push/pop when full, simultaneous push/pop, empty behavior, sustained pointer wraparound, output-stall stability, reset discard, conservation; parameterized width and depth. Run at depths 1, 3, 4 and width 7/depth 3. |
| `directed/tb_arithmetic_datapath.sv` | Module-level combinational check of all four signed 16-bit lane products and the balanced adder-tree result over 75 directed/structured words (300 checked products). |
| `directed/tb_dot_product_top.sv` | Top-level arithmetic boundaries, zeros, positive/negative signs, all-`-128` maximum and minimum vectors, continuous traffic with latency/II timestamp checks, input bubbles, output backpressure and full-boundary push/pop, FIFO fill/drain, reset while idle/in-flight/stalled; run at FIFO depths 1, 3, 4. |
| `directed/tb_phase1_waveforms.sv` | Two self-checking waveform captures for normal streaming and output-stall/full-FIFO operation. |

The tests change stimulus on falling edges and score transfers on rising
edges. The top-level scoreboard computes expected results independently with
integer arithmetic, checks ordering, transaction conservation, output
stability during stalls, 3-cycle single-transaction latency, and 1-cycle
input-to-output initiation interval. Exact evidence and waveform links are in
[reports/phase1/README.md](../reports/phase1/README.md).

### Run

From the repository after setting up the pinned environment documented in
[DEVELOPMENT.md](../docs/DEVELOPMENT.md):

```bash
python scripts/run_phase1_tests.py
```

The runner uses the ignored `.tools` environment on Windows or tools already
on `PATH` on Linux/CI. It runs lint for FIFO depths 1, 3, and 4, Yosys generic
elaboration/synthesis, invalid-parameter rejection checks, all directed
simulations, and waveform captures. Logs and build products go to
`reports/generated/phase1/`; curated VCDs go to
`reports/phase1/waveforms/`.

### Infrastructure and smoke

- `infrastructure/test_repository.py` runs with `pytest` and checks repository
  structure, required Phase 1 files, and tool discovery. It is not a hardware
  test.
- `smoke/` contains trivial probes used by `scripts/run_smoke.py` to check
  that EDA tools operate. They are not accelerator tests.

See [ROADMAP.md](../docs/ROADMAP.md) for the Phase 2 and Phase 3 verification
deliverables.
