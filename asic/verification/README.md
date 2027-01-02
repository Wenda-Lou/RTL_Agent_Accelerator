# Phase 6B wrapper pin-level cocotb verification

This directory is the pin-level verification tree for the promoted Tiny
Tapeout wrapper. It follows the Phase 2 `verification/cocotb/` conventions:
stimulus is driven on the falling clock edge, the pre-edge snapshot is taken
after `ReadOnly`, handshakes are scored from pre-edge values, and the
post-edge snapshot is taken after the rising edge and a second `ReadOnly`.

## Files

| File | Purpose |
| --- | --- |
| [`cocotb/wrapper_harness.py`](cocotb/wrapper_harness.py) | 24-pin cycle harness, pin contract checks, output X/Z checks, reset/busy/`ena` bookkeeping, per-case result payloads. |
| [`cocotb/wrapper_scoreboard.py`](cocotb/wrapper_scoreboard.py) | Queue scoreboard derived only from the independent `reference.siliconpilot_ref` model. Enqueues on the eighth accepted write byte (including the wrapper input holding buffer) and enforces the six-frame host-reachable capacity. |
| [`cocotb/wrapper_helpers.py`](cocotb/wrapper_helpers.py) | Host byte helpers and deterministic boundary-biased random frame generator. |
| [`cocotb/tests/test_wrapper_directed.py`](cocotb/tests/test_wrapper_directed.py) | Five directed scenarios: arithmetic extremes/sign extension, mid-frame reset after 1–7 bytes, busy write rejection, `ena` isolation, six-frame saturation. |
| [`cocotb/tests/test_wrapper_random.py`](cocotb/tests/test_wrapper_random.py) | Seeded random regression with byte-write bubbles, write-busy attempts, random/forced read backpressure, and randomized reserved bits. |

The reused independent model is
[`reference/siliconpilot_ref/model.py`](../../reference/siliconpilot_ref/model.py).
The reused error/accounting/reporting helpers are under
[`verification/cocotb/`](../../verification/cocotb/).

## Directed coverage

- Arithmetic: `-65024` reads `00 02 FF`; `+65536` reads `00 00 01`;
  `-128` reads `80 FF FF`; byte-2 sign extension is checked for negative and
  positive results.
- Mid-frame synchronous reset after every partial count 1…7; each reset
  clears `wr_idx_q`, `rd_idx_q`, and `in_buf_valid_q`; a clean frame after each
  reset returns the expected result with no ghost output.
- Busy writes: poison bytes offered while `wr_ready == 0` are ignored and do
  not alter the input holding buffer; the six accepted frames drain in order.
- `ena == 0`: all exposed handshake/status pins are masked while a core result
  remains internally valid and a partial frame is held; all state resumes
  after `ena` returns.
- Six-frame saturation: `FIFO=4, Stage2=1, Stage1=0, in_buf=1, advance=0`;
  the seventh frame is refused; all six results drain bit-exactly in FIFO
  order.

## Running

From the repository root:

```text
python scripts/run_phase6b_wrapper_dv.py --quick
python scripts/run_phase6b_wrapper_dv.py --full
python scripts/run_phase6b_wrapper_dv.py --only random --seed 6101 --target 2600
```

`--full` runs the five directed tests plus the four frozen deterministic
seeds **6101, 6203, 6301, 6407**, 2,600 completed frames per seed = **10,400**
completed random transactions. Generated logs/results stay under the ignored
`reports/generated/phase6b/dv/` directory. The curated evidence is under
[`reports/asic/phase6b/`](../../reports/asic/phase6b/), and the validator is
[`asic/phase6b_results.py`](../phase6b_results.py).

The DV checks the 4-state Icarus behavior of the literal X-safe output mask
and the complete pin contract. It does not claim gate-level simulation, timing
signoff, or any D-10 process/clock choice; D-10 remains open.
