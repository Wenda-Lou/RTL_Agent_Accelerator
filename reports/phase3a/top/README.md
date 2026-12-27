# Phase 3A.2 top-level formal verification evidence (v2, FV-04–FV-06 corrected)

**Date:** 2026-12-26

**Local formal verdict after corrections:** **PASS**, pending independent re-review.

**Baseline:** `ce91d8b3015f73ae316fb41414eaef2aca414daa` (`main` / `origin/main`) · **Local branch:** `phase3a2-top-formal` · **State:** uncommitted, unpushed.

The actual `rtl/dot_product_top.sv` and its instantiated `int8_multiply_lanes`, `dot_product_add_tree` and `sync_fifo` were checked at `FIFO_DEPTH` 1, 3 and 4. All 15 corrected tasks passed with zero validation errors. No RTL was modified and no new tag was created. Independent review returned CONDITIONAL PASS; FV-04/FV-05/FV-06 corrections are recorded in [docs/PHASE3A_TOP_REVIEW.md](../../../docs/PHASE3A_TOP_REVIEW.md).

Machine-readable evidence: [results.json](results.json) · human inventory: [PROPERTY_INVENTORY.md](PROPERTY_INVENTORY.md) · narrative report: [docs/PHASE3A_TOP_REPORT.md](../../../docs/PHASE3A_TOP_REPORT.md) · review corrections: [docs/PHASE3A_TOP_REVIEW.md](../../../docs/PHASE3A_TOP_REVIEW.md) · learning note: [docs/learning/phase-03a-top-formal.md](../../../docs/learning/phase-03a-top-formal.md) · corrected review ZIP: [SiliconPilot-V_Phase3A2_Review_v2.zip](../../../SiliconPilot-V_Phase3A2_Review_v2.zip).

## Actual corrected task results

| Task | Kind | Mode | Depth | Result | Runtime (s) | Actual engine evidence |
| --- | --- | --- | ---: | --- | ---: | --- |
| `bmc_d1` | general | bmc | 1 | PASS | 100.869 | bound 32, engine steps 0..31 |
| `bmc_d3` | general | bmc | 3 | PASS | 243.091 | bound 32, engine steps 0..31 |
| `bmc_d4` | general | bmc | 4 | PASS | 569.35 | bound 32, engine steps 0..31 |
| `cover_d1` | general | cover | 1 | PASS | 1.165 | 26 goals, 18 VCDs |
| `cover_d3` | general | cover | 3 | PASS | 1.723 | 26 goals, 20 VCDs |
| `cover_d4` | general | cover | 4 | PASS | 1.862 | 26 goals, 20 VCDs |
| `prove_d1` | general | prove | 1 | PASS | 6.354 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |
| `prove_d3` | general | prove | 3 | PASS | 14.428 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |
| `prove_d4` | general | prove | 4 | PASS | 15.648 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |
| `timing_cover_d1` | timing | cover | 1 | PASS | 0.664 | 2 goals, 2 VCDs |
| `timing_cover_d3` | timing | cover | 3 | PASS | 0.671 | 2 goals, 2 VCDs |
| `timing_cover_d4` | timing | cover | 4 | PASS | 0.664 | 2 goals, 2 VCDs |
| `timing_prove_d1` | timing | prove | 1 | PASS | 0.806 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |
| `timing_prove_d3` | timing | prove | 3 | PASS | 1.017 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |
| `timing_prove_d4` | timing | prove | 4 | PASS | 0.848 | basecase 0..19; tries [20, 19, 18, 17, 16]; induction 16 |

Total measured task-loop wall time: **959.629 s**; sum of the 15 logged task runtimes: **959.160 s**. Local pinned tools: Yosys `Yosys 0.72+113 (git sha1 9e486d9dc, Release, GNU /usr/bin/x86_64-w64-mingw32-g++ 15.2.1)`, `SBY v0.72`, Z3 `Z3 version 4.15.5 - 64 bit`, Python `3.12.14`.

## Coverage and witnesses

| Task | Required goals | Audit goals | Timing goals | Reached | Unique VCD witnesses |
| --- | ---: | ---: | ---: | ---: | ---: |
| `cover_d1` | 18 | 8 | 0 | 26/26 | 18 |
| `cover_d3` | 18 | 8 | 0 | 26/26 | 20 |
| `cover_d4` | 18 | 8 | 0 | 26/26 | 20 |
| `timing_cover_d1` | 0 | 0 | 2 | 2/2 | 2 |
| `timing_cover_d3` | 0 | 0 | 2 | 2/2 | 2 |
| `timing_cover_d4` | 0 | 0 | 2 | 2/2 | 2 |
| **Total** | **54** | **24** | **6** | **84/84** | **64 unique VCDs, 1,271,698 bytes** |

FV-05 corrected semantics: TC04 requires current-cycle `rst_n=1`; TC11 requires full FIFO, empty stage2, `out_ready=0`, FIFO unable to accept, and advance/in_ready high; TC17 is retained; TC18 uses the new audited zero-initialized `f_later_reset_stage` tracker to require later reset with outstanding work, a new post-reset accepted transaction, and successful completion without an intervening reset. All reach at all depths (TC04 step3, TC11 steps5/7/8, TC17 step5, TC18 step7).

Every cover-to-witness mapping, sampled cover step and witness SHA-256 is in `results.json`; each also records the Sby trace mapping and the parsed cover engine-log evidence. Curated witnesses are under `witnesses/<task>/`. The 18 required scenario covers and eight general audit covers are named in `PROPERTY_INVENTORY.md`. Several labels can share a solver trace, hence 84 reached goals map to 64 unique VCDs.

## Instrumentation, evidence validation and review corrections

- **23/23** observation aliases per depth passed named connection, width, real-source-driver and single-alias-driver checks.
- All **11** formal-only state registers have zero initialization attributes: `ghost_count`, `f_past_valid`, `f_active_seen`, `f_stream_run`, `f_global_stall_run`, `f_out_stall_run`, `f_post_reset_age`, `f_post_reset_input`, `f_saw_max`, `f_single_stage`, `f_later_reset_stage`. The new tracker survives qualifying reset edges only to preserve the TC18 scenario; it does not drive DUT state.
- Forward signal reachability from formal-only state: 80 internal formal wires reached, 10 DUT-owned DFF state inputs checked, zero DUT state hits at depths 1/3/4.
- Expected Sby XML inventory: 59 general assertion labels and 26 general cover objects; 64 timing assertion labels and 2 timing cover objects. All matched. Summary validation: 0 errors. XML validation is per-testcase: required assertions executed/passed and covers skipped in BMC/prove; required covers executed/passed with tracefile and assertions skipped in cover mode; duplicates, missing/extra, skipped, failed, errored and contradictory records rejected.
- Cover engine-log reached labels/steps and `Status: passed` are cross-checked against Sby PASS summary and XML tracefile mappings; `engine_evidence.cover` is recorded. The 26 top-level validation pytest cases include the reproduced skipped-assertion/executed-cover swap and direct XML parser negatives.
- **FV-04:** `.gitignore` explicitly re-includes `reports/phase3a/top/witnesses/**/*.vcd` and `.../diagnostics/**/*.vcd`; the v2 ZIP includes and independently verifies every referenced witness against results.json size/SHA-256 and includes the diagnostic VCD against its manifest.

## Reproduction and raw evidence

```powershell
.\.venv\Scripts\python.exe scripts\run_phase3a_top_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_top_formal.py --all
```

Equivalent Make targets: `make formal-top-baseline`, `make formal-top-check`. The runner uses `formal/top/top.sby` and `sby -f -d reports/generated/phase3a/top/<task> formal/top/top.sby <task>`.

Actual engine logs are in ignored `reports/generated/phase3a/top/<task>/engine_0/logfile*.txt`; raw instrumentation RTLIL is `reports/generated/phase3a/top/instrumentation_d{1,3,4}.il`. The corrected review archive is `SiliconPilot-V_Phase3A2_Review_v2.zip`; the original v1 archive is preserved and superseded. The diagnostic induction trace for the missing-pointer-bound strengthening issue is under `diagnostics/`; it is not a DUT counterexample.

## Limits

- The proof covers the actual top only at the three FIFO depths and fixed 18-bit output width; arbitrary parameters are out of scope.
- T04 proves capture from actual combinational sources, not arithmetic equivalence to independent mathematics. T06/T08 prove accounting and FIFO integration, not payload identity/ordering.
- T10 is conditional on timing-only assumptions (reset-free continuous input and output-ready); it is not active in the general safety environment. BMC is bounded; only k-induction tasks claim unbounded safety.
- Covers show reachability only, not exhaustive functional coverage. No mutations, AI repair, holdout, synthesis, STA or PPA are included.
- This work is local and pending independent re-review; it has not been committed, pushed or hosted-CI executed. The Phase 3A.1 baseline main CI Run #11 is historical baseline evidence only.
