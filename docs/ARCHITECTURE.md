# SiliconPilot-V architecture — Phase 1 approved design

**Status:** D-01 through D-07 are approved and implemented for Phase 1. D-08
(synthesis target and timing constraints) remains deferred.

**Approval date:** 2026-12-23

[SPEC.md](SPEC.md) is the normative behavior contract. This document explains
the chosen microarchitecture, why it was chosen, and how the modules and
control signals fit together.

## 1. Design at a glance

```text
                    +------------------------+
 in_data[63:0] ---->|  int8_multiply_lanes   |---- p0..p3 (signed 16)
 in_valid --------->|  four signed INT8      |        |
                    +------------------------+        | register into stage 1
                                                      v
 +------------------+      stage1_valid ----> +----------------------+
 | in_ready logic   |                         |  four product regs   |
 | advance control  |<---- fifo_in_ready ---- |  stage1_valid        |
 +--------+---------+                         +----------+-----------+
          |                                              |
          |                                              v
          |                                   +----------------------+
          |                                   | dot_product_add_tree |
          |                                   | balanced 17-bit sums |
          |                                   | -> signed 18-bit sum |
          |                                   +----------+-----------+
          |                                              |
          |                                              v
          |                                   +----------------------+
          |                                   | stage 2 sum + valid  |
          |                                   +----------+-----------+
          |                                              |
          |                                     stage2_valid, sum
          |                                              v
          |                                   +----------------------+
          +---- advance = !stage2_valid ----->|   sync_fifo          |
                || fifo_in_ready               | 18-bit x FIFO_DEPTH  |
                                              | default depth 4      |
                                              +----+------------+----+
                                                   |            |
                                         out_valid |            | out_ready
                                                   v            v
                                              out_data[17:0]  (pop when
                                                               valid & ready)
```

The two compute stages are controlled as one group. The output FIFO can drain
independently, and its `in_ready` tells the pipeline whether a result can move
forward on the next edge. There is no input FIFO and no combinational path
from the input data to the output data.

## 2. Approved decisions and why

| Decision | Chosen design | Why this choice |
| --- | --- | --- |
| D-01 | One 64-bit input beat containing four `x` bytes and four `w` bytes | A transaction is self-contained; no configuration protocol or weight-bank state is needed for the MVP. |
| D-02 | Signed 18-bit output; no saturation or `tlast` | Preserves every possible result exactly and keeps the arithmetic contract easy to check. |
| D-03 | Registered 16-bit products, then balanced adder tree with registered 18-bit sum | Separates multiplication from addition, keeps the tree balanced, and gives a concrete two-stage pipeline for learning. |
| D-04 | Shared stall for both compute stages plus an independent output FIFO | Fewer per-stage ready paths and easier reasoning than elastic skid buffers; `advance = !stage2_valid || fifo_in_ready` is explicit. |
| D-05 | One synchronous output FIFO, default depth 4, width 18 | Absorbs short downstream stalls while limiting state and verification scope. |
| D-06 | Active-low synchronous reset that discards in-flight work | Matches the single-clock design; valid bits and FIFO occupancy define what must clear. |
| D-07 | Fixed four-lane INT8 datapath; FIFO width and depth are parameters | Keeps the MVP arithmetic fixed while making the reusable FIFO useful at depth 1, non-power-of-two depths, and other widths. |
| D-08 | No technology target or timing constraints yet | PPA numbers without a library and clock assumption would be misleading; timing belongs to Phase 5. |

The candidate alternatives from the Phase 0 design study (weight-register
bank, constant weights, INT16 saturation, larger FIFOs, skid buffers, variable
lane count, asynchronous reset, etc.) are retained in Git history. They are
not current design choices.

## 3. Module hierarchy and responsibilities

The hierarchy is intentionally small:

| Module | File | Role |
| --- | --- | --- |
| `dot_product_top` | `rtl/dot_product_top.sv` | Owns the two pipeline stages, their valid bits, global stall control, and the output FIFO instance. |
| `int8_multiply_lanes` | `rtl/int8_multiply_lanes.sv` | Combinational four-lane signed INT8 multiply. Packs out four explicit signed 16-bit products. |
| `dot_product_add_tree` | `rtl/dot_product_add_tree.sv` | Combinational balanced adder tree: 17-bit signed pair sums, then signed 18-bit result. |
| `sync_fifo` | `rtl/sync_fifo.sv` | Reusable ready/valid synchronous FIFO with parameterized width and depth, explicit pointer wrap, occupancy count, and simultaneous push/pop support. |

There is no separate pipeline-controller module: the stall equation is small
enough to live with the stage registers in `dot_product_top`, where it is
easiest to compare against the specification. The modules do not hide state
or clocking behind unnecessary abstractions.

## 4. Arithmetic datapath

### 4.1 Lane packing and signed multiplication

For each lane `i`, the activation is `in_data[8*i +: 8]` and the weight is
`in_data[32 + 8*i +: 8]`. Both bytes are treated as signed two's-complement
INT8 values. Each lane sign-extends its two 8-bit operands to signed 16-bit
values and forms their product. The product of two INT8 values fits a signed
16-bit result (`[-16256, 16384]`). The four registered product values are
`p0`, `p1`, `p2`, `p3`.

The arithmetic is written with explicit signed declarations and sign
extension bits. No expression relies on an implicit operand-width choice.

### 4.2 Balanced adder tree

The four registered products are sign-extended to signed 17-bit values:

```text
sum01 = sign_extend_17(p0) + sign_extend_17(p1)
sum23 = sign_extend_17(p2) + sign_extend_17(p3)
```

The two pair sums fit signed 17 bits (`[-32512, 32768]`). They are then
sign-extended to signed 18-bit values and added:

```text
result = sign_extend_18(sum01) + sign_extend_18(sum23)
```

The exact result lies in `[-65024, 65536]`, which fits signed 18 bits.
`result` is registered as stage 2. The tree pairing is fixed as lanes
`(0,1)` and `(2,3)`; integer addition is associative when no intermediate
overflow occurs, and the widths above avoid overflow.

## 5. Pipeline control in detail

The two state-holding pipeline groups are:

```text
stage 1: product0..product3, stage1_valid
stage 2: result_sum,        stage2_valid
```

The control signals are:

```text
advance       = !stage2_valid || fifo_in_ready
in_ready      = rst_n && advance
fifo_in_valid = stage2_valid
```

`fifo_in_ready` is the FIFO input-ready signal. It is high when the FIFO has a
free slot or when it is full but a valid output pop occurs on the same edge.
The top-level input ready is masked by reset and is not a function of
`in_valid`. The output valid is the FIFO's reset-masked "not empty" state.

The next-state rules, when reset is inactive, are:

| `stage2_valid` | `fifo_in_ready` | `advance` | Result on the rising edge |
| --- | --- | --- | --- |
| 0 | don't care | 1 | Stages advance; no FIFO push. A stage-1 result may move into stage 2. |
| 1 | 1 | 1 | Stage 2 is pushed to the FIFO; stage 1 advances; stage 2 captures the previous stage 1. |
| 1 | 0 | 0 | Both compute-stage valid and data registers hold; `in_ready` is low (when not in reset); the FIFO may still drain independently. |

When `advance` is high, `stage1_valid` becomes `in_valid && in_ready`;
`stage2_valid` becomes the old `stage1_valid`. Data registers update only
on an advancing edge (not only when the corresponding valid bit is high):
the product registers sample the combinational lane products and the sum
register samples the combinational tree result. On a bubble the valid bit is
zero, so the accompanying data is not a transaction and must not be observed.
When `advance` is low, all stage valid and data registers hold.

This is a **global stall with bubble collapse at stage 2 only**: if stage 2 is
empty, the pipeline is allowed to advance even if the FIFO is full. A valid
result then waits at stage 2 until the FIFO can accept it. The output FIFO's
read side is not gated by `advance`; the downstream sink can consume queued
results at any time `out_valid && out_ready` is true.

### 5.1 Why there is no combinational loop

- `out_valid` depends only on reset and the FIFO's empty state, not on
  `out_ready` or `in_valid`.
- `out_ready` can affect `fifo_in_ready` only when the FIFO is full and a
  valid pop makes room on the same edge.
- `fifo_in_ready` affects `advance` and therefore `in_ready`, but `in_valid`
  does not feed back into `in_ready`.
- No output is driven combinationally from an input data path.

The full-FIFO path from `out_ready` to `in_ready` is a deliberate,
single-clock ready path. It must be considered when timing constraints are
chosen in Phase 5.

## 6. Synchronous FIFO microarchitecture

`sync_fifo` uses a `DATA_WIDTH`-wide storage array of `DEPTH` entries, a read
pointer, a write pointer, and an occupancy count.

- Data is written into `memory[write_ptr]` only on a push.
- `out_data` is the combinational read of `memory[read_ptr]`. This is a
  register-array read-port assumption; no input-to-output bypass exists when
  empty.
- Push is qualified by `in_valid && in_ready`; pop is qualified by
  `out_valid && out_ready`.
- When full, `in_ready` is high if a valid pop occurs on the same edge, so a
  full FIFO can accept a new word while retiring its head.
- Each pointer advances only on its own operation and wraps explicitly after
  the last address. Depth 1 is a valid degenerate case: both pointers remain
  at zero and occupancy is a one-bit count.
- Occupancy increments on push-only, decrements on pop-only, and stays
  unchanged on simultaneous push/pop. Address widths and counter widths are
  computed from `DEPTH`, so non-power-of-two depths do not require unused
  pointer states to wrap naturally.
- Reset clears the pointers and count. Memory is not reset; data at invalid
  entries is not specified.
- Parameters below 1 are rejected at elaboration by an explicit illegal-
  parameter guard.

For depth 1 or for a full FIFO with simultaneous push and pop, the array is
written and the head is read on the same edge. The consumer samples the old
head before the edge; the newly written value becomes the last queued word
after the pointers advance. This follows from nonblocking sequential updates
and is exercised by the directed FIFO tests.

## 7. Reset behavior

All sequential state uses the rising edge of `clk`.

- If `rst_n` is low at a rising edge, stage-1 valid, stage-2 valid, FIFO read
  pointer, FIFO write pointer, and FIFO occupancy clear to zero.
- While `rst_n` is low, the top-level `in_ready` and `out_valid` are masked
  low. The FIFO's own handshake outputs are masked as well.
- Reset discards every accepted but undelivered transaction, whether it is in
  stage 1, stage 2, or the FIFO.
- Product and sum registers and FIFO memory do not need to be reset. A stale
  value with a cleared valid bit or empty FIFO is not a transaction.
- A reset must span a rising edge to clear sequential state. If it is
  asserted and released entirely between edges, external handshakes are
  masked while asserted but no flush edge occurs. The top-level driver should
  hold reset across at least one rising edge.

## 8. Timing behavior: latency and initiation interval

The exact handshake latency under an empty pipeline/FIFO with `out_ready`
held high is **3 rising-edge cycles** from input acceptance to output
acceptance. `out_valid` first becomes visible just after the second cycle
following input acceptance; the earliest output acceptance edge is the third.

```text
edge       t0          t1          t2          t3
in handshake  tx0         tx1         tx2         tx3
stage1 after  tx0         tx1         tx2         tx3
stage2 after  -           tx0         tx1         tx2
FIFO after    -           -           tx0         tx1   (tx0 accepted at t3)
out_valid     0           0           1           1
```

At `t3`, the FIFO both retires `tx0` and accepts `tx1` while the compute
stages advance. Under continuous input and `out_ready = 1`, accepted inputs
are one cycle apart and accepted outputs are one cycle apart after the warm-up
latency: the **initiation interval is 1 cycle**. With backpressure, the FIFO
can fill to its depth and the two compute stages hold their contents; latency
increases while order and data integrity must remain unchanged.

These are behavioral results for directed tests in Phase 1, not timing
closure. Clock period, hold/setup margins, and maximum frequency are not
claimed without D-08.

## 9. Verification hooks and future work

Phase 1 includes directed SystemVerilog testbenches and a stable test driver
under `verification/directed/`. They check the arithmetic boundaries,
streaming and stall control, FIFO corner cases across depths 1, 3, and 4,
reset cases, and rising-edge latency/II measurements. The implementation also
passes lint and generic Yosys synthesis/elaboration checks. The evidence is
summarized in [PHASE1_REPORT.md](PHASE1_REPORT.md).

Phase 2 adds an independent Python golden model and a cocotb framework that
drives and samples the same frozen RTL only through its documented pins for
the black-box checks, with optional white-box invariants kept separate. Its
local 15,000-transaction random regression, directed scenarios, and coverage
results are recorded in [PHASE2_REPORT.md](PHASE2_REPORT.md). That work does
not change the architecture or timing behavior in this document. The
independent review's DV-01–DV-04 verification-infrastructure corrections and
local closure evidence are in [PHASE2_REVIEW.md](PHASE2_REVIEW.md).

Still future:

- Phase 3: at least six meaningful formal properties and six meaningful
  mutations.
- Phase 4: AI-assisted diagnosis and repair experiments; independent holdout
  evaluation is reserved for this later repair benchmark.
- Phase 5: selected synthesis library, constraints, Yosys synthesis analysis,
  OpenSTA timing analysis, final experiments, and release.

The global-stall design and combinational FIFO read port are deliberate
simplifications. Elastic skid buffers, a synchronous-read FIFO, pipelining the
tree further, or varying lane count would be architectural changes requiring
new review, not silent Phase 1 additions.
