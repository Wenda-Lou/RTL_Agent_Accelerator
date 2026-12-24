# SiliconPilot-V hardware specification — Phase 1

**Status:** D-01 through D-07 are approved by the project owner for Phase 1
implementation. D-08 remains deferred. Implementation and directed bring-up
evidence are recorded in [PHASE1_REPORT.md](PHASE1_REPORT.md); the Phase 2
functional verification gate is recorded in [PHASE2_REPORT.md](PHASE2_REPORT.md).

**Approval date:** 2026-12-23

## 1. Status vocabulary

| Term | Meaning |
| --- | --- |
| **Proposed** | An option offered for review; it is not binding. |
| **Approved** | Explicitly accepted by the project owner and recorded here or in [ARCHITECTURE.md](ARCHITECTURE.md). |
| **Implemented** | RTL or test code exists; this alone does not claim correctness. |
| **Verified** | Named evidence shows a stated property within its scope and assumptions. |
| **Future** | Planned work or an acceptance criterion, not a current result. |

## 2. Approved MVP scope

| ID | Requirement | Status | Phase 1 evidence |
| --- | --- | --- | --- |
| H-01 | Four pairs of signed INT8 operands and four signed multipliers. | **Approved** | Four combinational lane products in `rtl/int8_multiply_lanes.sv`; directed arithmetic cases. |
| H-02 | Full-precision signed 18-bit dot-product result without overflow. | **Approved** | Registered 18-bit result; signed extrema and all-`-128` cases. |
| H-03 | Two-stage pipelined datapath. | **Approved** | Stage 1 products and stage 2 sum; directed streaming tests. |
| H-04 | Ready/valid streaming interfaces. | **Approved** | Top-level handshake tests with bubbles and backpressure. |
| H-05 | One synchronous output FIFO with correct backpressure. | **Approved** | FIFO and top-level fill, drain, full-simultaneous, and wraparound tests. |
| H-06 | Active-low synchronous reset with defined flush behavior. | **Approved** | Idle, active-traffic, and output-stall reset tests. |
| H-07 | Synthesizable SystemVerilog. | **Approved** | Verilator lint and generic Yosys synthesis/elaboration checks. |
| H-08 | Initiation interval of one cycle without backpressure. | **Approved** | Continuous-stream rising-edge timestamp measurement. |

The Phase 1 verification is directed bring-up, not full verification closure.
Phase 2, formal verification, mutation benchmarks, the reference model, and AI
repair remain future work.

### 2.1 Out of scope for the MVP

- asynchronous FIFOs or multi-clock clock-domain crossing;
- full AXI integration or AXI compliance claims;
- systolic arrays, arbitrary lane counts, or a general neural-network
  accelerator;
- INT16 saturation, truncation, rounding, or `tlast` sidebands;
- complex multi-agent orchestration; and
- technology-specific timing signoff or post-layout analysis.

## 3. Top-level interface contract

The top-level module is `dot_product_top` in `rtl/dot_product_top.sv`.

| Port | Direction | Type | Meaning |
| --- | --- | --- | --- |
| `clk` | input | `logic` | Rising-edge clock; the only clock domain. |
| `rst_n` | input | `logic` | Active-low synchronous reset. |
| `in_valid` | input | `logic` | Input transaction is being offered. |
| `in_ready` | output | `logic` | Top-level can accept an input on this edge. |
| `in_data` | input | `logic [63:0]` | Four packed activation/weight pairs. |
| `out_valid` | output | `logic` | A result is available at the output. |
| `out_ready` | input | `logic` | Downstream can accept a result on this edge. |
| `out_data` | output | `logic signed [17:0]` | Full-precision signed dot-product result. |

No `tlast`, sideband, or configuration port exists in the Phase 1 top level.
The reusable FIFO has parameterized data width and depth; the top level fixes
the arithmetic payload at 18 bits and exposes only `FIFO_DEPTH` as its
parameter.

### 3.1 Input packing

For lane index `i = 0, 1, 2, 3`:

```text
x[i] = signed(in_data[8*i +: 8])
w[i] = signed(in_data[32 + 8*i +: 8])
```

Thus `in_data[7:0]` is `x[0]`, `in_data[15:8]` is `x[1]`, `in_data[23:16]` is
`x[2]`, `in_data[31:24]` is `x[3]`, and the upper 32 bits hold `w[0]` through
`w[3]` in the same little-endian lane order. All bytes are two's-complement
signed INT8 values in `[-128, 127]`.

### 3.2 Output arithmetic

```text
p[i] = x[i] * w[i]                         exact signed lane product
y    = p[0] + p[1] + p[2] + p[3]            exact signed dot product
```

The result is signed two's-complement 18-bit data. There is no saturation,
truncation, or rounding. The range consequences are:

| Quantity | Range | Width used |
| --- | --- | --- |
| `x[i]`, `w[i]` | `[-128, 127]` | signed 8 bits |
| `p[i]` | `[-16256, 16384]` | signed 16 bits |
| `p[0] + p[1]`, `p[2] + p[3]` | `[-32512, 32768]` | signed 17 bits |
| `y` | `[-65024, 65536]` | signed 18 bits |

Signed 18-bit represents `[-131072, 131071]`, so every possible result fits.
All operands are explicitly sign-extended at width boundaries; the RTL does
not rely on implicit expression-width propagation.

## 4. Streaming, pipeline, and stall contract

A transaction transfers on a rising clock edge when `valid`, `ready`, and
`rst_n` are all asserted at that edge. No transfer occurs while `rst_n` is
low.

The two compute stages are:

1. **Stage 1:** four combinational signed INT8 multipliers feed four
   registered signed 16-bit products and their valid bit.
2. **Stage 2:** a balanced adder tree over the registered products uses
   sign-extended signed 17-bit pair sums and registers the final signed 18-bit
   sum with its valid bit.

The top-level control equations are:

```text
advance      = !stage2_valid || fifo_in_ready
in_ready     = rst_n && advance
fifo_in_valid = stage2_valid
```

`fifo_in_ready` is high when the FIFO can accept the current stage-2 result on
this edge. It includes the allowed full-FIFO simultaneous pop/push case.

- When `advance` is high and reset is inactive, `stage1_valid` takes the
  accepted input-valid bit (`in_valid && in_ready`), `stage2_valid` takes the
  old `stage1_valid`, and the registered data at each stage loads from its
  preceding combinational stage. This happens on every advancing edge,
  including bubble cycles; data accompanying a zero valid bit is not a
  transaction. Bubbles advance the same way as valid entries.
- When `advance` is low, both compute-stage valid registers and both associated
  data sets hold their values.
- Writing stage 2 into the FIFO and popping the FIFO are independent of the
  pipeline's bubble-collapse decision, except that `fifo_in_ready` prevents a
  push when the FIFO is full and not popping.
- Because `advance` is true when stage 2 is empty, the compute pipeline can
  accept a transaction into an available slot even while a full FIFO is
  waiting for a pop. It then stalls when a valid result is in stage 2 and the
  FIFO still cannot accept it.

There is no combinational handshake loop:

```text
out_ready -> FIFO pop -> FIFO in_ready (only when full)
          -> stage2 pop decision -> advance -> in_ready
out_valid <- FIFO empty state and rst_n
```

`in_ready` does not depend on `in_valid`; `out_valid` does not depend on
`out_ready` or `in_valid`.

Output `out_valid` is the FIFO's reset-masked nonempty indication. Once valid
output data is presented while `out_ready` is low, both `out_valid` and
`out_data` remain stable across rising edges until accepted or reset.

## 5. Synchronous FIFO contract

The reusable `sync_fifo` module in `rtl/sync_fifo.sv` has parameters:

```text
DATA_WIDTH = 18
DEPTH      = 4
```

`DATA_WIDTH` and `DEPTH` may be any positive integers. The top level uses
`DATA_WIDTH = 18` and passes its `FIFO_DEPTH` parameter (default 4) to the
FIFO. Unsupported values below 1 are rejected at elaboration.

FIFO behavior:

- One push and one pop may occur on the same rising edge; a push is allowed
  when full if a valid pop occurs on that edge (`in_ready` reflects this).
- No combinational bypass exists from input to output. `out_data` comes from
  the stored register-array contents at the read pointer; a just-pushed word
  can be observed only after the clock edge that writes it and increments
  occupancy.
- The storage array has a combinational read port with registered write. This
  is a register-file/distributed-memory assumption, not a synchronous-read
  block-RAM contract.
- The FIFO supports depth 1 and positive non-power-of-two depths. Pointer
  increment is explicit: each pointer wraps to zero after the `DEPTH - 1`
  entry; it does not rely on binary overflow of a power-of-two address.
- Address width is at least one bit (`max(1, ceil(log2(DEPTH)))`). Occupancy
  uses a width that can represent `0` through `DEPTH` inclusive.
- Read and write pointers and occupancy reset synchronously. Memory contents
  are not reset.
- The FIFO masks its own `in_ready` and `out_valid` with `rst_n`; the top level
  also masks externally visible handshake outputs. Empty-pop and full-push
  without a pop cannot change state or data.

## 6. Reset contract

`rst_n` is an active-low synchronous reset for internal state:

- On a rising edge with `rst_n = 0`, `stage1_valid`, `stage2_valid`, the FIFO
  read pointer, write pointer, and occupancy clear to zero.
- `in_ready` and `out_valid` are masked low combinationally while `rst_n` is
  low. Because reset is synchronous, state is flushed only by a rising edge
  with `rst_n = 0`; if reset is too short to span an edge, the masked
  handshakes prevent a transfer but no state flush has occurred.
- All pre-reset in-flight transactions are discarded. Outputs from them must
  never be accepted after reset is released.
- Valid bits and FIFO occupancy are the state that must clear. Data registers
  and FIFO memory contents need not be zero and may be stale while their valid
  indication is low.
- A new transaction accepted after reset release behaves normally; no stale
  transaction may reappear.

## 7. Exact cycle-level latency and throughput

Cycle labels below are rising-edge indices. The pipeline and FIFO start empty,
`rst_n` is high, and `out_ready` is held high.

| Rising edge | Input action | State after the edge | Output action on the edge |
| --- | --- | --- | --- |
| `t0` | Accept `tx0` | Stage 1 holds `tx0` products; stage 2 empty | None |
| `t1` | Accept `tx1` | Stage 1 holds `tx1`; stage 2 holds `tx0` sum | None |
| `t2` | Accept `tx2` | Stage 1 holds `tx2`; stage 2 holds `tx1`; FIFO holds `tx0` | None (`out_valid` was low before the edge) |
| `t3` | Accept `tx3` | Stage 2 holds `tx2`; FIFO holds `tx1` after its pop/push edge | Accept `tx0` (`out_valid` is high before the edge) |

Measured as rising-edge transaction timestamps:

```text
handshake latency = output-acceptance edge - input-acceptance edge = 3 cycles
```

`out_valid` first rises just after edge `t2`, which is **two cycles** after
the `t0` input acceptance; the consumer sees a valid output at edge `t3`.
Both figures are stated to avoid mixing “first valid present” with
“transaction accepted”.

With continuous input and `out_ready = 1`, accepted input edges are `t0`,
`t1`, `t2`, ... and accepted output edges are `t3`, `t4`, `t5`, ...: the
steady-state initiation interval is **one cycle**. Backpressure can freeze
the compute stages and increase latency, but it must not drop, duplicate, or
reorder transactions.

## 8. Verification and implementation status

Phase 1 implementation and directed bring-up evidence are recorded in
[PHASE1_REPORT.md](PHASE1_REPORT.md). Phase 2 adds the independent pure-Python
golden model under `reference/siliconpilot_ref`, the reusable cocotb
verification framework under `verification/cocotb`, an independent scoreboard
and protocol checker, white-box cycle invariants, explicit functional
coverage, and seeded constrained-random regressions. The independent review
returned CONDITIONAL PASS; [PHASE2_REVIEW.md](PHASE2_REVIEW.md) records its
findings DV-01–DV-04 and the locally revalidated corrections. The corrected
local evidence in [PHASE2_REPORT.md](PHASE2_REPORT.md): 49 golden-model tests,
10 scoreboard self-tests, 8 coverage-semantics tests, 34 runner-validation
tests, 26 Phase 1 checks, 15 white-box directed cocotb runs, 15,000 accepted
reset-free randomized transactions (3 FIFO depths x 5 seeds x 1,000), extra
randomized reset runs, six black-box-only portability runs, 73/73 corrected
required functional coverage bins, and the 3-cycle handshake latency /
2-cycle first-valid presentation / 1-cycle II performance contract at depths
1, 3, and 4.

These simulation results are **not** formal proof, RTL code coverage,
independent holdout evaluation, mutation benchmarks, or synthesis/timing
signoff. Those remain later work or outside the approved Phase 2 scope.

## 9. Approved decisions

The project owner approved D-01 through D-07 in the Phase 1 brief dated
2026-12-23. D-08 remains deferred until Phase 5.

| ID | Approved decision |
| --- | --- |
| D-01 | 64-bit packed streaming input: four `x` bytes in bits `[31:0]` and four `w` bytes in bits `[63:32]`, lane `i` at byte offset `8*i`. |
| D-02 | Signed 18-bit full-precision output; no saturation, truncation, or `tlast`. |
| D-03 | Two-stage compute pipeline: four registered signed 16-bit products, then a balanced signed adder tree with 17-bit pair sums and a registered signed 18-bit result. |
| D-04 | Shared global stall for the two compute stages, with independent output FIFO consumption and `advance = !stage2_valid || fifo_in_ready`. |
| D-05 | One synchronous output FIFO, default depth 4, data width 18. |
| D-06 | Active-low synchronous reset; clear valid/occupancy state and discard all in-flight transactions. |
| D-07 | Fixed four-lane INT8 compute architecture; FIFO data width and depth are parameters. |
| D-08 | Technology-specific synthesis target and timing constraints remain deferred. |

The design alternatives and rationale are retained in
[ARCHITECTURE.md](ARCHITECTURE.md). The earlier proposed requirements are no
longer pending; the table at the top of this document records their approved
state.
