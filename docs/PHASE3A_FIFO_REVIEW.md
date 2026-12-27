# Phase 3A.1 independent review corrections

**Date:** 2026-12-25

**Review verdict received:** CONDITIONAL PASS

> **Final disposition (2026-12-26): APPROVED, MERGED, AND HOSTED-CI VALIDATED.**
> Independent review approved the corrected set. Commit
> `ce91d8b3015f73ae316fb41414eaef2aca414daa` was pushed on
> `phase3a-fifo-formal`, fast-forward merged to `main`, and new main-branch
> GitHub Actions Run #11 (`51904213603`) passed all three jobs. Feature-branch
> Run #10 (`51877273086`) also passed. The final reports and local evidence
> remain the corrected v2 set described below.

**Status at correction handoff:** corrected local revalidation **PASS**;
independent review later approved the set, as recorded above.

The independent review of `SiliconPilot-V_Phase3A1_Review.zip` verified the
archive checksums, frozen RTL hashes, formal harness/SBY configuration, five
DUT control alias connections in RTLIL, 26 assertions / 3 assumptions / 16
cover objects per configuration (before the new C11 and corrected V05/V06),
BMC through step 31, basecase through step 19, temporal induction at step 18,
all 48 v1 cover-to-witness mappings, and independently replayed all 32 v1 VCD
witnesses. It identified no production RTL defect and did not rerun the
formal solver. The three review corrections below were then implemented.

This is a local correction record. No production RTL, frozen Phase 1/Phase 2
tag, safety assertion, or environmental assumption was changed. No commit,
push, merge, or tag was created. Phase 3A.2 was not started.

## FV-01 — Strengthen reachability and vacuity coverage

**Finding.** The v1 `V05_input_backpressure` cover was exactly
`in_valid && !in_ready`. During reset `in_ready` is combinationally masked low,
so all three v1 V05 witnesses had `rst_n=0`, `in_valid=1`, `in_ready=0`,
occupancy zero. They demonstrated reset masking, not genuine active-cycle
backpressure. V06 could also be satisfied by a reset immediately after
initialization without a prior active cycle.

**Corrections in `formal/fifo/fifo_formal.sv` (cover-only logic):**

- `V05_input_backpressure` now requires
  `rst_n && in_valid && !in_ready && (dut_count == FULL_COUNT)` inside the
  history-valid guard. Each corrected witness reaches at steps **3/5/6** for
  depth 1/3/4. Direct VCD inspection confirms active-high reset, valid high,
  ready low, and occupancy exactly `DEPTH`; none relies on reset assertion.
- Added zero-initialized `f_active_seen`, set after an active (`rst_n=1`)
  sampled cycle and not cleared by reset. `V06_later_arbitrary_reset` is now
  `!rst_n && f_active_seen`, reached at **3/3/3**. This requires a later
  sampled reset after at least one active non-reset cycle.
- Added a separate new required cover **`C11_recovery_after_occupied_reset`**
  and a cover-only five-state history machine (`f_recovery_stage`, values
  `IDLE`, `PRE_ACCEPTED`, `IN_RESET`, `RELEASED`, `POST_ACCEPTED`). The
  reached sequence requires: a pre-reset accepted input; reset sampled while
  `dut_count != 0`; reset release; a newly accepted post-reset input; and a
  successful post-reset output acceptance. Continuous reset cycles remain the
  same reset episode; reset during `RELEASED` or `POST_ACCEPTED` discards the
  attempt. The goal is reached at **5/5/5**.
- Strengthened `C05_read_pointer_wraparound` and
  `C06_write_pointer_wraparound` to require an active accepted pop/push at
  `LAST_ADDR` on the prior sample **and the actual post-operation pointer
  value zero** on the next sample. C05 reaches at **4/6/7**, C06 at
  **3/5/6**. For depth 1 (`LAST_ADDR=0`), this is explicitly the zero-distance
  wrap-to-self case; no alternate address is fabricated.
- All seven auxiliary history registers (`f_past_valid`, `f_full_seen`,
  `f_stall_run`, `f_reset_seen`, `f_post_reset_input`, `f_active_seen`,
  `f_recovery_stage`) have zero declarations. The runner verifies each
  initialization in the raw RTLIL at every depth.

No assumption was added or changed. No safety/strengthening assert was
changed or weakened. The new state is cover-only and cannot constrain DUT
behavior in BMC/prove tasks; the F/S assertion and assumption counts remain
26 / 3. F01–F08 and S01–S12 still prove at induction depth 18.

**Actual corrected coverage:** 17 cover labels (11 required C01–C11 plus 6
audit V01–V06) × 3 depths = **51 configuration-specific goals, all reached**.
The regenerated witness set has **40 VCDs** — **11 at depth 1, 15 at depth 3,
14 at depth 4** — totaling **220,618 bytes** (previous v1: 16 labels × 3 = 48
goals, 32 VCDs, 144,990 bytes). The exact per-goal step, witness path, byte
count, and shared-witness co-goals are in `results.json`; the regenerated v2
archive also includes detailed property/assumption/cover inventories.

## FV-02 — Fail-closed formal result validation

**Reproduced defect.** With v1 `validate_formal_summary`, setting
`prove_d4.basecase_checked_through_step` from 19 to 0 still returned an empty
error list. The validator only tested that the field was an integer ≥0; it
did not compare it with configured `PROVE_DEPTH`, did not require the complete
step range, and did not carry actual engine-log step sets or success markers
into the summary.

**Corrections:**

- `scripts/run_phase3a_fifo_formal.py` now parses the actual solver engine
  logs, not just the sby top-level status or summary metadata:
  - BMC: `engine_0/logfile.txt` assertion-step list, all `Status:` lines, and
    explicit `Status: passed` marker;
  - proof: `engine_0/logfile_basecase.txt` step list and success marker, plus
    `engine_0/logfile_induction.txt` tried-step list, successful try, temporal
    induction marker, and passed status.
  - It records these as per-task `engine_evidence` with engine-log paths,
    SHA-256 hashes, step arrays, and status/marker fields. No solver evidence
    is fabricated if a log is missing: the record enters ERROR.
- `formal/fifo/fifo_results.py:validate_formal_summary` now requires, using
  the configured constants: `bound == BMC_BOUND` and BMC assertion steps
  exactly `0..31`; basecase depth `== PROVE_DEPTH` (20) and checked step
  `== PROVE_DEPTH - 1` (19); basecase steps exactly `0..19`; an actual
  basecase success marker; induction success with tries in `1..20`, the
  reported success step matching the final successful try, the temporal
  induction success marker, and passed engine status. It rejects missing
  engine evidence, wrong log paths/hashes, failed/unknown status lines,
  missing success markers, and contradictions between the summary metadata,
  sby status/exit code, XML inventory, and engine evidence.
- The exact prior reproduction now returns:
  `['prove_d4: basecase_checked_through_step does not match PROVE_DEPTH - 1 (19)']`.
  The current valid summary still returns an empty error list.
- `verification/infrastructure/test_fifo_formal_automation.py` now has
  **29 passing tests** (17 prior + 12 new). New negative tests cover truncated
  basecase evidence, missing intermediate basecase steps, missing basecase
  success marker, incorrect basecase depth (including the exact 19→0
  reproduction), truncated BMC evidence, missing intermediate BMC steps,
  missing BMC success marker, invalid induction step, missing induction
  success marker, contradictory result metadata, failed engine evidence
  paired with a PASS summary, and missing engine evidence. Existing tests
  were updated for the stricter instrumentation/evidence schema.

**Actual preservation of history:** the original successful v1 result and
32 witnesses were copied before regeneration to
`reports/phase3a/fifo/history/phase3a1_v1/` (results SHA-256
`1c8c05cc0d79c4ce11816b6cf8a903b988b6bb88659dcbdbfe4b0a873967532a`).
The original `SiliconPilot-V_Phase3A1_Review.zip` remains unchanged at the
repository root (SHA-256
`76636385dbb115bc6052a420b7190f9e2355f60891d05e27153b439038ae2772`).
The v1 JSON intentionally does not satisfy the new v2 validator because it
lacks the new engine evidence and correct v2 cover catalog; it is historical
review evidence only, not a current PASS.

## FV-03 — Hosted CI baseline tag availability

**Finding.** A default shallow checkout does not guarantee the historical
annotated baseline tag needed by `git rev-parse v0.2.0-functional-dv^{}` is
available to the formal job.

**Corrections:**

- `.github/workflows/ci.yml`, formal job checkout now sets
  **`fetch-depth: 0`** and retains **`persist-credentials: false`**.
- Added an explicit CI step before the formal matrix:
  `python scripts/run_phase3a_fifo_formal.py --baseline-check`.
- The runner's baseline preflight now verifies the annotated tag type, actual
  tag object SHA, peeled target commit, all four frozen RTL hashes, and
  reports observed values. Local observed values:
  tag type `tag`; tag object
  `4a4ce95c29c7189c10a89664d78be3bc877f98fd`; target
  `ec04fafbc98006e872ac620d6e71b259bbe251b6`; result `Baseline preflight: PASS`.
  The full formal run performs the same check again and does not bypass any
  integrity condition.
- `actionlint 1.7.12 .github/workflows/ci.yml` exits **0** locally. At the
  correction handoff hosted CI had not been executed; it was later observed
  successfully on feature Run #10 and main Run #11 after approval.

## Revalidation results

All entries below were observed locally after the corrections:

| Gate | Actual result |
| --- | --- |
| `python -m pytest -q` | **137 passed** |
| `python scripts/run_phase1_tests.py` | **26/26 checks passed** |
| `make phase2-check` | **PASS** — full Phase 2 regression; 15,000 random accepted/completed, 73/73 bins, white-box/black-box gates |
| BMC depths 1/3/4 | **PASS** — bound 32; actual engine step lists cover 0..31; runtimes 1.104 / 16.756 / 6.554 s |
| Unbounded safety depths 1/3/4 | **PASS** — basecase depth 20 through step 19; induction depth 18; runtimes 0.809 / 2.090 / 2.227 s |
| Corrected/added covers | **PASS** — 17/17 labels at each depth, 51/51 goals, 40 VCDs, 220,618 bytes |
| Total formal runtime | **32.048 s** measured wall clock for all nine tasks |
| Production RTL | **4/4 SHA-256 hashes unchanged**; baseline `v0.2.0-functional-dv` |
| Instrumentation/connectivity | **PASS** — 5/5 aliases each depth, correct widths/memory, all seven history registers zero-initialized |
| Negative validator tests | **29 passed**, including every FV-02 corruption class |
| `python scripts/check_repository.py` | **PASS** |
| actionlint 1.7.12 | **exit 0** |

Selected per-depth VCD state replay confirmed corrected V05 witnesses are
active/full (`rst_n=1`, `in_valid=1`, `in_ready=0`, `dut_count==DEPTH`), and
the C11 witness contains accepted input, reset while occupied, release, new
post-reset acceptance, and successful output acceptance. All 40 current VCDs
are mapped to reached goals in `results.json`.

No required local gate failed. No formal counterexample arose. No safety
property was weakened and no unjustified assumption was added.

## Deliverables and review boundary

Updated source/evidence: `formal/fifo/fifo_formal.sv`, `formal/fifo/fifo_results.py`,
`scripts/run_phase3a_fifo_formal.py`,
`verification/infrastructure/test_fifo_formal_automation.py`,
`.github/workflows/ci.yml`, `docs/PHASE3A_FIFO_REPORT.md`,
`docs/learning/phase-03a-fifo-formal.md`, `reports/phase3a/fifo/results.json`,
the corrected witness set/mapping, and this review record. The updated review
archive is `SiliconPilot-V_Phase3A1_Review_v2.zip`.

No production RTL defect was identified or patched. The correction set was
approved, committed as `ce91d8b…`, fast-forward merged to `main`, and
validated by new main-branch GitHub Actions Run #11. The feature branch
`phase3a-fifo-formal` remains at the same commit. Top-level accelerator formal
verification is the separately authorized local Phase 3A.2 work; full FIFO
data-order proof, mutations, AI repair, holdout, and STA/PPA remain not
started. **Phase 3A.1 is closed.**
