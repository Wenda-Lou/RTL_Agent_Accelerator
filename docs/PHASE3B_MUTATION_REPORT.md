# Phase 3B Mutation Benchmark — Stage B Report

**Status:** local Stage B **PASS pending independent review**. Branch `phase3b-mutation-benchmark`; no commit, push, tag, pull request, or Phase 4 work. Required push CI and `.github/workflows/ci.yml` are unchanged.

**Frozen baseline:** `2dc1f950c42d9aad678e45a9f6e58f10607776d3` on `main` / `origin/main`, annotated tag `v0.3.0-formal` object `3868f763737e7fcfa24528d8fdc203a3b5fc10a6`. It was frozen after hosted main Run #16 (`52384983801`, all eight jobs) and is unchanged by this work.

## 1. Scope and guardrails

This is the curated Stage B successor to the exploratory [Stage A plan](PHASE3B_MUTATION_PLAN.md). The ten original eligible mutants M01–M10 are retained with single-hunk patches; E01 is a new explicitly equivalent control. The untouched Stage A snapshot remains [stagea_results.json](../benchmarks/mutants/stagea_results.json); the Stage B curated result is [reports/phase3b/results.json](../reports/phase3b/results.json).

Every mutation run executes in an ignored per-mutant copy under `reports/generated/phase3b/mutants/<id>/`. The runner copies frozen `rtl/` and `formal/` into scratch, applies one unique text anchor, and rechecks all four original RTL SHA-256 values before each mutant and after compile, simulation, and formal phases. All records in the matrix have both before/after checks PASS; final source hashes equal the frozen values. No file under `rtl/`, `formal/`, `reference/`, `verification/`, the specifications, or prior Phase 1/2/3A reports/evidence was edited. The optional workflow is a separate opt-in file; `ci.yml` is unchanged.

Tool snapshot: Python `3.12.14`; `Yosys 0.72+113 (git sha1 9e486d9dc, Release, GNU /usr/bin/x86_64-w64-mingw32-g++ 15.2.1)`; `SBY v0.72`; `Z3 version 4.15.5 - 64 bit`; OSS CAD Suite snapshot 2026-12-23.

## 2. Final catalog, eligibility, and equivalent control

Catalog: [benchmarks/mutants/catalog.json](../benchmarks/mutants/catalog.json) (SHA-256 `9d54acf1b4d1f795dc74533b427df7896df416dc6363deadf4f2dfbfb1ba21f9`). Each record includes file, category, description, expected violation, exact anchor/replacement, patch path, patch SHA-256, anchor SHA-256, formal task and timeout. E01 also records its equivalence reason.

**Eligibility rules:**

- `eligible` — compile/elaborate PASS and experimentally distinguished from golden by a valid simulation kill or formal CEX. These ten alone form the denominators.
- `equivalent` — explicitly excluded from all numerators and denominators. E01 commutes the two equal-width signed operands of the final 18-bit adder (`sum01_ext + sum23_ext` → `sum23_ext + sum01_ext`). Addition is commutative, so this is a semantically equivalent single edit. It cannot earn kill credit.
- `invalid` — compile/elaboration failure, excluded from every denominator. This cut has no invalid candidate.

**Compile gate:** Yosys `read_slang` + `prep -top dot_product_top` at depths 1, 3, and 4 passed **33/33** mutant/depth runs (11 catalog entries × 3).

| ID | Name / category | Target | Class | Patch SHA-256 (first 12) |
| --- | --- | --- | --- | --- |
| E01 | adder_final_operands_commuted / equivalent/commutative-addition | `dot_product_add_tree.sv` | equivalent | `84f2a0676268` |
| M01 | weight_zero_extension / arithmetic/sign-extension | `int8_multiply_lanes.sv` | eligible | `97abae1d1c11` |
| M02 | weight_lanes_0_1_swapped / arithmetic/lane-permutation | `int8_multiply_lanes.sv` | eligible | `6426b708018a` |
| M03 | lane0_adder_input_zero_extended / arithmetic/add-tree-width | `dot_product_add_tree.sv` | eligible | `6b1e4186cc74` |
| M04 | stage1_products_update_during_stall / pipeline/flow-control | `dot_product_top.sv` | eligible | `7bd9a45a5090` |
| M05 | advance_ignores_fifo_backpressure / pipeline/flow-control | `dot_product_top.sv` | eligible | `cc06757d0324` |
| M06 | fifo_head_reads_next_entry / fifo/pointer-addressing | `sync_fifo.sv` | eligible | `344a6a01788b` |
| M07 | read_pointer_wrap_off_by_one / fifo/non-power-of-two-wrap | `sync_fifo.sv` | eligible | `184fe1379cb3` |
| M08 | full_simultaneous_push_pop_blocked / fifo/throughput-handshake | `sync_fifo.sv` | eligible | `aa463426e89c` |
| M09 | in_ready_mask_removed_during_reset / reset/handshake-contract | `dot_product_top.sv` | eligible | `7d3d833bb7d1` |
| M10 | stage2_valid_not_cleared_on_reset / reset/state-clearing | `dot_product_top.sv` | eligible | `c829b7df55a7` |

**Equivalent control E01 outcome:** compile PASS at all depths; simulation PASS all six representative scenarios in 2.092 s with no kill credit; targeted formal `comb_integrity.sby` (Z3 prove) PASS in 0.855 s. It is recorded in `excluded_ids` and is absent from every kill numerator and denominator. This exercises the real exclusion path rather than only discussing it.

## 3. Measurement protocol and kill-credit rules

### Simulation

Existing Phase 2 cocotb tests run in-process per mutant inside a subprocess worker, against only the scratch RTL. The fixed ordered fast representative suite at depth 4 is: `directed-arithmetic`, `directed-streaming`, `directed-reset`, `short-reset-pulse`, `performance`, then `random-regression` seed 4242 accepted target 64. The suite stops at the first failing scenario. Wall time includes subprocess startup plus simulation/build for that run. The golden simulation baseline PASSED all six in 2.326 s. This is a representative fast suite, not the full Phase 2 acceptance regression.

A simulation kill requires status FAIL, a nonempty harness mismatch/failure message, and an accepted functional category (`arithmetic_mismatch`, `protocol_violation`, `transaction_conservation_failure`, or `coverage_failure`). `testbench_infrastructure_error`, `timeout`, `simulator_toolchain_error`, worker `ERROR`, `UNKNOWN`, or absent result never earns credit. The worker process has a 180 s timeout and is killed as a process tree on expiry.

### Formal

Each entry receives one targeted frozen SymbiYosys/Z3 task against mutated scratch RTL. Tasks and per-task timeouts are fixed in the catalog; process-tree wall time is recorded. A formal kill is strictly `FAIL_WITH_CEX`, at least one named assertion ID, a nonnegative integer CEX step, and a nonempty structural VCD trace copied to `reports/phase3b/witnesses/<id>.vcd`. PASS, TIMEOUT, ERROR, or UNKNOWN never earns credit. The combinational proof is exhaustive for all inputs; other probes are bounded as stated in the Stage A plan (`bmc_d4`/`bmc_d3`/`bmc_d1`, bound 32).

## 4. Measured Stage B detection matrix

| ID | Class | Compile | Simulation result / first scenario | Simulation wall (s) | Formal task | Formal result / assertions / CEX step | Formal wall (s) |
| --- | --- | --- | --- | ---: | --- | --- | ---: |
| E01 | equivalent | PASS | PASS / all six | 2.092 | `integrity/comb_integrity.sby` `comb` | PASS / — (PASS) / — | 0.855 |
| M01 | eligible | PASS | FAIL / `directed-arithmetic` | 0.615 | `integrity/comb_integrity.sby` `comb` | FAIL_WITH_CEX / C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T03_lane_product2_matches_ref; C_T04_lane_product3_matches_ref; C_T08_reference_dot_matches_lane_sum / 0 | 0.712 |
| M02 | eligible | PASS | FAIL / `directed-arithmetic` | 0.622 | `integrity/comb_integrity.sby` `comb` | FAIL_WITH_CEX / C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T08_reference_dot_matches_lane_sum / 0 | 0.740 |
| M03 | eligible | PASS | FAIL / `directed-arithmetic` | 0.656 | `integrity/comb_integrity.sby` `comb` | FAIL_WITH_CEX / C_T05_sum_comb_matches_reference_sum / 0 | 0.719 |
| M04 | eligible | PASS | FAIL / `directed-streaming` | 1.067 | `integrity/top_transport.sby` `bmc_d4` | FAIL_WITH_CEX / S_T07_tracked_stage1_recorded_lane1 / 9 | 6.740 |
| M05 | eligible | PASS | FAIL / `directed-streaming` | 0.867 | `integrity/top_transport.sby` `bmc_d4` | FAIL_WITH_CEX / S_T04_ghost_next_in_range / 8 | 3.977 |
| M06 | eligible | PASS | FAIL / `directed-arithmetic` | 0.588 | `integrity/fifo_ordering.sby` `bmc_d4` | FAIL_WITH_CEX / L01_tracked_head_data / 3 | 0.665 |
| M07 | eligible | PASS | FAIL / `directed-arithmetic` | 0.559 | `integrity/fifo_ordering.sby` `bmc_d3` | FAIL_WITH_CEX / S_F06_pointer_count_relation; S_F07_partial_pointers_differ; S_F21_read_ptr_advances / 5 | 0.688 |
| M08 | eligible | PASS | FAIL / `directed-streaming` | 0.920 | `fifo/fifo.sby` `bmc_d4` | FAIL_WITH_CEX / S02_ready_equation / 6 | 0.707 |
| M09 | eligible | PASS | FAIL / `directed-arithmetic` | 0.540 | `top/top.sby` `bmc_d1` | FAIL_WITH_CEX / T01_reset_masks_interface / 1 | 0.661 |
| M10 | eligible | PASS | FAIL / `directed-arithmetic` | 0.576 | `top/top.sby` `bmc_d1` | FAIL_WITH_CEX / T01_post_reset_clears_pipeline_valids; T06_ghost_conservation / 2 | 0.655 |

All simulations used depth 4. All eligible mutants have raw simulation FAIL. M01–M09 earn simulation credit; M10 has error category `testbench_infrastructure_error` and earns no simulation credit. The exact first-failure messages are:

| ID | Simulation error category | Observed message |
| --- | --- | --- |
| M01 | `arithmetic_mismatch` | output mismatch for transaction 3: expected 70, got -2490 |
| M02 | `arithmetic_mismatch` | output mismatch for transaction 2: expected 70, got 69 |
| M03 | `arithmetic_mismatch` | output mismatch for transaction 4: expected 18, got -65518 |
| M04 | `protocol_violation` | compute-stage product0_q changed while the global pipeline was stalled |
| M05 | `protocol_violation` | post-edge in_ready did not match the advance equation |
| M06 | `protocol_violation` | out_data is unresolved while out_valid is asserted |
| M07 | `arithmetic_mismatch` | output mismatch for transaction 4: expected 18, got 0 |
| M08 | `protocol_violation` | fifo_in_ready did not match occupancy/pop rule |
| M09 | `protocol_violation` | in_ready must be masked low while rst_n is asserted |
| M10 | `testbench_infrastructure_error` | could not sample stage2_valid as a resolved 0/1 value: contains X/Z bits: Logic('X') |

**M10 conservative credit:** omitting `stage2_valid` from synchronous reset leaves it X in four-state simulation; the harness raises `testbench_infrastructure_error` because it cannot sample a resolved known internal signal. This is a genuine defect evidenced as unresolved DUT state, but Stage B deliberately withholds simulation kill credit from that error category. Formal supplies the independent `FAIL_WITH_CEX` at step 2 with `T01_post_reset_clears_pipeline_valids` and `T06_ghost_conservation`. Thus M10 is eligible because formal distinguishes it, and the simulation numerator stays 9.

## 5. Exact kill-rate arithmetic and observed values

Let **E** be the set of catalog entries with classification `eligible`: |E| = 10. Excluded = {E01}; no invalid entries.

- **Simulation:** `K_sim = |{m∈E : simulation.kill_credit(m)}| / |E|` after the validator recomputes credit from FAIL + accepted category + real message. Result **9 / 10 = 90.0%** (M01–M09).
- **Formal:** `K_formal = |{m∈E : formal.status == FAIL_WITH_CEX and valid named-assertion/VCD evidence}| / |E|`. Result **10 / 10 = 100.0%** (M01–M10).
- **Combined:** `K_combined = |{m∈E : sim_killed(m) OR formal_killed(m)}| / |E|`. Result **10 / 10 = 100.0%**.
- Equivalent and invalid entries are in neither numerator nor denominator. TIMEOUT, ERROR, UNKNOWN, and `testbench_infrastructure_error` are not kills. Raw simulation status was FAIL for all ten eligible entries, but only nine have accepted kill credit; formal has ten CEX, zero PASS for eligible, zero timeouts/errors. No eligible mutant survived both and no simulation-credited mutant lacks a formal CEX.

The validator does not trust these numbers: it recomputes credit and aggregate sets/rates from per-mutant evidence, rejects contradictory IDs/numerators/denominators/rates, and requires exact manifest coverage. Results are also compared with the catalog classification and patch hashes.

## 6. Analysis and limitations

- **Speed:** in this single local sequential run, simulation was faster for all eligible mutants: 0.540–1.067 s versus formal 0.655–6.740 s. Per-mutant wall sums: simulation 9.102 s, formal 17.119 s; whole run 30.671 s including baseline simulation, compile, all E01 work, copying, and validation. These are exploratory single-run timings, not a statistical performance claim.
- **Formal-only:** M10 under the conservative credit rule. **Simulation-only:** none. **Detected by both:** M01–M09. **Survivors / timeouts / errors:** none in the chosen probes. Formal also gives assertion-localized CEX (combinational step 0 for M01–M03; step 9 M04; step 8 M05; step 3 M06; step 5 M07; step 6 M08; step 1 M09; step 2 M10), while simulation gives direct scenario-level mismatches/invariants.
- **Scope:** ten hand-authored, shallow, property-aligned faults and one deliberately easy equivalent control. No random mutation generation, no deep/equivalent-proof obligations beyond E01, no full-regression or multi-seed estimate, no coverage of all possible formal tasks, and no claim of a mature mutation score. 100% combined is a sanity result; the honest limitations from Stage A remain.
- **Diagnostic strength:** several formal kills use strengthening/reference assertions (`C_T*`, `S_*`, `T0*`) that are valid properties proved for golden RTL. The exact IDs are above; readers can distinguish these from standalone end-to-end output comparisons. Simulation mismatches corroborate nine of ten formal kills, and E01 passing both guards against obvious over-detection.

## 7. Stage B implementation and verification

- [scripts/run_phase3b_mutations.py](../scripts/run_phase3b_mutations.py): `--baseline-check`, `--job all`, `--validate-only`; deterministic catalog order; scratch-only materialization; unique-anchor check; before/after frozen hash gates; subprocess simulation workers; process-tree timeouts; formal trace capture; curated witness/manifest generation; mandatory self-validation. Baseline-check accepts the frozen base as an ancestor, so the manual workflow remains usable after later commits.
- [benchmarks/mutants/mutation_results.py](../benchmarks/mutants/mutation_results.py): independent fail-closed validator. It checks catalog/patch/anchor hashes, compile gate, classification/denominator rules, real mismatch message, accepted simulation category, named assertion IDs and CEX step, VCD structural header/nonempty/hash/size, exact witness set, per-file manifest hashes, frozen RTL, before/after flags, and recomputed aggregate arithmetic.
- [tests/test_phase3b_mutation_validation.py](../tests/test_phase3b_mutation_validation.py): **30 new negative/structural tests**, including forged kills without ID/VCD, mismatched/empty witness hashes, non-CEX/timeout/error credit, testbench infrastructure error credit, equivalent/invalid denominator inclusion, contradictory rates, tampered frozen hash, wrong patch hash, nonunique anchor, manifest omission/tamper, extra witness and RTL byte tamper.
- Curated evidence: [results.json](../reports/phase3b/results.json), [README](../reports/phase3b/README.md), [SHA256SUMS.txt](../reports/phase3b/SHA256SUMS.txt), and **10 CEX VCDs totaling 101,190 bytes** under [witnesses](../reports/phase3b/witnesses/). VCDs are exact non-normalized byte evidence via `.gitattributes`/`.gitignore`; generated scratch remains ignored. The manifest has **12 entries** and covers every curated file except itself. E01 has no witness because it passes.
- [.github/workflows/mutation-benchmark.yml](../.github/workflows/mutation-benchmark.yml) is a separate **workflow_dispatch-only** opt-in job with OSS CAD Suite 2026-12-23, a 30-minute timeout, baseline-check, full run, validate-only, and curated result upload. `.github/workflows/ci.yml` was not edited. Hosted manual CI has not been run in Stage B.

## 8. Reproduce

```powershell
python scripts/run_phase3b_mutations.py --baseline-check
python scripts/run_phase3b_mutations.py --job all
python scripts/run_phase3b_mutations.py --validate-only
python -m pytest
python scripts/check_repository.py
```

Stage B local result: curated validation **0 errors**, **225 passed** in the full pytest suite (195 pre-existing + 30 new). Repository hygiene PASS. YAML syntax parsed for both workflow files; the opt-in workflow has only `workflow_dispatch`, timeout 30 minutes, and pinned tool snapshot. No commit is authorized by this report; stop for independent review.

