# SiliconPilot-V

**A hardware-first RTL engineering project and hands-on learning platform.**

SiliconPilot-V is built around a real, synthesizable digital accelerator: a
four-lane signed INT8 streaming dot-product engine. RTL design, computer
architecture, functional and formal verification, synthesis, timing analysis,
and reproducible experiments are the primary work. AI-assisted RTL diagnosis
and repair are a later, secondary differentiator built on that foundation.

> **Release status: SiliconPilot-V `v1.0.0-mvp` — all five phases complete on `main`.**
>
> - **Phase 1 — RTL:** frozen four-module accelerator; RTL SHA-256 values stayed unchanged through every later phase.
> - **Phase 2 — Functional verification:** independent golden model + cocotb; **15,000** randomized accepted/completed transactions and **73/73** corrected coverage bins.
> - **Phase 3A — Formal verification:** **43/43 tasks PASS**, **0 validation errors** — FIFO, top-level streaming/pipeline, and payload integrity via Strategy C.
> - **Phase 3B — Mutation benchmark:** **10 eligible mutants + E01 equivalent control**; simulation **9/10**, formal **10/10**.
> - **Phase 4 — AI-assisted RTL repair:** live DeepSeek API: baseline **0/10 → one-shot 6/10 → iterative 9/10**; estimated total **$0.0338**; unseen holdout not evaluated.
> - **Phase 5 — Synthesis & STA:** Yosys + Nangate45 + OpenSTA **3.2.0**: top area **2,697.5–3,238.6 µm²**; **500 MHz ≤ Fmax < 666.7 MHz** pre-layout, meeting **10.0 ns** at all three FIFO depths.
> - **License:** **MIT** (`LICENSE`, Copyright (c) 2026 Wenda Lou).
>
> These are real measured results with explicit scope: Phase 4 is one public-dev run (no holdout); Phase 5 is pre-layout, ideal-clock cell-area/timing with assumed I/O constraints, **not** P&R, extracted-RC, CTS/SI/hold signoff, power, or silicon readiness. See [PHASE5_SYNTHESIS_REPORT.md](docs/PHASE5_SYNTHESIS_REPORT.md) and [the roadmap](docs/ROADMAP.md).

Preserved milestone tags: `v0.1.0-rtl-baseline`, `v0.2.0-functional-dv`, `v0.3.0-formal`, `v0.3.1-mutation-benchmark`, `v0.4.0-ai-repair`, and this final `v1.0.0-mvp`. Earlier reports remain linked below and in the roadmap.

## Project objective

The project should demonstrate strong conventional hardware engineering:

- synthesizable SystemVerilog and a clear digital microarchitecture;
- signed fixed-point arithmetic and pipelining;
- ready/valid streaming, synchronous FIFO behavior, and backpressure;
- directed, randomized, formal, and independent holdout verification;
- synthesis and static timing analysis with stated assumptions; and
- reproducible engineering experiments, including measured AI repair work.

The target MVP completion date is **March 2027**. The schedule is flexible and
does not override engineering quality.

## Approved and implemented Phase 1 design

D-01 through D-07 were approved by the project owner on 2026-12-23. D-08
Option A (Nangate45 typical + OpenSTA) was approved for Phase 5 and completed
with the pre-layout constraints documented in the Phase 5 report.

- 64-bit packed input: four signed `x` bytes in `in_data[31:0]` followed by
  four signed `w` bytes in `in_data[63:32]`, lane `i` at byte `8*i`.
- Four signed INT8 multipliers and a two-stage compute pipeline:
  registered signed 16-bit products, then a balanced adder tree with signed
  17-bit pair sums and a registered signed 18-bit result.
- Signed 18-bit full-precision output; no saturation, truncation, or `tlast`.
- Ready/valid handshakes with global stall of the two compute stages and an
  independent synchronous output FIFO, default depth 4.
- Active-low synchronous reset that flushes all in-flight transactions.
- Fixed four-lane architecture; the reusable FIFO has parameterized data
  width and depth, supporting depth 1 and positive non-power-of-two depths.
- Exact handshake latency of **3 clock cycles**; `out_valid` first appears
  **2 cycles** after input acceptance; the no-backpressure initiation
  interval is **1 cycle**.

Exact ports, packing, timing behavior, and reset/FIFO contracts are in
[SPEC.md](docs/SPEC.md); implementation rationale and module descriptions are
in [ARCHITECTURE.md](docs/ARCHITECTURE.md). Asynchronous FIFOs, multi-clock
CDC, full AXI integration, systolic arrays, and complex multi-agent systems
remain outside the MVP.

## Status at a glance

| Area | Current status | Evidence or next gate |
| --- | --- | --- |
| Repository and documentation | **Complete five-phase MVP:** `v1.0.0-mvp` at final green `main`; prior milestones `v0.1.0`–`v0.4.0` preserved; MIT licensed | [PHASE5_SYNTHESIS_REPORT.md](docs/PHASE5_SYNTHESIS_REPORT.md), [PHASE4_REPAIR_REPORT.md](docs/PHASE4_REPAIR_REPORT.md), [ROADMAP.md](docs/ROADMAP.md) |
| Local EDA environment | Persistent hash-pinned `.tools` environment on this host | [DEVELOPMENT.md](docs/DEVELOPMENT.md), [toolchain.json](toolchain.json) |
| Accelerator RTL | Frozen four-module baseline; SHA-256 values unchanged through final Phase 5 release (mutants and LLM scratch edits never altered frozen RTL) | [PHASE5_SYNTHESIS_REPORT.md](docs/PHASE5_SYNTHESIS_REPORT.md), [PHASE4_REPAIR_REPORT.md](docs/PHASE4_REPAIR_REPORT.md), [PHASE3A_INTEGRITY_REPORT.md](docs/PHASE3A_INTEGRITY_REPORT.md) |
| Phase 1 directed verification | 26/26 checks pass | [PHASE1_REPORT.md](docs/PHASE1_REPORT.md) |
| Independent golden model | Implemented; 49 unit tests pass | [reference/README.md](reference/README.md) |
| Phase 2 functional verification | **Approved and frozen:** local PASS with 15,000 randomized accepted/completed transactions, 73/73 corrected coverage bins, directed/performance/reset and 6 black-box-only runs pass | [reports/phase2/README.md](reports/phase2/README.md), [regression_results.json](reports/phase2/regression_results.json), [PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) |
| Phase 3A.1 FIFO formal verification | **Approved, merged, and main CI Run #11 PASS:** F01–F08 plus S01–S12 proven at depths 1/3/4 (width 18); all 51 cover goals reached; 40 VCD witnesses | [PHASE3A_FIFO_REVIEW.md](docs/PHASE3A_FIFO_REVIEW.md), [PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md), [results.json](reports/phase3a/fifo/results.json) |
| Phase 3A.2 top-level formal verification | **Approved, merged to `main`, and main CI Run #13 (`52219208842`) PASS:** all four jobs, all 15 formal tasks, zero validation errors; 84/84 cover goals, 64 unique VCDs | [PHASE3A_TOP_REPORT.md](docs/PHASE3A_TOP_REPORT.md), [PHASE3A_TOP_REVIEW.md](docs/PHASE3A_TOP_REVIEW.md), [results.json](reports/phase3a/top/results.json) |
| Phase 3A.3 payload integrity and ordering | **Approved, merged, and main CI Run #16 (`52384983801`) PASS:** all eight jobs, 43/43 total formal tasks, zero validation errors; `v0.3.0-formal` frozen | [PHASE3A_INTEGRITY_REPORT.md](docs/PHASE3A_INTEGRITY_REPORT.md), [results.json](reports/phase3a/integrity/results.json), [reports/phase3a/integrity/README.md](reports/phase3a/integrity/README.md) |
| Phase 3B mutation benchmark | **Approved, merged, and main CI Run #19 (`52424127099`) PASS; frozen as `v0.3.1-mutation-benchmark`:** 10 eligible + E01 equivalent control; simulation 9/10, formal 10/10, combined 10/10; 10 CEX VCDs | [PHASE3B_MUTATION_REPORT.md](docs/PHASE3B_MUTATION_REPORT.md), [reports/phase3b/README.md](reports/phase3b/README.md), [results.json](reports/phase3b/results.json) |
| AI-assisted repair (Phase 4) | **Complete on `main` at `4350e20`, tagged `v0.4.0-ai-repair`, main CI Run #25 PASS:** first live DeepSeek benchmark baseline 0/10, one-shot 6/10, iterative 9/10; full public acceptance; est. $0.0338; **no holdout evaluated** | [PHASE4_REPAIR_REPORT.md](docs/PHASE4_REPAIR_REPORT.md), [reports/phase4/deepseek_chat/README.md](reports/phase4/deepseek_chat/README.md) |
| Phase 5 synthesis and STA | **Complete — real pre-layout mapped evidence:** Nangate45 top area 2,697.506 / 3,059.532 / 3,238.550 µm²; OpenSTA 3.2.0 sweeps all three top depths; all meet 10.0 ns; **500 MHz ≤ Fmax < 666.7 MHz**; 30 measured points, WNS/TNS/worst slack reported | [PHASE5_SYNTHESIS_REPORT.md](docs/PHASE5_SYNTHESIS_REPORT.md), [reports/phase5/README.md](reports/phase5/README.md), [results.json](reports/phase5/results.json) |

The Phase 1 directed tests and Phase 2 cocotb tests are public development
evidence, not formal proof, RTL code coverage, independent holdout, or timing
signoff. The Verilator baseline remains the lint/elaboration tool; cocotb RTL
simulation uses Icarus because native Windows cocotb+Verilator is unsupported
in the pinned environment (see [PHASE1_REVIEW.md](docs/PHASE1_REVIEW.md)).

## Repository map

```text
.
├── README.md                  Project overview and current status
├── docs/                      Specification, architecture, roadmap, development guide
│   ├── PHASE0_REPORT.md       Historical Phase 0 audit and review handoff
│   ├── PHASE1_REPORT.md       Phase 1 implementation and directed evidence
│   ├── PHASE1_REVIEW.md       Independent review and preflight audit
│   ├── PHASE2_REPORT.md       Phase 2 implementation, results, and limitations
│   ├── PHASE2_REVIEW.md       Review findings DV-01–DV-04, corrections, revalidation
│   ├── PHASE3A_FIFO_REPORT.md FIFO formal environment, proof/cover results and limits
│   ├── PHASE3A_FIFO_REVIEW.md Review FV-01–FV-03 disposition and corrected revalidation
│   ├── PHASE3A_TOP_REPORT.md  Top-level T01–T10/TS01–TS12, timing, evidence and limits
│   ├── PHASE3A_TOP_REVIEW.md  Conditional-PASS findings FV-04–FV-06 and corrected revalidation
│   ├── PHASE3A_INTEGRITY_PLAN.md    Approved Strategy C integrity design and Stage A cost probes
│   ├── PHASE3A_INTEGRITY_REPORT.md  Stage B payload integrity/order proof report and evidence
│   ├── learning/              Worked learning notes, including Phases 3A.1–3A.3
│   └── archive/               Superseded proposal, retained for history
├── rtl/                       Frozen approved synthesizable RTL
├── reference/                 Independent Python golden model and package
├── verification/              Cocotb framework, unit tests, Phase 1 tests, smoke
├── formal/fifo/               Phase 3A.1 FIFO formal wrapper, sby tasks, docs
├── formal/top/                Phase 3A.2 actual-top safety/timing harness and automation
├── formal/integrity/          Phase 3A.3 FIFO ordering, comb proof, cutpoint transport, validator
├── synthesis/                 Phase 5 mapped synthesis templates, OpenSTA TCL, provenance
├── benchmarks/                Phase 3B RTL mutation benchmark and catalog
├── holdout/                   Reserved independent holdout policy
├── agent/                     Phase 4 AI diagnosis/repair harness and adapters
├── experiments/               Future reproducible experiment definitions
├── reports/                   Phase 1/2 and Phase 3A.1/3A.2/3A.3 curated evidence
├── scripts/                   Setup, environment, RTL validation, runners, checks
├── toolchain.json             Pinned Windows EDA archives and SHA-256 digests
├── .github/workflows/ci.yml   Python/EDA, Phase 1/2, formal FIFO/top and four integrity shard jobs
├── .github/workflows/synthesis-sta.yml  Opt-in Linux mapped synthesis/OpenSTA sweep (manual only)
├── Makefile                   Task runner for Linux, WSL, and CI
├── pyproject.toml             Pytest configuration
└── requirements-dev.txt       Pinned Python development dependencies
```

`.tools/` is the ignored persistent local toolchain directory. Downloaded
vendor libraries and build tools are not committed. The project uses the MIT
License; see [LICENSE](LICENSE).

## Start with these documents

| Document | Purpose |
| --- | --- |
| [docs/SPEC.md](docs/SPEC.md) | Normative approved hardware contract: ports, arithmetic, FIFO/reset rules, latency, II |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Approved microarchitecture, module responsibilities, control signals, rationale |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase 0–5 sequence, evidence required at each gate, and target date |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Pinned toolchain setup, task runner, verification commands, conventions, CI |
| [docs/PHASE1_REVIEW.md](docs/PHASE1_REVIEW.md) | Independent static-review dispositions R-01–R-07 and testbench source audit |
| [docs/PHASE2_REPORT.md](docs/PHASE2_REPORT.md) | Phase 2 verdict, architecture, results, accounting, coverage, limitations, review checklist |
| [docs/PHASE2_REVIEW.md](docs/PHASE2_REVIEW.md) | Independent review findings, DV-01–DV-04 correction evidence, coverage delta, final local verdict |
| [docs/PHASE3A_FIFO_REPORT.md](docs/PHASE3A_FIFO_REPORT.md) | Phase 3A.1 FIFO formal verdict, assumptions, F01–F08/S01–S12 proof results, covers, witnesses, validation and limits |
| [docs/PHASE3A_FIFO_REVIEW.md](docs/PHASE3A_FIFO_REVIEW.md) | Phase 3A.1 review findings FV-01–FV-03, correction details, and corrected local revalidation results |
| [docs/PHASE3A_TOP_REPORT.md](docs/PHASE3A_TOP_REPORT.md) | Phase 3A.2 local actual-top formal report: property matrix, proofs, covers, regressions, evidence and limitations |
| [docs/PHASE3A_TOP_REVIEW.md](docs/PHASE3A_TOP_REVIEW.md) | Phase 3A.2 independent review corrections: FV-04 witness completeness, FV-05 cover semantics, FV-06 per-property XML validation and revalidation |
| [docs/PHASE3A_INTEGRITY_PLAN.md](docs/PHASE3A_INTEGRITY_PLAN.md) | Phase 3A.3 approved Strategy C design, soundness composition, covers, measured Stage A costs and risks |
| [docs/PHASE3A_INTEGRITY_REPORT.md](docs/PHASE3A_INTEGRITY_REPORT.md) | Phase 3A.3 Stage B payload integrity/order results, validator, evidence, sensitivity sanity checks and limits |
| [docs/learning/phase-02-functional-verification.md](docs/learning/phase-02-functional-verification.md) | Worked explanation of golden model, cocotb scheduling, driver/monitor/scoreboard, coverage, and failure reproduction |
| [docs/learning/phase-03a-fifo-formal.md](docs/learning/phase-03a-fifo-formal.md) | Worked explanation of assertions/assumptions/covers, BMC, k-induction, strengthening invariants, vacuity and solver limits |
| [docs/learning/phase-03a-top-formal.md](docs/learning/phase-03a-top-formal.md) | Ghost accounting, why it is not data ordering, stalls/recovery, conditional timing, sampled edges, induction and counterexample reading |
| [docs/learning/phase-03a3-integrity.md](docs/learning/phase-03a3-integrity.md) | Symbolic single-transaction tracking, location mapping, cutpoint composition, and why BMC sits beside induction |
| [reports/phase2/README.md](reports/phase2/README.md) | Phase 2 evidence tables, per-seed results, coverage, performance, and reproduction commands |
| [reports/phase3a/fifo/README.md](reports/phase3a/fifo/README.md) | Phase 3A.1 formal task table, runtime, cover steps, witness index and reproduced commands |
| [reports/phase3a/top/README.md](reports/phase3a/top/README.md) | Phase 3A.2 formal task table, runtime, cover/witness index, evidence validation and reproduction |
| [reports/phase3a/integrity/README.md](reports/phase3a/integrity/README.md) | Phase 3A.3 task table, curated cover VCDs, evidence manifest and telemetry index |
| [docs/learning/README.md](docs/learning/README.md) | Learning contract and index of worked notes |

The previous proposal is retained as a **non-authoritative** historical
document at [docs/archive/proposal-v0.md](docs/archive/proposal-v0.md).

## Quick development checks

Linux/WSL with the pinned OSS CAD Suite tools on `PATH`:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements-dev.txt
make check
make phase1-check
make phase2-smoke
make phase2-check
make formal-fifo-check
make formal-top-check
```

Windows PowerShell, using the hash-pinned `.tools` environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement requirements-dev.txt
.\.venv\Scripts\python.exe scripts\setup_eda.py
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\run_phase1_tests.py
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --quick
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --full
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
.\.venv\Scripts\python.exe scripts\run_phase3a_top_formal.py --all
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job all
```

`run_phase2_tests.py --quick` runs the unit gates and a short cocotb random
smoke. `--full` runs the acceptance regression: 49 golden-model tests, 10
scoreboard self-tests, 8 coverage-semantics tests, 34 runner-validation tests,
Phase 1 26 checks, 15 white-box directed cocotb runs, 15 reset-free
randomized runs (3 depths × 5 seeds × 1,000 accepted), six extra randomized
reset runs, six black-box-only portability runs, and the corrected 73-bin
coverage gate.

`run_phase3a_fifo_formal.py --mode {bmc,prove,cover,all}` runs the FIFO
formal task matrix through `sby` and emits structured, fail-closed evidence;
`all` is the Phase 3A.1 formal closure command. Its 29 synthetic validation
tests also run as part of `python -m pytest`.

`run_phase3a_top_formal.py --all` is the Phase 3A.2 top-level closure command;
`--baseline-check` verifies the approved baseline and immutable tag evidence.
Its automated validation tests run as part of `python -m pytest`.

`run_phase3a_integrity_formal.py --job {comb,d1,d3,d4,all}` runs the approved
Phase 3A.3 Strategy C integrity gate (standalone comb proof, FIFO ordering
lemma and cutpoint transport per depth); `all` also curates the 42 per-goal
cover VCDs and `SHA256SUMS.txt`. `--baseline-check` verifies the merged
Phase 3A.2 baseline, frozen RTL and immutable tags; `--validate-only`
revalidates curated results and hashes without solvers. Its synthetic negative
validator tests run as part of `python -m pytest`.

`python scripts/run_phase3b_mutations.py --baseline-check` verifies the frozen
`v0.3.0-formal` base/tags/RTL hashes; `--job all` runs the isolated mutation
matrix, curates witnesses/results/manifest under `reports/phase3b/`, and
self-validates; `--validate-only` rechecks all rules without solvers. Its 30
validator tests run in `python -m pytest`. The optional workflow
`.github/workflows/mutation-benchmark.yml` is manual-only and is not part of
required push CI.

Phase 4's local report and curated run snapshot are
[PHASE4_REPAIR_REPORT.md](docs/PHASE4_REPAIR_REPORT.md) and
[reports/phase4/deepseek_chat/README.md](reports/phase4/deepseek_chat/README.md).
The full benchmark command (only after locally exporting the provider
credential; never paste it into chat) is
`python scripts/run_phase4_repair.py --backend deepseek --model deepseek-chat --arm all --tasks public --acceptance-level full --max-cost-usd 2.00 --run-id phase4-full-benchmark`.
The numbers above are from run `phase4-deepseek-chat`, whose recorded API
snapshot was `deepseek-flash`; estimated costs are planning estimates, not a
vendor invoice.

Phase 5's final real pre-layout Nangate45 + OpenSTA 3.2.0 results are in
[PHASE5_SYNTHESIS_REPORT.md](docs/PHASE5_SYNTHESIS_REPORT.md) and
[reports/phase5/README.md](reports/phase5/README.md). The Linux
[synthesis-sta workflow](.github/workflows/synthesis-sta.yml) was dispatched
manually as [Run #5 (`52833461019`)](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52833461019)
and succeeded, producing all 30 sweep points. Top depths 1/3/4 map to
2,697.506 / 3,059.532 / 3,238.550 µm² (3,380.333 / 3,834.000 / 4,058.333 GE);
all meet 10.0 ns, with measured bracket 500 MHz ≤ Fmax < 666.667 MHz. The
critical path is the combinational I/O path `rst_n` → `in_ready` (7/8/8
library-cell stages) under the assumed `0.20*T` I/O delays and `0.05*T`
uncertainty. The report explains the exact `0.55*T` slack slope and why
register-to-register arithmetic paths could become limiting if I/O delays were
reduced or registered. The Liberty is installed only under ignored
`.tools/nangate45/`; hashes and source/license provenance are recorded in
[synthesis/library_provenance.json](synthesis/library_provenance.json).
Re-run locally with `python scripts/run_phase5_synthesis.py --baseline-check`,
`--job all` (Linux OpenSTA required for timing), and `--validate-only`.
These results are pre-layout with no extracted RC, P&R, CTS/skew, SI, hold,
multi-corner, or power signoff. Project license: MIT.

Single-case reproduction, for example:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only random-regression --depth 4 --seed 5519 --accepted 1000
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only directed-reset --depth 3 --waves
.\.venv\Scripts\python.exe scripts\run_phase2_tests.py --only blackbox-streaming --depth 4
```

Generated logs/build products and failure artifacts stay in ignored
`reports/generated/phase2/`; curated JSON and evidence summaries are in
`reports/phase2/`. `make phase2-repro DEPTH=3 SEED=2207 SCENARIO=random-regression`
is the task-runner single-case form.

## Status language and working rules

Documents distinguish **proposed** requirements, **approved** decisions,
**implemented** functionality, **verified** functionality, and **future**
work. A design is not approved until recorded in the specification or
architecture decision log after human review. Passing a tool probe, lint run,
directed test, or constrained-random regression is not formal proof or full
verification closure.

D-01 through D-07 are approved and implemented in Phase 1. D-08 Option A
(Nangate45 + OpenSTA) was approved for Phase 5. Phase 2 passed local
functional verification and is frozen as `v0.2.0-functional-dv`. Phases
3A.1–3A.3 are approved, merged and hosted-CI validated; `v0.3.0-formal` is the
formal milestone and `v0.3.1-mutation-benchmark` is the Phase 3B milestone.
Phase 4 is approved, merged at `4350e20`, validated by main CI Run #25, and
frozen as annotated `v0.4.0-ai-repair`: first live DeepSeek benchmark baseline
0/10, one-shot 6/10, iterative 9/10, estimated $0.0338; unseen holdout was not
evaluated. Phase 5 is complete for the MVP: real mapped area and real OpenSTA
3.2.0 timing for top depths 1/3/4, all meeting 10.0 ns with bracket
500 MHz ≤ Fmax < 666.667 MHz pre-layout. The project is MIT licensed and the
five phases culminate in annotated tag `v1.0.0-mvp`. No physical signoff,
power, or independent holdout claim is made.

Phase 6A subsequently closed: independent review returned UNCONDITIONAL PASS,
and the owner approved and froze **D-09-A4** (Variant A pure synchronous byte
bridge, no BIST, `ena`-qualified ready/valid, X-safe output mask,
`FIFO_DEPTH=4`, six-frame serial-host saturation limit recorded). **D-10 is
APPROVED and FROZEN as H-03**: IHP SG13G2 1x2 primary, SKY130 HD 1x2 as an
un-frozen fallback only (slow-corner max-slew still open), at 20 ns / 50 MHz,
with `PL_RESIZER_HOLD_SLACK_MARGIN=0.3`, `GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`,
and `PL_TARGET_DENSITY_PCT=60`. H-03 hardening run `53237875009`, OpenSTA sweep
`53239465924`, and GDS SHA-256
`0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a` validate the
freeze; see [docs/PHASE6A_FEASIBILITY_REPORT.md](docs/PHASE6A_FEASIBILITY_REPORT.md)
for the closure addendum and B-02/H-03/H-04/H-01 bracket. Phase 6B wrapper
pin-level DV and wrapper formal evidence is complete on
`phase6b-wrapper-dv-formal` and awaits independent review; see
[docs/PHASE6B_WRAPPER_REPORT.md](docs/PHASE6B_WRAPPER_REPORT.md) and the frozen
[docs/ASIC_SPEC.md](docs/ASIC_SPEC.md). D-10 is frozen as H-03; Phase 6B is not
merged.

**Phase 6C signoff:** the frozen H-03 GDS passed zero-delay post-route GLS and
all three SDF functional corners, but the strict SDF annotation gate is not
clean (10 constant tie-cell outputs remain unannotated and Icarus 13.0 lacks
SDF `TIMINGCHECK`). The primary KLayout DRC and antenna checks are clean; six
global metal-density items remain pending chip-level dummy fill. See
[docs/PHASE6C_SIGNOFF_REPORT.md](docs/PHASE6C_SIGNOFF_REPORT.md) for evidence,
run links, and non-claims.

## License

MIT License — Copyright (c) 2026 Wenda Lou. See [LICENSE](LICENSE).
