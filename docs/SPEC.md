# SiliconPilot-V hardware specification — Phase 0 proposal

**Status:** Draft for human review. No hardware requirement or design decision
in this file has been approved yet.

**Last updated:** 2026-12-23

## 1. Purpose and status vocabulary

This document states the proposed behavior of the MVP accelerator. It is a
review artifact, not evidence that any behavior is implemented or verified.
The following terms are used consistently across the repository:

| Term | Meaning |
| --- | --- |
| **Proposed** | A requirement or option offered for review; it may change. |
| **Approved** | A decision explicitly accepted by the project owner and recorded in the design record. |
| **Implemented** | Code exists, but it may still be wrong or unverified. |
| **Verified** | Evidence from a named test, proof, or analysis shows a stated property within its assumptions. |
| **Future** | Planned work or an acceptance criterion, not a current result. |

At the end of Phase 0 there are **no approved hardware design decisions**,
no accelerator RTL, and no accelerator verification evidence.

## 2. Proposed MVP requirements

These requirements come from the Phase 0 project brief. They define the
intended learning and engineering target, not an agreed port list or
microarchitecture.

| ID | Proposed requirement | Current status |
| --- | --- | --- |
| H-01 | Accept four pairs of signed INT8 operands and compute with four signed multipliers. | Proposed |
| H-02 | Produce the full-precision signed 18-bit dot-product result without overflow. | Proposed |
| H-03 | Use a pipelined datapath. | Proposed |
| H-04 | Use ready/valid streaming interfaces for input and output. | Proposed |
| H-05 | Use a synchronous FIFO and handle backpressure correctly. | Proposed |
| H-06 | Have defined, correct reset behavior and a single clock domain. | Proposed |
| H-07 | Be synthesizable SystemVerilog. | Proposed |
| H-08 | Target an initiation interval of one cycle when there is no backpressure. | Proposed |

“Four pairs” does not yet say where the two operands come from. They may both
be streamed, one side may be held in a register, or weights may be constants.
That choice is decision D-01 in [ARCHITECTURE.md](ARCHITECTURE.md); it is not
settled by this brief.

### 2.1 Out of scope for the MVP

- asynchronous FIFOs or multi-clock clock-domain crossing;
- full AXI integration (the proposed interface is a simpler ready/valid
  stream and must not be described as AXI-compliant);
- systolic arrays;
- a general neural-network accelerator or arbitrary RTL support; and
- complex multi-agent orchestration.

These exclusions do not forbid discussing an extension later, but they keep
the first design small enough to understand and verify completely.

## 3. Proposed arithmetic contract

The following is the mathematical consequence of the proposed requirements;
it is not yet an approved implementation.

Let each operand be a signed two's-complement 8-bit integer, so
`x_i, w_i ∈ [-128, 127]` for lane `i ∈ {0, 1, 2, 3}`. Define each lane product
and the result as:

```text
p_i = x_i * w_i                 (exact signed product)
y   = p_0 + p_1 + p_2 + p_3     (exact signed sum)
```

There is no rounding. The useful range analysis is:

- one lane product is in `[-16256, 16384]`, which requires a signed 16-bit
  representation;
- the four-lane sum is in `[-65024, 65536]`, which requires a signed 18-bit
  representation because signed 17-bit tops out at `65535`; and
- a signed 18-bit result represents `[-131072, 131071]`, so every possible
  full-precision dot product fits.

A full-precision output is therefore not saturated to INT16. The archived
pre-Phase-0 proposal suggested INT16 saturation and sign-extension; that
would discard valid low-order information and is **not** part of the restarted
scope unless explicitly reintroduced through design review.

Whether the output port carries all 18 bits, uses another encoding, or carries
packet sidebands such as `tlast` remains decision D-02.

## 4. Proposed streaming behavior

If the standard ready/valid interpretation is approved, a transfer occurs on
a rising clock edge when both `valid` and `ready` are high. The proposed
behavioral obligations are:

- accepted input transactions produce the same number of ordered output
  transactions, unless reset explicitly discards in-flight state;
- a source keeps `valid` asserted and its payload stable until the transfer
  occurs;
- a sink may deassert `ready` at any time, so valid output data must remain
  stable while it is awaiting acceptance;
- input acceptance, pipeline progress, and output acceptance must not lose,
  duplicate, or reorder a transaction; and
- reset clears in-flight validity and buffer state as approved in D-06; it
  does not promise completion of discarded transactions.

The one-cycle initiation-interval target applies to steady-state operation
without backpressure. Pipeline latency is not yet fixed and will depend on the
approved staging.

## 5. Current implementation and evidence

| Area | State at end of Phase 0 | Evidence |
| --- | --- | --- |
| Accelerator RTL | **Not implemented** | `rtl/` contains only its README. |
| Reference model | **Not implemented** | `reference/` contains only its README. |
| Accelerator simulation | **Not implemented** | `verification/smoke/` contains only trivial tool probes. |
| Formal properties | **Not implemented** | `formal/` contains only its README; the smoke assertion is not an accelerator property. |
| Synthesis and timing | **Not performed** | `synthesis/` contains only its README; no PPA numbers exist. |
| AI agent and repair experiments | **Not implemented** | `agent/` and `experiments/` contain only their READMEs. |

The Python dependency checks and trivial EDA probes passed locally in the
audited environment. Their exact results and limits are in
[PHASE0_REPORT.md](PHASE0_REPORT.md). Those checks validate infrastructure,
not H-01 through H-08.

## 6. Future MVP acceptance criteria

These are **future** criteria, not Phase 0 deliverables:

- synthesizable and functionally correct accelerator RTL;
- a bit-accurate reference model;
- at least 1,000 accepted randomized transactions across multiple seeds;
- directed arithmetic and protocol boundary tests;
- at least six meaningful formal properties;
- at least six meaningful RTL mutations;
- independent holdout verification;
- automated AI repair experiments;
- synthesis and timing reports with documented assumptions; and
- reproducible CI and experiment results.

The exact passing thresholds, seeds, property set, mutation set, and tool
settings will be recorded when their phases are designed. No criterion is
claimed complete at Phase 0.

## 7. Decisions required before Phase 1

The following items require explicit human review. Their alternatives and
tradeoffs are in [ARCHITECTURE.md](ARCHITECTURE.md).

| Decision | Topic | Status |
| --- | --- | --- |
| D-01 | Operand and weight delivery, input payload width and ordering | Pending |
| D-02 | Output width and encoding; whether packet markers are included | Pending |
| D-03 | Pipeline staging, latency, and the exact one-cycle-throughput contract | Pending |
| D-04 | Backpressure mechanism and FIFO placement | Pending |
| D-05 | FIFO depth and behavior details | Pending |
| D-06 | Reset type, polarity, and transaction-discard semantics | Pending |
| D-07 | Parameterization and MVP configuration limits | Pending |
| D-08 | Synthesis target, clock constraint, and timing assumptions | Pending; can be finalized in Phase 5 |

No RTL should be written against guessed answers to D-01 through D-07.
