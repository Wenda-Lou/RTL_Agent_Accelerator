# Phase 1 learning note: pipeline latency, initiation interval, and flow control

This note accompanies the implemented Phase 1 design. It explains the
concepts in [SPEC.md](../SPEC.md) and [ARCHITECTURE.md](../ARCHITECTURE.md)
and records what the directed evidence shows. It is not a claim of complete
verification.

## Concept 1: exact signed arithmetic and bit growth

Each lane multiplies two signed 8-bit values. The exact product range is
`[-16256, 16384]`, so it needs a signed 16-bit register. A balanced adder tree
first forms two signed 17-bit pair sums, then adds those (sign-extended to 18
bits) into a signed 18-bit result.

Why 18 rather than 17 bits? The largest sum is four times `(-128)*(-128)`,
which is `65536`. Signed 17-bit's largest positive value is `65535`, just one
short. Explicit sign extension at every widening boundary makes each step's
interpretation unambiguous.

**RTL location:** [int8_multiply_lanes.sv](../../rtl/int8_multiply_lanes.sv)
and [dot_product_add_tree.sv](../../rtl/dot_product_add_tree.sv).

## Concept 2: latency versus initiation interval

Latency is the delay for one transaction from input acceptance to output
acceptance. Initiation interval (II) is the spacing between successive
accepted transactions.

Using rising-edge timestamps with empty storage and `out_ready=1`:

| Edge | Input accepted | Output accepted |
| --- | --- | --- |
| `t0` | `tx0` | — |
| `t1` | `tx1` | — |
| `t2` | `tx2` | — |
| `t3` | `tx3` | `tx0` |

There are two compute registers and one FIFO write/read transition between
the input handshake and the output handshake. The measured latency is
**3 cycles** from input acceptance at `t0` to output acceptance at `t3`.
`out_valid` becomes high just after `t2`, two cycles after input acceptance.
Those are two measurements of different events; calling both “latency”
without qualification would be confusing.

Once the pipe is full, `t1`, `t2`, `t3`, ... accept a new input and `t3`,
`t4`, `t5`, ... accept an output: both II values are **1 cycle**. The pipeline
is full before the first output is delivered, which is why latency can be
larger than II without reducing steady-state throughput.

**Evidence:** `tb_dot_product_top.sv` records accepted edges and
delivered-latency values for 24 continuous inputs at each tested FIFO depth;
all were 3 cycles, and input acceptance edges were one cycle apart.
[normal.vcd](../../reports/phase1/waveforms/normal.vcd) shows the same
relationship at 10 ns per cycle.

## Concept 3: ready/valid transfer and stability

A transfer occurs only on a rising clock edge with `valid && ready` (and reset
inactive). If `out_valid=1` and `out_ready=0`, the sender must hold both valid
and payload stable until a later edge accepts the transfer or reset flushes
it. The receiver may change `ready` at any time; `valid` cannot be used as a
signal to wait for `ready` after it has been asserted.

In the top-level RTL, `in_ready` is a function of state and downstream
capacity, not `in_valid`. `out_valid` is the FIFO nonempty state masked by
reset, not a function of `out_ready`. That separation prevents a handshake
from creating a combinational loop.

**Evidence:** the top monitor checks that a valid output and its data are
unchanged across every stalled edge. `tb_phase1_waveforms.sv` holds a seventh
input offer unchanged for four stalled edges while `in_ready=0`.

## Concept 4: global stall and the output FIFO

The approved control equation is:

```text
advance = !stage2_valid || fifo_in_ready
in_ready = rst_n && advance
```

When stage 2 holds valid data and the FIFO cannot accept it, `advance=0`:
product registers, sum register, and both valid bits hold. The FIFO still
serves its own output handshake independently. When the FIFO drains and
`out_ready` is high, `fifo_in_ready` can rise again.

There is one subtle case: if stage 2 is empty, `advance` is true even when
the FIFO is full and not popping. The pipeline may accept a transaction into
an empty stage. It then freezes if the output is still blocked. This is the
approved “bubble collapse” in the stage-2 term, not a missing stall condition.

When a full FIFO is popped and a new result is pushed on the same edge, both
the head output and the newly written tail are handled by the same clock
edge. The FIFO scoreboard models pop before append when scoring accepted
transfers, matching the externally visible order.

Why choose a global enable first? It has one control equation and makes
“freeze everything together” easy to reason about. An elastic ready/valid
pipeline or skid buffers could keep more stages working under partial
backpressure, at the cost of per-stage control and more corner cases. That
would be a future design change requiring review.

## Concept 5: synchronous FIFO corner cases

The reusable FIFO has a storage array, read/write pointers, and an occupancy
count. Push/pop are qualified by ready/valid handshakes.

- **Full:** when `count == DEPTH`, a push is allowed only if a valid pop
  occurs on the same edge. With no pop, `in_ready=0`.
- **Empty:** `out_valid=0`; a pop is ignored. `out_data` is not a transaction
  unless `out_valid=1`.
- **No bypass:** `out_data` is read from stored array contents, never
  combinationally wired from `in_data`. A push affects output visibility only
  after a rising edge writes the entry and occupancy is nonzero.
- **Pointer wrap:** pointers compare against `DEPTH-1` and wrap to zero
  explicitly. This works for depth 1 and non-power-of-two depth 3; it does not
  assume a power-of-two binary overflow.
- **Read-port assumption:** the array has registered writes and a
  combinational read port. Mapping it to a synchronous-read block RAM would
  change timing and handshake behavior and is not this design.
- **Reset:** pointers and occupancy clear; memory contents are not required
  to be cleared because empty state disqualifies them as transactions.

## Concept 6: synchronous reset that flushes work

`rst_n=0` at a rising edge clears stage valid bits, FIFO pointers, and
occupancy. While `rst_n=0`, both handshake outputs are masked low, so no
transaction is accepted or delivered. Accepted-but-unfinished transactions
are intentionally discarded.

Because reset is synchronous, state is cleared only by an edge with reset
low. If reset is asserted and released entirely between edges, the handshakes
are masked during that time but no state-flush edge occurred. The testbench
holds reset across multiple rising edges for the reset scenarios.

## What the Phase 1 evidence supports — and what it does not

**Supported by named directed tests:** arithmetic boundary values, all
listed protocol scenarios at FIFO depths 1/3/4, width parameterization on the
FIFO, reset discard, pointer wrap, output stability under stalls, transaction
conservation, 3-cycle latency, and II=1 for the tested scenarios.

**Not yet established:** exhaustive/randomized equivalence to an independent
reference model, coverage percentages, formal proof for all reachable states,
mutation detection, holdout performance, PPA, or timing closure. Those remain
Phase 2 and later work in [ROADMAP.md](../ROADMAP.md).

## Reflection and open questions

- The gap between “pipeline stage 2 valid” and “FIFO push” initially looks
  like an extra cycle; the timestamp table makes the latency and first
  `out_valid` cycle distinct.
- The hardest verification corners are not the four multiplications. They
  are the shared stall enable, full-FIFO pop-plus-push, pointer wrap, and
  reset masking. The Phase 1 tests target those explicitly.
- When a target clock and library are chosen, the longest combinational path
  (multiply-to-register or ready-to-in_ready) remains to be measured. There is
  no timing conclusion yet.
