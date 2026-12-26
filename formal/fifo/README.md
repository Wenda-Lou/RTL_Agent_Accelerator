# FIFO formal verification (Phase 3A.1)

This directory contains the independent formal verification environment for
the frozen `rtl/sync_fifo.sv` module (depths 1, 3, and 4; data width 18).
It proves FIFO safety properties and checks reachability witnesses. It does
**not** prove top-level accelerator behavior or full FIFO data ordering.

## Files

| File | Purpose |
| --- | --- |
| `fifo_formal.sv` | Formal wrapper instantiating the actual `sync_fifo` RTL, assumptions (A), safety/strengthening assertions (F01–F08, S01–S12), and cover goals (C01–C11, V01–V06) |
| `fifo.sby` | SymbiYosys task matrix: BMC, unbounded proof, and cover for each depth 1/3/4 |
| `fifo_results.py` | Property/catalog constants and fail-closed summary validator |
| `../../scripts/run_phase3a_fifo_formal.py` | Reproducible task runner, instrumentation audit, witness capture, structured JSON |

## Commands

From repository root on Windows:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode bmc
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode prove
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode cover
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
```

GNU Make equivalents:

```text
make formal-fifo-bmc
make formal-fifo-prove
make formal-fifo-cover
make formal-fifo-check
```

`--mode all` runs all nine required tasks (three configurations × three
modes), writes `reports/phase3a/fifo/results.json`, and copies the VCD cover
witnesses to `reports/phase3a/fifo/witnesses/`. The current corrected set has
40 VCDs. The original v1 result and 32 VCDs are preserved under
`reports/phase3a/fifo/history/phase3a1_v1/`. Generated sby work directories
live under ignored `reports/generated/phase3a/fifo/`.

## Formal model and instrumentation

The top module is a wrapper that instantiates the actual, unchanged
`sync_fifo #(.DATA_WIDTH(18), .DEPTH(DEPTH))`. Symbolic inputs are `rst_n`,
`in_valid`, `in_data[17:0]`, and `out_ready`. No shadow FIFO is implemented.

Yosys' native `read -formal -sv` frontend did not resolve hierarchical
references to the child DUT's internal signals (it treated them as undriven
implicit wires), and native `bind` syntax was not accepted. The supported
selected approach is the suite's **`read_slang --formal`** frontend, which
elaborates the actual DUT hierarchy and resolves `dut.count`,
`dut.read_ptr`, `dut.write_ptr`, `dut.push`, `dut.pop`, and
`dut.memory[dut_read_ptr]`. The runner audits the raw elaborated RTLIL for
the five alias buffer connections, internal widths, memory width/size, and
the zero-initialized history-valid guard (`f_past_valid`) plus all seven
zero-initialized auxiliary history registers at every depth.
The audit result is recorded under `instrumentation` in the JSON summary.

## Assumptions

- `A_initial_reset`: the first sampled clock edge has `rst_n=0`, establishing
  known synchronous reset state. After that, `rst_n` is completely arbitrary
  on every cycle (including later resets during traffic).
- `A_source_holds_valid` and `A_source_holds_data`: if a source offer was
  stalled on the previous active cycle (`rst_n=1`, `in_valid=1`,
  `in_ready=0`), then on the next cycle with `rst_n=1`, `in_valid` remains 1
  and `in_data` is unchanged. A current `rst_n=0` cancels the obligation,
  matching “until acceptance or reset.”

`out_ready` is never constrained (arbitrary backpressure and stalls are
allowed). No fairness/liveness assumptions, no assumptions about DUT output
correctness, internal counters/pointers, or control decisions are used. Reset
is not constrained inactive after initialization.

## Required safety and strengthening assertions

The assertion labels are preserved as SymbiYosys property IDs and are also
reported in the JSON. F06-F08 have sub-assertions; a property passes only
when all of its sub-assertions pass.

| ID | Summary |
| --- | --- |
| F01 | `dut_count <= DEPTH` after initialization |
| F02 | `dut_count == 0` implies no pop |
| F03 | A full-FIFO push requires a pop on the same edge |
| F04/F05 | Read/write pointers are legal addresses |
| F06 | External-handshake-derived next occupancy for push-only, pop-only, simultaneous, neither; reset has priority via the separate reset assertions |
| F07 | Handshakes masked while `rst_n=0`; after a sampled reset edge count/read_ptr/write_ptr/out_valid clear; memory is not required to reset |
| F08 | A stalled valid output stays valid and data-stable through the next active cycle until acceptance or reset |
| S01–S12 | Strengthening invariants: pointer/count relation, ready/valid equations, internal push/pop agreement with external handshakes, pointer distinctness/equality, output head relation, explicit pointer advance/hold/wrap |

## Cover goals

Required covers `C01`-`C11`: becomes full; drains full to empty; simultaneous
push/pop; simultaneous push/pop while full; read/write pointer wraparound;
extended output stall ≥3 cycles; recovery after a stall; reset while occupied;
successful post-reset transaction; and recovery after an occupied reset
(accepted pre-reset input, reset while occupied, reset release, new accepted
post-reset input, successful post-reset output acceptance). C05/C06 require the
actual post-operation pointer value zero after an active accepted pop/push at
`LAST_ADDR`. For `DEPTH=1`, `LAST_ADDR=0`: that is the zero-distance
wrap-to-self case.

Audit covers `V01`-`V06` explicitly show that assumptions still permit
accepted inputs, accepted outputs, empty after traffic, output and input
backpressure, simultaneous operations, and later arbitrary resets. V05 now
requires genuine active-cycle input backpressure (`rst_n=1`, `in_valid=1`,
`in_ready=0`, occupancy == DEPTH), and V06 requires a later reset after at
least one active non-reset cycle. All 17 labels (51 configuration-specific
goals) were reached at all three depths.

## Result validation

`run_phase3a_fifo_formal.py` requires successful sby exit, sby status PASS,
`DONE (PASS, rc=0)`, parsed sby XML assertion/cover inventory, and for each
task the actual engine-log evidence: BMC assertion steps 0..31 with an
explicit passed marker, basecase steps 0..19 and depth 20, and successful
induction evidence with the reported step in range. `fifo_results.py` then
validates the complete structured summary, including per-step coverage and
success markers
fail-closed: missing, malformed, incomplete, timed-out, contradictory, or
unproved evidence cannot produce PASS. See
[`docs/PHASE3A_FIFO_REPORT.md`](../../docs/PHASE3A_FIFO_REPORT.md) for the
actual observed results, runtimes, and limitations, and
[`docs/PHASE3A_FIFO_REVIEW.md`](../../docs/PHASE3A_FIFO_REVIEW.md) for the
FV-01–FV-03 review corrections.
