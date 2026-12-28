# Phase 3B Mutation-Benchmark Curated Evidence

**Status:** Stage B local PASS pending independent review. No commit.

Base commit: `2dc1f950c42d9aad678e45a9f6e58f10607776d3`. Tool snapshot: OSS CAD Suite 2026-12-23 (Yosys / SBY v0.72 / Z3 4.15.5).

## Results

| Protocol | Killed / eligible | Rate |
| --- | ---: | ---: |
| Simulation fast representative suite | 9 / 10 | 90.0% |
| Targeted formal proof/BMC | 10 / 10 | 100.0% |
| Combined union | 10 / 10 | 100.0% |

`eligible` mutants alone form every kill-rate denominator. E01 is an explicitly equivalent commutative-adder control: it compiles, passes all simulation scenarios, and passes the targeted proof, and is excluded from all numerators and denominators. M10 has a raw simulation FAIL with `testbench_infrastructure_error` and receives no simulation kill credit; formal supplies a `FAIL_WITH_CEX` at step 2. No timeout/error/unknown is counted as killed.

## Per-mutant evidence

| ID | Class | Compile d1/d3/d4 | Sim | First failing scenario | Formal | Failed assertion(s) / step | Wall sim / formal (s) | VCD |
| --- | --- | --- | --- | --- | --- | --- | ---: | --- |
| M01 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T03_lane_product2_matches_ref; C_T04_lane_product3_matches_ref; C_T08_reference_dot_matches_lane_sum / 0 | 0.615 / 0.712 | witnesses/M01.vcd |
| M02 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | C_T01_lane_product0_matches_ref; C_T02_lane_product1_matches_ref; C_T08_reference_dot_matches_lane_sum / 0 | 0.622 / 0.740 | witnesses/M02.vcd |
| M03 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | C_T05_sum_comb_matches_reference_sum / 0 | 0.656 / 0.719 | witnesses/M03.vcd |
| M04 | eligible | PASS | FAIL (kill credit) | directed-streaming | FAIL_WITH_CEX | S_T07_tracked_stage1_recorded_lane1 / 9 | 1.067 / 6.740 | witnesses/M04.vcd |
| M05 | eligible | PASS | FAIL (kill credit) | directed-streaming | FAIL_WITH_CEX | S_T04_ghost_next_in_range / 8 | 0.867 / 3.977 | witnesses/M05.vcd |
| M06 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | L01_tracked_head_data / 3 | 0.588 / 0.665 | witnesses/M06.vcd |
| M07 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | S_F06_pointer_count_relation; S_F07_partial_pointers_differ; S_F21_read_ptr_advances / 5 | 0.559 / 0.688 | witnesses/M07.vcd |
| M08 | eligible | PASS | FAIL (kill credit) | directed-streaming | FAIL_WITH_CEX | S02_ready_equation / 6 | 0.920 / 0.707 | witnesses/M08.vcd |
| M09 | eligible | PASS | FAIL (kill credit) | directed-arithmetic | FAIL_WITH_CEX | T01_reset_masks_interface / 1 | 0.540 / 0.661 | witnesses/M09.vcd |
| M10 | eligible | PASS | FAIL | directed-arithmetic | FAIL_WITH_CEX | T01_post_reset_clears_pipeline_valids; T06_ghost_conservation / 2 | 0.576 / 0.655 | witnesses/M10.vcd |
| E01 | equivalent | PASS | PASS | all PASS | PASS | — / — | 2.092 / 0.855 | — |

`results.json` records compile logs, first simulation mismatch messages, formal CEX steps, exact raw/curated VCD hashes and sizes, tool versions, aggregate numerators/denominators, and before/after frozen-RTL checks for every mutant. `SHA256SUMS.txt` covers every curated file except itself.

The full engineering report and limitations are in `docs/PHASE3B_MUTATION_REPORT.md` at the repository root.
