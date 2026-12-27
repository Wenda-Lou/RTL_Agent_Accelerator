# Phase 3A.2 top-level pipeline and streaming formal verification

This directory proves properties of the **actual** `rtl/dot_product_top.sv`
and its instantiated children:

- `rtl/int8_multiply_lanes.sv`
- `rtl/dot_product_add_tree.sv`
- `rtl/dot_product_top.sv` (both registered compute stages and global control)
- `rtl/sync_fifo.sv` (the real output FIFO instance)

The top-level ports remain the real accelerator interface: 64-bit `in_data`
and signed 18-bit `out_data`. No behavioral replacement or abstract DUT is
used. `FIFO_DEPTH` is checked at 1, 3, and 4.

## Files and tasks

| File | Purpose |
| --- | --- |
| `top_formal.sv` | Actual-DUT wrapper, general assumptions, T01–T10, TS01–TS12, cover histories |
| `top.sby` | 15 tasks: 9 general tasks plus conditional timing proof/cover tasks |
| `top_results.py` | Property/assumption/cover catalogs and fail-closed summary validator |
| `top_instrumentation.py` | Raw RTLIL alias, width, driver, initialization, and noninterference audit |

General tasks are `bmc_d{1,3,4}`, `prove_d{1,3,4}`, and `cover_d{1,3,4}` with
`TIMING_MODE=0`. Additional conditional tasks are
`timing_prove_d{1,3,4}` and `timing_cover_d{1,3,4}` with `TIMING_MODE=1`.

The engines are `smtbmc z3` for every task. BMC is configured for 32 steps,
proof for depth 20 (basecase plus k-induction), and cover for depth 40.

## General environment assumptions

Only the following ready/valid environment restrictions are active in the
general safety tasks:

1. **`A_initial_reset`** — reset is asserted at the initial sampled edge.
   Subsequent reset timing and duration are unconstrained.
2. **`A_source_holds_valid`** — a valid offered input that was blocked by
   backpressure remains valid on the next active cycle.
3. **`A_source_holds_data`** — that blocked input's data remains stable until
   acceptance or reset.

The source obligation is conditioned on the previous sampled edge being
active and stalled, and on the current cycle not being reset. Input data
values, input bubbles, downstream `out_ready` (including indefinite stalls),
simultaneous input/output handshakes, and later resets remain unconstrained.
There is no fairness, eventual-readiness, occupancy, progress, or DUT
correctness assumption. Only `A_initial_reset` applies at the first edge;
all history assertions using `$past` are guarded by the explicitly
zero-initialized `f_past_valid`.

### Separate conditional timing scenario

`TIMING_MODE=1` adds exactly three assumptions, only for the
`timing_prove_d*` and `timing_cover_d*` tasks:

- `A_timing_reset_free` — `rst_n` remains high after the initial reset edge.
- `A_timing_continuous_input` — `in_valid` is high on every active sampled
  edge after initial reset.
- `A_timing_continuous_output_ready` — `out_ready` is high on every such edge.

These are the explicitly defined non-stalling, reset-free conditions for
T10. They are compiled only into the timing tasks and never enter the
general T01–T09 proofs or their covers.

## Required property matrix

| ID | Scope | Assertion groups |
| --- | --- | --- |
| **T01** | Reset correctness | Current-cycle interface masking; state cleared only after the sampled reset edge: both valid bits and FIFO occupancy |
| **T02** | Output stability | Under `out_valid && !out_ready`, next active sample keeps valid high and data stable (reset exception) |
| **T03** | Pipeline stall stability | When global advance is disabled on an active edge, both valid bits, four product registers and `sum_q` hold |
| **T04** | Pipeline advancement | When advance is enabled, stage-1 valid captures the input handshake; stage-2 valid follows old stage-1; valid bubbles propagate; product registers capture lane-product sources and `sum_q` captures `sum_comb` |
| **T05** | Backpressure | Independent count/stage-2 reference equations for FIFO ready, advance and input ready; full with valid stage-2 and no pop blocks; full simultaneous pop permits replacement; full with empty stage-2 advances; immediate unblock recovery |
| **T06** | Transaction conservation | Ghost counter updated only from external `in_fire`/`out_fire`; reset clear; widened next-state equality; conservation `ghost == FIFO occupancy + stage1_valid + stage2_valid`; independent no-underflow/no-overflow and range checks |
| **T07** | Capacity bound | `ghost <= FIFO_DEPTH + 2`; output acceptance requires nonzero ghost outstanding work |
| **T08** | FIFO integration | Actual FIFO input valid/data and output ports wired to stage-2/top; push/pop equal stage-2 transfer and output acceptance; all four occupancy-transition cases; full replacement; blocked stage-2 retained |
| **T09** | Reset recovery | After a sampled reset, ghost outstanding and control state are zero; no `out_valid` before three active post-reset sampled edges; valid output requires outstanding work |
| **T10** | Conditional latency/throughput | Only in timing tasks: empty-start first input acceptance; no output valid before age 3; first sampled valid after the two-cycle rise; handshake at latency three; sustained one-cycle initiation from age 3 onward |

The ghost counter is a 4-bit state (`GHOST_WIDTH=4`). Its next-state arithmetic
is explicitly widened to 5 bits before comparison with the capacity bound,
so an attempted underflow or overflow cannot hide as modular wraparound.
The capacity is 3, 5, and 6 for depths 1, 3, and 4 respectively.

T04 deliberately proves capture of the RTL's actual combinational sources,
not equivalence to an independent mathematical multiplier or dot-product
model. T06/T08 establish accounting and FIFO integration, not payload identity
or data ordering.

## Strengthening invariants

`TS01`–`TS12` are proved assertions, not assumptions. They carry the FIFO
control facts needed for inductive convergence:

- `out_valid` reference equation and occupancy bound;
- write pointer = `(read_ptr + count) modulo FIFO_DEPTH`;
- distinct pointers for partial occupancy and equal pointers for empty/full;
- output data equals the actual memory head;
- pointer advance/hold cases from reference push/pop;
- legal read/write pointer bounds (depth 1 forces the sole legal pointer 0).

The top-level proof uses the actual FIFO and re-establishes these facts. It
does not assume a Phase 3A.1 result without discharging it in this proof.

## Covers and witnesses

The general cover tasks require all 18 named scenario covers per depth:

`TC01_initial_reset_release`, `TC02_single_transaction_complete`,
`TC03_continuous_input_output`, `TC04_bubble_propagates_to_stage2`,
`TC05_both_pipeline_stages_occupied`, `TC06_fifo_full`,
`TC07_max_total_outstanding`, `TC08_genuine_global_pipeline_stall`,
`TC09_three_consecutive_global_stalls`,
`TC10_full_fifo_simultaneous_push_pop`,
`TC11_full_fifo_empty_stage2_advance`,
`TC12_immediate_recovery_after_stall`,
`TC13_drain_after_maximum_occupancy`,
`TC14_reset_during_active_computation`,
`TC15_reset_during_full_occupancy`,
`TC16_reset_while_output_stalled`, and
`TC17_post_reset_transaction_completion`, and
`TC18_later_reset_outstanding_recovery_completion`.

`TC04` requires current-cycle `rst_n=1` in addition to its advancing-edge
history. `TC11` reaches a full FIFO with empty stage 2, downstream
`out_ready=0`, FIFO unable to accept, and global `advance`/`in_ready` high.
`TC17` remains the ordinary post-reset completion cover. `TC18` is separate:
its zero-initialized `f_later_reset_stage` tracker records a later sampled
reset with `ghost_count != 0`, then requires a new accepted transaction after
release and a successful output completion without an intervening reset.

Eight further general audit covers (`TV01`–`TV08`) exercise accepted input
and output, input bubbles, downstream backpressure, active input
backpressure, a later reset, simultaneous handshakes, and a three-cycle
output stall. The timing cover tasks add `TT01` and `TT02` for first-valid
latency and sustained throughput. Cover histories are explicitly
zero-initialized and reset-sensitive; they cannot be satisfied by the
initial reset edge or unrelated state. Mapping from every reached cover to
its copied VCD witness is in
`reports/phase3a/top/results.json`.

## Instrumentation and fail-closed evidence

`top_instrumentation.py` elaborates the actual RTL with
`read_slang --formal` and inspects the raw RTLIL. For each depth it checks
all 23 hierarchical observation aliases for:

- an exact named buffer connection from the intended DUT signal;
- matching expected/source/alias/buffer widths;
- a real source driver and a single alias driver;
- no unexpected `obs_*` alias.

It also checks all eleven explicit formal-only state registers (including the
ghost and `f_past_valid`) have a zero `init` attribute, and performs a
forward signal-graph reachability check showing none of their Q nets reaches
any DUT-owned state D input. These are assertions/audits, not assumptions.

`top_results.py` rejects missing, stale, malformed, contradictory, or
incomplete evidence. The runner parses raw engine logs for complete BMC step
ranges, complete basecase step ranges, temporal-induction success step and
status markers, hashes logs and witnesses, and refuses to classify
bounded-only, timeout, unknown, or failed induction as unbounded PASS.

Sby's pinned JUnit-format XML is validated per testcase, not only by aggregate
counts: a passed testcase has no status child, a skipped one has
`<skipped/>`, an executed passing COVER also has a `tracefile` attribute, and
the suite must have one matching build-execution record plus consistent
`tests`/`skipped`/`errors`/`failures` and `expect`/`status` properties. In
BMC/prove modes every required ASSERT must be executed/passed and every COVER
must be skipped; in cover mode every required COVER must be executed/passed
with a tracefile and every ASSERT skipped. Duplicate, missing, extra, skipped,
failed, errored or contradictory records fail closed. Cover engine logs are
also cross-checked against `PASS` summaries and XML tracefile mappings, and
the copied witness is hashed. The negative tests, including the reproduced
skipped-assertion/executed-cover swap, are in
`verification/infrastructure/test_top_formal_automation.py`.

## Reproduction

Run from the repository root with the pinned OSS CAD Suite tools and Python
dependencies available:

```bash
python scripts/run_phase3a_top_formal.py --baseline-check
python scripts/run_phase3a_top_formal.py --all
```

or `make formal-top-check`. To replay one SymbiYosys task:

```bash
sby -f formal/top/top.sby bmc_d4
sby -f formal/top/top.sby timing_prove_d3
```

The runner creates fresh task directories under
`reports/generated/phase3a/top/`, copies only the curated VCD witnesses to
`reports/phase3a/top/witnesses/<task>/`, writes the validated structured
record to `reports/phase3a/top/results.json`, and preserves the exact engine
logs and raw instrumentation RTLIL in the generated directory.

## Scope limits

- Only `FIFO_DEPTH` 1, 3, and 4 with the actual fixed 18-bit output data
  width are proved; there is no arbitrary-parameter claim.
- Arithmetic equivalence to an independent mathematical model is outside
  Phase 3A.2.
- Full FIFO data ordering and payload identity are not proved; that is
  Phase 3A.3 work and must not start without review.
- T10 is conditional and is not a general-environment liveness claim.
- Covers show reachability only, not exhaustive functional coverage.
- The proof target is the single-clock synchronous design; no asynchronous
  reset, multi-clock, fairness, or liveness claim is made.
