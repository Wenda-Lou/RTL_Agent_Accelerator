# SiliconPilot-V roadmap

**Last updated:** 2026-12-30

**Target MVP completion:** March 2027. The schedule is flexible and never
overrides engineering quality.

## Status

| Phase | Objective | Status |
| --- | --- | --- |
| **0. Repository reinitialization** | Audit, clean structure, documentation, development infrastructure, toolchain smoke tests | **Complete; reviewed before Phase 1** |
| **1. Specification and microarchitecture** | Approve the hardware contract and design, then implement it incrementally | **Complete:** frozen four-module RTL; unchanged SHA-256 hashes through final release |
| **2. Reference model and functional verification** | Independent bit-accurate model, directed and randomized tests, scoreboard | **Complete / frozen as `v0.2.0-functional-dv`:** independent golden model + cocotb; 15,000 randomized accepted/completed transactions; 73/73 corrected coverage bins |
| **3. Formal verification and mutation benchmarks** | Meaningful properties and controlled RTL mutations | **Complete:** Phase 3A.1–3A.3 formal verification **43/43 tasks PASS, 0 validation errors** — FIFO, top, payload integrity via Strategy C; Phase 3B mutation benchmark **10 eligible + E01 equivalent control**, simulation **9/10**, formal **10/10**; `v0.3.0-formal` at `2dc1f95`, `v0.3.1-mutation-benchmark` at `9978ff3` |
| **4. AI-assisted diagnosis and repair** | Automated repair loop evaluated against baselines and a protected holdout | **Complete for Phase 4 on `main` at `4350e20`:** annotated `v0.4.0-ai-repair`; live DeepSeek API baseline **0/10 → one-shot 6/10 → iterative 9/10**, estimated $0.0338; unseen holdout not evaluated |
| **5. Synthesis, timing, experiments, release** | Reproducible PPA analysis, final experiments, documentation, release | **Complete:** Yosys + Nangate45 + OpenSTA **3.2.0**; mapped top area **2,697.5–3,238.6 µm²**, **500 MHz ≤ Fmax < 666.7 MHz** pre-layout; all 30 timing points measured; project MIT licensed and final milestone `v1.0.0-mvp` |

Phase 0 evidence is summarized in [PHASE0_REPORT.md](PHASE0_REPORT.md); Phase 1
evidence is in [PHASE1_REPORT.md](PHASE1_REPORT.md); Phase 2 acceptance
evidence is in [PHASE2_REPORT.md](PHASE2_REPORT.md) and
[PHASE2_REVIEW.md](PHASE2_REVIEW.md), and
[reports/phase2/](../reports/phase2/README.md). Phase 3A.1 FIFO formal
evidence is in [PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md) and
[reports/phase3a/fifo/](../reports/phase3a/fifo/README.md); Phase 3A.2
top-level evidence is in
[PHASE3A_TOP_REPORT.md](PHASE3A_TOP_REPORT.md) and
[reports/phase3a/top/](../reports/phase3a/top/README.md); Phase 3A.3 Stage B
evidence is in [PHASE3A_INTEGRITY_REPORT.md](PHASE3A_INTEGRITY_REPORT.md) and
[reports/phase3a/integrity/](../reports/phase3a/integrity/README.md). The workflow is
defined in [.github/workflows/ci.yml](../.github/workflows/ci.yml). Hosted CI
results are claimed only where separately observed and recorded: Phase 3A.1
feature Run #10 and main Run #11 passed all three jobs; Phase 3A.2 main Run #13
passed all four jobs. Phase 3A.3 was committed, fast-forward merged, and
validated by main-branch Run #16 (`52384983801`) with all eight jobs; the
annotated milestone is `v0.3.0-formal`. Phase 3B was approved, merged, passed
main CI Run #19 (`52424127099`), and frozen as annotated
`v0.3.1-mutation-benchmark` at `9978ff3`. Phase 4 results were merged at
`4350e20`, passed main CI Run #25, and frozen as annotated `v0.4.0-ai-repair`.
Phase 5 is complete for the MVP: real mapped Nangate45 area and real OpenSTA
3.2.0 timing were produced by Linux Run #5 (`52833461019`) at `ad2d444`.
Final release is `v1.0.0-mvp`. Unseen holdout remains not evaluated.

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
2026-12-23. D-08 Option A (Nangate45 + OpenSTA) was approved for Phase 5.
Phase 2's review corrections
(DV-01–DV-04) were applied and local acceptance is frozen as
`v0.2.0-functional-dv`. Phase 3A.1 was the first authorised Phase 3 subset:
FIFO formal verification. It is approved, committed as `ce91d8b…`, merged to
`main`, and hosted-CI validated (Run #10 feature and Run #11 main).
Phase 3A.2 was approved, fast-forward merged to `main`, and validated by
main-branch Run #13. Phase 3A.3 was approved, merged, passed main Run #16,
and frozen as `v0.3.0-formal`. Phase 3B is approved, merged, passed main CI
Run #19 and frozen as `v0.3.1-mutation-benchmark`. Phase 4 results are merged
at `4350e20`, passed main CI Run #25, and frozen as annotated
`v0.4.0-ai-repair`; its first live DeepSeek benchmark (baseline 0/10, one-shot
6/10, iterative 9/10; estimated $0.0338; public full acceptance) is complete
for that public run. Unseen holdout H01–H04 is not evaluated. Phase 5 is
complete for the MVP with real mapped Nangate45 area and OpenSTA 3.2.0 timing;
final release is `v1.0.0-mvp`.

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

**Phase 3A.1 final status:** FIFO-only safety formal verification was
approved after independent review, committed as `ce91d8b…`, fast-forward
merged into `main`, and validated by new main-branch GitHub Actions Run #11.
F01–F08 and S01–S12 were proven for `DATA_WIDTH=18`, depths 1, 3, and 4; all
17 cover labels at all depths (51 configuration-specific goals) were reached,
with 40 current VCD witnesses. The original 32-trace v1 set is preserved as
historical evidence. Phase 3A.2 is approved and merged; Phase 3A.3 is approved,
merged, passed main Run #16, and frozen in `v0.3.0-formal`. Phase 3B is
approved, merged, hosted-CI validated and frozen as
`v0.3.1-mutation-benchmark`. See
[PHASE3A_FIFO_REVIEW.md](PHASE3A_FIFO_REVIEW.md),
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md), and
[reports/phase3a/fifo/results.json](../reports/phase3a/fifo/results.json).

**Phase 3A.2 final status:** the actual
`dot_product_top` and its
child modules are covered by T01–T10 and TS01–TS12 at `FIFO_DEPTH` 1, 3 and 4,
with separate conditional timing tasks. The complete local 15-task run,
covers, evidence validation, regressions and independent-review ZIP are
recorded in [PHASE3A_TOP_REPORT.md](PHASE3A_TOP_REPORT.md) and the
CONDITIONAL-PASS findings and corrections in
[PHASE3A_TOP_REVIEW.md](PHASE3A_TOP_REVIEW.md). The corrected work was
approved, fast-forward merged to `main` at `6a83821`, and validated by
main-branch Run #13 (`52219208842`); it does not itself claim arithmetic
equivalence or FIFO data ordering.

**Phase 3A.3 final status:** approved, fast-forward merged, and validated by
main-branch Run #16 (`52384983801`) with all eight jobs and 43/43 formal tasks.
The annotated milestone `v0.3.0-formal` peels to `2dc1f95`. Strategy C proved
payload ordering and end-to-end arithmetic identity: 19/19 tasks, zero
validation errors, 42 per-goal curated cover VCDs. Details are in
[PHASE3A_INTEGRITY_REPORT.md](PHASE3A_INTEGRITY_REPORT.md) and
[reports/phase3a/integrity/](../reports/phase3a/integrity/README.md). Strategy M
remains an exploratory timed-out probe, not a gate.

**Phase 3B Stage B status (2026-12-28, local):** pending independent review.
Ten eligible single-edit mutants M01–M10 plus explicitly equivalent E01 exercise
the full catalog, isolated simulation, targeted formal, witness, manifest and
validator paths. Results are simulation 9/10, formal 10/10, combined 10/10;
M10 receives no simulation kill credit for `testbench_infrastructure_error`.
Ten curated CEX VCDs and 12 manifest entries are under
[reports/phase3b/](../reports/phase3b/README.md); design and limits are in
[PHASE3B_MUTATION_REPORT.md](PHASE3B_MUTATION_REPORT.md). No commit; optional
workflow is manual-only and required `ci.yml` is unchanged.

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

**Phase 4 first live benchmark — completed, approved, merged and tagged `v0.4.0-ai-repair`:**
run `phase4-deepseek-chat`, requested model `deepseek-chat`, returned snapshot
`deepseek-flash`, acceptance level `full`. Baseline zero-edit was 0/10; one-shot
was 6/10; feedback iterative (K=3) was 9/10. E01 was excluded: baseline
unchanged/passed, one-shot `patch_apply_failed`, iterative `perturbed_and_passed`.
Estimated total cost $0.0338415 at planning rates (not an invoice); model
generation wall 46.462 s of 1,404.285 s whole-run wall. Full evidence and
limitations are in [PHASE4_REPAIR_REPORT.md](PHASE4_REPAIR_REPORT.md) and
[reports/phase4/deepseek_chat/](../reports/phase4/deepseek_chat/README.md).
No unseen holdout H01–H04 has been evaluated. Phase 5 is complete.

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

**Phase 5 completion status:** D-08 Option A is approved and complete. Pinned
Nangate45 typical Liberty (`8d540a4d…`, 0.798 µm² NAND2_X1) was mapped with
Yosys 0.72+113 and ABC 1.01. Top mapped area at FIFO_DEPTH 1/3/4 is
**2,697.506 / 3,059.532 / 3,238.550 µm²** (**3,380.333 / 3,834.000 /
4,058.333 GE**). OpenSTA **3.2.0** (pinned source
`f62d2fb3918d1cb31e0ac0d30d20f09a652e05a3`) ran the full 10-period sweep for
all three top depths on Linux: [workflow Run #5 (`52833461019`)](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52833461019).
All depths meet **10.0 ns**; 2.0 ns passes and 1.5 ns fails, giving measured
**500 MHz ≤ Fmax < 666.667 MHz**. The worst path is `rst_n` → `in_ready`,
7/8/8 mapped library-cell stages. Under the assumed 0.20*T input, 0.20*T output
and 0.05*T uncertainty budget, slack follows the exact `0.55*T` slope; actual
path delays are 0.941892 / 0.915247 / 0.944458 ns. Internal register-to-register
arithmetic paths could become tighter if IO delays were reduced or registered;
report_checks did not measure those as the worst path. Full sweep tables,
provenance, insight and limits are in
[PHASE5_SYNTHESIS_REPORT.md](PHASE5_SYNTHESIS_REPORT.md),
[reports/phase5/](../reports/phase5/README.md) and
[learning note](learning/phase-05-synthesis-sta.md). Pre-layout only: no P&R,
extracted RC, CTS/skew, SI, hold/multi-corner signoff or power claims. MIT
License. Final milestone: `v1.0.0-mvp`.

## Future MVP acceptance criteria mapped to phases

| Future criterion | Main phase | Status now |
| --- | --- | --- |
| Synthesizable, functionally correct accelerator RTL | 1, 2, 5 | **Met for the pre-layout MVP:** frozen RTL unchanged; Phases 1–4 verified; real Nangate45 mapped synthesis and OpenSTA timing at all top depths, all meeting 10 ns; not physical signoff |
| Bit-accurate reference model | 2 | **Met for Phase 2** — independent Python model, 49 unit tests |
| At least 1,000 accepted randomized transactions across multiple seeds | 2 | **Met** — 15,000 accepted and completed (3 depths x 5 seeds x 1,000) |
| Directed arithmetic and protocol boundary tests | 1, 2 | **Met** — Phase 1 26 checks and Phase 2 directed cocotb scenarios |
| At least six meaningful formal properties | 3 | **Met for Phases 3A.1–3A.3** — FIFO F01–F08, top-level T01–T10, and Strategy C payload-ordering/integrity (19 tasks) proved at approved depths and hosted-CI validated; frozen as `v0.3.0-formal` |
| At least six meaningful RTL mutations | 3 | **Met for Phase 3B** — 10 eligible single-edit mutants plus E01 equivalent control, approved, merged, hosted-CI validated and frozen as `v0.3.1-mutation-benchmark` |
| Independent holdout verification | 4 | **Not met** — H01–H04 not created/evaluated; no holdout outcome in the first live benchmark |
| Automated AI repair experiments | 4 | **Complete for the first public Phase 4 run** — merged at `4350e20`, annotated `v0.4.0-ai-repair`; baseline 0/10, one-shot 6/10, iterative 9/10 on ten public dev mutants; single run, no unseen holdout |
| Synthesis and timing reports with documented assumptions | 5 | **Met for the pre-layout MVP:** real Nangate45 mapped area/counts and 30 OpenSTA 3.2.0 sweep points; WNS/TNS/worst slack; measured 500–666.667 MHz Fmax bracket; assumptions and non-claims documented; no power/physical signoff |
| Reproducible CI and experiment results | All phases | **Met for the MVP record:** final main CI and opt-in Linux OpenSTA Run #5 passed; paid-model AI run remains one public-dev experiment (no independent hosted re-run or holdout) |

These are acceptance targets for the completed MVP, not a claim that every
row is complete. Phase 1 evidence is scoped in
[PHASE1_REPORT.md](PHASE1_REPORT.md), Phase 2 evidence in
[PHASE2_REPORT.md](PHASE2_REPORT.md), Phase 3A.1 FIFO formal evidence in
[PHASE3A_FIFO_REPORT.md](PHASE3A_FIFO_REPORT.md), Phase 3A.2 evidence in
[PHASE3A_TOP_REPORT.md](PHASE3A_TOP_REPORT.md), Phase 3A.3 evidence in
[PHASE3A_INTEGRITY_REPORT.md](PHASE3A_INTEGRITY_REPORT.md), Phase 3B evidence
in [PHASE3B_MUTATION_REPORT.md](PHASE3B_MUTATION_REPORT.md), and Phase 4 live
evidence in [PHASE4_REPAIR_REPORT.md](PHASE4_REPAIR_REPORT.md).
The independent holdout H01–H04 remains unevaluated, and physical signoff,
power, and generalizable AI repair claims are outside this MVP record.
Final Phase 5 evidence is in
[PHASE5_SYNTHESIS_REPORT.md](PHASE5_SYNTHESIS_REPORT.md).

## Phase 6 — ASIC feasibility, wrapper DV, and wrapper formal

**Phase 6A closure (owner-approved):** Stage A and Stage B explored a Tiny
Tapeout 24-pin feasibility wrapper under `asic/` and completed two real
Dockerized LibreLane hardening runs (SKY130 HD 1x2 and IHP SG13G2 1x2 at
20 ns). Independent review returned UNCONDITIONAL PASS. The owner approved
and froze **D-09 as `D-09-A4` ("keep it simple")**: Variant A, pure 8-bit
synchronous byte bridge, no BIST, `ena`-qualified `wr_ready`/`rd_valid`,
constant `uio_oe = 8'b1111_1100`, X-safe output mask, `FIFO_DEPTH=4`, and the
measured six-frame serial-host saturation limit. **D-10 is APPROVED and
FROZEN as H-03**: IHP SG13G2 1x2 primary, SKY130 HD 1x2 as an un-frozen
fallback only, at 20 ns / 50 MHz, with `PL_RESIZER_HOLD_SLACK_MARGIN=0.3`,
`GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`, and `PL_TARGET_DENSITY_PCT=60`.
H-03 hardening run `53237875009` and OpenSTA sweep `53239465924` (GDS SHA-256
`0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a`) and the
B-02/H-03/H-04/H-01 bracket are recorded in
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md). Evidence:
`reports/asic/phase6a/`.

**Phase 6B (complete on `phase6b-wrapper-dv-formal`; awaiting independent
review, not merged):** the authoritative D-09-A4 contract is
[ASIC_SPEC.md](ASIC_SPEC.md). The promoted wrapper
`asic/rtl/tt_um_wenda_siliconpilot.sv` is byte-identical to the reviewed
Phase 6A Variant A source (SHA-256
`3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`). Pin-level
cocotb DV passed five directed scenarios (arithmetic extremes and byte-2 sign
extension, mid-frame reset after 1–7 bytes, busy write rejection, `ena == 0`
isolation, and six-frame saturation) plus four deterministic seeds with
2,600 completed frames each: **10,400 completed random transactions** with
zero arithmetic, ordering, protocol, or X-state errors. Wrapper formal
reached **33 proved assertions** and **15/15 cover witnesses** (BMC depth 48,
unbounded k-induction proof, cover depth 160) with the promoted wrapper and
the untouched frozen core. Evidence:
[PHASE6B_WRAPPER_REPORT.md](PHASE6B_WRAPPER_REPORT.md) and
`reports/asic/phase6b/`. **D-10 is frozen as H-03** and Phase 6B is not merged into
`main`.

**Phase 6C signoff:** the frozen H-03 GDS passed zero-delay post-route GLS and
all three SDF functional corners, with the strict SDF annotation gate
remaining non-clean (10 unannotated constant tie-cell outputs; Icarus 13.0
lacks SDF `TIMINGCHECK`). The primary KLayout DRC and antenna checks are clean;
six global metal-density items remain pending chip-level dummy fill at shuttle
integration. See [PHASE6C_SIGNOFF_REPORT.md](PHASE6C_SIGNOFF_REPORT.md) for
the full evidence and non-claims.
