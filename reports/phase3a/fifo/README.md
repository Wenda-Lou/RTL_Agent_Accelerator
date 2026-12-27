# Phase 3A.1 FIFO formal verification evidence

**Date:** 2026-12-25

**Final status (2026-12-26):** **APPROVED, MERGED, AND HOSTED-CI VALIDATED**.
Committed as `ce91d8b3015f73ae316fb41414eaef2aca414daa`, fast-forward merged to
`main`, and passed new main-branch GitHub Actions Run #11 (`51904213603`) for
all three jobs. Feature-branch Run #10 (`51877273086`) also passed. The
evidence below is the corrected v2 local result set that was reviewed.

**Baseline:** `v0.2.0-functional-dv` → `ec04fafbc98006e872ac620d6e71b259bbe251b6`

The actual frozen `rtl/sync_fifo.sv` was verified at data width 18 for
depths 1, 3, and 4. No RTL was modified. The evidence below was generated
locally; Phase 3A.1 has since been approved, committed, merged, and hosted-CI
executed as recorded above. This is the corrected result set after review
findings FV-01–FV-03. The original
successful v1 results and 32 witnesses are preserved under
[history/phase3a1_v1/](history/phase3a1_v1/) and in the unchanged
`SiliconPilot-V_Phase3A1_Review.zip`.

Machine-readable evidence: [results.json](results.json) · narrative report:
[docs/PHASE3A_FIFO_REPORT.md](../../../docs/PHASE3A_FIFO_REPORT.md) ·
review corrections:
[docs/PHASE3A_FIFO_REVIEW.md](../../../docs/PHASE3A_FIFO_REVIEW.md) ·
learning note:
[docs/learning/phase-03a-fifo-formal.md](../../../docs/learning/phase-03a-fifo-formal.md).

## Reproduce

From the repository root in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_fifo_formal.py --mode all
```

GNU Make equivalents:

```text
make formal-fifo-bmc
make formal-fifo-prove
make formal-fifo-cover
make formal-fifo-check
```

Raw sby work directories and logs are under ignored
`reports/generated/phase3a/fifo/`. The full runner checks the frozen RTL
hashes, annotated baseline tag object/target, `read_slang` hierarchical
connections, zero-initialization of all seven auxiliary history registers,
runs all nine sby tasks, and validates the complete summary and actual
engine-log step evidence fail-closed before writing this result.

## Toolchain observed

| Tool | Version |
| --- | --- |
| Yosys | 0.72+113, git `9e486d9dc`, Windows x64 release build |
| SymbiYosys | SBY v0.72 |
| Yosys-SMTBMC | Python script bundled with SBY v0.72 / OSS CAD Suite snapshot 2026-12-23; script SHA-256 `c6936cc0ffcfabc9eeef4a7158844e5908d72805f2d988fb5501898f55462692` |
| Z3 | 4.15.5, 64-bit |
| OSS CAD Suite | snapshot 2026-12-23 (existing ignored `.tools` environment) |
| Python | 3.12.14 (host `.venv`) |

No tool version was changed.

## Safety and strengthening results

**F01–F08 proven for all three configurations by unbounded k-induction.**
Every task proved 26 assertions: the 14 F01–F08 sub-assertions plus 12
strengthening invariants S01–S12. No failed, bounded-only, unknown, or
inconclusive safety property remains. The F/S assertions and assumptions are
unchanged from v1; only cover-only history and validation were strengthened.

| Task | Configuration | Mode | Result | Evidence / depth | Runtime (s) |
| --- | --- | --- | --- | --- | ---: |
| `bmc_d1` | A: depth 1, width 18 | bounded BMC | PASS | bound 32; engine assertion steps 0..31; success marker | 1.104 |
| `bmc_d3` | B: depth 3, width 18 | bounded BMC | PASS | bound 32; engine assertion steps 0..31; success marker | 16.756 |
| `bmc_d4` | C: depth 4, width 18 | bounded BMC | PASS | bound 32; engine assertion steps 0..31; success marker | 6.554 |
| `prove_d1` | A: depth 1, width 18 | unbounded k-induction | PASS | basecase depth 20 (steps 0..19), induction depth 18 | 0.809 |
| `prove_d3` | B: depth 3, width 18 | unbounded k-induction | PASS | basecase depth 20 (steps 0..19), induction depth 18 | 2.090 |
| `prove_d4` | C: depth 4, width 18 | unbounded k-induction | PASS | basecase depth 20 (steps 0..19), induction depth 18 | 2.227 |
| `cover_d1` | A: depth 1, width 18 | reachability cover | PASS | 17/17 cover labels; 11 witness VCDs | 0.743 |
| `cover_d3` | B: depth 3, width 18 | reachability cover | PASS | 17/17 cover labels; 15 witness VCDs | 0.827 |
| `cover_d4` | C: depth 4, width 18 | reachability cover | PASS | 17/17 cover labels; 14 witness VCDs | 0.853 |

Engine/solver for every task: **smtbmc / z3**. Complete run measured
**32.048 s** locally (wall clock; omitted from formal correctness claims).
All BMC tasks passed all 26 assertions up to step 31 with no counterexample.
The prove tasks' basecase passed through step 19 and temporal induction
succeeded at depth 18, giving unbounded safety for the finite-state FIFO
under the stated assumptions. Serialized `engine_evidence` records now retain
actual per-step lists, status lines, success markers and log hashes for BMC,
basecase, and induction. A BMC PASS alone is not presented as a proof.

## Required cover reachability

Each cell is the shortest witness step (zero-based solver step) at that FIFO
depth. All 11 required cover labels were reached at all three depths
(11 × 3 = 33 required goal instances).

| Cover | Depth 1 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: |
| `C01_fifo_becomes_full` | 3 | 5 | 6 |
| `C02_fifo_drains_from_full_to_empty` | 4 | 8 | 10 |
| `C03_simultaneous_push_pop` | 3 | 3 | 3 |
| `C04_simultaneous_push_pop_full` | 3 | 5 | 6 |
| `C05_read_pointer_wraparound` (post-operation pointer) | 4 | 6 | 7 |
| `C06_write_pointer_wraparound` (post-operation pointer) | 3 | 5 | 6 |
| `C07_extended_output_stall_3plus` | 5 | 5 | 5 |
| `C08_recovery_after_output_stall` | 4 | 4 | 4 |
| `C09_reset_while_fifo_occupied` | 3 | 3 | 3 |
| `C10_successful_post_reset_transaction` | 3 | 3 | 3 |
| `C11_recovery_after_occupied_reset` (new) | 5 | 5 | 5 |

For `DEPTH=1`, `LAST_ADDR=0`: C05/C06 observe the actual post-operation
pointer zero (zero-distance wrap-to-self) after an active accepted pop/push
at `LAST_ADDR`. For all depths they require both the pre-operation last
address and the actual wrapped post-operation pointer zero.

C11 is the new review-required recovery sequence. Its cover-only,
zero-initialized five-state machine records a pre-reset accepted input, reset
while the FIFO is occupied, reset release, a newly accepted post-reset input,
and that transaction's successful output acceptance. A reset in the released
or post-accept stage discards the attempt; consecutive reset cycles while
occupied are the same reset episode.

## Vacuity and overconstraint audit covers

All six audit covers were also reached at every depth (6 × 3 = 18 goal
instances): `V01_accepted_input` steps 2/2/2, `V02_accepted_output` 3/3/3,
`V03_empty_after_traffic` 4/4/4, `V04_output_backpressure` 3/3/3,
`V05_input_backpressure` 3/5/6, and `V06_later_arbitrary_reset` 3/3/3.

**FV-01 correction:** `V05_input_backpressure` now requires
`rst_n && in_valid && !in_ready && (dut_count == FULL_COUNT)` inside the
history-valid guard, so all witnesses demonstrate genuine active-cycle,
full-FIFO backpressure rather than reset masking. `V06_later_arbitrary_reset`
now requires `f_active_seen`, a zero-initialized latch set after an active
non-reset sampled cycle, so the initialization-adjacent reset cannot satisfy
it. The total is 17 labels × 3 depths = **51 reached configuration-specific
goals**, with **40 current VCD witness files**.

## Witnesses and integrity

**40 VCD witness traces, 220,618 bytes total**, are stored in
[witnesses/](witnesses/): 11 at depth 1, 15 at depth 3, and 14 at depth 4.
The original 32-trace / 144,990-byte v1 set is preserved under
[history/phase3a1_v1/](history/phase3a1_v1/). Current traces cover multiple
goals in some cases; the exact cover-label → step → witness path → byte-count
mapping is in [results.json](results.json) under `tasks.cover_d*.covers`.

Summary validation: **ok = true, 0 errors**, `full_phase3a1_formal_pass` is
true. The runner parses actual BMC/basecase/induction engine logs and requires
complete ranges 0..31 / 0..19, `Status: passed`, the induction
`Temporal induction successful.` marker, valid reported induction step, and
consistent log hashes. It rejects missing/truncated/intermediate-step gaps,
wrong basecase depth, invalid induction step, failed engine evidence paired
with PASS, and missing engine evidence. **29 synthetic validation tests**
pass. Instrumentation audit passed for the five internal DUT aliases
(`dut.count`, `dut.read_ptr`, `dut.write_ptr`, `dut.push`, `dut.pop`), memory
width/size 18×(depth), legal internal widths, and zero-initialized
`f_past_valid` plus all seven auxiliary history registers.

## Limits of this evidence

- Only DATA_WIDTH=18 and depths 1, 3, and 4 were checked; no arbitrary
  parameter generalization is claimed.
- BMC at depth 32 is bounded evidence only; the unbounded claim rests on the
  successful k-induction proof tasks.
- Covers prove reachability only, not safety; no fairness assumptions exist.
- Full symbolic FIFO data ordering/data-integrity is not proved in Phase
  3A.1. S08 checks only that the output equals the head entry at the actual
  read pointer.
- No top-level accelerator formal properties, RTL mutations, AI repair,
  holdout, or timing/PPA work is included.
- At the local correction handoff hosted CI had not yet run. It was later
  executed successfully on feature Run #10 and new main Run #11; the formal
  job uses `fetch-depth: 0` and an explicit baseline preflight.
