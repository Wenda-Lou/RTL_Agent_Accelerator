# Phase 6B — Full-Chip Wrapper Pin-Level DV & Wrapper Formal Report

**Phase 6B status:** COMPLETE on branch `phase6b-wrapper-dv-formal`; all local
gates PASS and the review bundle is packaged. **STOP GATE: Phase 6B has not
been merged into `main` and awaits independent review.**

**Decision status:** **D-09 is FROZEN as `D-09-A4`** (Phase 6A closure);
**D-10 remains OPEN** and is not decided or frozen by this work. The Phase 6A
recommendation (IHP SG13G2 1x2 primary / SKY130 HD 1x2 backup at 20 ns /
50 MHz) remains an un-frozen recommendation.

**Authoritative contract:** [`docs/ASIC_SPEC.md`](ASIC_SPEC.md).

**Consolidated evidence:** [`reports/asic/phase6b/results.json`](../reports/asic/phase6b/results.json)
and [`SHA256SUMS.txt`](../reports/asic/phase6b/SHA256SUMS.txt).

**Baseline:** Phase 6A closure commit `86ec9a4` passed CI run
[#53222142651](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53222142651)
(8/8 jobs success), was fast-forward merged into `main`, and
`phase6b-wrapper-dv-formal` was created from that merged `main` (also
`86ec9a4`). The branch is not merged into `main`.

## 1. Guardrails and scope

- The four frozen [`rtl/`](../rtl/) files are byte-unchanged from the approved
  baseline; their SHA-256 values are recorded in the spec and in the evidence.
- The promoted wrapper
  [`asic/rtl/tt_um_wenda_siliconpilot.sv`](../asic/rtl/tt_um_wenda_siliconpilot.sv)
  is a byte-for-byte copy of the reviewed Phase 6A RV-6A-01 Variant A wrapper:
  SHA-256 `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`,
  7,098 bytes. Its logic was not changed during promotion.
- **No paid orders and no cloud LibreLane hardening runs** were made in Phase
  6B. Only the local pinned Icarus/cocotb simulation and local pinned
  SymbiYosys/Z3 formal tools were used. The opt-in ASIC workflow was not
  triggered and remains `workflow_dispatch`-only.
- Pre-existing untracked review archives and local history files were not
  staged, modified, or deleted.
- D-09-A4 freezes Variant A with no BIST. Variant B remains outside this
  contract, and D-10 (process, tile, clock, budget) remains open.

## 2. Frozen contract summary

The full 24-pin table, byte order, `ena`/`rst_n` semantics, X-safe mask, and
capacity rules are in [ASIC_SPEC.md](ASIC_SPEC.md). The key frozen points are:

- 64-bit host frame written LSB-first: bytes 0–3 are `x0..x3`, bytes 4–7 are
  `w0..w3` (signed INT8 operands).
- Result read as three bytes LSB-first; byte 2 is
  `{{6{core_out_data[17]}}, core_out_data[17:16]}`, a sign-extended int24 MSB
  byte.
- `uio_oe = 8'b1111_1100` on every cycle, including reset and `ena == 0`.
- `wr_ready = rst_n && ena && !in_buf_valid_q`; `rd_valid = rst_n && ena &&
  core_out_valid`; host transfers are exactly `wr_en && wr_ready` and
  `rd_en && rd_valid`.
- `uo_out = selected_byte & {8{core_out_valid}}` (literal X-safe bitwise AND).
- `rst_n` is synchronous active-low; a sampled reset edge clears `wr_idx_q`,
  `rd_idx_q`, and `in_buf_valid_q`, discarding partial frames and unread
  results. A between-edge pulse only masks the handshake pins.
- `FIFO_DEPTH = 4` and the measured **six-frame serial-host saturation
  limit**: at saturation FIFO=4, Stage2=1, Stage1=0, `in_buf=1`, `advance=0`;
  the seventh frame is refused (`wr_ready == 0`). Seven simultaneously
  accepted frames is not host-reachable and is not claimed.

## 3. Pin-level cocotb DV

### 3.1 Method and reuse

The DV under [`asic/verification/cocotb/`](../asic/verification/cocotb/)
drives the promoted 24-pin wrapper only at its pins, on the falling edge, and
samples on `ReadOnly` after the rising edge, matching the Phase 2
`verification/cocotb/` conventions.

- Expected results come only from the independent
  [`reference/siliconpilot_ref/model.py`](../reference/siliconpilot_ref/model.py)
  (`unpack_input` + `dot_product`); no RTL internals feed the scoreboard.
- The queue scoreboard (`wrapper_scoreboard.py`) enqueues a frame at the
  eighth accepted host write byte, so the wrapper's registered input holding
  buffer is included in pin-level outstanding accounting. Its capacity limit
  is six frames for `FIFO_DEPTH=4` (FIFO 4 + core stage 2 1 + wrapper input
  buffer 1; core stage 1 is empty at that state). A seventh outstanding frame
  is rejected as a capacity failure.
- Every cycle checks: `uio_oe == 8'hFC`; `uio_out[1:0] == 0`; the `wr_ready`
  equation; `ena`/reset masking; `in_frame_start`/`out_byte0` status equations;
  output X/Z resolvability; read data bytes against the sign-extended golden
  int24 stream; and the scoreboard FIFO order. The harness is in
  [`wrapper_harness.py`](../asic/verification/cocotb/wrapper_harness.py).
- Error categories are tracked through the existing cocotb error taxonomy:
  arithmetic, ordering/transaction conservation, protocol, X-state, and
  simulation. The passing payloads record all five counts as zero.

### 3.2 Directed results (all PASS)

| Directed scenario | Cycles | Completed frames | Observed evidence |
| --- | ---: | ---: | --- |
| Arithmetic extremes and byte order | 126 | 9 | `-65024` read bytes `00 02 FF` (`0xFF0200`); `+65536` read bytes `00 00 01` (`0x010000`); `-128` read bytes `80 FF FF`; sign-extension byte 2 checked for negative and positive values |
| Mid-frame synchronous reset | 154 | 7 | Reset sampled after 1, 2, 3, 4, 5, 6 and 7 accepted bytes; each reset cleared `wr_idx_q`, `rd_idx_q` and `in_buf_valid_q`; 28 partial bytes aborted; clean result after each reset (11, 12, 13, 14, 15, 16, 17); zero ghost outputs |
| Busy write rejection | 100 | 7 | Six frames filled without reads; 12 busy cycles offered `0xA5` while `wr_ready == 0`; 0 poison bytes accepted; `wr_idx_q` stayed 0 and `in_buf_q` unchanged; six results in order `[70, 18, -65024, 65536, -128, 16129]`; seventh result absent; drain recovery frame returned `0` |
| `ena == 0` isolation | 34 | 2 | Six `ena == 0` cycles with a pending result internally valid and a three-byte partial write; all handshake pins held low every cycle; `wr_idx_q` stayed 3 and `rd_idx_q` stayed 0; no host transfers, `uo_oe` constant `0xFC`; after `ena` returned, results `[300, -65024]` in order |
| Six-frame saturation | 99 | 7 | After six frames without reads: **FIFO=4, Stage2=1, Stage1=0, in_buf=1, advance=0**, `wr_ready=0`, `core_in_ready=0`, `rd_valid=1`; 12 seventh-frame offers, 0 accepted; drain results `[70, 18, -65024, 65536, -128, 16129]` bit-exact with byte-2 sign extension; no extra outputs; recovery frame returned `0` |

The saturation occupancy is exactly the frozen contract shape. The sixth
accepted frame sits in the wrapper input holding buffer, the fourth FIFO
entry is in the core output FIFO, and core stage 2 holds one result; stage 1
is empty because the serial eight-cycle host frame rate cannot feed it before
the core stalls. The theoretical seven-slot shape is not host-reachable and is
not claimed.

### 3.3 Seeded random regression

Full regression command:
`python scripts/run_phase6b_wrapper_dv.py --full`.

| Seed | Cycles | Completed frames | Max outstanding | Write bubble cycles | Forced read-low cycles | Busy write attempts | Read stall cycles |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6101 | 29,693 | 2,600 | 2 | 6,727 | 4,096 | 2,159 | 4,100 |
| 6203 | 29,608 | 2,600 | 2 | 6,682 | 4,084 | 2,118 | 4,096 |
| 6301 | 29,449 | 2,600 | 2 | 6,542 | 4,060 | 2,097 | 4,094 |
| 6407 | 29,470 | 2,600 | 2 | 6,508 | 4,064 | 2,155 | 4,121 |
| **Total** | **118,220** | **10,400** | — | **26,459** | — | — | — |

Each random run writes 2,600 deterministic frames with random byte-write
bubbles (including forced bubbles), random read enable with periodic forced
read backpressure, randomized `uio_in[7:2]` reserved bits every cycle,
write-busy attempts when the input buffer is occupied, and the scoreboard
checking every read byte and completion in FIFO order. The aggregate is
**10,400 completed random transactions** (requirement ≥ 10,000) across four
deterministic seeds, with **0 arithmetic, ordering, protocol, X-state or
simulation errors**. The word-stream SHA-256 digest for each seed is recorded
in `results.json` and in the per-seed evidence JSON.

Across all 9 DV cases (directed + random), the harness recorded **10,432
completed frames**, **237,475 pin-contract samples**, **237,475 `uio_oe`
constant checks**, **237,466 output X-state samples**, **95,638 read-byte
value checks**, and all five error counts at **0**.

## 4. Wrapper formal verification

### 4.1 Environment and assumptions

[`asic/formal/tt_wrapper.sby`](../asic/formal/tt_wrapper.sby) runs the
`bmc`, `prove`, and `cover` tasks with `smtbmc z3`. The formal harness
[`asic/formal/tt_wrapper_formal.sv`](../asic/formal/tt_wrapper_formal.sv)
instantiates the promoted wrapper and the four frozen core RTL modules
unchanged; `read_slang --formal` resolves hierarchical observations of the
wrapper and its untouched `dot_product_top` instance. No behavioral
replacement, cutpoint, or copied datapath is used.

The only assumption is an initial synchronous reset edge
(`A_initial_reset`). After that, `rst_n`, `ena`, `ui_in`, and `uio_in`
(including reserved bits) are unrestricted on every cycle. There is no
fairness or liveness assumption. The actual frozen core is present, so the
cover traces include real core buffering and output behavior rather than a
free abstraction.

### 4.2 Task matrix (all PASS, exit 0)

| Task | Engine / bound | Result | Elapsed |
| --- | --- | --- | ---: |
| `bmc` | `smtbmc z3`, depth 48 | **PASS**; 33 assertions passed, 15 covers skipped | 95.674 s |
| `prove` | `smtbmc z3`, depth 20 base case + k-induction | **PASS by k-induction**; 33 assertions passed, 15 covers skipped | 2.160 s |
| `cover` | `smtbmc z3`, depth 160 | **PASS**; 15/15 cover goals reached, 33 assertions skipped; 15 named VCD witnesses | 60.165 s |

All three tasks were run locally by
[`scripts/run_phase6b_wrapper_formal.py`](../scripts/run_phase6b_wrapper_formal.py);
the runner re-used the reviewed Sby status/log/XML parsers, validated the
complete property inventory, and copied every cover trace from XML. The
formal evidence is `reports/asic/phase6b/evidence/formal/tasks/{bmc,prove,cover}/`
with status, config, log and JUnit XML; the 15 witness VCDs are under
`reports/asic/phase6b/evidence/formal/witnesses/`.

### 4.3 Required proof obligations

| Requirement | Key proven assertions | Result |
| --- | --- | --- |
| `uio_oe` constant `8'b1111_1100` | `A01_uio_oe_constant` | PASS |
| No `core_in_valid` before eight accepted write bytes | `A12_no_core_valid_before_frame`, `A12a_accepted_byte_monitor_relation`, `A12b_accepted_byte_monitor_bound`, `A12c_no_frame_valid_before_eight_bytes`, `A09b_core_in_valid_only_after_frame`, `A09_monitor_wr_idx_equiv`, `A10_monitor_in_buf_valid_equiv` | PASS |
| `core_in_valid && !core_in_ready` keeps valid and data stable | `A13_core_input_stall_valid_stable`, `A14_core_input_stall_data_stable` | PASS |
| `core_out_ready` fires only on a byte-2 read handshake | `A15_core_out_ready_only_byte2_handshake`, `A15b_core_out_ready_equation`, `A05_rd_valid_equation`, `A11_monitor_rd_idx_equiv` | PASS |
| Reset clears `wr_idx_q`, `rd_idx_q`, `in_buf_valid_q` | `A16_reset_clears_wr_idx`, `A17_reset_clears_rd_idx`, `A18_reset_clears_in_buf_valid` | PASS |
| `ena`/reset mask all exposed handshakes and busy writes are refused | `A04_wr_ready_equation`, `A19_ena_or_reset_masks_host_handshake`, `A20_busy_write_refused` | PASS |
| Byte slicing, sign-extended byte 2, and zero invalid output | `A25_invalid_core_output_is_zero`, `A26a_byte0_is_result_lsb`, `A26b_byte1_is_result_mid`, `A26c_byte2_sign_extends_int18` | PASS |

The complete 33-assertion/15-cover inventory is in
[`asic/formal/tt_wrapper_results.py`](../asic/formal/tt_wrapper_results.py)
and in `results.json`. Every assertion is reported passed in both bounded and
unbounded proof tasks; every cover is reported passed in the cover task.

### 4.4 Non-vacuity covers and curated witnesses

The 15 required cover goals were reached: first accepted write byte; frame
buffer filled; core input handshake; core input stall; core result valid;
read byte 0/1/2 handshakes; byte-2 pop; `ena == 0` blocking a pending result;
busy write rejected; mid-frame reset asserted; **six-frame saturation**;
seventh frame refused; reset after a result; recovered frame after reset.
`C12_six_frame_saturation` was reached at step 55 of the cover trace. Some
solver traces are shared by more than one goal (Yosys reuses a satisfying
trace); each goal still has its own named VCD copy, byte hash, and manifest
entry. The 15 curated VCDs total 562,997 bytes.

### 4.5 Scope of the formal claim

The proof establishes the wrapper control/contract properties listed above
over the actual frozen core RTL. The core's own FIFO and datapath properties
remain covered by the reviewed Phase 3A proofs; Phase 6B does not re-prove or
change them. Formal is 2-state; the X-safe behavior of the literal
`selected_byte & {8{core_out_valid}}` mask is checked structurally by the
formal invalid-output assertion and in 4-state Icarus cocotb (all sampled
outputs resolved, zero X-state errors). No gate-level simulation, timing
signoff, or physical layout claim is made in Phase 6B.

## 5. Evidence, validator, and local exit gates

- Curated evidence: **38 manifest entries** in
  [`reports/asic/phase6b/SHA256SUMS.txt`](../reports/asic/phase6b/SHA256SUMS.txt)
  (consolidated `results.json`, curated README, nine per-case DV payloads,
  three formal task artifact sets, and 15 VCD witnesses). The manifest covers
  every curated file except itself; the VCDs are byte-exact binary evidence.
- Fail-closed validator: [`asic/phase6b_results.py`](../asic/phase6b_results.py).
  `python -m asic.phase6b_results` validates the manifest, the frozen
  contract, wrapper/core hashes, every DV payload's arithmetic/reset/busy/
  `ena`/saturation/random statements, all formal status/log/XML/state
  inventories, all witness hashes/VCD markers, and required report/spec
  statements.
- Negative pytest suite: [`tests/test_phase6b_wrapper_validation.py`](../tests/test_phase6b_wrapper_validation.py)
  — **25 negative/fail-closed tests**, all passing in the final gate.
- [`scripts/check_repository.py`](../scripts/check_repository.py) is extended
  with the Phase 6B files, wrapper SHA, and witness/evidence presence checks
  without weakening prior Phase 0–6A checks.
- [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) adds a
  `phase6b-wrapper` job that runs the full pin-level DV (`--full`), the
  wrapper formal task matrix, and the curated-evidence validator with the
  pinned OSS CAD Suite and Python 3.12. It does not invoke LibreLane or the
  opt-in ASIC hardening workflow.
- Reproduction commands:
  ```text
  python scripts/run_phase6b_wrapper_dv.py --full
  python scripts/run_phase6b_wrapper_formal.py
  python -m asic.phase6b_results
  python -m pytest
  python scripts/check_repository.py
  ```

The review bundle is `SiliconPilot-V_Phase6B_Review.zip` in the repository
root. It contains this report, `docs/ASIC_SPEC.md`, the promoted wrapper and
frozen RTL hashes, the DV/formal source, validator, negative tests, curated
evidence, and key generated logs/summaries. Large raw simulator build trees
and solver status databases are intentionally not included.

## 6. Phase 6B exit validation and STOP gate

Final local exit gates on the Phase 6B branch (observed):

- `python scripts/run_phase6b_wrapper_dv.py --full`: **PASS**, 9 cases,
  10,400 random completed frames across 4 seeds, 32 directed completions.
- `python scripts/run_phase6b_wrapper_formal.py`: **PASS**, 3/3 tasks,
  33 assertions, 15/15 cover goals witnessed.
- `python -m asic.phase6b_results`: **PASS, 0 errors**.
- `python -m pytest`: **330 passed** (305 pre-existing tests plus 25 new
  Phase 6B validator/CI tests), exit 0.
- `python scripts/check_repository.py`: **PASS**, exit 0.

**STOP GATE:** the Phase 6B branch `phase6b-wrapper-dv-formal` is ready for
**independent review** and is **not merged** into `main`. D-10 remains open.
No Phase 7 commitment is implied by this report.
