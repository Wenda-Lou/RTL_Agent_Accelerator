# Learning notes

SiliconPilot-V is intended to teach digital hardware engineering as it is
built. A working artifact is not enough: each phase should leave behind a
clear explanation of the concept, the alternative not chosen, the evidence,
and a reflection on what was learned.

Phase 1 implements the approved accelerator RTL; Phase 2 adds the independent
golden model and cocotb verification framework local acceptance gate.
Phase 3A.1 adds the first formal environment, for the frozen synchronous
FIFO; it is approved, merged to `main`, and hosted-CI validated. Phase 3A.2
extends formal verification to the actual top-level pipeline, streaming
protocol and conditional timing; it is approved, merged at `6a83821`, and
validated by main CI Run #13. Phase 3A.3 is approved, merged, hosted-CI validated, and frozen in
`v0.3.0-formal`; it proves payload integrity and ordering. Phase 3B is approved,
merged and frozen as `v0.3.1-mutation-benchmark`. Phase 4 adds an offline repair
harness with a stdlib DeepSeek adapter and a first live benchmark, now approved,
merged, validated by main CI Run #25 and tagged `v0.4.0-ai-repair`: baseline
0/10, one-shot 6/10, iterative 9/10 on the public dev suite; unseen holdout
was not evaluated. Phase 5 is complete for the MVP: real Nangate45 mapped area
and real OpenSTA 3.2.0 timing were produced by Linux workflow Run #5. Top
depths meet 10.0 ns and the pre-layout sweep bracket is 500 MHz ≤ Fmax <
666.667 MHz; the worst path is the I/O-to-I/O `rst_n` → `in_ready` path.
The project uses the MIT License and the final milestone is `v1.0.0-mvp`. These notes distinguish conceptual explanations
from the evidence recorded in
[PHASE1_REPORT.md](../PHASE1_REPORT.md), [PHASE2_REPORT.md](../PHASE2_REPORT.md),
[PHASE3A_FIFO_REPORT.md](../PHASE3A_FIFO_REPORT.md),
[PHASE3A_TOP_REPORT.md](../PHASE3A_TOP_REPORT.md),
[PHASE3A_INTEGRITY_REPORT.md](../PHASE3A_INTEGRITY_REPORT.md),
[PHASE3B_MUTATION_REPORT.md](../PHASE3B_MUTATION_REPORT.md),
[PHASE4_REPAIR_REPORT.md](../PHASE4_REPAIR_REPORT.md), and
[PHASE5_SYNTHESIS_REPORT.md](../PHASE5_SYNTHESIS_REPORT.md); review corrections
FV-01–FV-03 are recorded in
[PHASE3A_FIFO_REVIEW.md](../PHASE3A_FIFO_REVIEW.md). Phase 5 timing/PPA and
unseen holdout remain open.

Phase 1 worked notes: [phase-01-pipeline-and-flow-control.md](phase-01-pipeline-and-flow-control.md).

Phase 2 worked notes: [phase-02-functional-verification.md](phase-02-functional-verification.md).

Phase 3A.1 worked notes: [phase-03a-fifo-formal.md](phase-03a-fifo-formal.md).

Phase 3A.2 worked notes: [phase-03a-top-formal.md](phase-03a-top-formal.md).

Phase 3A.3 Stage B worked notes: [phase-03a3-integrity.md](phase-03a3-integrity.md).

Phase 3B mutation-benchmark worked notes: [phase-03b-mutation-benchmark.md](phase-03b-mutation-benchmark.md).

Phase 4 AI-repair worked notes: [phase-04-ai-repair.md](phase-04-ai-repair.md).

Phase 5 synthesis/STA worked notes: [phase-05-synthesis-sta.md](phase-05-synthesis-sta.md).

## Per-phase learning cycle

For each development phase:

1. **Explain the concept first.** Use a small diagram, a numerical example,
   or a cycle-by-cycle table before looking at implementation details.
2. **Show the alternatives and tradeoffs.** State what gets simpler, what
   gets harder, and what evidence would distinguish the choices. Include an
   option that is adequate but less sophisticated when one exists.
3. **Request human approval for major design decisions.** Record the choice,
   rationale, reviewer, and date. Do not treat silence as approval.
4. **Implement incrementally.** Make the smallest coherent change that moves
   toward the approved behavior. Keep the implementation faithful to the
   written contract.
5. **Verify.** Use the phase's tests, assertions, or analysis and state the
   scope and assumptions. A simulation example is not a proof; a tool
   starting successfully is not design verification.
6. **Document results and lessons.** Include surprises, failed attempts,
   remaining uncertainty, and what you would try next.

## Phase 0: terms worth separating

These distinctions matter for every later claim:

| Term | Question it answers | Example in this project |
| --- | --- | --- |
| **Specification** | What behavior is required? | A signed dot product must be exact for every INT8 operand pair. |
| **Microarchitecture** | How is that behavior organized in hardware? | Two arithmetic stages, a synchronous FIFO, and a stall policy. |
| **RTL implementation** | What logic describes that organization? | SystemVerilog registers and combinational expressions. |
| **Simulation** | Does selected input behavior match the model on tested cases? | A scoreboard compares RTL outputs with a Python model over seeded transactions. |
| **Formal verification** | Under stated assumptions, do all allowed behaviors satisfy a property? | A proof that a full FIFO never accepts another write. |
| **Synthesis** | What hardware can be inferred from the RTL for a target library? | Yosys maps the design to cells; this is not yet physical layout. |
| **Static timing analysis** | Do paths meet a clock constraint for a specified library and assumptions? | OpenSTA reports slack for a chosen period. |
| **Evidence scope** | Which configuration and properties were actually checked? | A bounded proof at depth N is not an unbounded proof. |

Hardware correctness is the primary goal. AI assistance is useful only when
its proposals are held to verification evidence and compared fairly with
baselines.

## A small arithmetic warm-up

The proposed operand range is signed two's-complement INT8: `-128` through
`127`.

- What are the most negative and most positive possible products of two
  such operands? The extremes are `-128 * 127 = -16256` and
  `-128 * -128 = 16384`.
- How many signed bits hold one product? Signed 16-bit covers `[-32768,
  32767]`; signed 15-bit does not cover `16384`.
- How many signed bits hold four such products with no overflow? The range is
  `[-65024, 65536]`. Signed 17-bit tops out at `65535`, so 18 signed bits are
  needed.
- Why is INT16 saturation from the old plan different from an exact 18-bit
  result? It clips valid sums outside `[-32768, 32767]`.

This is arithmetic analysis, not RTL. The complete proposal is in
[SPEC.md](../SPEC.md).

## Phase 1: questions to be able to answer

Before approving the first design, try to explain:

- Why can a pipeline accept a result every cycle while its latency is several
  cycles? What is the difference between latency and initiation interval?
- What exactly must a sender hold stable while `valid=1, ready=0`? What may
  the receiver change?
- If the output FIFO is full, where can data be lost if the pipeline does not
  stall? Why is a shared clock enable simple, and when is it too conservative?
- What are the failure modes of a synchronous FIFO at full, empty, and
  simultaneous read/write?
- What happens to already accepted but unfinished transactions when reset
  asserts?
- Which parts of a ready/valid path are combinational, and how could that
  affect timing?

The approved answers are in the Phase 1 [SPEC.md](../SPEC.md) and
[ARCHITECTURE.md](../ARCHITECTURE.md). The worked explanation, decisions,
evidence, and reflection are in the
[Phase 1 learning note](phase-01-pipeline-and-flow-control.md).

## Suggested note format for later phases

When a phase begins, add short notes beside this file, for example
`phase-01-pipeline-basics.md`. Prefer one concept per note:

```text
Concept:
Everyday analogy or diagram:
Where it appears in SiliconPilot-V:
Alternatives and tradeoffs:
Decision and reviewer/date:
Prediction before building:
What was implemented:
Evidence (test/proof and scope):
What surprised us or failed:
Open questions:
```

Keep notes honest and specific. “Seen in simulation” is not “proved”; a
planned lesson is not a completed one.
