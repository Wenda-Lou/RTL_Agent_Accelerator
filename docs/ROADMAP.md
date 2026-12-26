# SiliconPilot-V roadmap

**Last updated:** 2026-12-25

**Target MVP completion:** March 2027. The schedule is flexible and never
overrides engineering quality.

## Status

| Phase | Objective | Status |
| --- | --- | --- |
| **0. Repository reinitialization** | Audit, clean structure, documentation, development infrastructure, toolchain smoke tests | **Complete; reviewed before Phase 1** |
| **1. Specification and microarchitecture** | Approve the hardware contract and design, then implement it incrementally | **Complete; tested and reviewed before Phase 2** |
| **2. Reference model and functional verification** | Independent bit-accurate model, directed and randomized tests, scoreboard | **Approved and frozen as `v0.2.0-functional-dv`** |
| **3. Formal verification and mutation benchmarks** | Meaningful properties and controlled RTL mutations | **In progress:** Phase 3A.1 FIFO-only formal subset returned CONDITIONAL PASS; FV-01–FV-03 corrections applied with corrected local revalidation PASS, awaiting re-review; top-level formal and mutations not started |
| **4. AI-assisted diagnosis and repair** | Automated repair loop evaluated against baselines and a protected holdout | Not started |
| **5. Synthesis, timing, experiments, release** | Reproducible PPA analysis, final experiments, documentation, release | Not started |

Phase 0 evidence is summarized in [PHASE0_REPORT.md](PHASE0_REPORT.md); Phase 1
evidence is in [PHASE1_REPORT.md](PHASE1_REPORT.md); Phase 2 acceptance
evidence is in [PHASE2_REPORT.md](PHASE2_REPORT.md) and
[PHASE2_REVIEW.md](PHASE2_REVIEW.md), and
[reports/phase2/](../reports/phase2/README.md). Phase 3A.1 FIFO formal
evidence is in [PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md) and
[reports/phase3a/fifo/](../reports/phase3a/fifo/README.md). The workflow is
defined in [.github/workflows/ci.yml](../.github/workflows/ci.yml). Hosted CI
results are not claimed here unless separately observed and recorded.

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
2026-12-23. D-08 remains deferred to Phase 5. Phase 2's review corrections
(DV-01–DV-04) were applied and local acceptance is frozen as
`v0.2.0-functional-dv`. Phase 3A.1 is the first authorised Phase 3 subset:
FIFO formal verification only, with local evidence awaiting independent
review. It has not been committed, pushed, or hosted-CI validated; top-level
formal properties, mutations, AI repair, holdout, and timing work remain
future gates.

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

**Boundary at Phase 1 exit:** This was directed bring-up, not Phase 2
verification closure. At that gate there was no independent Python reference
model, randomized regression with accepted-transaction accounting, formal
proof, or mutation result yet; Phase 2 now adds the first two (see below).

**Exit evidence:** [PHASE1_REPORT.md](PHASE1_REPORT.md) and
[reports/phase1/README.md](../reports/phase1/README.md). D-08 remains deferred
to Phase 5.

## Phase 2 — Reference model and functional verification

**Purpose:** Establish independent, bit-accurate expected behavior and test
the implementation thoroughly.

**Concepts:** golden models versus implementations; self-checking testbenches
and scoreboards; transaction constraints; deterministic seeding; coverage
goals versus coverage achieved; reset and backpressure corner cases.

**Delivered:**

- independent pure-Python golden model and 49 passing unit tests, including an
  exhaustive 256 x 256 single-lane INT8 arithmetic sweep;
- reusable cocotb clock/reset, driver, ready controller, monitors, queue
  scoreboard, protocol checker, seeded stimulus, coverage collector,
  transaction accounting, white-box invariants, and structured reporting;
- explicit black-box-only harness mode (six representative pin-only runs,
  zero white-box checks) and fail-closed runner validation of JUnit XML,
  custom JSON, runner return path, test identity/count, and run metadata;
- directed cocotb scenarios for arithmetic boundaries, streaming and
  backpressure, fill/drain, full-FIFO simultaneous push/pop, pointer wrap,
  idle/active/stalled/full resets, short reset pulses, and performance;
- 15,000 accepted and completed reset-free randomized transactions across
  FIFO depths 1, 3, and 4, with five deterministic seeds and 1,000 accepted
  per depth/seed, plus six extra randomized reset runs;
- 73/73 corrected required functional coverage bins hit, with no required bin
  uncovered; sampled-valid/ready input-event semantics and symmetric pair-sum
  coverage corrected under the independent review;
- verified 2-cycle first-valid presentation, 3-cycle handshake latency,
  1-cycle continuous II, bounded-stall behavior, and recovery at all three
  required depths;
- 49 golden-model, 10 scoreboard, 8 coverage-semantics, and 34 runner-validation
  tests passing, plus structured JSON results/failure records and a report of
  the independent review closure ([PHASE2_REVIEW.md](PHASE2_REVIEW.md)); and
- a documented future independent-holdout custody policy.

**Boundary:** Formal properties, RTL mutation benchmarks, independent holdout
evaluation, AI repair, and timing/PPA analysis were not performed. The frozen
Phase 1 RTL and tag were not modified.

**Exit evidence:** [PHASE2_REPORT.md](PHASE2_REPORT.md),
[PHASE2_REVIEW.md](PHASE2_REVIEW.md), [PHASE1_REVIEW.md](PHASE1_REVIEW.md),
[reports/phase2/README.md](../reports/phase2/README.md), and
`reports/phase2/regression_results.json`. Passing these tests demonstrates
only the tested scope, not universal correctness.

## Phase 3 — Formal verification and mutation benchmarks

**Purpose:** Check important invariants beyond examples and measure whether
the verification suite detects realistic faults.

**Concepts:** assertions versus assumptions; bounded versus unbounded proof;
witnesses and vacuity; reset induction; state invariants; mutation validity
and equivalence.

**Phase 3A.1 status (2026-12-25):** FIFO-only safety formal verification
returned **CONDITIONAL PASS** on independent review. Corrections FV-01–FV-03
are applied and corrected local revalidation is PASS, awaiting re-review.
F01–F08 and S01–S12 were proven for `DATA_WIDTH=18`, depths 1, 3, and 4; all
17 cover labels at all depths (51 configuration-specific goals) were reached,
with 40 current VCD witnesses. The original 32-trace v1 set is preserved as
historical evidence. No top-level formal proof, mutation manifest, or full
FIFO data-order proof exists yet; the remaining Phase 3 work should not start
without review. See
[PHASE3A_FIFO_REVIEW.md](PHASE3A_FIFO_REVIEW.md),
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md), and
[reports/phase3a/fifo/results.json](../reports/phase3a/fifo/results.json).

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
| Synthesizable, functionally correct accelerator RTL | 1, 2, 5 | Partially met — Phase 1 lint/generic synthesis; Phase 2 directed/random regression pass; Phase 3A.1 FIFO safety formal PASS; top-level formal and STA pending |
| Bit-accurate reference model | 2 | **Met for Phase 2** — independent Python model, 49 unit tests |
| At least 1,000 accepted randomized transactions across multiple seeds | 2 | **Met** — 15,000 accepted and completed (3 depths x 5 seeds x 1,000) |
| Directed arithmetic and protocol boundary tests | 1, 2 | **Met** — Phase 1 26 checks and Phase 2 directed cocotb scenarios |
| At least six meaningful formal properties | 3 | **Partially met for Phase 3A.1** — F01–F08 proved for FIFO depths 1/3/4 at width 18; top-level properties and full data-order proof still pending |
| At least six meaningful RTL mutations | 3 | Not met |
| Independent holdout verification | 4 | Not met — reserved for the later AI repair benchmark |
| Automated AI repair experiments | 4 | Not met |
| Synthesis and timing reports with documented assumptions | 5 | Not met |
| Reproducible CI and experiment results | All phases | Partially met — local Phase 1, Phase 2, and Phase 3A.1 formal gates pass; the prepared FIFO formal CI job has not been observed on hosted CI |

These are acceptance targets for the completed MVP, not a claim that every
row is complete. Phase 1 evidence is scoped in
[PHASE1_REPORT.md](PHASE1_REPORT.md), Phase 2 evidence in
[PHASE2_REPORT.md](PHASE2_REPORT.md), and Phase 3A.1 FIFO formal evidence in
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md). Top-level formal, mutation,
holdout, AI repair, and timing work remain future.
