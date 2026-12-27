# Phase 3A.1 report — FIFO formal verification

**Date:** 2026-12-25

> **Final disposition (2026-12-26): APPROVED, MERGED, AND HOSTED-CI VALIDATED.**
> The independent review approved Phase 3A.1. It was committed as
> `ce91d8b3015f73ae316fb41414eaef2aca414daa` on `phase3a-fifo-formal`,
> fast-forward merged into `main`, and validated by new main-branch GitHub
> Actions Run #11: all three jobs passed. The feature-branch Run #10 also
> passed. The detailed local results below remain the corrected v2 evidence
> recorded before approval; they are not a hosted-CI transcript.

**Local verdict at review handoff: PASS** — FIFO safety, reachability, and
regression-protection criteria met locally after review corrections.
Independent review later approved the work and the final disposition above
supersedes the earlier pending-status statements retained in the historical
text below.

**Review revision:** This report incorporates the independent-review
conditional-pass corrections FV-01, FV-02, and FV-03 documented in
[PHASE3A_FIFO_REVIEW.md](PHASE3A_FIFO_REVIEW.md). The original v1 evidence is
preserved unchanged under `reports/phase3a/fifo/history/phase3a1_v1/` and in
the original `SiliconPilot-V_Phase3A1_Review.zip`.

## 1. Scope and result summary

Phase 3A.1 creates the first independent formal verification environment for
the existing reusable synchronous FIFO. The verified DUT is the actual,
unchanged `rtl/sync_fifo.sv` at `DATA_WIDTH=18` and `DEPTH` 1, 3, and 4. No
top-level accelerator formal proof or full FIFO data-order proof is claimed.

All required local gates passed:

| Gate | Actual result |
| --- | --- |
| Frozen Phase 2 baseline | `v0.2.0-functional-dv` at `ec04fafbc98006e872ac620d6e71b259bbe251b6`; all four RTL hashes unchanged |
| Instrumentation audit | PASS — five DUT internal aliases, memory geometry, internal widths, zero-initialized history guard and all seven auxiliary history registers |
| BMC (3 configurations) | PASS — bound 32, checked through step 31, 26 assertions each |
| Unbounded safety proof (3 configurations) | PASS — all F01–F08 and strengthening S01–S12 proven by k-induction; basecase through step 19; induction depth 18 |
| Required covers (11 × 3 depths, including new C11) | PASS — all 33 reached |
| Vacuity/overconstraint audit covers (6 × 3) | PASS — all 18 reached |
| Total cover goals (17 × 3 depths) | PASS — all 51 reached with 40 VCD witnesses |
| Summary validation | PASS — 0 errors; actual engine-log evidence, complete step ranges, success markers, induction evidence and auxiliary-state initialization checked |
| Phase 1 regression | PASS — 26/26 checks |
| Phase 2 regression | PASS — 15,000 random accepted/completed, 73/73 coverage bins, full white-box/black-box gates |
| Existing Python tests | PASS — 137 passed |

**Formal task runtime:** 32.048 s total measured wall clock for the nine tasks
on this Windows host. Per-task runtimes are recorded in
[results.json](../reports/phase3a/fifo/results.json) and below.

## 2. Frozen baseline and repository state

- **Repository:** `Wenda-Lou/RTL_Agent_Accelerator`
- **Approved baseline commit:** `ec04fafbc98006e872ac620d6e71b259bbe251b6`
- **Approved baseline tag:** `v0.2.0-functional-dv` (annotated tag object
  `4a4ce95c29c7189c10a89664d78be3bc877f98fd`)
- **Local branch for this work:** `phase3a-fifo-formal`, based at the baseline.
- **Implementation boundary:** local changes only during implementation; no
  commit, push, merge, or tag creation was performed before review. The untracked
  `SiliconPilot-V_Phase2_Review.zip` was preserved.
- **RTL unchanged:** `git diff baseline -- rtl` is empty and all frozen hashes
  match:

| Frozen RTL file | SHA-256 |
| --- | --- |
| `rtl/sync_fifo.sv` | `7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` |
| `rtl/int8_multiply_lanes.sv` | `d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620` |
| `rtl/dot_product_add_tree.sv` | `14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72` |
| `rtl/dot_product_top.sv` | `d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c` |

## 3. Tools and environment

All tools came from the existing pinned `.tools` environment; no version was
changed or installed.

| Tool | Observed version |
| --- | --- |
| Yosys | 0.72+113, git `9e486d9dc`, Release, Windows x64 build |
| SymbiYosys (`sby`) | SBY v0.72 |
| Yosys-SMTBMC | Python script bundled with SBY v0.72 / OSS CAD Suite snapshot 2026-12-23; script SHA-256 `c6936cc0ffcfabc9eeef4a7158844e5908d72805f2d988fb5501898f55462692` |
| Z3 | 4.15.5, 64-bit |
| OSS CAD Suite | snapshot 2026-12-23, Windows x64, `.tools/oss-cad-suite` |
| Python (host `.venv`) | 3.12.14 |
| SymbiYosys engine | `smtbmc z3` for every BMC, proof, and cover task |

Yosys-SMTBMC has no separate `--version` flag in this distribution; its
bundled script hash is recorded above and in the JSON tool metadata.

## 4. Formal architecture and instrumentation

### 4.1 Files

```text
formal/fifo/
    fifo_formal.sv       actual-DUT wrapper, assumptions, assertions, covers
    fifo.sby             nine SymbiYosys tasks (3 modes × 3 configurations)
    fifo_results.py      property/cover catalog and fail-closed summary validator
    README.md            environment, commands, assumptions, result pointer
scripts/run_phase3a_fifo_formal.py
    instrumentation audit, sby task runner, parsed evidence, JSON/witness output
verification/infrastructure/test_fifo_formal_automation.py
    synthetic valid/incomplete/contradictory formal-summary tests
reports/phase3a/fifo/
    results.json          structured result summary
    witnesses/*.vcd      40 current VCD witness traces
    history/phase3a1_v1/ original v1 results + 32 historical VCDs
```

### 4.2 Actual DUT and single-clock model

`fifo_formal` is a wrapper with symbolic top-level inputs `rst_n`, `in_valid`,
`in_data[17:0]`, and `out_ready`; `clk` is the single formal clock. It
instantiates:

```systemverilog
sync_fifo #(.DATA_WIDTH(DATA_WIDTH), .DEPTH(DEPTH)) dut (
    .clk(clk), .rst_n(rst_n),
    .in_valid(in_valid), .in_data(in_data), .in_ready(in_ready),
    .out_valid(out_valid), .out_ready(out_ready), .out_data(out_data)
);
```

The actual `rtl/sync_fifo.sv` is read from the working tree; no FIFO
implementation, shadow FIFO, or storage array is recreated in the harness.
The `DATA_WIDTH` and `DEPTH` parameter sweep is done at elaboration:
`read_slang --formal --top fifo_formal -G DEPTH={1,3,4} -G DATA_WIDTH=18`.

### 4.3 Internal signal visibility

The checked DUT internals are `dut.count`, `dut.read_ptr`, `dut.write_ptr`,
`dut.push`, `dut.pop`, and the read-side `dut.memory[dut_read_ptr]` relation.

Native `read -formal -sv` did not resolve the hierarchical references: it
emitted implicit-wire warnings for `dut.inner` in a probe, leaving an
undriven wire rather than the DUT signal. A small probe also showed the native
frontend does not accept `bind` syntax. This conclusion is based on probe
evidence, not an assumption that hierarchical references work.

The selected supported instrumentation is **`read_slang --formal`** from the
pinned Yosys installation. It resolves hierarchical DUT signals into actual
driven nets. The runner additionally verifies the raw elaborated RTLIL at
every depth:

- a `$buf` connection from `dut.count` → `dut_count`;
- a `$buf` connection from `dut.read_ptr` → `dut_read_ptr`;
- a `$buf` connection from `dut.write_ptr` → `dut_write_ptr`;
- a `$buf` connection from `dut.push` → `dut_push`;
- a `$buf` connection from `dut.pop` → `dut_pop`;
- memory width 18 and size equal to the configured depth (`dut.memory`);
- internal wire widths: depth 1 count/pointer = 1/1; depth 3 = 2/2; depth 4
  count = 3, pointer = 2; and
- `f_past_valid` has initial value zero; all seven cover-history registers
  (`f_past_valid`, `f_full_seen`, `f_stall_run`, `f_reset_seen`,
  `f_post_reset_input`, `f_active_seen`, `f_recovery_stage`) are verified
  zero-initialized.

The audit is included in `results.json` under `instrumentation`, and its raw
RTLIL artifacts are under ignored
`reports/generated/phase3a/fifo/instrumentation_d*.il`.

## 5. Symbolic inputs, reset history, and assumptions

### 5.1 Initialization and history

The harness declares `logic f_past_valid = 1'b0`. Its initial value is
verified zero in the elaborated RTLIL. Every `$past` expression is guarded by
`if (f_past_valid)`. On the one cycle where the guard is false, the only
active assumption is `A_initial_reset: assume(!rst_n)`, forcing the first
sampled edge to be a synchronous reset edge. After that edge `f_past_valid`
is 1 and no initialization-only restriction remains on `rst_n`; later cycles
may assert reset arbitrarily, including during active traffic.

### 5.2 Assumptions

| ID | Formal assumption | Justification |
| --- | --- | --- |
| `A_initial_reset` | On the first sampled edge `rst_n=0` | Establishes a known reset control state before properties are checked; simulation and hardware contracts also start from reset |
| `A_source_holds_valid` | After a previous active stall (`$past(rst_n) && $past(in_valid) && !$past(in_ready)`), if current `rst_n=1` then current `in_valid=1` | Standard ready/valid source obligation; a valid offer remains asserted until accepted or reset |
| `A_source_holds_data` | Under the same guard, current `in_data == $past(in_data)` | A stalled valid payload remains stable until acceptance or reset |

`out_ready` is never constrained: arbitrary downstream backpressure and long
stalls are allowed. No fairness, liveness, bounded-progress, traffic, reset
timing, or DUT-correctness assumptions are used. In particular, no assumption
constrains `dut.count`, pointers, `out_valid`, `in_ready`, `push`, `pop`, or
memory data. Synchronous reset is allowed at any later cycle.

The source-hold obligations use current `rst_n=0` as the reset escape; a reset
may cancel a pending source offer. At a sampled reset edge the reset branch
has priority over occupancy update.

## 6. Required safety properties F01–F08

All assertions are immediate labelled assertions sampled at `posedge clk`
inside the formal always block. The label is preserved by Yosys/SBY and is
the property ID in the JSON/XML evidence.

| ID | Formal property (post-initialization) | Assertion label(s) | BMC depth 1/3/4 | Proof depth 1/3/4 |
| --- | --- | --- | --- | --- |
| F01 | `dut_count <= DEPTH` | `F01_occupancy_bounds` | PASS | PASS |
| F02 | `dut_count == 0` implies no pop | `F02_no_underflow` | PASS | PASS |
| F03 | full FIFO push implies pop on the same edge | `F03_no_overflow` | PASS | PASS |
| F04 | `dut_read_ptr <= DEPTH-1` | `F04_read_pointer_bounds` | PASS | PASS |
| F05 | `dut_write_ptr <= DEPTH-1` | `F05_write_pointer_bounds` | PASS | PASS |
| F06 | next occupancy matches the four external handshake cases | `F06_push_only_increments`, `F06_pop_only_decrements`, `F06_simultaneous_holds`, `F06_idle_holds` | PASS | PASS |
| F07 | reset masks handshakes; cleared state after sampled reset edge; no stale valid output | `F07_handshakes_masked_in_reset`, `F07_reset_clears_control`, `F07_reset_invalidates_output` | PASS | PASS |
| F08 | stalled valid output keeps valid and stable data until acceptance or reset | `F08_stall_valid_stable`, `F08_stall_data_stable` | PASS | PASS |

**F06 external derivation:** the next-occupancy cases use the previous
cycle's externally observed handshakes `$past(in_valid) && $past(in_ready)`
and `$past(out_valid) && $past(out_ready)`; they do not use internal
`dut.push`/`dut.pop` to choose the expected transition. Separate strengthening
assertions S04/S05 prove the internal operations equal those external
handshakes. Reset priority is handled by the `$past(rst_n)` guard on F06 and
by F07's reset-clearing assertions. Full FIFO and depth-1 behavior are
covered by the same property code with DEPTH-parameterized widths/constants.

**F07 memory:** the FIFO memory is deliberately not asserted zero after reset;
only control state and output validity are required to clear.

**F08 reset exception:** the property is guarded by previous active
`$past(rst_n)` and current `rst_n`. A current reset assertion is the permitted
exception; after a previous active stall with reset remaining high,
`out_valid` stays 1 and `out_data` equals `$past(out_data)`.

### 6.1 Strengthening invariants S01–S12

These are assertions (not assumptions), proved in the same inductive safety
set. They strengthen the proof and make pointer/wrap/ready behavior explicit.
All 12 were proven at all three depths.

| ID | Strengthening assertion |
| --- | --- |
| S01 | `write_ptr == (read_ptr + count) mod DEPTH` |
| S02 | `in_ready == rst_n && ((count != DEPTH) || (out_valid && out_ready))` |
| S03 | `out_valid == rst_n && (count != 0)` |
| S04 | `dut.push == (in_valid && in_ready)` |
| S05 | `dut.pop == (out_valid && out_ready)` |
| S06 | partial occupancy (`0<count<DEPTH`) implies read/write pointers differ |
| S07 | empty or full occupancy implies read/write pointers equal |
| S08 | `out_data == dut.memory[dut.read_ptr]` (read path only) |
| S09 | accepted input advances write pointer with explicit last-to-zero wrap |
| S10 | without accepted input, write pointer holds |
| S11 | accepted output advances read pointer with explicit last-to-zero wrap |
| S12 | without accepted output, read pointer holds |

S01/S07 and S09–S12 make the pointer-count relation and explicit modulo
behavior available to the induction step; S06 supports data stability under a
partial-FIFO push without a pop. They are not environmental assumptions.

## 7. Bounded model checking results

All tasks use engine `smtbmc`, solver `z3`, mode `bmc`, configured bound 32.

| Task | Depth | Data width | Bound | Deepest checked step | Result | Counterexample | Runtime (s) |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: |
| `bmc_d1` | 1 | 18 | 32 | 31 | PASS | none | 1.104 |
| `bmc_d3` | 3 | 18 | 32 | 31 | PASS | none | 16.756 |
| `bmc_d4` | 4 | 18 | 32 | 31 | PASS | none | 6.554 |

For each BMC task the validator now requires the actual
`engine_0/logfile.txt` evidence to list every `Checking assertions in step`
entry for the complete configured range **0 through 31** (no gaps), to carry
the explicit `Status: passed` engine marker, and to have a matching SHA-256
record. The summary's `checked_through_step` and bound metadata are cross-checked
against that engine evidence. These are bounded no-counterexample results only
and are not labeled unbounded proofs. Every BMC task covered all 26 assertions
(F01–F08 plus strengthening S01–S12).

## 8. Unbounded safety proof results

Each proof task used `smtbmc z3` in `mode prove`: basecase bounded search plus
temporal k-induction. The basecase checked through step 19 (depth 20).
Induction tried from depth 20 downward and reported temporal induction
successful at depth 18 in all three configurations. All 26 assertions
(F01–F08 and S01–S12) were in the proved set.

| Task | Depth | Basecase depth / deepest step | Induction depth | Result | Runtime (s) |
| --- | ---: | ---: | ---: | --- | ---: |
| `prove_d1` | 1 | 20 / 19 | 18 | PASS — unbounded k-induction | 0.809 |
| `prove_d3` | 3 | 20 / 19 | 18 | PASS — unbounded k-induction | 2.090 |
| `prove_d4` | 4 | 20 / 19 | 18 | PASS — unbounded k-induction | 2.227 |

**Proven properties:** F01–F08 and S01–S12 at all three configurations.
**Bounded-only safety properties:** none required remain bounded-only.
**Failed properties:** none. **Unknown/inconclusive:** none. No counterexample
was produced. The proof is specific to the three configurations and the
recorded assumptions; it is not a parameter-general theorem. The validator
requires the actual basecase engine log to contain every assertion step
0..19, the explicit success marker, and `basecase_depth == 20`; it requires the
actual induction engine log to show `Trying induction` attempts in the
configured range ending at the reported success step, `Temporal induction
successful.`, and `Status: passed`.

## 9. Cover reachability results

All cover tasks used `smtbmc z3` in `mode cover`, depth 40. Result: PASS,
17/17 cover labels at each depth. Integer entries below are zero-based witness
steps; the per-depth witness paths are in `results.json` and the VCDs in
`reports/phase3a/fifo/witnesses/`.

| Cover | Depth 1 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: |
| C01 FIFO becomes full | 3 | 5 | 6 |
| C02 FIFO drains full → empty | 4 | 8 | 10 |
| C03 simultaneous push and pop | 3 | 3 | 3 |
| C04 simultaneous push/pop while full | 3 | 5 | 6 |
| C05 read pointer wraparound (post-operation pointer) | 4 | 6 | 7 |
| C06 write pointer wraparound (post-operation pointer) | 3 | 5 | 6 |
| C07 extended output stall ≥3 cycles | 5 | 5 | 5 |
| C08 recovery after output stall | 4 | 4 | 4 |
| C09 reset while FIFO occupied | 3 | 3 | 3 |
| C10 successful post-reset transaction | 3 | 3 | 3 |
| C11 recovery after occupied reset (new) | 5 | 5 | 5 |

For `DEPTH=1`, `LAST_ADDR=0`; C05/C06 observe the actual post-pop/post-push
pointer value zero. This is a zero-distance wrap-to-self transition. For all
depths, C05/C06 require a preceding active accepted pop/push at
`LAST_ADDR` and the actual wrapped pointer value `0` on the next sampled
cycle, not merely a pointer equal to `LAST_ADDR` before the operation. Covers
show reachability only and are not safety proof.

**FV-01 corrected/added cover semantics:**

- `V05_input_backpressure` is now
  `rst_n && in_valid && !in_ready && (dut_count == FULL_COUNT)` inside the
  history-valid guard. It therefore demonstrates genuine active-cycle
  backpressure, not reset masking. Depth 1/3/4 witnesses reach at steps
  3/5/6; direct VCD inspection confirms `rst_n=1`, `in_valid=1`,
  `in_ready=0`, and full occupancy in each.
- `V06_later_arbitrary_reset` now requires `f_active_seen`, a zero-initialized
  latch set after at least one active non-reset sampled cycle. Depth 1/3/4
  witnesses reach at 3/3/3.
- `C11_recovery_after_occupied_reset` is a new, separate goal. A
  zero-initialized five-state cover-history machine records: a pre-reset
  accepted input, reset while occupied, reset release, a newly accepted
  post-reset input, and its successful output acceptance. A reset while in
  the released or post-accept stage discards the failed attempt rather than
  allowing an intervening reset to satisfy the sequence. Depth 1/3/4
  witnesses reach at 5/5/5.
- No safety assertion was changed, no assumption was added, and no
  DUT-controlled output/internal state is constrained. The seven auxiliary
  history registers are all verified zero-initialized in raw RTLIL.

### Witnesses

**40 current VCD witness traces (11 for depth 1, 15 for depth 3, 14 for depth
4; 220,618 bytes total)** are preserved at `reports/phase3a/fifo/witnesses/`.
Each trace may witness multiple cover statements. The exact label → step →
witness path mapping is in `results.json` under `tasks.cover_d*.covers`; no
safety task produced a counterexample. The original 32-trace v1 set remains
byte-for-byte under `reports/phase3a/fifo/history/phase3a1_v1/` and in the
original review archive.

## 10. Vacuity and overconstraint audit

The environment was tested with additional cover statements, all reached at
all depths:

| Audit cover | Depth 1 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: |
| V01 accepted input | 2 | 2 | 2 |
| V02 accepted output | 3 | 3 | 3 |
| V03 empty after traffic (nonempty prior cycle, no reset) | 4 | 4 | 4 |
| V04 output backpressure | 3 | 3 | 3 |
| V05 active-cycle input backpressure (`rst_n=1`, `in_valid=1`, `in_ready=0`, full) | 3 | 5 | 6 |
| V06 later arbitrary reset after ≥1 active non-reset cycle | 3 | 3 | 3 |

Thus the assumptions do not permanently force reset inactive, do not exclude
accepted inputs or outputs, do not prevent full/empty states, do not prevent
either-side backpressure, and do not prevent resets during active traffic.
No required cover goal was unreachable or removed. C01/C03/C04/C09 already
also provide full/occupied/simultaneous/reset-in-traffic witnesses, and the
V covers add explicit audit evidence. No cover was turned into an assumption.
The proof also cannot be vacuous in the sense of a disabled antecedent:
all 51 configuration-specific covers were reachable, including accepted
input/output, full/empty, genuine active backpressure, stalls, reset in
traffic, and full reset-occupancy-recovery sequences.

## 11. Automation, validation, and generated artifacts

### Commands

From repository root on Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode bmc
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode prove
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode cover
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
```

GNU Make equivalents: `make formal-fifo-bmc`, `make formal-fifo-prove`,
`make formal-fifo-cover`, `make formal-fifo-check`.

Raw sby work directories, per-task logs/XML, run logs, instrumentation RTLIL,
and generated summaries stay under ignored
`reports/generated/phase3a/fifo/`. Curated evidence is
`reports/phase3a/fifo/results.json` and its witness VCD directory. No large
generated work directory is staged or committed.

### Fail-closed validation

`scripts/run_phase3a_fifo_formal.py` requires:

- the Phase 2 tag object/target and all four RTL hashes before running;
- successful Yosys `read_slang` instrumentation evidence, zero-initialized
  `f_past_valid`, and all seven zero-initialized auxiliary history registers;
- sby exit code 0, sby status file `PASS`, matching `DONE (PASS, rc=0)`;
- parsed sby XML with the exact 26 assertion IDs and 17 cover IDs (inactive
  class reported as expected skipped count);
- actual BMC engine evidence with assertion-check steps covering every integer
  0..31 exactly once, `Status: passed` success evidence, and a matching engine
  log SHA-256; summary `bound` and `checked_through_step` must agree;
- actual basecase engine evidence with every assertion-check step 0..19 and
  `Status: passed`; `basecase_depth` must equal the configured 20 and
  `basecase_checked_through_step` must equal 19;
- actual induction engine evidence showing `Trying induction` steps within
  1..20, the reported final success step, `Temporal induction successful.`,
  `Status: passed`, and a matching SHA-256; cover labels plus existing
  nonempty witness files; and
- a complete 9-task summary with no missing task, no FAIL/UNKNOWN/ERROR/
  TIMEOUT status, no contradictory status/exit/evidence, and no extra or
  missing property IDs.

`formal/fifo/fifo_results.py:validate_formal_summary` is pure and fail-closed
for the final JSON. Its tests
`verification/infrastructure/test_fifo_formal_automation.py` (**29 passed**)
cover valid full/partial summaries, baseline/hash mismatch, missing tasks,
non-PASS statuses including UNKNOWN/ERROR/TIMEOUT, contradictory sby
status/exit, BMC bound/checked-depth mismatch, missing induction evidence,
missing assertion IDs, missing/unreached cover goals, missing/empty witnesses,
missing tool/instrumentation evidence, vacuity failure, malformed/incomplete
root objects, and the FV-02 negative cases: truncated base-case evidence,
missing intermediate base-case steps, missing base-case success marker,
incorrect base-case depth, truncated BMC evidence, missing intermediate BMC
steps, missing BMC success marker, invalid induction step, missing induction
success marker, contradictory result metadata, failed engine evidence paired
with a PASS summary, and missing engine evidence.

The original false-PASS reproduction now fails closed:
`prove_d4.basecase_checked_through_step = 0` produces an error from
`validate_formal_summary`, and the actual engine evidence would also reject a
missing step list because it is not `[0,1,...,19]`. The original v1
`results.json` lacks the new engine-evidence fields and correctly no longer
validates as PASS; it is retained only as historical evidence.

## 12. Regression protection

Observed after applying the review corrections and regenerating the formal
evidence:

| Regression | Actual local result |
| --- | --- |
| `python -m pytest` | **137 passed** (108 prior Python tests + 29 formal-automation tests) |
| `python scripts/run_phase1_tests.py` | **26 checks passed**; waveforms regenerated |
| `make phase2-check` / `scripts/run_phase2_tests.py --full` | **PASS** — 49 golden-model + 10 scoreboard + 8 coverage + 34 runner-validation unit gate tests, 26 Phase 1 checks, directed/performance/reset, 15,000 random accepted/completed, 73/73 coverage, all required white-box and black-box gates |
| Frozen RTL hashes | **4/4 match** baseline |
| DUT source hash | `rtl/sync_fifo.sv = 7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` unchanged |

The workflow file prepares a separate `formal-fifo` job using the same
pinned OSS CAD Suite snapshot 2026-12-23, Python 3.12, pinned Python
requirements, and a 30-minute job timeout. Its checkout is `fetch-depth: 0`
with `persist-credentials: false`, making the historical annotated baseline
tag available. A separate baseline preflight step runs
`python scripts/run_phase3a_fifo_formal.py --baseline-check` before the formal
matrix; the run itself then runs
`python scripts/run_phase3a_fifo_formal.py --mode all`. The workflow was
locally linted with **actionlint 1.7.12 → exit 0** (no shellcheck integration).

**Final hosted evidence:** feature-branch GitHub Actions Run #10
(`51877273086`) passed all three jobs for commit `ce91d8b…`. After the
authorized fast-forward merge, new main-branch Run #11 (`51904213603`)
passed all three jobs for that same commit: repository/Python checks (137
passed in 2.05 s), EDA smoke/Phase 1/Phase 2 (4/4 probes, 26 checks, full
Phase 2 PASS, 15,000 random transactions, 73/73 bins), and FIFO formal
(baseline preflight PASS, instrumentation PASS, all nine tasks PASS,
assertion-step ranges complete, validation errors 0). Hosted per-task formal
runtimes were 1.146 / 28.983 / 10.543 s BMC, 0.719 / 2.858 / 3.066 s proof,
and 0.453 / 0.601 / 0.639 s cover; logged task sum 49.008 s. The hosted
console does not print numeric induction depth; the local recorded depth 18
and all actual hosted engine-evidence validation remained PASS.

## 13. Failure handling and limitations

No formal counterexample occurred, so there is no genuine RTL defect to
report and no RTL patch was proposed. No property was weakened, no cover
removed, and no assumption added to hide a failure. The actual observed
results are therefore all PASS with no UNKNOWN/ERROR.

Limits:

- Proof applies only to the three required parameter configurations
  (`DATA_WIDTH=18`, depths 1, 3, 4), not arbitrary parameters.
- This is FIFO safety/cover, not full symbolic FIFO data-order proof; S08 only
  relates `out_data` to the actual read-pointer memory entry. Data content
  correctness/ordering remains out of scope.
- BMC is bounded (bound 32); only the `prove` tasks claim unbounded safety.
- Covers demonstrate reachability, not safety or liveness.
- Native Windows hierarchical formal instrumentation required `read_slang`
  (documented and audited); native read/bind probes failed as described.
- The local solver/tool versions and measured runtimes are host-specific;
  proof status is tied to recorded assumptions/tools.
- Phase 3A.1 did not implement top-level formal properties, mutations, AI
  repair, holdout, or timing/PPA work. Hosted CI was not observed during the
  original implementation handoff; final hosted evidence is recorded above.
- The FV-01–FV-03 correction set was originally local and uncommitted; it was
  later approved, committed, merged, and hosted-CI validated as recorded in
  the final disposition. The original v1 results/witness set is preserved
  under `reports/phase3a/fifo/history/phase3a1_v1/` (and in the original
  review ZIP); all current counts in this report are the corrected v2 set.

## 14. Review checklist

1. Verify `v0.2.0-functional-dv` / `4a4ce95...` / `ec04faf...`, branch
   `phase3a-fifo-formal`, untouched frozen RTL and preserved untracked review
   ZIP.
2. Review `fifo_formal.sv` for the actual-DUT wrapper, assumption scope,
   initialization guard, F01–F08, S01–S12, and all cover labels.
3. Confirm the `read_slang` instrumentation audit evidence and probe findings.
4. Review `fifo.sby` task definitions and `run_phase3a_fifo_formal.py`
   fail-closed checks, including the parsed sby XML assertion/cover inventory.
5. Re-run `python scripts/run_phase3a_fifo_formal.py --mode all` and compare
   the structured results, runtimes, and 40 current witness traces.
6. Confirm no required cover is missing or silently waived; inspect the
   corrected V05/V06, new C11 recovery cover, post-operation pointer covers,
   depth-1 wrap-to-self explanation, and V01–V06 audit evidence.
7. Confirm the 29 formal-automation tests and the Phase 1/Phase 2 regression
   results remain passing.
8. Review limitations; do not treat BMC or cover as unbounded proof or data
   ordering proof, and do not start Phase 3B/3 full closure without review.
