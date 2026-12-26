# Learning note — Phase 3A.1 FIFO formal verification

This note is a practical walkthrough of the formal environment in
`formal/fifo/`. It assumes only basic digital logic and some SystemVerilog.
The worked example uses the real FIFO safety set, not a toy counter.

## 1. Why formal verification after simulation?

Phase 2 tested directed cases and 15,000 constrained-random transactions. That
is strong evidence that sampled inputs behave correctly, but a simulator can
only execute the inputs it was given. Formal verification asks a different
question:

> For every input sequence allowed by the environment assumptions, does the
> property hold at every reachable clock edge?

Simulation enumerates examples. Formal proof uses a finite-state model and a
solver (here `smtbmc` with Z3) to reason over all input assignments at once.
For the FIFO, the formal state is tiny; this makes the exhaustive question
tractable.

Neither approach replaces the other:

- Simulation is good for concrete data values, arithmetic, performance
  properties, and debugging realistic traffic sequences.
- Formal is good for safety invariants, control corner cases, and showing
  that no hidden short counterexample exists under stated assumptions.
- A formal safety proof does **not** prove that output data ordering is
  correct. This environment deliberately does not claim full data-order
  verification.

## 2. What “symbolic input” means here

The wrapper has four unconstrained design inputs at a clock tick:
`rst_n`, `in_valid`, `in_data[17:0]`, and `out_ready`. They are not driven by
a testbench sequence. On every cycle the solver may choose *any* 1-bit or
18-bit value allowed by the assumptions, and it searches for a path to an
assertion failure.

The clock is a formal step counter rather than a real-time square wave. A
transition is evaluated at each sampled `posedge clk`; `$past(x)` means the
value of `x` at the preceding sampled edge (more generally, preceding `n`
sampled edges for `$past(x,n)`).

The two-state FIFO implementation is not copied into the harness. The formal
wrapper instantiates the actual `rtl/sync_fifo.sv` module:

```systemverilog
sync_fifo #(.DATA_WIDTH(DATA_WIDTH), .DEPTH(DEPTH)) dut (
    .clk(clk), .rst_n(rst_n),
    .in_valid(in_valid), .in_data(in_data), .in_ready(in_ready),
    .out_valid(out_valid), .out_ready(out_ready), .out_data(out_data)
);
```

`in_ready`, `out_valid`, and `out_data` are DUT outputs, not inputs chosen by
the environment. The assumptions must never directly constrain these DUT
outputs. The only environment rules are about inputs (`rst_n`, source
validity/data) and are listed in section 4.

### Seeing the real internals

Checking a property such as “`dut_count` never exceeds `DEPTH`” needs the
actual DUT state, not a signal tied to zero. The native Yosys `read -formal
-sv` probe did not resolve hierarchical references: it treated `dut.inner`
as an implicitly declared undriven wire. A `bind` syntax probe was also not
accepted by the native frontend.

The environment therefore uses `read_slang --formal`, whose slang frontend
resolves hierarchical references. The runner then audits the *elaborated
RTLIL* to confirm connections, rather than trusting only the source text.
For example, the raw RTLIL contains a `$buf` cell from `dut.count` to
`dut_count` and initialized guard states:

```text
attribute \init 1'0
wire $pub@1126  # \f_past_valid
```

The audit checks the five internal aliases (`dut.count`, `dut.read_ptr`,
`dut.write_ptr`, `dut.push`, `dut.pop`), memory geometry, internal widths,
and the zero-initialized `f_past_valid` for each depth. This is why
instrumentation is part of the evidence, not an implementation detail.

## 3. Assertions, assumptions, and covers

These three constructs look similar in SystemVerilog but have completely
different meanings.

| Construct | Meaning | Who must satisfy it? | Example |
| --- | --- | --- | --- |
| `assert(expr)` | The property must be true on every reachable cycle | DUT + environment | `F01_occupancy_bounds: assert (dut_count <= FULL_COUNT);` |
| `assume(expr)` | The environment will satisfy this; it restricts the allowed input sequences | Testbench/environment contract | `A_initial_reset: assume(!rst_n);` on the first sampled edge |
| `cover(expr)` | There exists at least one reachable cycle where this is true | Nobody; it is a reachability goal | `C01_fifo_becomes_full: cover (dut_count == FULL_COUNT);` |

Do not turn a desired DUT property into an `assume`. If you assume
`dut_count <= DEPTH`, you prove only that your assumption is consistent, not
that the FIFO obeys it. Our F01 remains an assertion. Likewise, S01–S12 are
assertions, not assumptions: they must be proved by induction and cannot
silently restrict reachable states.

### Our assumptions

| Label | Code-level intent | Why legitimate |
| --- | --- | --- |
| `A_initial_reset` | On the first sampled edge only, require `rst_n=0`. | Both simulation tests and the hardware contract start with a synchronous reset. It establishes known control state before history-dependent properties run. |
| `A_source_holds_valid` | If the previous active cycle had a stalled valid input, the source keeps `in_valid=1` on the next active cycle. | Standard ready/valid obligation: a producer must not withdraw an unaccepted offer (unless reset is asserted). |
| `A_source_holds_data` | Under the same condition, `in_data` stays unchanged. | A transfer has one well-defined payload; a producer may not mutate it while waiting. |

The exact guard includes `rst_n` in both the previous and current cycle:
reset may cancel an outstanding offer. `out_ready` is never assumed. There is
no fairness/liveness assumption, no constraint on when reset may occur later,
and no assumption about DUT outputs or internal control. If an assumption
were too strong, cover witnesses would be limited or absent; the V01–V06
covers explicitly check that normal and stressed traffic remains possible.

### Covers are not proofs of safety

`cover(dut_count == FULL_COUNT)` finds one path to a full FIFO. That is useful
to show the state is reachable and to test assumptions, but it does not say
no overflow occurs. A cover is a “can this happen?” witness; an assertion is
a “must this hold?” obligation. The environment uses both and reports them
separately.

## 4. `$past`, history-valid guarding, and reset

`$past(x)` is meaningful only after at least one earlier sampled edge. An
uninitialized history value can make a property trivially fail, pass, or be
unpredictable, depending on the solver model. We make the edge count explicit:

```systemverilog
logic f_past_valid = 1'b0;   // verified initial value zero in RTLIL
always_ff @(posedge clk) begin
    f_past_valid <= 1'b1;
    if (!f_past_valid) begin
        A_initial_reset: assume (!rst_n);
    end
    if (f_past_valid) begin
        // every $past(...) is inside this guard
    end
end
```

After the first sampled edge, `f_past_valid` is one and `$past(...)` refers
to a defined prior sample. The initial reset ensures the first post-reset
state is the known reset state. There is no assumption that reset is zero
forever: later cycles may assert `rst_n=0` at any time.

Reset is handled with explicit priority. For example, F06 is evaluated only
when `$past(rst_n)` was high:

```systemverilog
if ($past(rst_n)) begin
    case ({$past(in_valid) && $past(in_ready),
           $past(out_valid) && $past(out_ready)})
      2'b10: F06_push_only_increments:
          assert (dut_count == ($past(dut_count) + 1'b1));
      ...
    endcase
end
if (!$past(rst_n)) begin
    F07_reset_clears_control:
        assert ((dut_count == '0) && (dut_read_ptr == '0) &&
                (dut_write_ptr == '0));
    F07_reset_invalidates_output: assert (!out_valid);
end
```

This says: if the previous edge was an active edge, occupancy follows the
observed handshakes; if the previous edge was a reset edge, control clears.
The memory is deliberately not required to reset. After reset, stale memory
bits are irrelevant because count=0 and `out_valid=0`; only a legal
push-then-pop sequence can expose an entry.

## 5. The required safety properties in plain language

| ID | What it prevents / guarantees |
| --- | --- |
| F01 | Occupancy cannot become a value outside 0..DEPTH. |
| F02 | An empty FIFO cannot pop; no underflow. |
| F03 | A full FIFO cannot accept a push unless a pop occurs on the same edge; no overflow. |
| F04/F05 | Read/write pointers never leave 0..DEPTH-1, including at wrap. |
| F06 | Occupancy next state is correct for all four externally observed handshake combinations: push-only +1, pop-only -1, both hold, neither hold. |
| F07 | During reset both handshake outputs are masked; after a reset edge count and pointers clear and `out_valid` is low. Memory clear is not required. |
| F08 | Once a valid output is stalled, it remains valid and data-stable until accepted or reset. |

F08 is more than “output does not glitch”. It protects a stalled producer:
if the consumer has not taken a word, the source may hold its offer; the FIFO
must not silently advance, change data, or withdraw valid. Its precise guard
is:

```systemverilog
if ($past(rst_n) && $past(out_valid) && !$past(out_ready) && rst_n) begin
    F08_stall_valid_stable: assert (out_valid);
    F08_stall_data_stable: assert (out_data == $past(out_data));
end
```

Current `rst_n=0` is the only reset exception. There is no assumption on
`out_ready`, so the solver may hold it low for arbitrary numbers of cycles.

## 6. Strengthening invariants and why they are allowed

Some proofs need extra true statements to make the induction step go through.
We assert S01–S12 in the same formal design. They are obligations to prove,
not constraints that narrow the environment. Representative examples:

```systemverilog
S01_pointer_count_relation:
    assert (dut_write_ptr == reduced_write_ptr[ADDR_WIDTH-1:0]);
S04_internal_push_matches_external:
    assert (dut_push == (in_valid && in_ready));
S08_out_data_is_head:
    assert (out_data == dut.memory[dut_read_ptr]);
S11_read_ptr_advances:
    assert (dut_read_ptr == $past(read_ptr_inc));
```

S01 relates write pointer, read pointer, count, and the explicit modulo-DEPTH
wrap. S09–S12 spell out pointer advance/hold with the same explicit
last-address wrapping used by the DUT. S02/S03 are the exact ready/valid
equations. S04/S05 connect the internal push/pop the DUT uses to the
externally observed handshakes. These ties make the state space inductive:
the proof can assume the invariant has held through previous steps and show
it survives the next DUT transition.

The invariants are not a substitute for the properties. A strengthening
invariant must itself pass basecase and induction; it cannot simply assume
the desired conclusion. All S01–S12 were proved along with F01–F08.

### Worked proof idea: push-only occupancy transition

Consider F06's `2'b10` case: previous active cycle had external acceptance
`in_valid && in_ready = 1` and no output acceptance (`out_valid && out_ready
= 0`).

1. The external readiness equation S02, and reset-mask S03, connect external
   handshakes to internal push/pop. S04/S05 also assert the internal signals
   equal those external expressions.
2. In the actual RTL, an accepted push writes `memory[write_ptr]`, advances
   the write pointer (with wrap), and increments `count`.
3. A no-pop cycle leaves the read pointer and count-decrement path inactive.
   Therefore count at the next sampled edge is `$past(dut_count)+1`.
4. The wrapping facts in S09/S10 and the pointer/count relation S01 prevent
   the state from escaping the legal pointer range; S06/S07 constrain the
   possible relations between pointers when partial/empty/full.
5. The solver proves the same argument for pop-only, simultaneous, neither,
   and reset through their respective cases. The basecase establishes the
   inductively assumed statement for the initial post-reset state; the
   induction step keeps the full invariant set over each next transition.

The proof report's “induction depth 18” means the solver needed to unroll
18 time steps for the temporal induction argument to converge (it tried
depths 20, 19, and succeeded at 18). The basecase was checked through step
19. This is stronger than the separate BMC length, but still finite and tool
specific.

## 7. BMC in practice

Bounded model checking (BMC) unrolls the transition relation for a fixed
number of cycles and asks the solver: can any assertion fail within these
steps? “PASS at depth 32” means no assertion failed at sampled steps 0
through 31 for any allowed input sequence, for that configuration.

Observed in this project:

| Configuration | Bound | Deepest checked step | Result |
| --- | ---: | ---: | --- |
| DEPTH=1, DATA_WIDTH=18 | 32 | 31 | PASS, no counterexample |
| DEPTH=3, DATA_WIDTH=18 | 32 | 31 | PASS, no counterexample |
| DEPTH=4, DATA_WIDTH=18 | 32 | 31 | PASS, no counterexample |

BMC is useful during development because a failure gives a short concrete
trace that can be replayed and debugged. It is not an unbounded proof: a bug
that requires 33 cycles would be missed. We therefore label BMC “PASS
(bounded)” and rely on the separate k-induction proof for unbounded safety.

## 8. Induction in practice

Temporal k-induction has two obligations:

- **Basecase:** all assertions hold for the first `k` sampled steps from the
  assumed initial state. Our basecase config is depth 20 and the log shows
  checking through step 19.
- **Induction step:** assuming the assertions hold for the previous `k`
  steps, show they must hold at the next step, for all allowed inputs. The
  solver tries some `k` values; in all our proof tasks it printed
  “Trying induction in step 20..”, then 19, then 18, followed by “Temporal
  induction successful.”

Together, a passing basecase and induction step establish the assertion set
for all reachable times from the initial state. Actual observed results:

| Configuration | Basecase deepest step | Induction depth | Result |
| --- | ---: | ---: | --- |
| DEPTH=1 | 19 | 18 | PASS — unbounded k-induction |
| DEPTH=3 | 19 | 18 | PASS — unbounded k-induction |
| DEPTH=4 | 19 | 18 | PASS — unbounded k-induction |

No counterexample arose. No proof task was reported as UNKNOWN, ERROR, or
TIMEOUT. The proof depends on the assumptions in section 3 and on all
strengthening assertions being present; the runner validates the exact
26-assertion XML inventory so a silently removed assertion cannot become a
false PASS.

## 9. Covers and the vacuity/overconstraint audit

A formal proof can be vacuous if the assumptions make the checked scenario
unreachable. For example, assuming “invalid traffic never occurs” might make
an overlap property easy but useless. Our extra covers `V01`–`V06` check the
environment from the other side:

- V01/V02: inputs and outputs are actually accepted.
- V03: FIFO reaches empty after a nonempty cycle without reset.
- V04: output backpressure is reachable.
- V05: **active-cycle** input backpressure is reachable with `rst_n=1`,
  `in_valid=1`, `in_ready=0`, and occupancy exactly `DEPTH`.
- V06: reset is reachable after at least one active non-reset sampled cycle.
- C01/C03/C04/C09 also supply full, simultaneous, simultaneous-full, and
  occupied-reset witnesses.
- C11 is the new recovery sequence: accepted pre-reset input, reset while
  occupied, reset release, new post-reset accepted input, and successful
  post-reset output acceptance.

All 17 cover labels (C01–C11 required plus V01–V06 audit) were reached at
depth 1, depth 3, and depth 4 — 51 configuration-specific reached goals.
The required cover witnesses were not dropped because unreachable. C05/C06
now require the actual post-operation pointer value zero following an active
accepted pop/push at `LAST_ADDR`, not just `ptr == LAST_ADDR` before the
operation. At depth 1, the pointer is one bit and the only legal address is
zero; the post-pop/post-push pointer remains zero, the zero-distance
wrap-to-self case. This is explicitly stated in the code, report, and JSON
catalog rather than silently pretending there are multiple addresses.

Witnesses:

- 40 VCD files (11 at depth 1, 15 at depth 3, 14 at depth 4; 220,618 bytes),
  stored under `reports/phase3a/fifo/witnesses/`. The original 32 v1 traces
  are preserved at `reports/phase3a/fifo/history/phase3a1_v1/witnesses/`.
- The JSON results map each cover ID at each depth to its witness step and
  VCD path.
- Many covers share one trace, so the number of traces is smaller than
  17 × 3 reachable goal instances.

### What the FV-01 review correction teaches

A short cover expression can be accidentally vacuous for the scenario it was
meant to demonstrate. The old V05 was `in_valid && !in_ready`; it was reached
while `rst_n=0`, when `in_ready` is deliberately masked low and occupancy was
zero. That is reset behavior, not genuine active input backpressure. The
corrected goal requires `rst_n=1`, `in_valid=1`, `in_ready=0`, and
`dut_count == FULL_COUNT` together. V06 similarly requires `f_active_seen`,
a zero-initialized latch proving an active non-reset cycle occurred before
the later reset. These are cover-only history registers, not assumptions.

The new C11 goal also shows that history must be reset-aware. A monotonic
“seen accepted/seen reset” flag could allow a sequence to appear satisfied
after an intervening reset invalidated it. The five-state recovery machine
therefore moves from `PRE_ACCEPTED` to `IN_RESET` only when reset is sampled
while occupied, holds `IN_RESET` across consecutive reset cycles, then
requires release and a newly accepted input before `POST_ACCEPTED` can reach
the output-acceptance cover. A reset in `RELEASED` or `POST_ACCEPTED`
discards that attempt. All history state is zero-initialized and checked in
the elaborated RTLIL.

A cover PASS is not a safety proof; it records that the state or event was
reachable in at least one allowed run. It also does not prove all possible
input combinations were explored; that is the assertion tasks' job.

## 10. Fail-closed result validation

A common scripting mistake is to print PASS if a command exited without an
obvious error, even after a timeout, missing log, missing cover, or partially
written JSON. The Phase 3A.1 runner and `fifo_results.py` prevent that:

- baseline annotated tag object, its peeled target commit, tag type, and all
  RTL hashes must match before tasks; `--baseline-check` performs this
  preflight;
- each task needs sby exit 0, a parsed sby status file `PASS`, a matching
  `DONE (PASS, rc=0)` line, and a valid sby XML with exact assertion/cover
  inventories;
- actual BMC `engine_0/logfile.txt` evidence must list every assertion-check
  step 0..31 (no gaps), explicitly report `Status: passed`, and carry a
  matching SHA-256; the summary bound/step metadata is cross-checked;
- actual basecase engine evidence must list every assertion-check step 0..19
  and report success; `basecase_depth` must be 20 and
  `basecase_checked_through_step` must be 19;
- actual induction evidence must show tries in 1..20 ending at the reported
  success step, “Temporal induction successful.”, and `Status: passed`;
- cover tasks need all required/audit labels mapped to existing nonempty VCD
  witnesses;
- a final `validate_formal_summary` check rejects missing tasks, missing
  assertions/covers, statuses `FAIL`/`UNKNOWN`/`ERROR`/`TIMEOUT`,
  incomplete/truncated step lists, missing success markers, invalid
  induction steps, contradictory summary/engine statuses, wrong basecase
  depth or checked-step value, missing engine evidence/tools/instrumentation,
  and malformed roots.

The synthetic tests do not invoke a solver. They build valid summaries and
mutate each evidence field to verify the validator refuses to emit PASS. The
suite now contains **29 tests**, adding the FV-02 negative cases: truncated
basecase/BMC evidence, missing intermediate basecase/BMC steps, missing
basecase/BMC success markers, incorrect basecase depth, invalid induction
step, missing induction success marker, contradictory result metadata, and
failed engine evidence paired with a PASS summary. In particular, changing
`prove_d4.basecase_checked_through_step` from 19 to 0 now fails validation.
That makes the failure paths explicit and repeatable, separately from the
real solver results.

## 11. Limits of solver results

Always pair a formal PASS with its scope:

1. **Parameter scope:** DEPTH 1, 3, 4 and DATA_WIDTH 18 only. There is no
   proof for arbitrary positive depths, non-18 widths, or all data values
   beyond the symbolic width.
2. **Property scope:** F01–F08 safety and readiness/wrap invariants. Full
   data ordering/data integrity is not proved. S08 merely ties `out_data` to
   the current head memory entry.
3. **Assumption scope:** source-hold and initial-reset contract only. No
   assumption on output readiness, no fairness. A different environment may
   violate F08, for example an out-of-contract source that retracts valid.
4. **Solver scope:** Z3 4.15.5 with Yosys/SBY 0.72+113. A PASS is a result of
   this finite model and tool version, not a mathematical proof independent
   of the encoding.
5. **BMC vs proof:** the bound-32 PASS does not imply unbounded safety; only
   the successful k-induction tasks do.
6. **Coverage vs proof:** covers show reachability, not universal behavior.
7. **Missing gates:** no top-level accelerator formal, mutation benchmarks,
   AI repair, independent holdout, or timing/PPA signoff is present.

## 12. Reproducing the evidence

On this Windows host:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode bmc
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode prove
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode cover
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
```

Equivalently on GNU Make: `formal-fifo-bmc`, `formal-fifo-prove`,
`formal-fifo-cover`, `formal-fifo-check`. The full run validates all nine
tasks fail-closed and then writes `reports/phase3a/fifo/results.json`.
Generated sby workdirs stay under ignored
`reports/generated/phase3a/fifo/`. Actual results and observed runtime are in
the Phase 3A.1 report and JSON; this note describes how to read and
generalize those results, not a substitute for the evidence files.
