> **Archived historical proposal — superseded in Phase 0 on 2026-12-23.**
>
> This file records the pre-reinitialization plan and is retained for context.
> It is **not authoritative** for scope, schedule, architecture, verification,
> or acceptance criteria. In particular, it is agent-first and six-week
> plan-oriented, and it assumes compile-time weights, INT16 saturation, and
> packet sidebands that are not part of the restarted proposed baseline.
> Current documents start at [README](../../README.md),
> [SPEC](../SPEC.md), [ARCHITECTURE](../ARCHITECTURE.md), and
> [ROADMAP](../ROADMAP.md). The text below is otherwise unchanged.

# SiliconPilot-V
## Verification-Grounded Agentic RTL Engineering Framework

**Project Proposal & Implementation Plan**

**Project Type:** Hardware Design × AI Agents × EDA Automation  
**Team:** 2 Undergraduate Engineers (Hardware/RTL + AI/ML)  
**Duration:** 6 Weeks (4-Week Minimum Viable Product)  
**Target Period:** Winter 2026–2027  
**Status:** Proposed — Not Yet Implemented

---

# Part I — Project Proposal

## 1. Executive Summary

SiliconPilot-V is an open-source, agent-assisted RTL engineering framework that integrates hardware simulation, formal verification, coverage analysis, automated bug repair, and synthesis-driven optimization into a unified workflow.

The project addresses a practical hardware engineering problem:

**Can an AI agent use real EDA feedback to identify, repair, and optimize RTL designs while preserving functional correctness?**

Instead of relying on an LLM to generate hardware code without verification, SiliconPilot-V uses deterministic verification tools to evaluate every proposed change.

The project consists of two primary components:

1. **A handwritten, synthesizable SystemVerilog streaming accelerator** serving as a realistic hardware design under test.
2. **An agentic verification and optimization framework** capable of executing EDA tools, interpreting failures, proposing modifications, and validating candidate solutions.

The final system will be evaluated against non-agent and one-shot LLM baselines using reproducible RTL mutation benchmarks and hardware implementation metrics.

## 2. Problem Statement

Traditional RTL development requires engineers to repeatedly perform simulation, debug failed waveforms, inspect assertions, modify RTL, and rerun verification.

These iterations can be time-consuming, particularly when failures involve interactions among pipelines, FIFO buffering, arithmetic operations, and flow-control protocols.

Existing AI-assisted hardware tools demonstrate promising RTL generation and optimization capabilities. However, generated modifications may introduce functional regressions, violate protocol semantics, or improve synthesis metrics by accidentally removing required functionality.

SiliconPilot-V will investigate whether combining agentic reasoning with structured simulation results, formal counterexamples, and deterministic verification gates can make RTL debugging and optimization more reliable.

The goal is not to invent a general-purpose autonomous chip designer. It is to implement and evaluate a constrained, reproducible engineering workflow on a realistic digital hardware subsystem.

## 3. Project Objectives

### Objective A — Digital Hardware Development

Design a parameterizable streaming compute accelerator in synthesizable SystemVerilog.

The hardware must demonstrate:

- Fixed-point arithmetic and signed MAC operations.
- FIFO buffering and ordered data transmission.
- Pipeline design and valid-data alignment.
- Ready/valid flow control and backpressure handling.
- Reset behavior and saturation arithmetic.
- Configurable microarchitectural parameters.

### Objective B — Verification Infrastructure

Build a repeatable verification environment incorporating:

- Bit-accurate Python reference model.
- Directed and randomized cocotb testing.
- Self-checking scoreboard and regression automation.
- SystemVerilog assertions and selected formal properties.
- RTL mutation-based fault injection.
- Structured failure reports and trace collection.

### Objective C — AI Agent Engineering

Develop an orchestration system capable of:

- Executing compilation, simulation, and formal verification.
- Reading structured test failures and counterexamples.
- Identifying potentially faulty RTL modules and statements.
- Generating candidate RTL patches.
- Re-running verification after modifications.
- Rejecting invalid changes automatically.
- Analyzing synthesis reports and suggesting architectural improvements.

### Objective D — Experimental Evaluation

Compare agent-assisted engineering against simpler approaches to determine whether feedback-driven reasoning offers measurable benefits.

Evaluation must use actual experimental results rather than claimed or assumed performance improvements.

## 4. Proposed Hardware Architecture

### 4.1 Streaming Accelerator

The initial hardware workload will be a four-element signed INT8 dot-product accelerator.

Each input transaction contains four signed 8-bit values packed into one 32-bit word.

The accelerator computes:

**y = x₀w₀ + x₁w₁ + x₂w₂ + x₃w₃**

The initial version uses four compile-time constant signed INT8 weights.

The accumulator must be wide enough to represent the full sum without intermediate overflow. For four signed INT8 products, an 18-bit signed accumulator is sufficient.

The result is saturated to signed INT16 and sign-extended to the 32-bit output interface.

No floating-point operations or rounding are required in the initial version.

### 4.2 Streaming Data Path

Input Stream (32-bit)  
↓  
Input FIFO  
↓  
Vector Unpack  
↓  
4 × Signed Multiplier Lanes  
↓  
Adder Tree / Accumulator  
↓  
Saturation + Pipeline  
↓  
Output FIFO  
↓  
Output Stream (32-bit)

### 4.3 Interface Specification

The design uses an AXI-Stream-style interface with:

| Signal | Description |
|---|---|
| `clk` | System clock |
| `rst_n` | Active-low synchronous reset |
| `s_axis_tdata[31:0]` | Input data |
| `s_axis_tvalid` | Input valid |
| `s_axis_tready` | Input ready |
| `s_axis_tlast` | Input packet boundary |
| `m_axis_tdata[31:0]` | Output data |
| `m_axis_tvalid` | Output valid |
| `m_axis_tready` | Output ready |
| `m_axis_tlast` | Output packet boundary |

One accepted input transaction produces exactly one output transaction, except for transactions explicitly flushed by reset.

Output ordering must be preserved. `tlast` must remain associated with its original transaction.

During output backpressure, valid output data and `tlast` must remain stable until the receiver accepts the transaction.

The initial design is single-clock and does not claim full AXI4 protocol compliance.

### 4.4 Planned RTL Modules

| Module | Responsibility |
|---|---|
| `fifo.sv` | Parameterizable synchronous FIFO |
| `stream_buffer.sv` | Streaming input/output buffering |
| `mac_lane.sv` | Signed fixed-point multiplication |
| `compute_array.sv` | Dot-product computation and accumulation |
| `pipeline_ctrl.sv` | Pipeline validity and stall handling |
| `top.sv` | System integration |

Later extensions may include status registers, configurable lane counts, and additional workloads.

## 5. Agent Architecture

SiliconPilot-V will use one central orchestrator with reusable, well-defined tool skills.

### 5.1 Agent Workflow

Specification + RTL Source  
↓  
Compile / Lint  
↓  
Simulation + Regression  
↓  
Formal Verification + Failure Analysis  
↓  
Agent Bug Localization  
↓  
Candidate RTL Patch  
↓  
Deterministic Verification Gate  
↓  
Accept or Reject  
↓  
Optional Synthesis / PPA Evaluation

### 5.2 Core Agent Skills

| Skill | Function |
|---|---|
| `compile_rtl` | Compile and lint SystemVerilog |
| `run_regression` | Execute directed/randomized tests |
| `run_formal` | Execute formal property checks |
| `coverage_report` | Summarize verification gaps |
| `localize_bug` | Identify likely fault locations |
| `propose_patch` | Generate candidate RTL changes |
| `analyze_timing` | Interpret synthesis/timing reports |
| `propose_optimization` | Suggest architectural modifications |
| `accept_candidate` | Apply deterministic acceptance rules |

All tool outputs will use machine-readable records containing status, test identifiers, failure locations, and relevant signal values.

The LLM may propose changes but cannot override test results.

Candidate patches will run in isolated working directories with fixed resource and execution limits. The agent cannot modify protected reference models, test oracles, or acceptance criteria to make its own patch pass.

A passing test suite does not constitute a mathematical proof of full functional equivalence. Claims will be limited to the verification actually performed.

## 6. Verification Methodology

### 6.1 Simulation

Use Verilator and cocotb for functional simulation.

Required test categories include:

- Reset and initialization.
- Signed arithmetic boundary values.
- Positive and negative saturation.
- Continuous input streaming.
- Input/output stalls.
- Random backpressure.
- FIFO full/empty transitions.
- Transaction ordering and `tlast` alignment.

A Python integer reference model will provide expected outputs.

### 6.2 Formal Verification

Use SymbiYosys and supported SVA properties for selected local invariants.

Priority properties:

- No FIFO underflow or overflow under valid handshakes.
- Correct occupancy and pointer bounds.
- Output stability during backpressure.
- Reset state correctness.
- No output without a corresponding accepted input, subject to the defined reset semantics.

Progress/liveness properties will require explicit environmental fairness assumptions.

Property non-vacuity must be checked where applicable.

### 6.3 Mutation Benchmark

Create controlled RTL faults representing realistic engineering errors.

Target fault categories:

- Off-by-one counter errors.
- Incorrect signed arithmetic.
- Wrong saturation behavior.
- FIFO pointer errors.
- Missing reset assignments.
- Ready/valid protocol violations.
- Pipeline alignment errors.
- Incorrect `tlast` propagation.
- Incorrect FSM transitions.
- Faulty comparisons.

Each mutant will have an identifier, mutation description, original source location, expected behavior, and independent verification outcome.

The initial benchmark target is 20 valid, nontrivial mutants, with expansion if time permits.

## 7. Research Questions and Evaluation

### RQ1 — Bug Localization

Does structured simulation/formal feedback improve the accuracy of locating RTL faults?

**Metrics:** Top-1/Top-3 localization accuracy, investigation time, and tool-call count.

### RQ2 — Automated Repair

Can iterative verification-grounded repair produce more valid fixes than one-shot LLM patching?

**Metrics:** Verified repair rate, regression failures, attempts per successful repair, and inference/tool cost.

### RQ3 — Verification Closure

Can targeted test generation detect faults missed by fixed randomized regression under the same simulation budget?

**Metrics:** Mutation kill rate, behavioral coverage, and simulation cost.

### RQ4 — PPA Optimization

Can feedback-guided optimization find useful area/timing trade-offs without violating correctness constraints?

**Metrics:** Post-synthesis area, critical-path delay, post-route timing when available, candidate validity, and Pareto quality.

All methods must use comparable evaluation budgets. The final report will include failures and cases where conventional search performs as well as or better than the agent.

## 8. Technology Stack

**Hardware:** SystemVerilog, Verilog, FPGA/ASIC RTL design principles.

**Verification:** Verilator, cocotb, pytest, SVA, SymbiYosys.

**EDA:** Yosys; Vivado or OpenROAD for implementation-stage evaluation where available.

**Agent:** Python, LLM API, structured tool wrappers, experiment database, Git-based patch management.

**Infrastructure:** GitHub, GitHub Actions, reproducible environment setup, experiment logs.

Open-source verification tools will be used as engineering and research tools, not represented as replacements for commercial ASIC signoff.

## 9. Project Scope

### Must Have

- Synthesizable RTL streaming accelerator.
- Bit-accurate reference model.
- Automated regression environment.
- Selected formal properties.
- Mutation benchmark.
- Agent-driven localization and patch attempts.
- Reproducible baseline comparison.

### Should Have

- Coverage-guided testing.
- Synthesis-driven optimization.
- Pipeline/FIFO configuration exploration.
- Automated CI and performance visualization.

### Out of Scope for Initial Release

- Full neural network accelerator.
- Arbitrary RTL project support.
- Multi-clock CDC verification.
- Complete commercial-grade UVM environment.
- Full autonomous chip design.
- Silicon signoff.
- Guaranteed FPGA board deployment.

---

# Part II — Six-Week Implementation Plan

## 10. Team Responsibilities

| Workstream | Hardware Lead | AI/Agent Lead |
|---|---|---|
| RTL architecture | Owner | Reviewer |
| SystemVerilog implementation | Owner | Support |
| Reference model | Reviewer | Owner |
| cocotb verification | Co-owner | Co-owner |
| Formal/SVA | Owner | Support |
| Mutation benchmark | Co-owner | Co-owner |
| Agent orchestration | Reviewer | Owner |
| EDA tool integration | Co-owner | Co-owner |
| PPA analysis | Owner | Support |
| Benchmark evaluation | Co-owner | Co-owner |
| Documentation | Co-owner | Co-owner |

The hardware lead owns the synthesizable design and hardware correctness decisions. The AI/Agent lead owns the orchestration system and experimental methodology.

## 11. Weekly Milestones

| Week | Focus | Required Deliverable |
|---|---|---|
| 1 | RTL baseline | Working accelerator + integer reference + passing regression |
| 2 | Formal + mutations | Core assertions + automated fault injection |
| 3 | Agent integration | Compile/test/localize/patch loop |
| 4 | MVP benchmark | Verified debugging workflow + baseline comparison |
| 5 | PPA optimization | Synthesis-driven candidate evaluation |
| 6 | Finalization | Reproducible repository, CI, report, demo |

### Week 1 — Hardware Baseline

**Hardware Lead**

- Finalize interface and arithmetic specification.
- Implement signed MAC datapath.
- Implement FIFO and pipeline control.
- Integrate the streaming top-level.
- Debug reset, stall and output alignment.

**AI/Agent Lead**

- Initialize repository and tool environment.
- Implement bit-accurate Python reference model.
- Develop directed cocotb tests and scoreboard.
- Establish randomized regression execution.

**Exit criteria:** RTL compiles and passes directed tests and a randomized regression containing at least 1,000 accepted transactions across multiple seeds.

### Week 2 — Verification Infrastructure

**Hardware Lead**

- Add protocol assertions.
- Verify FIFO and backpressure invariants.
- Create local formal harnesses.
- Review and validate injected RTL bugs.

**AI/Agent Lead**

- Implement mutation generation and tracking.
- Build structured failure reports.
- Automate regression execution for mutants.
- Record detected and undetected faults.

**Exit criteria:** At least six useful checked properties and an initial benchmark of at least 12 valid mutants, progressing toward 20.

### Week 3 — Agent Integration

**Hardware Lead**

- Connect source-level RTL information with failure traces.
- Review patch correctness and protocol behavior.
- Improve regression cases based on observed failures.

**AI/Agent Lead**

- Implement the orchestrator.
- Implement tool-call wrappers and JSON outputs.
- Add bug localization and candidate patch generation.
- Add isolated patch execution and rollback.

**Exit criteria:** End-to-end execution from a failing mutant to a proposed patch and a deterministic accept/reject decision, demonstrated on at least three distinct fault cases.

### Week 4 — MVP Evaluation

**Hardware Lead**

- Review repaired RTL.
- Strengthen corner-case verification.
- Check formal assumptions and regression completeness.

**AI/Agent Lead**

- Implement baseline evaluation scripts.
- Run one-shot and iterative agent experiments.
- Measure localization and repair outcomes.
- Generate initial result tables.

**Exit criteria:** Complete a reproducible comparison on the frozen benchmark, including at least 12 valid mutants and a target of 20.

**MVP Release:** `v0.1 — Verification-Grounded RTL Debugging Agent`

The project must be independently demonstrable at this point, even if Weeks 5–6 are not completed.

### Week 5 — PPA-Aware Optimization

**Hardware Lead**

- Analyze synthesis results and critical paths.
- Explore pipeline depth and buffering changes.
- Validate all accepted architectural candidates.

**AI/Agent Lead**

- Integrate synthesis report parsing.
- Implement random/coordinate/agent-guided search.
- Track valid and rejected candidate configurations.
- Generate area/timing trade-off plots.

**Exit criteria:** At least 20 valid candidate evaluations where computational resources permit, with consistent tool settings and clearly labeled synthesis or implementation metrics.

### Week 6 — Final Engineering Release

**Both Engineers**

- Clean and document the repository.
- Add reproducible setup and CI scripts.
- Produce architecture and verification diagrams.
- Finalize benchmark results.
- Record a complete debugging demo.
- Document limitations and failed approaches.

**Exit criteria:** A new user can reproduce the baseline RTL tests, at least one agent repair attempt, and the principal reported evaluation results.

**Final Release:** `v1.0 — SiliconPilot-V`

## 12. Experiment Design

| Experiment | Baseline | Proposed Method |
|---|---|---|
| Localization | One-shot LLM with source context | Agent with structured EDA feedback |
| Repair | One-shot patch | Iterative patch + verification |
| Fault detection | Fixed randomized tests | Coverage-guided tests |
| Optimization | Random/coordinate search | Agent-guided search |

Experimental controls:

- Freeze RTL specification and reference model before benchmarking.
- Keep hidden evaluation tests separate from agent-visible debugging tests.
- Use fixed mutant sets and recorded random seeds.
- Record model version, prompts, tokens, tool calls and costs.
- Use the same maximum attempt budget for comparable methods.
- Report inconclusive results and timeouts separately from successful repairs.
- Prevent information leakage from mutation manifests into agent prompts.

No performance improvements will be reported until measured.

## 13. Risk Management

| Risk | Mitigation |
|---|---|
| RTL baseline takes too long | Freeze four-lane MAC; remove optional features |
| Formal proofs time out | Focus on local invariants and bounded checks |
| Agent repeatedly produces invalid patches | Limit attempts and preserve failure logs |
| Verification misses a regression | Add independent hidden tests and formal checks |
| UVM compatibility issues | Use cocotb and supported assertions |
| FPGA tools or board unavailable | Use Yosys/OpenROAD; label ASIC proxy results |
| Agent fails to outperform baseline | Preserve localization/verification contribution and report result |
| API costs become excessive | Cache outputs and cap attempts per mutant |
| Scope expands beyond six weeks | Enforce Week 4 MVP freeze |

## 14. Final Deliverables

The final GitHub repository should contain:

1. Synthesizable SystemVerilog RTL source.
2. Hardware specification and architecture documentation.
3. Bit-accurate reference model and automated testbench.
4. Formal verification properties and documented assumptions.
5. Mutation benchmark and fault manifest.
6. Agent orchestration code and reusable EDA skills.
7. Experiment scripts, results and baseline comparisons.
8. Synthesis/PPA reports where available.
9. Reproduction instructions and CI.
10. Demo video and final technical report.

## 15. Success Criteria

**Minimum successful outcome:** A correct, synthesizable streaming accelerator with automated verification, a nontrivial mutation benchmark, and an agent capable of producing and evaluating RTL repair attempts.

**Strong outcome:** Demonstrated repair and localization performance against fair baselines, formal-assisted debugging, and repeatable synthesis-driven optimization.

**Stretch outcome:** FPGA implementation or additional external RTL benchmarks.

Project success does not require the agent to outperform every baseline. A rigorously evaluated negative result is preferable to an unsupported improvement claim.

## 16. Expected Engineering Value

For hardware engineering, the project demonstrates:

- RTL microarchitecture design.
- Fixed-point arithmetic and pipelined datapaths.
- Streaming protocols and FIFO control.
- Simulation, assertions and formal verification.
- Timing/resource analysis.
- Reproducible hardware debugging.

For AI engineering, the project demonstrates:

- Tool-using agent orchestration.
- Structured reasoning over engineering feedback.
- Automated repair workflows.
- Benchmark and evaluation methodology.
- Reliable, constrained agent execution.

## 17. Immediate Next Steps

Before implementation begins, the team must:

1. Confirm available development machines, operating systems and EDA tools.
2. Agree on the initial RTL specification and arithmetic semantics.
3. Define protected verification artifacts and acceptance rules.
4. Establish the repository and ownership boundaries.
5. Start Week 1 with RTL and reference-model development in parallel.

**Project Principle:** Hardware correctness is mandatory. AI assistance is evaluated by its ability to improve a real engineering workflow, not by the amount of generated code.

---

**Final Project Positioning**

*SiliconPilot-V is a verification-grounded, agent-assisted RTL engineering platform built around a handwritten streaming compute accelerator, reproducible verification infrastructure, and measured EDA feedback.*

The primary engineering contribution is the digital hardware and its verification methodology. Agent orchestration extends that foundation into automated debugging and optimization.
