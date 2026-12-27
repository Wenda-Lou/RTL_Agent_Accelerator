# Phase 3A.2 independent review corrections

**Date:** 2026-12-26

**Independent review verdict received:** **CONDITIONAL PASS** — the core formal
safety proofs, ghost transaction accounting, frozen RTL integrity, and actual
induction logs passed review.

**Status after corrections:** all three findings below are resolved locally;
the corrected result set awaits independent re-review. This is a local,
uncommitted correction set on `phase3a2-top-formal` at
`ce91d8b3015f73ae316fb41414eaef2aca414daa`. No commit, push, merge, tag,
production-RTL change, safety-assertion weakening, assumption weakening,
Phase 3A.3, mutation, AI-agent, synthesis, STA or PPA work was performed.

The corrected independent-review archive is
`SiliconPilot-V_Phase3A2_Review_v2.zip`. The original v1 archive is preserved
unchanged; it is superseded for review because of FV-04. The v2 archive
manifest and `SHA256SUMS.txt` are inside the ZIP. Structured evidence is in
`reports/phase3a/top/results.json`.

## FV-04 — Missing VCD evidence

**Finding.** The v1 archive included none of the 59 curated Phase 3A.2 cover
VCDs referenced by `results.json`, and the preserved induction diagnostic VCD
was also absent. The root cause was the repository-wide `*.vcd` ignore rule:
only Phase 1 and Phase 3A.1 directories had re-inclusion exceptions. The v1
archive builder selected untracked files through Git, so Git's ignore filter
silently excluded the Phase 3A.2 witness files. SHA-256 validation only covered
the files present in the archive and therefore did not detect the missing
witnesses.

**Corrections.**

- `.gitignore` now explicitly re-includes
  `reports/phase3a/top/witnesses/**/*.vcd` and
  `reports/phase3a/top/diagnostics/**/*.vcd`.
- `.gitattributes` marks both paths `binary -eol`, so curated VCD bytes are not
  line-ending normalized.
- The corrected archive builder collects the task-subdirectory VCDs and the
  diagnostic VCD. After building the ZIP it reads `results.json` from the ZIP
  and, for **every** cover reference, opens that member in the final ZIP and
  compares its exact byte length and SHA-256 with the recorded
  `witness_size_bytes` and `witness_sha256`. It also compares the complete
  curated witness set with the set of referenced paths, so extra or missing
  witnesses fail.
- The non-RTL induction diagnostic has its own manifest with recorded
  size/SHA-256; the final ZIP is reopened and independently verified against
  that manifest. The diagnostic VCD is present and was regenerated from the
  corrected final harness with only the two pointer-bound assertion blocks
  temporarily omitted, then the harness was restored byte-for-byte.
- The archive still verifies `SHA256SUMS.txt` against all members and
  `REVIEW_MANIFEST.md`; witness completeness against `results.json` is an
  additional, separate check.

**Actual corrected evidence:** The final v2 ZIP contains all 84 cover-goal references, backed by 64 unique VCD files totalling 1,271,698 bytes. Each referenced path was reopened from the final ZIP and matched its results.json size and SHA-256; the archive witness set exactly equals the referenced set. The preserved diagnostic trace is present (61,138 bytes, SHA-256 `cead741776f931d53bf49f4aec827bc8adb9abb9181733d548668194e0148ab0`) and matches `reports/phase3a/top/diagnostics/manifest.json`.

## FV-05 — Strengthened cover semantics

**Finding.** Some cover predicates admitted too much behavior:

- `TC04_bubble_propagates_to_stage2` used only previous-cycle history and did
  not require current-cycle `rst_n`.
- `TC11_full_fifo_empty_stage2_advance` did not require downstream
  `out_ready=0` or that the FIFO was unable to accept.
- `TC17_post_reset_transaction_completion` was a generic post-reset completion
  and did not demonstrate recovery specifically after a later reset with
  outstanding transactions.

**Corrections.**

- `TC04` now requires current `rst_n=1` together with previous active
  `rst_n=1`, previous `advance=1`, previous `stage1_valid=0`, current
  `stage1_valid=1`, and current `stage2_valid=0`. This witnesses a bubble in
  stage 1 moving to stage 2 while a new valid enters stage 1, only on an active
  current cycle.
- `TC11` now requires active current reset, FIFO full, `stage2_valid=0`,
  downstream `out_ready=0`, actual FIFO `in_ready=0` (unable to accept), and
  global `advance=1`/`in_ready=1`. The combination specifically demonstrates
  that empty stage 2 enables compute-pipeline advancement even though the full
  FIFO is blocked by the downstream stall.
- `TC17` remains unchanged and retains the ordinary post-reset completion
  witness.
- Added separate `TC18_later_reset_outstanding_recovery_completion`. A new
  zero-initialized cover-only 2-bit tracker `f_later_reset_stage`:
  - enters `F_LR_RESET` on a sampled `rst_n=0` edge where `ghost_count != 0`;
  - stays in reset through, or enters from release, a path that waits for a new
    post-reset `in_fire`;
  - enters `F_LR_ACCEPTED` only on a new accepted transaction after that reset;
  - is invalidated by any intervening reset and covers only when
    `F_LR_ACCEPTED && out_fire && rst_n` holds.
  It is independent of DUT state, is not a DUT input, and the state is
  explicitly initialized to zero and included in the instrumentation audit.
- Formal-only state audit now covers **11** registers (the new tracker plus the
  original ten), all zero-initialized. No safety assertion, assumption or proof
  goal was removed or weakened. T01–T10 and TS01–TS12 are unchanged.
- The cover catalog and documentation now identify **18** required general
  scenario covers plus eight audit covers per depth, plus the two timing
  covers. Expected Sby XML inventories changed only for cover objects:
  general assertion labels remain 59 and timing assertion labels remain 64;
  general cover objects are now 26 (was 25), timing remains 2.
- New semantics were rerun at all depths. All corrected general cover tasks reached 26/26 goals at depths 1/3/4, with 18/20/20 unique VCDs. The actual reached steps were: TC04 step 3 at all depths; TC11 steps 5/7/8 for depths 1/3/4; TC17 step 5 at all depths; TC18 step 7 at all depths. The 11th register `f_later_reset_stage` is zero-initialized (`init 2'00`) and the formal-only-state reachability audit still reaches zero DUT state inputs.

## FV-06 — Per-property XML status validation

**Finding.** The previous XML validation checked aggregate suite counts and
the set of property IDs but not each testcase's status. A crafted XML with the
correct aggregate counts and inventories but with a required assertion marked
skipped and a cover marked executed was accepted.

**Actual pinned format inspected.** The pinned Sby JUnit-style XML has:

- `<testsuites>` with one direct `<testsuite>` whose `name` is the task and
  whose `<properties>` include `expect=PASS`, `status=PASS`, and `os`;
- `tests` equal to the count of typed ASSERT+COVER cases, with `skipped`,
  `errors`, and `failures` as aggregate counters;
- one untyped `classname=<task> name="build execution"` testcase;
- typed `<testcase type="ASSERT|COVER" id="...">` property records;
- a skipped property represented by a `<skipped/>` child, while an executed
  passing property has no status child;
- an executed passing COVER with a `tracefile="engine_0\...vcd"` attribute.

**Corrections to `_parse_xml_inventory()`.** It now validates the root and
suite identity/counts/status properties, exactly one build-execution record,
child-status markers, optional contradictory status attributes, testcase
identity/classname/name format, and uniqueness of normalized IDs. It enforces
per-mode status: BMC/prove requires every required ASSERT executed/passed and
every COVER skipped; cover mode requires every required COVER executed/passed
with a tracefile and every ASSERT skipped. Missing, extra, duplicate, skipped,
failed, errored, unknown-child or contradictory records fail closed. Aggregate
`tests`/`skipped`/`errors`/`failures` are cross-checked against the actual
per-testcase states, not accepted by themselves.

**Cover-engine cross-check.** Cover engine logs are parsed for every reached
goal/step and `Status: passed`; the reached set and each step must equal the
Sby `PASS` summary, each PASS-summary witness path must equal the XML
`tracefile` mapping, and each referenced VCD is copied and hashed. The parsed
engine-log evidence (including its SHA-256 and reached map) is stored in
`results.json` under `engine_evidence.cover`.

**Negative tests.** Added direct tests against the real parser (not a mocked
validator), including the reproduced skipped-assertion/executed-cover swap
with unchanged aggregate counts in both BMC and cover modes; duplicate IDs;
failed/errored records; missing cover records; missing tracefiles; inconsistent
aggregate counters; invalid suite status; and cover engine-log mismatch/status
failures. After the corrected full matrix rerun the XML parser accepted all 15 actual pinned Sby XML files with the new expected inventories; top-level validation errors are 0. The top-level automation/XML test file now has 26 passing pytest cases, and the full Python suite has 163 passed.

## Revalidation after corrections

The complete 15-task Phase 3A.2 matrix was rerun from the corrected harness
(not reused from before the findings), then all existing regression gates and
frozen-integrity checks were rerun. No proof result was carried over from the
v1 run.

| Gate | Actual corrected result |
| --- | --- |
| Phase 3A.2 complete matrix | PASS — all 15 tasks rerun; verdict PASS; validation errors 0; task-loop wall time 959.629 s (sum of logged task times 959.160 s) |
| BMC d1/d3/d4 | PASS — bound 32 through step 31; runtimes 100.869 / 243.091 / 569.350 s |
| General proofs d1/d3/d4 | PASS — basecase through step 19; induction tries 20→16 successful at 16; runtimes 6.354 / 14.428 / 15.648 s |
| Conditional timing proofs d1/d3/d4 | PASS — same basecase/induction configuration; runtimes 0.806 / 1.017 / 0.848 s |
| General covers d1/d3/d4 | PASS — 26/26 at each depth; 78 general goals; 58 unique general VCDs (1,167,951 bytes) |
| Timing covers d1/d3/d4 | PASS — 2/2 at each depth; 6 timing goals; 6 unique VCDs (103,747 bytes) |
| All cover goals / archive witness check | PASS — 84/84 reached, 64 unique VCDs, 1,271,698 bytes; every results.json witness path present in final ZIP with matching size/SHA-256 |
| XML/instrumentation/evidence validation | PASS — 59 general /64 timing assertion labels; 26 general /2 timing cover objects; 23/23 aliases ×3 depths; 11 zero-initialized formal-only registers; 0 errors |
| Full Python test suite | PASS — 163 passed in 3.07 s |
| Repository checks | PASS — check_repository exit 0 |
| Phase 1 directed regression | PASS — 26 checks recorded |
| Phase 2 full functional regression | PASS — 49+10+8+34 unit gates; 26 Phase1; directed/reset/performance; 15,000 random accepted/completed; 73/73 bins; white-box/black-box/accounting/latency gates |
| Phase 3A.1 FIFO formal replay | PASS — all 9 tasks, verdict PASS, validation errors 0, 35.814 s; curated historical evidence restored byte-for-byte |
| Workflow lint / frozen integrity | actionlint 1.7.12 exit 0; RTL diffs against both annotated tag baselines exit 0; tags unchanged |

## Files changed for the correction set

- `.gitignore`, `.gitattributes` — witness/diagnostic exceptions and exact-byte
  VCD handling.
- `formal/top/top_formal.sv` — TC04/TC11 strengthened, TC17 retained, TC18 plus
  `f_later_reset_stage` added.
- `formal/top/top_results.py` — new cover catalog/counts, 11-state audit list,
  cover engine evidence and witness trace/SHA validation.
- `scripts/run_phase3a_top_formal.py` — per-testcase XML status validation,
  cover engine-log and witness-mapping cross-checks, corrected expected
  inventories.
- `verification/infrastructure/test_top_formal_automation.py` — direct XML
  parser negative tests and updated cover/evidence fixtures.
- `formal/top/README.md`, `reports/phase3a/top/README.md`,
  `reports/phase3a/top/PROPERTY_INVENTORY.md`,
  `docs/learning/phase-03a-top-formal.md`, `docs/PHASE3A_TOP_REPORT.md`,
  `README.md`, `docs/ROADMAP.md`, `docs/DEVELOPMENT.md`,
  `reports/README.md`, `formal/README.md`, `scripts/check_repository.py`,
  and this review record.
- Regenerated `reports/phase3a/top/results.json`, its 84 cover witnesses /
  mapping and diagnostic manifest, plus `review_archive_v2.json` metadata.
- `SiliconPilot-V_Phase3A2_Review_v2.zip` — new self-contained review archive.
  The original `SiliconPilot-V_Phase3A2_Review.zip` and all Phase 3A.1
  archives/history remain untouched.

No production RTL was modified. The original Phase 3A.1 review evidence and
historical witness sets remain preserved. This correction set stops for
independent re-review.
