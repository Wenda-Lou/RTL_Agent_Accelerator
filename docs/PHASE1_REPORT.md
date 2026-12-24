# Phase 1 report — RTL implementation and directed bring-up

> **Historical Phase 1 handoff.** This report describes the state at the end
> of Phase 1. Later Phase 2 verification evidence is in
> [PHASE2_REPORT.md](PHASE2_REPORT.md); the normative hardware contract in
> [SPEC.md](SPEC.md) is unchanged.

**Date:** 2026-12-23

**Status:** Phase 1 deliverables are implemented and the listed directed
bring-up checks passed. The work is ready for human review before Phase 2.

**Scope boundary:** This is not full verification closure. There is no
independent Python reference model, cocotb randomized regression with 1,000
accepted transactions, formal proof, mutation benchmark, holdout, AI repair,
PPA claim, or timing result yet.

## 1. Approved design implemented

The project owner approved D-01 through D-07 in the Phase 1 brief. The exact
contract is in [SPEC.md](SPEC.md) and the reasoning is in
[ARCHITECTURE.md](ARCHITECTURE.md).

| ID | Approved design implemented |
| --- | --- |
| D-01 | 64-bit packed input: signed `x[0..3]` in `in_data[31:0]`, signed `w[0..3]` in `in_data[63:32]`, lane `i` at byte `8*i`. |
| D-02 | Signed 18-bit full-precision output; no saturation, truncation, or `tlast`. |
| D-03 | Two compute stages: four registered signed 16-bit products; balanced adder tree with signed 17-bit pair sums and a registered signed 18-bit result. |
| D-04 | Global stall for both compute stages: `advance = !stage2_valid || fifo_in_ready`; `in_ready = rst_n && advance`; FIFO drains independently. |
| D-05 | One synchronous output FIFO, default depth 4, data width 18. |
| D-06 | Active-low synchronous reset clears pipeline valid bits and FIFO occupancy, masks handshakes, and discards in-flight transactions. |
| D-07 | Fixed four-lane INT8 compute architecture; reusable FIFO is parameterized in data width and depth. |
| D-08 | Deferred to Phase 5. No technology library, clock period, or timing report was invented. |

## 2. RTL modules and learning notes

The RTL is deliberately small; each file corresponds to one clear hardware
idea.

| Module / file | Purpose and learning point |
| --- | --- |
| `dot_product_top` in `rtl/dot_product_top.sv` | Integrates the two compute stages, valid bits, global stall, and output FIFO. It shows how valid bits and data advance together under a shared enable and how that global stall interacts with a decoupled FIFO. |
| `int8_multiply_lanes` in `rtl/int8_multiply_lanes.sv` | Four combinational signed multipliers. Each operand is explicitly sign-extended before multiplication, with a signed 16-bit product per lane. |
| `dot_product_add_tree` in `rtl/dot_product_add_tree.sv` | A balanced two-level adder tree: two signed 17-bit pair sums, explicitly sign-extended to a signed 18-bit final sum. It demonstrates bit growth without intermediate overflow. |
| `sync_fifo` in `rtl/sync_fifo.sv` | Reusable ready/valid synchronous FIFO with register-array storage, registered writes, a combinational read port, explicit pointer wrap, occupancy count, and full-FIFO simultaneous push/pop. |

Major top-level control signals:

- `advance` is high when stage 2 is empty or the FIFO can accept stage 2.
  Both compute-stage valid and data registers hold when it is low.
- `in_ready` is `rst_n && advance`. It does not depend on `in_valid`.
- `fifo_in_ready` means the FIFO has space or is full with a valid pop on the
  same edge. `fifo_in_valid` is the registered `stage2_valid`.
- `out_valid` and `out_ready` belong to the FIFO output handshake. FIFO
  draining is not gated by `advance`.
- `stage1_valid` qualifies the four product registers; `stage2_valid`
  qualifies the 18-bit sum register. Bubbles move through the same valid
  path.

There is no combinational loop: `out_valid` depends only on reset and FIFO
empty state; `in_valid` does not feed `in_ready`; `out_ready` can reach
`in_ready` only through the allowed full-FIFO pop/push path.

## 3. FIFO and reset details implemented

`sync_fifo` supports any positive `DATA_WIDTH` and `DEPTH`. It computes the
address width from `DEPTH` (minimum one bit), explicit last-address
comparisons for wrap, and a count width able to hold `0..DEPTH`. It permits a
push when full only if a valid pop occurs on the same edge, ignores empty pops
and full pushes without a pop, and has no input-to-output bypass. Read data is
the combinational view of the stored array at the read pointer; writes occur
on the rising edge. This read-port assumption is documented in [SPEC.md](SPEC.md).

Zero/negative FIFO depths or widths are rejected at elaboration by a named
illegal-parameter guard. Depths 1, 3, and 4 and an alternate width of 7 were
simulated.

On a rising edge with `rst_n=0`, stage-1 valid, stage-2 valid, FIFO pointers,
and FIFO occupancy clear. `in_ready` and `out_valid` are masked while reset is
asserted. Data registers and memory are not reset. All queued and in-flight
transactions are discarded; the tests verify that none reappear after reset.

## 4. Verification method

Phase 1 uses SystemVerilog directed testbenches with rising-edge scoreboards:

- `verification/directed/tb_sync_fifo.sv` models accepted pushes and pops in
  an expected queue and checks ready/valid rules, data, ordering, pointer
  wrap, stall stability, reset discard, and transaction conservation.
- `verification/directed/tb_dot_product_top.sv` models expected results with
  independent 32-bit integer arithmetic, checks output data/order and
  transaction conservation, and explicitly self-checks its boundary constants.
  Source changes happen on falling edges; transfers are sampled on rising
  edges before nonblocking state updates.
- `verification/directed/tb_arithmetic_datapath.sv` checks the combinational
  multiply lanes and adder tree directly over 75 words (300 products),
  including the extrema and mixed-sign cases.
- `verification/directed/tb_phase1_waveforms.sv` provides short self-checking
  normal and stalled captures for waveform evidence.

The driver holds an offered input's valid and payload stable when `in_ready`
is low. The monitors check that valid output data remains unchanged through
stalled rising edges. The top scoreboard records the rising-edge cycle of
each accepted input and its delivered output, so latency is measured in clock
edges rather than estimated from waveform cursor placement.

`scripts/run_phase1_tests.py` runs the matrix and writes per-check logs,
build products, and `summary.json` to ignored `reports/generated/phase1/`.

## 5. Results

### 5.1 Lint, synthesis/elaboration, and invalid parameters

| Check | Result |
| --- | --- |
| Repository hygiene / pytest infrastructure tests | PASS — 6 infrastructure tests; not RTL verification |
| Verilator `--lint-only -Wall`, top FIFO depth 1 | PASS |
| Verilator `--lint-only -Wall`, top FIFO depth 3 | PASS |
| Verilator `--lint-only -Wall`, top FIFO depth 4 | PASS |
| Yosys `hierarchy -check` / `proc` / `opt` / `synth` / `check -assert`, default depth | PASS — generic netlist only; no PPA claim |
| FIFO `DEPTH=0` elaboration wrapper | PASS as expected failure — named `fifo_illegal_parameter` guard |
| FIFO `DATA_WIDTH=0` elaboration wrapper | PASS as expected failure — named `fifo_illegal_parameter` guard |
| Arithmetic datapath module check | PASS — 75 words, 300 product values checked |

Verilator 5.055 devel and Yosys 0.72+113 were used from the pinned local
environment. No warnings were suppressed with `-Wno-fatal` in the lint
commands.

### 5.2 FIFO directed simulations

All counts are cumulative per-run scoreboard counts. The single discarded
transaction comes from the deliberate reset-with-queued-word scenario.

| Test | Depth | Width | Pushes | Pops | Discarded | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `fifo_depth_1_width_18` | 1 | 18 | 18 | 17 | 1 | PASS |
| `fifo_depth_3_width_18` | 3 | 18 | 28 | 27 | 1 | PASS |
| `fifo_depth_4_width_18` | 4 | 18 | 33 | 32 | 1 | PASS |
| `fifo_depth_3_width_7` | 3 | 7 | 28 | 27 | 1 | PASS |

The tests cover filling to occupancy `DEPTH`, rejecting a push while full
without a pop, simultaneous push/pop at full, draining, empty-pop rejection,
sustained wrap over a `3*DEPTH+7` transfer stream, output-stall data
stability, reset discard, and post-reset operation.

### 5.3 Top-level directed simulations

| Test | FIFO depth | Accepted | Delivered | Discarded by reset | Handshake latency | Continuous II | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `top_depth_1` | 1 | 58 | 53 | 5 | 3 cycles | 1 cycle | PASS |
| `top_depth_3` | 3 | 62 | 55 | 7 | 3 cycles | 1 cycle | PASS |
| `top_depth_4` | 4 | 64 | 56 | 8 | 3 cycles | 1 cycle | PASS |

For each depth, `accepted = delivered + discarded`; the scoreboard would fail
on an unexpected output, a missing output during drain, wrong data, or a
transaction-order mismatch.

The top-level tests cover:

- zero operands;
- mixed positive and negative signed operands;
- all four lanes at `-128 * -128`, giving the maximum signed sum `65536`;
- all four lanes at `-128 * 127`, giving the minimum sum `-65024`;
- additional per-lane max/min and mixed-sign vectors;
- 24 back-to-back accepted inputs with `out_ready=1`;
- input bubbles with no phantom transactions;
- output backpressure, filling the FIFO and both compute stages, holding the
  offered input stable, and draining;
- full-boundary input acceptance and output acceptance on the same edge;
- pointers wrapping past the FIFO depth for every tested depth;
- reset during idle, during compute-pipeline traffic, and during an active
  output stall with a full FIFO;
- post-reset operation with no stale data reappearing.

### 5.4 Exact latency and initiation interval

With an empty pipeline and FIFO, `out_ready=1`, and continuous input:

| Rising edge | Accepted input | Output action on that edge |
| --- | --- | --- |
| `t0` | `tx0` | None |
| `t1` | `tx1` | None |
| `t2` | `tx2` | None |
| `t3` | `tx3` | `tx0` accepted |

Measured with rising-edge transaction timestamps:

```text
handshake latency = output acceptance edge - input acceptance edge = 3 cycles
```

`out_valid` first becomes visible just after the edge at `t2`, two cycles
after the input acceptance at `t0`; the result is first accepted at `t3`.
Both statements are kept explicit so "valid present" and "transaction
accepted" are not conflated.

With 24 consecutive accepted inputs and `out_ready=1`, accepted input edges
were one clock apart and every delivered transaction had the same 3-cycle
latency. The measured steady-state initiation interval is **1 cycle**.
Backpressure test latencies are not expected to remain 3 cycles; the tests
check the data and transaction guarantees instead.

### 5.5 Waveform evidence

The runner generated and self-checked:

- [normal.vcd](../reports/phase1/waveforms/normal.vcd) — six inputs with
  `out_ready=1`; input handshakes at 35, 45, 55, 65, 75, and 85 ns, output
  handshakes at 65, 75, 85, 95, 105, and 115 ns. Measured interval: 30 ns =
  3 cycles; input II: 10 ns = 1 cycle. The first `out_valid` appears after
  the 55 ns edge.
- [stalled.vcd](../reports/phase1/waveforms/stalled.vcd) — six accepted
  inputs (35–85 ns) fill the FIFO and both stages while `out_ready=0`; at
  rising edges 95, 105, 115, and 125 ns the trace shows the seventh input
  held with `in_ready=0`, `out_valid=1`, and stable `out_data=0`; at 135 ns
  the held input is accepted together with the stalled output, followed by
  outputs at 145, 155, 165, 175, 185, and 195 ns.

The VCD timescale is 1 ps and the times above are converted to nanoseconds.
See [waveforms/README.md](../reports/phase1/waveforms/README.md) for signal
names and the reproduction command.

## 6. Persistent local toolchain

The original Phase 0 validated environment was removed from temporary
storage at the end of Phase 0. For Phase 1 it was restored persistently,
without changing versions, into ignored `.tools/`:

| Component | Pin / observed version |
| --- | --- |
| OSS CAD Suite | release snapshot `2026-12-23`, Windows x64; archive SHA-256 `e9d9c744ffb9948672d383481159f2b16558187f4d0931f2f66c969244b4f6fe` |
| w64devkit / GNU Make / GCC | 2.12.1 / 4.4.1 / 16.2.0; archive SHA-256 `4b83a2d99084cd47a63d7845cfcf6cb21423a2b941ef59f7b17d152d82e3333a` |
| Verilator | 5.055 devel, rev `v5.054-687-gcb98c223d` |
| Icarus Verilog | 14.0 devel, `s20260301-1708-geb2f75a2a-dirty` |
| Yosys | 0.72+113, git `9e486d9dc` |
| CPython / pytest / cocotb | 3.12.14 / 9.2.0 / 2.1.0 |

The exact download URLs, byte sizes, and hashes are in
[toolchain.json](../toolchain.json). `scripts/setup_eda.py` downloads or
reuses checksum-verified archives, verifies SHA-256 before extraction,
extracts only into `.tools/`, checks required entry points, and is
idempotent. `scripts/tool_environment.py` selects that local environment for
subprocesses without permanently changing the system PATH. Setup and usage
are in [DEVELOPMENT.md](DEVELOPMENT.md).

No OpenSTA installation or timing work was added; D-08 remains deferred.
No new Python dependency was needed for Phase 1: the runner uses the Python
standard library.

## 7. Scope limits and outstanding work

- **Not full verification:** these are directed bring-up tests. There is no
  code/functional coverage claim, randomized regression, independent Python
  reference model, independent holdout, or formal proof yet.
- **Not a randomized acceptance target:** the top tests accepted 58/62/64
  transactions per depth in the directed runs. The future acceptance target
  of at least 1,000 accepted randomized transactions across multiple seeds
  has not been attempted.
- **Not PPA or timing:** the Yosys result is a generic synthesis/elaboration
  check. OpenSTA was not installed and D-08 is deferred. No clock frequency,
  area, or slack is claimed.
- **Native Windows caveat:** the local toolchain is a pinned Windows snapshot
  with w64devkit for Verilator's host build. Linux/WSL remains the recommended
  future environment. WSL was unavailable on this host.
- **CI not rerun by this work:** the workflow was updated locally to run the
  Phase 1 RTL checks, but no push or hosted run is claimed here. The existing
  GitHub Actions status needs to be observed by the project owner.
- **Tool snapshots:** Verilator/Icarus/Yosys versions are development
  snapshots from the pinned suite; they are recorded so a future version
  change is visible, not silently assumed equivalent.

## 8. Review and next sequence

1. Review [SPEC.md](SPEC.md), [ARCHITECTURE.md](ARCHITECTURE.md), this report,
   and the two VCDs.
2. Exercise the tests with `python scripts/run_phase1_tests.py` (or
   `make phase1-check` where GNU Make is available). A quick repository gate is
   `python scripts/check_repository.py` plus `python -m pytest`.
3. Confirm the Phase 1 boundary: implement no further hardware changes without
   review; do not treat directed bring-up as closure.
4. Before Phase 2, agree the independent Python reference model interface,
   randomized test plan (seeds and accepted-transaction accounting), holdout
   custody, and the budget for at least 1,000 accepted randomized
   transactions across multiple seeds.

At the time of this Phase 1 handoff, Phase 2 had not started. Phase 2 status
is now recorded in [PHASE2_REPORT.md](PHASE2_REPORT.md); D-08 and Phase 3–5
remain future work.
