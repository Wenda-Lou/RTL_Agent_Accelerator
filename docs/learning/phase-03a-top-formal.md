# Phase 3A.2 learning note — top-level formal, ghosts, stalls, timing, and induction

This note is the worked explanation for the local Phase 3A.2 top-level formal
work. The authoritative machine-readable run record is
[reports/phase3a/top/results.json](../../reports/phase3a/top/results.json);
the engineering summary is
[PHASE3A_TOP_REPORT.md](../PHASE3A_TOP_REPORT.md).

## 1. From a FIFO proof to the whole accelerator

Phase 3A.1 proved safety of the reusable FIFO in isolation. That did not prove
that `dot_product_top` used the FIFO correctly. A top-level property can fail
even though both the FIFO and the compute stages are individually reasonable
if valid, ready, push or pop are connected wrongly.

Phase 3A.2 instantiates the actual `dot_product_top` and uses `read_slang` to
observe selected internal nets. The formal environment does **not** replace
the multipliers, adder tree or FIFO with a behavioral model. The observation
list is audited in raw RTLIL for connectivity, driver presence, width and
literal substitution.

The additional state is real hardware state:

- `stage1_valid`, four 16-bit product registers;
- `stage2_valid`, an 18-bit sum register;
- FIFO read/write pointers and occupancy, plus the stored data array;
- global control `advance`, `in_ready`, `fifo_in_ready`, push and pop.

The formal-only state is separate: `ghost_count`, the sampled-history guard,
and cover/timing history counters. The instrumentation audit walks the RTLIL
signal graph from those formal-only registers and checks that none of their
cones reaches a DUT-owned state register input. That is a structural
noninterference check, not a functional assumption.

## 2. Sampled-edge semantics

An assertion in an `always_ff @(posedge clk)` block is evaluated at a rising
edge using the values present **just before** that edge. The DUT also samples
those values. `$past(x)` means the value of `x` at the previous sampled edge.
Every assertion that uses `$past` is guarded by `f_past_valid`, which is
explicitly initialized to zero.

For an empty pipeline at the sampled acceptance edge `t0`, the useful timing
chain is:

| Sampled edge before the edge | Values that matter before the edge | State after the edge |
| --- | --- | --- |
| `t0` | empty; input handshake occurs | stage 1 holds transaction A |
| `t1` | stage 1 valid A, stage 2 empty | stage 2 holds A |
| `t2` | stage 2 valid A, FIFO empty, `out_valid=0` | FIFO push A; `out_valid` rises just after this edge |
| `t3` | `out_valid=1`; with `out_ready=1`, output handshake occurs | normal continuing state |

The distinction between **when a combinational signal rises** and **when a
sampled assertion can observe it** is essential. `out_valid` is derived from
the FIFO count, so it becomes high after edge `t2`; at sampled edge `t3` it is
seen high and accepted. The handshake latency from input acceptance `t0` to
output acceptance `t3` is three cycles. The first valid presentation is the
rise after `t2`, i.e. two cycle intervals after `t0`. T10 and the report use
this explicit edge convention rather than ambiguous "cycle count" wording.

Reset has two different meanings that T01 separates:

- **Current-cycle combinational masking.** While `rst_n=0`, top-level
  `in_ready` and `out_valid` are low immediately. That does not mean the
  internal valid bits were cleared before the clock edge.
- **Synchronous state clearing.** Valid bits and FIFO occupancy become zero
  only after a sampled edge with reset low. A reset pulse that never spans a
  rising edge does not clear state. The proof asserts clearing on the next
  sampled state after `$past(rst_n)==0`.

For a stall, the same pre-edge convention tells us what T03 must compare:
if `advance` was low on the preceding active sampled edge, then at the next
sampled edge `stage1_valid`, `stage2_valid`, `product0_q`–`product3_q` and
`sum_q` equal their `$past` values. T04 conversely checks the registered
state following an edge where `$past(advance)==1`.

## 3. Ghost state and transaction accounting

A ghost variable is formal state that is not part of the DUT. It is updated
only from externally visible events and used as an independent observer.

Here the two external events are:

```text
in_fire  = in_valid  && in_ready
out_fire = out_valid && out_ready
```

The formal-only 4-bit `ghost_count` starts at zero and updates only from those
two signals and reset. It never reads DUT occupancy, `stage1_valid`,
`stage2_valid` or FIFO pointers.

```text
ghost_next = ghost + in_fire - out_fire       (in 5-bit arithmetic)
reset: ghost_next = 0
```

The proof asserts, at every applicable sampled state:

```text
ghost_count == FIFO occupancy + stage1_valid + stage2_valid
```

That is a conservation equation between an external accounting observer and
two independent pieces of internal state. If the DUT silently dropped a
transaction, duplicated one, or failed to move a valid between stages, the
two sides could diverge while the DUT's own ready/valid equations looked
internally consistent.

An example at `FIFO_DEPTH=1`: with output stalled, accept A, B and C on
successive edges. After the third acceptance, A is in the FIFO, B is in
stage 2, C is in stage 1, and `ghost_count=3=FIFO_DEPTH+2`. For depth 3 the
maximum is 5 and for depth 4 it is 6. T07 proves those bounds.

The arithmetic is deliberately widened. A raw 4-bit subtraction from zero
would wrap to 15; that would be a silent modelling error. Instead the next
value is computed in five bits and T06 asserts it stays within the capacity.
Separate no-underflow and no-overflow assertions express the two failure
modes explicitly. Both widening and independent checks are part of the
evidence, not a proof annotation that can be disabled.

One subtlety: simultaneous `in_fire` and `out_fire` must hold the ghost
counter at the same value. That is a common streaming edge — a new input is
accepted while a FIFO output is consumed — so the update is naturally
`+in_fire - out_fire`, not two mutually exclusive cases.

## 4. Why conservation alone cannot prove data ordering

The ghost counter observes only transaction counts. It cannot see payload
identity. Suppose A is accepted before B. Replacing the FIFO head's A with B
while keeping all valid bits and occupancy the same would preserve
`ghost == occupancy + stage1_valid + stage2_valid` and every control cover.
Both a correct A-then-B implementation and an incorrect B-then-A ordering can
have identical occupancy trajectories.

Concrete example: accept A then B with no other traffic. A count-only proof
sees two outstanding transactions and two completions. It does not distinguish
output A,B from B,A. Arithmetic equivalence is also not what T04 proves:
T04 proves that `product0_q`–`product3_q` capture the actual multiplier
sources and that `sum_q` captures the actual adder-tree output. It does not
compare those values with an independent mathematical dot-product model.

T08 checks the actual FIFO connections and occupancy transitions, and TS06
only checks that `out_data` is the stored word at the actual read pointer.
None of these is a label-aware proof that the sequence at the output preserves
the acceptance order and payload of each input. A Phase 3A.3 data-order proof
would need per-transaction identity or a refined reference queue (or an
equivalent inductive payload invariant) and must not be inferred from this
occupancy proof.

## 5. Pipeline stall and recovery

The actual top-level control equations are:

```text
advance       = !stage2_valid || fifo_in_ready
in_ready      = rst_n && advance
fifo_in_valid = stage2_valid
fifo_in_ready = rst_n && ((count != FIFO_DEPTH) || pop)
```

The proof does not stop at restating those assignments. T05 computes an
independent reference from FIFO occupancy, stage-2 valid, reset and
`out_ready`, then asserts the DUT's internal advance/ready/input-ready
behavior matches it. It also proves named consequences:

- **Full, valid stage 2, no pop:** `fifo_in_ready=0`, so `advance=0` and
  `in_ready=0`. This is a genuine global stall. The stall covers require
  active reset-high operation, a full FIFO, a valid stage 2 and no pop.
- **Full with simultaneous pop:** `fifo_in_ready` is high because the full
  FIFO can replace its head on that edge. Stage 2 can transfer while an input
  is accepted. T08 asserts both push and pop and proves occupancy holds.
- **Full but stage 2 empty:** `!stage2_valid` makes `advance=1`, so the
  compute pipeline may accept another input even though the FIFO is full.
  This is bubble collapse at stage 2 only. The newly accepted work eventually
  reaches stage 2, where it can block.
- **Immediate recovery:** if the preceding active state was blocked and the
  blocking condition clears (for example `out_ready` rises), `fifo_in_ready`,
  `advance` and `in_ready` are high on that same cycle. There is no extra
  registered state delaying readiness.

For a depth-1 example, a full FIFO plus valid stage 2 and `out_ready=0` blocks
the compute pipeline. Asserting `out_ready=1` allows the head to pop and
stage 2 to replace it on the same edge; with continuous traffic the FIFO
occupancy remains one while the pipeline moves. If the sink then stalls
indefinitely, the design is allowed to stay blocked indefinitely; no fairness
or eventual-readiness assumption exists.

## 6. Conditional latency versus general safety

The general safety environment is deliberately hostile: reset can be asserted
at any later time, inputs can be bubbles or arbitrary data, and
`out_ready` can stay low forever. In that environment there is no finite
latency bound, because a transaction may be held by a full FIFO and a stalled
sink indefinitely. A property claiming fixed latency there would be false or
would require an unsound assumption.

T10 is therefore in **separate conditional tasks** with `TIMING_MODE=1`. Only
those tasks add reset-free, continuously valid input and continuously ready
output after the initial reset. Those assumptions are never present in the
T01–T09 general tasks.

Under the empty-start conditional scenario:

- the first input acceptance occurs at the first active sampled edge, age 0;
- no `out_valid` is sampled high at ages 0, 1 or 2;
- after the rise following the second subsequent edge, `out_valid` is first
  sampled high at age 3; with `out_ready=1` the output handshake occurs there;
- from age 3 onward both input and output fire every sampled edge, so the
  initiation interval is one cycle.

The cover pair `TT01` and `TT02` witnesses the first handshake and the
sustained stream. General audit covers show that bubbles, output
backpressure, active input backpressure and later resets are reachable, so
the general environment is not overconstrained.

## 7. Induction and strengthening invariants

The BMC tasks unroll 32 transitions and check assertion safety through step
31. A passing BMC run means no counterexample of that bounded length; it
does not prove all future cycles. The `prove` tasks use temporal
k-induction. `yosys-smtbmc -i` first proves a basecase, then searches for an
inductive step. A successful result requires the exact engine evidence:
complete basecase steps, `Temporal induction successful.`, a status of
`passed`, and the actual successful induction step. The grader rejects a
bounded-only, timeout, unknown or incomplete run rather than calling it PASS.

Induction needs invariants that are stronger than the individual required
properties. The proof set includes FIFO pointer/count relations, pointer
bounds, legal distinct/equal pointer cases, head-data equality, pointer
advance/hold cases, ghost conservation and range checks. All are **asserted
and proved**, not assumed. The actual top-level proof re-establishes these
FIFO facts over the instantiated FIFO; it does not import a Phase 3A.1 result
as an assumption.

A real debugging example from this work: an early exploratory proof at
`FIFO_DEPTH=1` failed in induction on `TS03_fifo_pointer_count_relation` and
`TS05_fifo_empty_or_full_pointers_equal`. The induction trace started from an
arbitrary state with `count=1` and both one-bit pointers equal to `1`. A pop
then wrapped the read pointer to `0` while the write pointer stayed `1` and
`count=0`, contradicting the empty-pointer invariant. That state is
unreachable for depth 1 because the only legal pointer is `0`. Adding the
proved pointer bounds `TS11`/`TS12` (`ptr <= 0`) excluded the spurious
inductive state and the proof passed. This was an incomplete strengthening
set, not an RTL bug and not a counterexample starting from the real initial
reset state. The diagnostic trace is preserved separately under
`reports/phase3a/top/diagnostics/` and is clearly labelled non-RTL.

## 8. Vacuity and overconstraint risks

An assertion with an impossible antecedent is trivially true. A proof can
also pass because assumptions quietly forbid the interesting behavior. We use
covers and assumption audits to reduce those risks.

For example, if a proof assumed that `out_ready` is always high, a claim about
output stability under backpressure would be vacuous. The general environment
does not assume that. `TV04_output_backpressure` reaches `out_valid &&
!out_ready`; `TV05_active_input_backpressure` reaches an active blocked
input; `TV06_later_arbitrary_reset` reaches a reset after active operation;
and `TV08_output_stall_threeplus` reaches an extended output stall. The
required covers likewise reach full FIFO, maximum total occupancy, a global
stall for at least three cycles, full-FIFO replacement, drain after maximum
occupancy, and reset while the output is stalled.

Covers themselves are witnesses, not safety proofs. Their history registers
are zero-initialized and reset-sensitive. For example, `TC01` specifically
requires the first release before any active cycle and empty control state;
it cannot be satisfied by an arbitrary mid-run empty FIFO. `TC02` uses a
single-transaction tracker so a second input acceptance disqualifies that
goal. `TC09` requires the third consecutive active global stall. `TC13`
requires a maximum-occupancy flag from the same reset epoch. Thus a cover
cannot accidentally be credited to the initial reset, reset masking or stale
history.

The timing assumptions are deliberately quarantined in separate tasks. Their
non-vacuity covers `TT01`/`TT02` show that the constrained scenario still
reaches a first output handshake and a sustained stream. This does not prove
that the assumptions are true for every system environment; it only proves
the conditional contract under its documented conditions.

The independent review sharpened several witnesses without changing any
safety assertion. `TC04` now also requires current-cycle `rst_n`, so it
cannot be witnessed during reset masking merely because previous-cycle
history looked active. `TC11` now requires the full FIFO, empty stage 2,
downstream not ready, FIFO not ready to accept, and global advance/input-ready
high: this is the specific bubble-collapse-at-stage-2 condition, not merely
an advance in some other full-FIFO state. `TC17` remains the ordinary
post-reset completion witness. A separate `TC18` uses a zero-initialized
cover-only state machine to remember a later reset that found outstanding
transactions, then requires a new accepted transaction after release and a
successful completion before any intervening reset. The tracker's state is
audited like every other formal-only register and is never an assumption or
DUT input.

## 9. Reading a formal counterexample waveform

If a safety assertion fails, the Sby log names the failing assertion, for
example `Assert failed in top_formal: T02_out_data_stable_under_stall`, and
writes a VCD such as `engine_0/trace.vcd` for BMC. For a failed induction
step the file is `trace_induct.vcd`. For a cover task, the `PASS` summary maps
each reached statement to its `trace*.vcd`; the curated JSON records the
goal-to-witness mapping and SHA-256.

Read the waveform with the same sampling convention as the RTL:

1. Find the failing time in the log. In the VCD, each time step is a sampled
   clock edge. Values shown for that step are sampled at the edge, not after
   the next state update.
2. Check `rst_n` and `f_past_valid` first. If `rst_n=0`, distinguish
   combinational masking from the state clearing on the following sampled
   state. If `f_past_valid=0`, a `$past` expression is intentionally not
   active yet.
3. Reconstruct the handshake at the previous sampled edge:
   `in_fire = in_valid && in_ready`, `out_fire = out_valid && out_ready`.
   Compare those with the next-state values of `stage1_valid`,
   `stage2_valid`, FIFO `count`, pointers and `ghost_count`.
4. Inspect the assertion's antecedent and `$past` terms, not just the current
   cycle. A broken reset assumption can make a property fail for the wrong
   reason; a missing strengthening invariant can make an induction step fail
   on an unreachable state.
5. If the trace is an induction counterexample, try to lift it to a genuine
   state reachable from reset. The depth-1 pointer example above is spurious
   because it has a pointer value outside the legal address bound. Add and
   prove the necessary invariant; do not weaken the property or add an
   unjustified assumption.

Concrete state to recognize in a cover witness: after filling depth 1 with
out_ready low, `count=1`, `stage1_valid=1`, `stage2_valid=1` and
`ghost_count=3`. The global-stall condition is composed of active reset,
full FIFO, no pop and a valid stage 2. Seeing those values together explains
why `in_ready` is low without inventing an extra stall controller.

Formal-result validation follows the same "do not trust the aggregate alone"
principle. In the pinned Sby XML, a skipped property has a `<skipped/>`
child, a passed property has no status child, and an executed COVER has a
`tracefile` attribute. A suite whose `tests`/`skipped` totals are right can
still lie property-by-property if an assertion is skipped while a cover is
executed. The corrected parser checks each testcase's state against its type
and task mode, requires a tracefile for every executed cover, checks unique
identities and consistent aggregate counts, and cross-checks cover engine-log
steps against the `PASS` summary and XML witness mapping. Aggregate counts and
an inventory set are evidence only after the individual records agree.

## 10. What Phase 3A.2 did and did not establish

The recorded run proves the T01–T09 safety and conservation properties for
the actual top at depths 1, 3 and 4, and conditional T10 timing under its
separate environment. It also proves the strengthening invariants and
reaches all required, audit and timing cover goals, with a VCD witness for
each goal's curated mapping. BMC, k-induction, engine-log evidence and cover
witnesses all need to pass before the summary is accepted.

It does **not** prove arithmetic equivalence to an independent mathematical
model, FIFO data ordering/payload identity, liveness or fairness, arbitrary
FIFO depths or data widths, asynchronous reset, or any mutation/repair
result. Those are separate gates requiring their own specifications and
evidence.
