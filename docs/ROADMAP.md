# SiliconPilot-V roadmap

**Last updated:** 2026-12-23

**Target MVP completion:** March 2027. The schedule is flexible and never
overrides engineering quality.

## Status

| Phase | Objective | Status |
| --- | --- | --- |
| **0. Repository reinitialization** | Audit, clean structure, documentation, development infrastructure, toolchain smoke tests | **Complete; reviewed before Phase 1** |
| **1. Specification and microarchitecture** | Approve the hardware contract and design, then implement it incrementally | **Implemented; directed bring-up passed; awaiting Phase 2 review** |
| **2. Reference model and functional verification** | Independent bit-accurate model, directed and randomized tests, scoreboard | Not started |
| **3. Formal verification and mutation benchmarks** | Meaningful properties and controlled RTL mutations | Not started |
| **4. AI-assisted diagnosis and repair** | Automated repair loop evaluated against baselines and a protected holdout | Not started |
| **5. Synthesis, timing, experiments, release** | Reproducible PPA analysis, final experiments, documentation, release | Not started |

Phase 0 evidence is summarized in [PHASE0_REPORT.md](PHASE0_REPORT.md); Phase 1
evidence is in [PHASE1_REPORT.md](PHASE1_REPORT.md). The workflow is defined
in [.github/workflows/ci.yml](../.github/workflows/ci.yml). Hosted CI results
are not claimed here unless separately observed and recorded.

## How every subsequent phase works

Each phase follows the same learning-oriented sequence:

1. **Explain the concepts** that the phase will apply.
2. **Present alternatives and tradeoffs**, including the cheaper/simpler
   option and the reason to choose or reject it.
3. **Obtain explicit human approval** for major design decisions before
   encoding them in RTL, tests, or benchmarks.
4. **Implement incrementally**, with small reviewable changes.
5. **Verify** with tests, proofs, or analysis appropriate to the phase.
6. **Document the result and lessons learned**, including failures and limits.

Phase 1 decisions D-01 through D-07 were approved by the project owner on
2026-12-23. D-08 remains deferred to Phase 5. No later phase starts
automatically.

## Phase 0 — Repository reinitialization

**Purpose:** Replace the provisional scaffold with a credible foundation for
hardware engineering and learning.

**Delivered:**

- a complete audit of the prior repository and Git state;
- a focused directory layout with one README per future-work area, without
  empty placeholder source files;
- rewritten project, specification, architecture, roadmap, development, and
  learning documentation that separate proposed, approved, implemented,
  verified, and future work;
- pinned Python development dependencies, a Makefile task runner, toolchain
  checks, infrastructure tests, formatting rules, ignore rules, and CI
  workflow;
- trivial local EDA smoke tests for Verilator, Icarus Verilog, Yosys, and
  SymbiYosys; and
- a historical archive of the superseded proposal.

**Boundary:** No accelerator RTL, reference model, accelerator verification,
formal property, mutation benchmark, AI agent, or synthesis/timing result is
part of Phase 0.

**Exit:** Human review of the Phase 0 report and the draft hardware decisions.
The repository is ready for Phase 1 discussion, not for hardware
implementation.

## Phase 1 — Hardware specification and RTL microarchitecture

**Purpose:** Turn the approved scope into a precise, teachable design and
implement it incrementally.

**Concepts:** signed arithmetic and bit growth; latency versus throughput and
initiation interval; pipeline registers and clock enable; ready/valid
handshakes; synchronous FIFO operation; reset semantics; combinational paths
around ready signals.

**Delivered:**

- recorded owner approval for D-01 through D-07 and rewrote [SPEC.md](SPEC.md)
  and [ARCHITECTURE.md](ARCHITECTURE.md) with exact interface, arithmetic,
  FIFO, reset, stall, latency, and initiation-interval contracts;
- restored a persistent, hash-pinned local EDA environment under ignored
  `.tools/`, with setup and environment helpers;
- implemented `sync_fifo`, `int8_multiply_lanes`, `dot_product_add_tree`, and
  `dot_product_top`;
- added directed FIFO and top-level bring-up tests for arithmetic boundaries,
  continuous streaming and bubbles, backpressure, fill/drain, simultaneous
  full push/pop, pointer wraparound, reset in idle/active/stalled states, and
  FIFO depths 1, 3, and 4 plus a width-7 FIFO parameter check;
- passed Verilator lint at depths 1, 3, and 4 and a generic Yosys
  synthesis/elaboration check;
- passed directed simulations and produced tracked normal and stalled VCD
  evidence; and
- measured a 3-cycle handshake latency and 1-cycle initiation interval under
  continuous traffic with no backpressure.

**Boundary:** This is directed bring-up, not Phase 2 verification closure.
There is no independent Python reference model, randomized regression with
accepted-transaction accounting, formal proof, or mutation result yet.

**Exit evidence:** [PHASE1_REPORT.md](PHASE1_REPORT.md) and
[reports/phase1/README.md](../reports/phase1/README.md). D-08 remains deferred
to Phase 5.

## Phase 2 — Reference model and functional verification

**Purpose:** Establish independent, bit-accurate expected behavior and test
the implementation thoroughly.

**Concepts:** golden models versus implementations; self-checking testbenches
and scoreboards; transaction constraints; deterministic seeding; coverage
goals versus coverage achieved; reset and backpressure corner cases.

**Work:**

- implement the Python reference model solely from the approved arithmetic
  specification, without sharing the DUT's arithmetic implementation;
- build directed tests for signed extrema, all multiplier sign combinations,
  maximum/minimum sums, reset, FIFO full/empty, stalls, and ordering;
- build cocotb randomized tests with a scoreboard and reproducible seeds;
- record at least 1,000 accepted randomized transactions, with accepted
  counts reported per seed rather than just stimulus cycles;
- add protocol-boundary and backpressure patterns; and
- create independent holdout tests with custody separate from agent-visible
  debugging tests.

**Exit evidence:** Bit-accurate model, directed checks, per-seed accepted
counts summing to at least 1,000, reproducible failure artifacts, and a
documented holdout boundary. Passing the tests demonstrates only the tested
scope, not universal correctness.

## Phase 3 — Formal verification and mutation benchmarks

**Purpose:** Check important invariants beyond examples and measure whether
the verification suite detects realistic faults.

**Concepts:** assertions versus assumptions; bounded versus unbounded proof;
witnesses and vacuity; reset induction; state invariants; mutation validity
and equivalence.

**Work:**

- define at least six meaningful properties covering arithmetic, ordering,
  FIFO bounds/occupancy, output stability under backpressure, reset, and
  handshake behavior, with explicit clock and environmental assumptions;
- run SymbiYosys on a pinned solver/toolchain and retain counterexamples and
  vacuity/non-vacuity evidence where applicable;
- define at least six meaningful RTL mutations with expected behavior and
  independent verification outcomes;
- confirm each mutant is a real behavioral change before scoring detection;
  exclusions must be explained, not silently dropped; and
- record which tests/properties detect each mutant and which fail to detect
  it.

**Exit evidence:** Reproducible formal results with assumptions and limits,
and a mutation manifest with measured detection outcomes. No proof of full
equivalence and no invented kill rate is allowed.

## Phase 4 — AI-assisted RTL diagnosis and repair

**Purpose:** Determine whether structured EDA feedback helps an AI agent
diagnose and repair real RTL faults while deterministic gates protect
correctness.

**Concepts:** localization versus repair; tool feedback; isolating candidate
patches; deterministic acceptance; data leakage; baselines and matched
budgets; negative and inconclusive results.

**Work:**

- define allowed RTL edits and protected artifacts (reference model, tests,
  oracles, benchmark manifests, acceptance rules);
- run proposed patches in isolated copies, with time/tool/attempt budgets;
- reject a patch unless compile, regression, relevant formal checks, and
  holdout gates pass as specified;
- compare one-shot and feedback-driven repair (and simpler baselines where
  useful) on the frozen mutation benchmark; and
- record model identifiers, prompts, seeds, tool-call counts, costs, failures,
  timeouts, and held-out outcomes separately.

**Exit evidence:** Reproducible repair experiments and honestly reported
outcomes. Success is measured, never assumed. The holdout must remain
independent of prompt and patch inputs.

## Phase 5 — Synthesis, timing, experiments, release

**Purpose:** Close the engineering loop with reproducible implementation
analysis and a release-quality record.

**Concepts:** synthesis versus place-and-route; technology libraries; clock
constraints, uncertainty, and I/O delays; critical paths; area/timing
tradeoffs; provenance and reproducibility.

**Work:**

- select and record a synthesis target/library and get human approval for
  clock period and constraint assumptions (D-08);
- synthesize with Yosys and run OpenSTA timing analysis against a documented
  library and constraint set;
- record tool versions, settings, assumptions, and whether results are
  pre-layout estimates rather than signoff;
- complete reproducibility checks, final experiments, a report, and a
  versioned release; and
- archive failures and limitations alongside positive results.

**Exit evidence:** Reproducible synthesis and static timing reports with
assumptions, final experiment record, updated documentation, and CI. No
silicon-signoff claim is made.

## Future MVP acceptance criteria mapped to phases

| Future criterion | Main phase | Status now |
| --- | --- | --- |
| Synthesizable, functionally correct accelerator RTL | 1, 2, 5 | Partially met — Phase 1 lint, generic synthesis, and directed bring-up pass; Phase 2 correctness closure pending |
| Bit-accurate reference model | 2 | Not met |
| At least 1,000 accepted randomized transactions across multiple seeds | 2 | Not met |
| Directed arithmetic and protocol boundary tests | 1, 2 | Partially met — Phase 1 boundary cases pass; Phase 2 full set pending |
| At least six meaningful formal properties | 3 | Not met |
| At least six meaningful RTL mutations | 3 | Not met |
| Independent holdout verification | 2 and 4 | Not met |
| Automated AI repair experiments | 4 | Not met |
| Synthesis and timing reports with documented assumptions | 5 | Not met |
| Reproducible CI and experiment results | All phases | Not met for accelerator work; local Phase 1 checks pass, hosted CI not yet observed |

These are acceptance targets for the completed MVP, not a claim that every
row is complete. Partial Phase 1 evidence is scoped in
[PHASE1_REPORT.md](PHASE1_REPORT.md).
