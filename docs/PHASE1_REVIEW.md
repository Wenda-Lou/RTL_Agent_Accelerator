# Phase 1 review and Phase 2 preflight audit

**Date:** 2026-12-23

**Baseline reviewed:** commit `6f0c747687567446040885524c32b017dd200eb4`
on `main`, annotated tag `v0.1.0-rtl-baseline` (tag object
`86de572482104ba4edc400ace473f568332ae4a3`).

**Role of this document:** It records the independent static review findings
supplied with the Phase 2 brief and the source audit performed during Phase 2
preflight. It is not a formal proof or a substitute for simulation.

## 1. Baseline verification

The Phase 2 preflight verified:

- local `main`, `HEAD`, and `origin/main` point to
  `6f0c747687567446040885524c32b017dd200eb4`;
- `v0.1.0-rtl-baseline` is an annotated tag whose peeled target is that exact
  commit;
- the working tree was clean before creating the local development branch;
- the local branch `phase2-functional-verification` was created without
  moving, deleting, or rewriting the tag;
- the complete Phase 1 runner passed **26/26 checks** and the six
  infrastructure pytest tests passed; and
- the four Phase 1 RTL SHA-256 values were recorded so Phase 2 can verify the
  baseline remains unchanged.

Baseline RTL hashes:

| File | SHA-256 |
| --- | --- |
| `rtl/sync_fifo.sv` | `7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` |
| `rtl/int8_multiply_lanes.sv` | `d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620` |
| `rtl/dot_product_add_tree.sv` | `14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72` |
| `rtl/dot_product_top.sv` | `d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c` |

## 2. Independent static review findings

The following findings were supplied with the Phase 2 review gate.

| ID | Finding | Disposition |
| --- | --- | --- |
| R-01 | Explicit multiplier operand extension may affect synthesis optimization. | Inspect during Phase 5. Phase 2 does not change the RTL. |
| R-02 | Illegal-parameter guard portability across tools. | Inspected during Phase 2 preflight. See section 3. No baseline change. |
| R-03 | Full-FIFO combinational path from `out_ready` to `in_ready`. | Analyze during Phase 5 STA. Phase 2 behavior checks include the path; no timing claim is made. |
| R-04 | Data registers update during invalid bubbles. | Future power optimization. This matches the approved “advance data on enabled edges” behavior; no baseline change. |
| R-05 | Global stall limits utilization of some pipeline bubbles. | Intentional MVP tradeoff; preserve and document. |
| R-06 | Directed testbench source audit remains outstanding. | Completed in Phase 2 preflight. No blocking mismatch was found; blind spots are recorded below and addressed by the Phase 2 infrastructure. No baseline RTL change. |
| R-07 | Holdout scope and custody require clarification. | Reserve independent holdout for later AI repair evaluation. Phase 2 documents custody and does not expose or claim a holdout. |

No blocking functional finding was identified in the independent static
review. The reviewer explicitly did not run independent simulation or formal
verification; those limitations are not converted into claims here.

## 3. R-02 parameter-guard portability audit

The signed `int` parameters and named `fifo_illegal_parameter` guard are
intentionally part of the frozen baseline. In the pinned tools:

| Tool | `DEPTH=0` | `DATA_WIDTH=0` | Negative depth |
| --- | --- | --- | --- |
| Icarus Verilog 14.0 | Fails elaboration with the named guard plus cast-size error | Fails elaboration with the named guard | Fails elaboration with the named guard plus cast-size error |
| Verilator 5.055 lint | Fails lint/elaboration (including width warnings) | Fails lint/elaboration | Fails lint/elaboration |
| Yosys 0.72 | Fails on static cast size and/or unresolved illegal-parameter module | Fails with unresolved `fifo_illegal_parameter` | Fails on static cast size and/or unresolved illegal-parameter module |

All tested unsupported parameter values fail elaboration in all three tools,
and valid positive configurations lint and synthesize in the Phase 1 runner.
The exact diagnostic and earliest error differ by tool; that portability
caveat is recorded rather than hidden. No baseline RTL was changed.

## 4. Directed testbench source audit (R-06)

The four Phase 1 directed sources were reviewed for specification
consistency, races, and verification blind spots.

### 4.1 Scheduling and race review

- Testbench drivers change inputs at falling edges (`tick`, `reset_dut`).
- The DUT state changes use nonblocking assignments in `always_ff` at rising
  edges. The Phase 1 scoreboards sample handshake values in the active region
  of the rising edge, before nonblocking updates commit, so they observe the
  pre-edge values that the DUT also samples.
- The scoreboards then wait `#1` before driver-side checks, and do not drive
  signals in the active region on a rising edge.
- The Phase 1 waveform scenario separately verifies the same latency using
  VCD timestamps, and the Phase 1 runner passed 26/26 on Icarus 14.0.

No reproducible scheduling race or specification mismatch was observed in
the pinned Icarus flow. The active-region sampling is, however, sensitive to
simulator scheduling conventions and does not include an explicit cocotb
`ReadOnly` phase. Phase 2 replaces that style with a cocotb harness that
drives at falling edges, samples pre-edge handshakes after `ReadOnly`, then
waits for the rising edge and samples post-edge state after another
`ReadOnly`. This is a verification-infrastructure improvement, not a baseline
RTL change.

### 4.2 Coverage and independence blind spots

The Phase 1 suite is useful directed bring-up, but it does not close the
following gaps:

1. **Independent oracle:** the top testbench computes expected values with
   its own SystemVerilog integer function. It self-checks named constants, but
   it is not an independent Python golden model and does not exhaust the
   signed INT8 arithmetic domain.
2. **First-valid timing:** the top testbench checks 3-cycle handshake latency
   and 1-cycle II, but does not explicitly check that `out_valid` first
   presents 2 cycles after input acceptance.
3. **Driver compliance:** the directed driver is intended to hold valid and
   data while stalled, but there is no general monitor assertion that it
   always does so.
4. **Reset detail:** the reset tests span multiple clock edges. They do not
   check a sub-cycle reset pulse that masks handshakes without flushing
   synchronous state.
5. **White-box invariants:** external transaction conservation is checked,
   but Phase 1 has no internal checks for
   `outstanding == FIFO count + stage1_valid + stage2_valid`, pointer bounds,
   occupancy bounds, or held data during a global stall.
6. **Stimulus breadth:** Phase 1 has no seeded random valid/ready patterns,
   accepted-transaction target, functional coverage bins, or coverage gate.
   Its short deterministic sequences cannot establish broad state-space
   coverage.
7. **Failure artifacts:** the Phase 1 runner writes stdout logs but no
   structured per-transaction failure record with expected/actual data,
   seed, configuration, handshake snapshot, and reproduction command.
8. **Scoreboard self-tests:** the Phase 1 scoreboard logic is not exercised
   against synthetic streams that deliberately contain wrong, missing,
   duplicate, reordered, or unexpected transactions.
9. **Distinguishability limitation:** equal numerical results can make some
   duplicate/reorder faults externally indistinguishable. Phase 2 uses
   distinguishable transaction values where practical and documents this
   inherent black-box limitation; it does not change the RTL interface to add
   transaction IDs.

The `tb_sync_fifo` and `tb_arithmetic_datapath` sources are internally
consistent with the approved specification and exercise the stated FIFO and
datapath cases. Their existing checks remain part of `make phase1-check` and
are not replaced by Phase 2. `tb_phase1_waveforms` remains the curated
waveform smoke scenario. No existing directed test was weakened or deleted.

## 5. Approved contract remains unchanged

The `SPEC.md` interface, packing, signed arithmetic widths, two-stage
pipeline, global stall, FIFO/reset behavior, three-cycle handshake latency,
and one-cycle initiation-interval target remain normative. Phase 2 adds
independent checks around that contract; it does not add AXI, CDC, formal
properties, mutation testing, AI repair, or new hardware behavior.

## 6. Phase 2 simulator decision and documented blocker

Verilator is the preferred simulator if it supports the pinned native Windows
cocotb flow. It does not, for reasons independent of the RTL:

1. The cocotb 2.1.0 runner looks for `verilator` via `shutil.which`; the
   pinned Windows suite provides a Perl wrapper and `verilator_bin.exe`, not
   an executable named `verilator.exe`.
2. Supplying a temporary `verilator.exe` shim allowed Verilator to launch,
   but the cocotb runner passed Windows backslash paths to GCC unescaped
   (`...\verilator.cpp` became a path with removed separators), so the C++
   build failed.
3. The installed cocotb distribution contains no
   `cocotbvpi_verilator.dll` on Windows; its configured path does not exist.
   The runner also emits Unix-only `-Wl,-rpath,... -lcocotbvpi_verilator`
   link arguments. Building or patching the simulator integration would
   change/replace pinned components and is outside the permitted baseline.

Icarus Verilog 14.0 with cocotb 2.1.0 was verified to load a cocotb test and
pass a timed probe on this host with an explicit `1ns/1ps` timescale. Phase 2
therefore uses **Icarus as the supported native cocotb simulator**, while
Verilator 5.055 remains the lint/elaboration tool in `make phase1-check` and
the Phase 2 regression. No pinned tool version was changed.

## 7. Dispositions before Phase 2 implementation

No specification discrepancy blocks Phase 2. The R-06 audit items above are
adopted as Phase 2 requirements: independent golden model, explicit cocotb
sampling, driver protocol checks, short-reset coverage, white-box invariants,
seeded random traffic, coverage bins and gate, structured failure artifacts,
and scoreboard self-tests. R-01, R-03, R-04, R-05, and R-07 remain deferred or
intentional as recorded in section 2. The frozen baseline RTL and existing
Git tag are untouched.
