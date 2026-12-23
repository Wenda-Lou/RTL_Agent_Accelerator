# SiliconPilot-V architecture — Phase 0 design study

**Status:** Proposed alternatives for human review. No architecture below is
approved or implemented.

**Last updated:** 2026-12-23

## 1. Scope and current state

The Phase 0 brief proposes a four-lane signed INT8 streaming dot-product
accelerator with a pipelined datapath, ready/valid interfaces, a synchronous
FIFO, backpressure, and reset correctness in one clock domain.

This document turns that brief into concrete questions. It records candidate
answers and their tradeoffs so the project owner can approve or change them
before RTL work begins. There are no accelerator RTL modules, no final port
list, and no performance claims at this point.

## 2. Concepts behind the proposed hardware

**Dot product.** Four signed 8-bit pairs are multiplied and summed:
`y = x0*w0 + x1*w1 + x2*w2 + x3*w3`. [SPEC.md](SPEC.md) works through the
range: each product needs signed 16 bits and the exact sum needs signed 18
bits for all input combinations. Keeping full precision avoids saturation
logic and makes the arithmetic oracle easier to reason about bit by bit.

**Pipeline.** A pipeline inserts registers between combinational operations.
That can shorten the critical path and allow a new input every cycle, at the
cost of latency, extra registers, and more state to control during stalls.
*Latency* is the number of cycles from accepting an input to presenting its
result. *Initiation interval* (II) is the number of cycles between accepting
successive inputs. II = 1 is the proposed target when nothing is stalled.

**Ready/valid and backpressure.** Each stream has a `valid` indication from
the sender and a `ready` indication from the receiver. Data transfers only on
a clock edge when both are asserted. If the receiver drops `ready`, a correct
sender must hold its valid result and payload steady until accepted. A
pipeline must either stop safely or have buffer space before backpressure
reaches it; otherwise an output can be overwritten.

**Synchronous FIFO.** First-in, first-out storage absorbs results when the
downstream sink is temporarily slow. A synchronous FIFO advances only on the
single clock and tracks write/read positions and occupancy. Full, empty,
simultaneous read/write, reset, and wraparound are classic sources of subtle
bugs and important verification targets.

## 3. Candidate baseline for review — not approved

The following is a deliberately small starting point to make the discussion
concrete. It is not the only reasonable design, and none of its choices are
binding until approved.

```text
                     +----------------------------+
s_valid/s_ready ---->|  register input selection  |
s_data[63:0]         |  4 x INT8 x 4 x INT8       |
                     +-------------+--------------+
                                   |
                       Stage 1: four signed multipliers
                       and registered 16-bit products
                                   |
                       Stage 2: exact adder tree
                       and registered 18-bit sum
                                   |
                       one clock-enable for both stages,
                       deasserted when the output FIFO cannot accept
                                   |
                          +--------v--------+
                          | synchronous FIFO |
                          |     depth D      |
                          +--------+--------+
                                   |
m_valid/m_ready <------------------+
m_data[17:0]
```

In this candidate, each input beat carries both vectors: four signed 8-bit
`x` values and four signed 8-bit `w` values, with a defined lane order. The
four products are full precision, the registered sum is full precision signed
18-bit, and the output streams an 18-bit value. No INT16 saturation, no
`tlast`, and no input FIFO are assumed in this baseline.

Under normal operation one input can be accepted each cycle. When the output
FIFO cannot accept another result, the arithmetic stages freeze together and
the input `ready` deasserts. The FIFO continues to hold any queued results and
serves the output handshake. `s_ready` therefore depends on available FIFO
space, not on whether `s_valid` is asserted. The exact combinational path and
the behavior when a stage is empty are implementation details to settle
during Phase 1.

The one-cycle II target is a normal-operation goal. Backpressure may reduce
throughput; it must never change data or transaction order.

## 4. Architectural alternatives and tradeoffs

### D-01 — How do operands and weights arrive?

| Option | Advantages | Costs and risks |
| --- | --- | --- |
| **A. Send four `x` and four `w` values together in a 64-bit beat** (candidate baseline) | Stateless transaction; no configuration protocol; both sides of the multipliers are exercised; simple scoreboard. | Wide input port; each result needs a fresh weight vector; system integration may later want narrower transport. |
| **B. Stream four `x` values in a 32-bit beat, with weights in a register bank** | Narrower input; weights reusable across many activations. | Needs a weight-load path, valid/ready rules around configuration, and state to reset and verify. |
| **C. Compile-time constant weights** | Smallest control surface; mirrors the old proposal. | Less representative of a general multiplier datapath; weights cannot change without rebuilding; would need a decision about which constants and how many. |

The ordering within a beat (`x0` in bits `[7:0]`, or a different convention)
also needs approval if option A or B is selected. Byte lane mapping is part
of the interface contract and must match the reference model.

### D-02 — What does an output transaction contain?

| Option | Advantages | Costs and risks |
| --- | --- | --- |
| **A. Signed 18-bit data only** (candidate baseline) | Direct full-precision result; no unused bits or false promise of saturation. | Not byte-aligned; downstream hardware must accept an 18-bit port. |
| **B. Signed 18-bit value in a wider, e.g. 32-bit, field with documented extension** | Easier attachment to byte-oriented software and buses. | Must specify exactly whether upper bits are sign extension or zero; extra pins and tests. |
| **C. Saturate to INT16 and extend to 32 bits** (old proposal) | Familiar 16-bit output range and an extra arithmetic lesson. | Discards information in the proposed full-precision scope; adds saturation corner cases; not carried forward without explicit re-approval. |

Packet boundary signals such as `tlast` were part of the old proposal but are
not required by the restarted MVP brief. They could be added as a sideband
for packet-oriented use, but they bring extra alignment and backpressure
properties. The candidate baseline omits them. This does not decide whether
an external wrapper may add them later.

### D-03 — How many pipeline stages?

| Option | Advantages | Costs and risks |
| --- | --- | --- |
| **A. Two arithmetic stages: registered products, then registered sum** (candidate baseline) | Clear separation of multiply and add; short control; a good first pipelining exercise. | More latency than a single combinational result; still introduces valid/stall alignment to get right. |
| **B. One arithmetic stage** | Fewest registers and simplest latency. | Takes the full multiplier-plus-adder-tree delay in one cycle; less pipelining experience. |
| **C. Three or more stages, e.g. split the adder tree or add an operand register** | Can shorten the combinational path for a chosen timing target. | More state, more shift/valid alignment, and more corners to verify; unnecessary before a timing target exists. |

The candidate's output FIFO adds storage between the last arithmetic stage
and the output interface. Exact cycle latency must be specified and measured
once staging and FIFO read behavior are approved; it is not claimed now.

### D-04 — How is backpressure handled?

| Option | Advantages | Costs and risks |
| --- | --- | --- |
| **A. Global clock-enable stall of the arithmetic stages plus an output FIFO** (candidate baseline) | Easy to reason about: all pipeline stages freeze together when the FIFO cannot take the next result; one FIFO absorbs output stalls. | `s_ready` follows available FIFO space; bubbles may cause conservative stalls; no storage ahead of the pipeline. |
| **B. Independent ready/valid elastic stages or skid buffers** | Can keep earlier stages busy while a later stage is blocked; often higher throughput under pressure. | More per-stage valid/ready logic and combinational ready paths; more opportunities for loss, duplication, or loop bugs. |
| **C. Input FIFO, arithmetic pipeline, output FIFO** | Input bursts can be accepted while the output is blocked. | More state and area; FIFO-to-pipeline and pipeline-to-FIFO contracts both need verification. |

The candidate uses a registered boundary at each arithmetic stage. It should
not claim useful work continues behind a full output FIFO if the global
enable is low; the conservative stall is intentional for the first version.

### D-05 — FIFO placement, depth, and interface details

The brief requires synchronous FIFO behavior but does not specify how many
FIFOs or how deep each is. A single output FIFO of depth four is a candidate
because it covers several cycles of downstream stall while keeping the first
design small. Other depths and input-only or input-plus-output placements are
valid alternatives. Whichever is approved, the design must specify:

- capacity (number of entries, not just address bits);
- full/empty behavior on simultaneous read and write;
- whether output data is available combinationally from stored state or only
  after a read edge;
- what happens when reset occurs with queued data; and
- whether depth is fixed or a compile-time parameter.

### D-06 — Reset type, polarity, and semantics

The old proposal used an active-low synchronous reset `rst_n`. That is a
reasonable candidate for consistency, but it is not approved by the brief.
Active-high synchronous reset and asynchronous-assert/synchronous-deassert
reset are alternatives. Asynchronous reset introduces extra timing and
recovery/removal considerations, even in one clock domain. At minimum the
approved choice must state:

- which state clears on reset (valid bits, FIFO count/pointers, output data);
- whether reset flushes accepted-but-not-delivered transactions; and
- that deassertion and inputs are sampled on the single clock edge.

### D-07 — Fixed or parameterized?

The MVP target is four lanes. Keeping the lane count fixed at four is the
candidate baseline: it limits parameter corner cases while the arithmetic and
flow control are learned. FIFO depth may still be a parameter. A fully
parameterized lane count or width is possible later but is not required for
the MVP and must not silently expand the scope.

### D-08 — Synthesis target and timing constraints

No standard-cell library, FPGA device, clock period, input/output delays, or
clock uncertainty has been chosen. Yosys synthesis and OpenSTA timing
analysis are target tools, but their reports are only meaningful against a
documented technology and constraint set. This decision belongs primarily to
Phase 5, after functional verification; no constraints or PPA claims should
be invented earlier.

## 5. Decision record

Record approval by changing the status and adding the reviewer/date in a
future revision. Until then, every hardware decision is **pending**.

| ID | Decision | Candidate for discussion | Status |
| --- | --- | --- | --- |
| D-01 | Operand/weight delivery and input beat layout | Both vectors in one 64-bit beat | Pending |
| D-02 | Output width, extension, and packet sidebands | Signed 18-bit result; no sidebands | Pending |
| D-03 | Pipeline staging and latency contract | Registered products, registered sum | Pending |
| D-04 | Backpressure mechanism | Global stall plus output FIFO | Pending |
| D-05 | FIFO placement and depth | One output FIFO, depth 4 | Pending |
| D-06 | Reset | Active-low synchronous reset, flushes in-flight work | Pending |
| D-07 | Parameterization | Four fixed lanes; FIFO depth parameter | Pending |
| D-08 | Synthesis target and timing assumptions | Deferred to Phase 5 | Pending |

Related non-microarchitectural decisions for the project owner are license
selection and the Phase 1 review outcome. Neither is assumed here.

## 6. Obsolete assumptions not carried forward

The archived [pre-Phase-0 proposal](archive/proposal-v0.md) is useful history,
but these assumptions are superseded unless reintroduced through review:

- the old six-week, agent-first schedule and team assignments;
- fixed compile-time weights, INT16 saturation, and a 32-bit output;
- a two-FIFO / AXI-Stream-style design with `tlast` as a stated baseline;
- its proposed module names and hierarchy;
- fixed targets of 20 mutants and other old targets; the restarted brief uses
  at least six meaningful mutations as a future acceptance criterion; and
- any claim that writing or generating code alone demonstrates hardware
  competence.

## 7. What Phase 2 and Phase 3 must eventually demonstrate

The following are obligations to plan for later, not verified results:

- arithmetic equivalence to an independent reference model for signed
  boundary values and randomized operands;
- accepted-transaction count and ordering under varied ready/valid patterns;
- stable output data and `valid` while stalled;
- FIFO full/empty, simultaneous access, wraparound, and reset invariants;
- no loss, duplication, overflow, or underflow under the stated assumptions;
- progress/fairness only with explicit environmental assumptions; and
- at least six meaningful properties and six meaningful mutations at the
  appropriate phases, subject to approval.

The first concrete step is to answer D-01 through D-07 in review. RTL starts
only after that approval.
