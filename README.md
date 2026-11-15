# SiliconPilot-V

**Verification-Grounded Agentic RTL Engineering Framework**

SiliconPilot-V is an RTL engineering and agent experimentation framework grounded in hardware verification. Built around a handwritten SystemVerilog streaming accelerator, the project aims to bring simulation, formal verification, fault injection, automated repair, and synthesis analysis into one workflow.

The central question: **Can an AI agent use real EDA feedback to locate and repair RTL defects while preserving functional correctness?**

> **Current status: repository scaffolding.** A minimal CI workflow checks the repository structure and the presence of nonempty project documents. Apart from that workflow, this README, and the project proposal, source files, configurations, tests, scripts, and other documents are empty placeholders. No accelerator, hardware verification workflow, or agent is runnable yet, and no experimental results are available.

See [proposal.md](proposal.md) for the full proposal and six-week implementation plan.

## Project Objectives

- **Hardware design:** Implement a synthesizable four-lane signed INT8 dot-product accelerator with FIFOs, pipelining, and ready/valid flow control.
- **Verification infrastructure:** Build a bit-accurate reference model, a self-checking scoreboard, directed and randomized tests, and selected formal properties.
- **Agent engineering:** Use structured tool feedback to locate defects and propose RTL patches, with deterministic verification gates deciding whether to accept or reject each candidate.
- **Experimental evaluation:** Compare baseline and feedback-driven methods using reproducible RTL mutation benchmarks, recording measured outcomes and costs.

The initial release focuses on a single clock domain and a fixed workload. A full neural network accelerator, arbitrary RTL project support, multi-clock CDC verification, and silicon signoff are outside the initial scope.

## Planned Hardware Architecture

```text
32-bit Input Stream
        │
    Input FIFO
        │
    Vector Unpack
        │
4 × Signed INT8 Multiplier
        │
  Adder / Accumulator
        │
 INT16 Saturation + Pipeline
        │
    Output FIFO
        │
32-bit Output Stream
```

Each input transaction contains four signed INT8 elements. Four compile-time constant weights define the computation:

```text
y = x₀w₀ + x₁w₁ + x₂w₂ + x₃w₃
```

| Item | Initial Design Requirement |
| --- | --- |
| Input / output width | 32 bits |
| Multiplication | Four signed INT8 × INT8 lanes |
| Accumulation | 18-bit signed accumulator |
| Output processing | Saturate to signed INT16, then sign-extend to 32 bits |
| Interface | AXI-Stream-style `tdata`, `tvalid`, `tready`, and `tlast` |
| Clock and reset | Single clock; active-low synchronous reset `rst_n` |
| Transaction semantics | One ordered output per accepted input, except transactions flushed by reset |
| Backpressure behavior | Hold valid output data and `tlast` stable while the receiver is stalled |

Parameters, byte ordering, and timing conventions will be defined in [docs/specification.md](docs/specification.md), which is currently empty.

## Repository Structure

All files below have been created. Their descriptions indicate planned responsibilities; implementation will follow in later stages.

```text
.
├── README.md                    # Project overview and current status
├── proposal.md                  # Project proposal and implementation plan
├── LICENSE                      # Placeholder; license has not been selected
├── pyproject.toml               # Python packaging and dependency placeholder
├── Makefile                     # Task entry point placeholder
├── .editorconfig                # Editor configuration placeholder
├── .gitignore                   # Git ignore rules placeholder
├── .github/
│   └── workflows/
│       └── ci.yml               # Repository structure and document checks
├── rtl/
│   ├── fifo.sv                  # Parameterizable synchronous FIFO
│   ├── stream_buffer.sv         # Streaming interface buffer
│   ├── mac_lane.sv              # Signed multiplier lane
│   ├── compute_array.sv         # Dot product and saturation
│   ├── pipeline_ctrl.sv         # Pipeline validity and stall control
│   └── top.sv                   # Top-level integration
├── src/
│   └── siliconpilot/
│       ├── __init__.py
│       ├── __main__.py          # Python module entry point
│       ├── cli.py               # Command-line interface
│       ├── model.py             # Bit-accurate reference model
│       ├── records.py           # Structured results and logging
│       ├── tools.py             # EDA tool wrappers
│       ├── verification.py      # Verification scheduling and result checks
│       ├── mutations.py         # Fault injection and tracking
│       ├── patches.py           # Patch validation and isolated application
│       ├── providers.py         # Model service and patch source adapters
│       ├── agent.py             # Localization, repair, and verification loop
│       └── experiments.py       # Baseline comparisons and experiment records
├── tests/
│   ├── unit/
│   │   ├── test_model.py
│   │   ├── test_tools.py
│   │   ├── test_mutations.py
│   │   ├── test_patches.py
│   │   └── test_agent.py
│   ├── cocotb/
│   │   ├── runner.py            # RTL simulation entry point
│   │   ├── test_fifo.py
│   │   └── test_top.py
│   └── holdout/
│       └── test_top.py          # Independent evaluation tests
├── formal/
│   ├── fifo_harness.sv          # FIFO formal verification harness
│   ├── fifo.sby
│   ├── stream_harness.sv        # Top-level stream protocol formal harness
│   └── stream.sby
├── benchmarks/
│   ├── README.md                # Benchmark definitions and usage
│   ├── mutations.json           # Mutation manifest
│   └── fixtures/
│       └── repair_patch.json    # Repair workflow test fixture
├── configs/
│   ├── default.json             # Default runtime configuration
│   ├── acceptance.json          # Candidate patch acceptance rules
│   └── experiments.json         # Experiment budgets and parameters
├── scripts/
│   ├── bootstrap.ps1            # Windows environment setup
│   ├── bootstrap.sh             # Linux environment setup
│   ├── run_regression.py
│   ├── run_benchmark.py
│   ├── run_experiments.py
│   └── run_synthesis.py
├── docs/
│   ├── architecture.md          # Hardware architecture
│   ├── specification.md         # Interface and arithmetic specification
│   ├── verification.md          # Verification strategy and formal assumptions
│   ├── agent.md                 # Agent workflow and modification boundaries
│   ├── experiments.md           # Experiment methodology and reproduction
│   ├── setup.md                 # Tool installation and version requirements
│   └── report.md                # Final technical report
└── results/
    └── README.md                # Measured results and artifact index
```

## Planned Verification and Repair Workflow

```text
Specification + RTL → Compile / Check → Simulation + Formal Verification
                                                   │
                                        Structured Failure Feedback
                                                   │
                                      Agent Localization + Patch Proposal
                                                   │
                                     Isolated Execution + Verification Gates
                                                   │
                                         Accept / Reject Candidate
                                                   │
                                  Optional Synthesis and Implementation Analysis
```

The implementation will follow these constraints:

- Agent-proposed patches must pass verification. The agent cannot override tool failures.
- Reference models, test oracles, and acceptance criteria remain independent of candidate RTL. Patches cannot modify them to obtain a passing result.
- Debugging tests and independent evaluation tests are managed separately. Answers from the mutation manifest must not enter the agent's prompt context.
- Random seeds, tool versions, model versions, attempt counts, and execution budgets are fixed and recorded.
- Verification failures, unavailable tools, timeouts, and passing results are recorded separately.
- Only measured results are reported, with the scope of formal properties and synthesis metrics stated explicitly.

## Planned Toolchain

| Layer | Tools |
| --- | --- |
| RTL | SystemVerilog |
| Reference model and orchestration | Python |
| Simulation and testing | Verilator, cocotb, pytest |
| Formal verification | SymbiYosys, supported assertions and solvers |
| Synthesis | Yosys |
| Optional implementation analysis | Vivado or OpenROAD |
| Experiment infrastructure | Git, GitHub Actions, structured logs |

Tool versions, installation instructions, and dependency locking will be added during implementation. The `pyproject.toml` and setup scripts are currently empty, so installation, test, and execution commands are not yet available. The current CI workflow runs on pushes, pull requests, and manual dispatches; it checks repository directories and nonempty project documents. Hardware regression and Python test jobs will be added as their implementations become available.

## Development Roadmap

| Stage | Focus | Target Acceptance Criteria |
| --- | --- | --- |
| Repository setup | Directories, placeholder files, and project README | Current stage |
| Week 1 | RTL baseline, reference model, simulation regression | At least 1,000 accepted transactions checked across multiple seeds |
| Week 2 | Formal properties and fault injection | At least six useful checked properties and 12 valid mutants; target 20 mutants |
| Week 3 | Agent localization, patching, and isolated verification | Demonstrate candidate acceptance or rejection on at least three defect categories |
| Week 4 | Frozen benchmark and method comparison | Complete MVP experiments under comparable budgets and document failures |
| Week 5 | Synthesis analysis and configuration exploration | At least 20 valid candidate evaluations where resources permit |
| Week 6 | Reproduction, CI, and final report | A new user can reproduce baseline verification and at least one repair attempt |

The next step is to define the hardware interface, arithmetic semantics, and verification boundaries, then implement the RTL and an independent reference model. See [proposal.md](proposal.md) for detailed tasks at each stage.
