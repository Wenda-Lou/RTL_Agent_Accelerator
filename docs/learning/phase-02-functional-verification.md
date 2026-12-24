# Phase 2 learning note: building an independent cocotb verification harness

This note explains the actual Phase 2 implementation in this repository. It
is a companion to [SPEC.md](../SPEC.md), [PHASE1_REVIEW.md](../PHASE1_REVIEW.md),
[PHASE2_REPORT.md](../PHASE2_REPORT.md), and
[PHASE2_REVIEW.md](../PHASE2_REVIEW.md), not a substitute for them.

## 1. DUT and testbench are different things

The **DUT** is the frozen accelerator RTL in `rtl/`: four signed INT8
multipliers, two compute pipeline stages, stall control, and an output FIFO.
The **testbench** is Python code that observes the DUT’s pins, drives valid
inputs, computes what the outputs should be, and checks the contract. The DUT
has no knowledge of transaction IDs, scores, coverage, or seeds; these are
verification-side metadata only.

The primary testbench is a cocotb test module running under Icarus Verilog:

```text
cocotb test (Python)
  -> drives cocotb HDL handles / reads their values
Icarus Verilog (VPI)
  -> evaluates the frozen SystemVerilog RTL
```

The public test list is in `verification/cocotb/tests/`. All 36 final white-box
acceptance runs passed locally: 15 directed/performance runs, 15
constrained-random runs, and 6 extra randomized-reset runs. Six additional
black-box-only portability runs also passed under the explicit pin-only mode.

## 2. Independent golden model

The golden model lives under `reference/siliconpilot_ref/model.py`. It must be
independent of how the RTL computes the result. Its arithmetic is ordinary
Python integer arithmetic:

```python
def dot_product(activations: Sequence[int], weights: Sequence[int]) -> int:
    x = _require_operand_vector(activations, "activations")
    w = _require_operand_vector(weights, "weights")
    result = sum(x[index] * w[index] for index in range(LANES))
    ...
    return result
```

It also validates the exact shapes and signed ranges, encodes/decodes INT8
operands and signed 18-bit output patterns, and packs/unpacks the 64-bit
word. Validation errors are explicit rather than silently wrapping Python
integers.

The model does not know about pipeline stages, FIFO occupancy, or the RTL’s
adder-tree widths. That independence is intentional: if the model mirrored
the RTL, a shared arithmetic misunderstanding could make both sides agree on
a wrong result. The unit suite includes an exhaustive `256 x 256` single-lane
INT8 product sweep (65,536 pairs); it passes as part of the 49 golden-model
tests.

## 3. Cocotb phases and race avoidance

Cocotb and an HDL simulator both act in a simulation time step. Reading a
value in the wrong phase can see an old value or race with an RTL
nonblocking update. The Phase 2 harness uses a fixed per-cycle schedule:

1. Wait for `FallingEdge(clk)`.
2. Drive `rst_n`, input, and output-ready pins; then await `ReadOnly()`, so
   combinational signals have settled for the upcoming rising edge.
3. Take the **pre-edge** snapshot. Transfers at the next rising edge are
   determined by this snapshot.
4. Await `RisingEdge(clk)`, then `ReadOnly()`, and take the **post-edge**
   snapshot for invariants.
5. Score the pre-edge handshakes and commit monitor/driver state once.

This is the core of `CocotbHarness.step`:

```python
await FallingEdge(self.dut.clk)
self.dut.rst_n.value = int(bool(rst_n))
self.driver.drive(bool(rst_n))
self.ready_controller.drive(bool(out_ready))
await ReadOnly()
pre = sample_external(self.dut)
pre_internal = sample_internal(self.dut)
await RisingEdge(self.dut.clk)
await ReadOnly()
post = sample_external(self.dut)
post_internal = sample_internal(self.dut)
```

Why not read `in_ready`/`out_valid` only after the edge? Those signals may
change immediately after the edge because the RTL’s nonblocking assignments
commit. The handshake at the edge belongs to the pre-edge values. Conversely,
the occupancy/valid bits after the edge belong to the post-edge snapshot.
Keeping the two snapshots separate eliminates a common scoreboard race.

The output data can legally be X while `out_valid=0` (FIFO memory is not
reset). The sampling layer treats X output data as “not a transaction” when
invalid, while the protocol checker raises an error if `out_valid=1` and
output data is unresolved. Invalid-bubble product/sum registers are handled
the same way and are checked for resolved values only when their valid bit is
set.

## 4. Driver: hold until handshake

`verification/cocotb/input_driver.py` owns the currently offered word. The
driver does not advance to the next word just because it drove one cycle; it
advances only after an actual `in_valid && in_ready` transfer.

```python
def drive(self, rst_n: bool) -> None:
    if not rst_n:
        if self.pending is not None:
            self.pending = None
            self.aborted_offers += 1
        self.dut.in_valid.value = 0
        self.dut.in_data.value = 0
    elif self.pending is not None:
        self.dut.in_valid.value = 1
        self.dut.in_data.value = self.pending
    else:
        self.dut.in_valid.value = 0
        self.dut.in_data.value = 0
```

A separate `ProtocolChecker` checks that the source held valid and payload
stable after any stalled active edge. A reset may abort the pending offer;
the driver records that as an aborted offer, not as accepted traffic.
`OutputReadyController` is deliberately independent: it drives only
`out_ready` and does not inspect transaction data or the scoreboard.

## 5. Monitors and scoreboard: actual handshakes only

The monitors observe the pre-edge snapshot. An input is recorded only if
`rst_n && in_valid && in_ready`; an output only if
`rst_n && out_valid && out_ready`. The scoreboard derives the expected result
from the decoded accepted input — never from the driver’s attempted word.

The core queue operation is:

```python
if actual != expected.expected:
    raise ArithmeticMismatchError(
        f"output mismatch for transaction {expected.tx_id}: "
        f"expected {expected.expected}, got {actual}",
        ...
    )
self.pending.popleft()
...
self.accounting.completed += 1
self.accounting.outstanding -= 1
```

Each accepted input receives a monotonically increasing verification-side
`tx_id`; it is never added to the RTL interface. The queue head is the oldest
outstanding transaction, so ordering, missing outputs, duplicates, and
unexpected outputs all become observable. Equal numerical outputs can make
some black-box duplicate/reorder faults externally indistinguishable; the
directed and structured tests use distinguishable values where practical,
and this inherent limitation is documented rather than hidden.

## 6. Transaction conservation

The ledger in `verification/cocotb/accounting.py` tracks four explicit
numbers: accepted, completed, flushed, and outstanding. Its invariant is:

```text
accepted - completed - flushed = outstanding
```

`Scoreboard.finalize_drained()` requires `outstanding == 0` and
`accepted == completed + flushed`. Capacity is checked after updates; at most
`FIFO_DEPTH + 2` transactions can be outstanding in the approved design.

The random regression’s 15 reset-free runs each accepted 1,000 and completed
1,000; no transaction was flushed in those runs. Across the extra randomized
reset runs, accepted = completed + flushed exactly; for example, depth 4,
seed 9103 accepted 300, completed 293, and flushed 7. A reset is accounted as
a flush at the synchronous reset edge, not as a lost output or a timeout.

## 7. Black-box versus white-box checks

**Black-box** checks use only pins and the golden model: arithmetic result,
ordering, output stability under stalls, input driver stability, reset
masking, transaction counts, latency, and initiation interval. This part of
the framework can be reused with any DUT implementing the same interface.
`CocotbHarness(mode="blackbox")` (or
`PHASE2_HARNESS_MODE=blackbox`) never calls `sample_internal()`, does not
create the white-box invariants object, and records only pin-level coverage.
The default/acceptance mode remains `whitebox`; the runner requires positive
white-box checks for every acceptance run and fails instead of silently
falling back if internal signals are unavailable.

**White-box** checks are in `verification/cocotb/invariants.py` and are
explicitly separate. At post-edge observation points after source updates
settle, the harness checks:

```python
expected_outstanding = (
    post_i.fifo_count + post_i.stage1_valid + post_i.stage2_valid
)
if outstanding != expected_outstanding:
    raise InvariantViolationError(...)
```

It also checks FIFO occupancy from 0 through `FIFO_DEPTH`, legal pointer
ranges, the `advance`/`in_ready`/`fifo_in_ready` relations, post-edge
handshake consistency, cleared valid/occupancy state on reset edges, and
held compute-stage valid/data when a pre-edge `advance == 0`. These are
simulation-time invariant checks, **not formal proofs**.

## 8. Constrained random without losing reproducibility

`verification/cocotb/stimulus.py` separates deterministic random streams for
operands, input-gap decisions, and ready-pattern choices. Before each run it
chooses a boundary bias, special-vector probability, and phase list. Each
phase selects an input mode (continuous, mixed, short bubbles, long bubbles)
and an output mode (always, sparse, short bursts, long stalls), with concrete
probability and burst-length parameters recorded in the result JSON.

On a cycle without a pending offer:

```python
if self.gap_remaining > 0:
    self.gap_remaining -= 1
    return None, out_ready
return self._next_word(), out_ready
```

The driver, not the generator, determines whether a word was accepted. After
an actual acceptance, `on_input_accepted()` samples the bubble-length policy
for the next gap. The regression adds a controlled drain with
`out_ready=1` after stimulus stops, and every loop has a bounded cycle limit.
The fixed seeds are `1103, 2207, 3301, 4409, 5519` for each depth 1, 3, and
4; each run accepted and completed 1,000 transactions.

## 9. Functional coverage

Coverage is defined in `verification/cocotb/coverage.py` before the final
regression. It is a set of explicit named bins, not a claim of code coverage:

- arithmetic operand values/signs, result signs/extrema, cancellation, lane
  activity, and pair-sum boundaries;
- black-box protocol events from pins;
- white-box FIFO/pipeline events from observed internal state;
- reset contexts and post-reset recovery; and
- depth-based cross bins for full simultaneous push/pop, pointer wrap,
  reset-while-stalled, and extended backpressure.

Coverage is incremented only from observed accepted inputs, completed
outputs, or sampled internal state. For example, the cancellation bin is
only hit when a completed result is zero **and** at least one lane product is
nonzero. The final corrected regression hit **73/73 required bins**; per-bin
hit counts are in `reports/phase2/coverage.json`. RTL code coverage was not
collected.

The independent review corrected input-event semantics: classifications now
use the sampled `in_valid`/`in_ready` values directly. A source bubble is a
non-reset cycle with `in_valid=0`, DUT backpressure is `in_valid=1` with
`in_ready=0`, an accepted input is `in_valid=1` with `in_ready=1`, and
continuous input means accepted handshakes on adjacent non-reset cycles. The
old gap-derived `input_bubble` bin was removed and replaced by explicit
`source_bubble` and `input_accepted` required bins. Both pair-sum extrema now
check both lane pairs; a swapped directed boundary vector exercises the
opposite orientation.

## 10. Failure reproduction and structured results

The test wrapper `execute_cocotb_test()` writes a structured failure record
if a test body raises. The failure record includes the baseline commit/tag,
simulator/cocotb/Python versions, test name, seed, FIFO depth, cycle, last
handshake samples, reset history, accepted transaction history, exception
category/details, and a reproduction command. A failing randomized run can
be rerun with:

```text
python scripts/run_phase2_tests.py --only random-regression --depth 4 --seed 5519 --accepted 1000
```

Add `--waves` to produce an FST from cocotb/Icarus. Failure categories are
kept distinct: arithmetic mismatch, protocol violation, transaction
conservation failure, timeout/missing output, coverage failure, simulator/
toolchain error, and testbench infrastructure error. A timeout is not
automatically labeled an RTL bug.

The runner writes machine-readable JSON for all runs; curated copies and
reproduction commands are under `reports/phase2/`. Build products, detailed
logs, and failure artifacts stay in ignored `reports/generated/phase2/`.

The runner is fail-closed. It validates the runner return path, the JUnit XML
and custom JSON independently, expected test identity and count, absence of
failed/errored/skipped tests, and scenario/FIFO-depth/seed/accepted-target/
harness-mode metadata. Missing, malformed, contradictory, or incomplete
artifacts become FAIL; a `.validation.json` record is written. Synthetic
artifact tests cover these paths, including failures the custom JSON alone
would otherwise miss.

## 11. What Phase 2 establishes — and what it does not

**Established locally after review corrections:** the frozen RTL passed 26
Phase 1 checks, 49 golden-model tests, 10 scoreboard self-tests, 8
coverage-semantics tests, 34 runner-validation tests, 15 white-box directed
cocotb runs, 15 constrained-random runs with 15,000 accepted/completed
transactions, 6 randomized reset runs, 6 black-box-only portability runs,
73/73 corrected required functional coverage bins, and the latency/II
performance contract at FIFO depths 1, 3, and 4.

**Not established:** formal proof, RTL code coverage, exhaustive state-space
coverage, timing closure, physical PPA, an independent holdout, or AI repair
results. Hosted CI for the modified workflow has not been run because no
commit or push was made. Verilator+cocotb could not be used on native Windows
(documented in [PHASE1_REVIEW.md](../PHASE1_REVIEW.md)), so Icarus is the
primary cocotb simulator; Verilator remains the lint/elaboration tool.
The independent reviewer did not rerun RTL simulations; the corrected
revalidation above is local evidence.

No RTL defect was exposed in Phase 2, and no frozen RTL file was changed.
