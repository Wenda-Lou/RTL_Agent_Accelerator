# Phase 3A.2 property and assumption inventory

Derived from `formal/top/top_results.py`; corrected v2 catalogue for the validated run record in `reports/phase3a/top/results.json`. Each listed assertion is present in the elaborated Sby XML inventory of the applicable tasks and was proved by every applicable `bmc`/`prove` task. Strengthening entries are proved assertions, not assumptions.

## Required properties T01–T10

| ID | Property scope | Assertions | Exact assertion labels |
| --- | --- | ---: | --- |
| **T01** | Current-cycle reset masking and state clearing after a sampled reset edge | 3 | `T01_reset_masks_interface`, `T01_post_reset_clears_pipeline_valids`, `T01_post_reset_clears_fifo_occupancy` |
| **T02** | Output valid/data stability under downstream backpressure, with reset exception | 2 | `T02_out_valid_stable_under_stall`, `T02_out_data_stable_under_stall` |
| **T03** | Global pipeline stall holds both valid bits and all registered datapath state | 7 | `T03_stage1_valid_holds`, `T03_stage2_valid_holds`, `T03_product0_q_holds`, `T03_product1_q_holds`, `T03_product2_q_holds`, `T03_product3_q_holds`, `T03_sum_q_holds` |
| **T04** | Advancing pipeline state matches accepted inputs, bubbles and combinational source registers | 6 | `T04_stage1_valid_captures_input_handshake`, `T04_stage2_valid_follows_stage1`, `T04_stage1_bubble_from_no_input_fire`, `T04_stage2_bubble_from_empty_stage1`, `T04_product_registers_capture_lane_products`, `T04_sum_q_captures_sum_comb` |
| **T05** | Backpressure/global-advance behavior against independent protocol conditions | 7 | `T05_fifo_in_ready_reference`, `T05_advance_reference`, `T05_in_ready_reference`, `T05_full_stage2_no_pop_blocks`, `T05_full_simultaneous_pop_allows_replacement`, `T05_full_empty_stage2_advances`, `T05_immediate_recovery_after_block` |
| **T06** | Ghost outstanding counter uses only external handshakes and equals occupancy plus valid bits | 6 | `T06_ghost_clears_on_reset`, `T06_ghost_update_matches_external_handshakes`, `T06_ghost_conservation`, `T06_ghost_no_underflow`, `T06_ghost_no_overflow`, `T06_ghost_next_in_range` |
| **T07** | Capacity bound 0..FIFO_DEPTH+2 and no output acceptance without outstanding work | 2 | `T07_capacity_bound`, `T07_no_output_fire_without_outstanding` |
| **T08** | Stage-2/FIFO integration, push/pop eligibility, replacement, blocking retention and occupancy transitions | 11 | `T08_fifo_input_valid_wired`, `T08_fifo_input_data_wired`, `T08_fifo_output_ports_wired`, `T08_fifo_push_equals_stage2_transfer`, `T08_fifo_pop_equals_output_fire`, `T08_occupancy_push_only_increments`, `T08_occupancy_pop_only_decrements`, `T08_occupancy_simultaneous_holds`, `T08_occupancy_idle_holds`, `T08_full_fifo_replacement_accepts_stage2`, `T08_stage2_retained_when_fifo_blocked` |
| **T09** | Reset cancels outstanding work; no stale post-reset output before three active edges | 3 | `T09_reset_cancels_outstanding`, `T09_no_output_before_three_active_edges`, `T09_output_valid_requires_outstanding` |
| **T10** | Conditional latency/throughput contract under reset-free continuous input and ready | 5 | `T10_first_input_acceptance_at_release`, `T10_no_out_valid_before_third_sampled_edge`, `T10_out_valid_presented_after_two_cycle_rise`, `T10_output_handshake_latency_three_cycles`, `T10_sustained_initiation_interval_one` |

## Strengthening invariants TS01–TS12

| ID | Meaning | Assertion label |
| --- | --- | --- |
| **TS01** | out_valid agrees with reset-masked nonempty occupancy | `TS01_fifo_out_valid_reference` |
| **TS02** | FIFO occupancy stays within 0..FIFO_DEPTH | `TS02_fifo_count_bound` |
| **TS03** | write_ptr equals (read_ptr + count) modulo DEPTH | `TS03_fifo_pointer_count_relation` |
| **TS04** | Partial occupancy implies distinct FIFO read/write pointers | `TS04_fifo_partial_pointers_differ` |
| **TS05** | Empty or full occupancy implies equal FIFO read/write pointers | `TS05_fifo_empty_or_full_pointers_equal` |
| **TS06** | FIFO out_data equals memory at the actual read pointer | `TS06_fifo_out_data_is_head` |
| **TS07** | FIFO write pointer advances after a reference push | `TS07_fifo_write_ptr_advances` |
| **TS08** | FIFO write pointer holds without a reference push | `TS08_fifo_write_ptr_holds` |
| **TS09** | FIFO read pointer advances after a reference pop | `TS09_fifo_read_ptr_advances` |
| **TS10** | FIFO read pointer holds without a reference pop | `TS10_fifo_read_ptr_holds` |
| **TS11** | FIFO read pointer stays within legal addresses (depth 1 is zero) | `TS11_fifo_read_pointer_bound` |
| **TS12** | FIFO write pointer stays within legal addresses (depth 1 is zero) | `TS12_fifo_write_pointer_bound` |

## General environment assumptions

- `A_initial_reset`
- `A_source_holds_valid`
- `A_source_holds_data`

General assumptions are permitted only as documented in `formal/top/README.md`: initial sampled reset and ready/valid source hold behavior. No fairness, readiness, occupancy or correctness assumption is made.

## Timing-only assumptions

- `A_timing_reset_free`
- `A_timing_continuous_input`
- `A_timing_continuous_output_ready`

These three assumptions occur only in the separately compiled `timing_prove_d*`/`timing_cover_d*` tasks (`TIMING_MODE=1`); they are absent from all general T01–T09 tasks.

## Required scenario covers (18 per general depth)

| Cover label | Meaning |
| --- | --- |
| `TC01_initial_reset_release` | Release from the initial synchronous reset after the first reset edge, with empty control state and no prior active cycle. |
| `TC02_single_transaction_complete` | Exactly one accepted input from an idle single-transaction tracker is followed by an output acceptance, with no second input acceptance in that interval. |
| `TC03_continuous_input_output` | At least three consecutive sampled edges with both input and output acceptance. |
| `TC04_bubble_propagates_to_stage2` | While current rst_n=1, after an advancing active edge with stage1_valid=0, stage2_valid=0 while a new valid is accepted into stage1. |
| `TC05_both_pipeline_stages_occupied` | Both stage1_valid and stage2_valid are high while active. |
| `TC06_fifo_full` | Output FIFO occupancy equals FIFO_DEPTH while active. |
| `TC07_max_total_outstanding` | Ghost outstanding count equals FIFO_DEPTH+2 while active. |
| `TC08_genuine_global_pipeline_stall` | Active full FIFO, valid stage2, no out_ready and global advance disabled. |
| `TC09_three_consecutive_global_stalls` | Global advance is disabled for at least three consecutive active sampled cycles. |
| `TC10_full_fifo_simultaneous_push_pop` | Full FIFO with actual push and pop asserted in the same cycle. |
| `TC11_full_fifo_empty_stage2_advance` | While active: full FIFO, stage2_valid=0, downstream out_ready=0, FIFO unable to accept, and global advance/in_ready asserted. |
| `TC12_immediate_recovery_after_stall` | After an active stalled sample, the next active sample has advance and in_ready high. |
| `TC13_drain_after_maximum_occupancy` | In one reset epoch, reach capacity then later reach ghost_count=0 while active. |
| `TC14_reset_during_active_computation` | Reset sampled with both pipeline valid bits still high. |
| `TC15_reset_during_full_occupancy` | Reset sampled while FIFO occupancy is FIFO_DEPTH. |
| `TC16_reset_while_output_stalled` | Previous sample had valid output and out_ready low; current sample is reset. |
| `TC17_post_reset_transaction_completion` | An output fires after at least one input was accepted since the last sampled reset. |
| `TC18_later_reset_outstanding_recovery_completion` | After a later sampled reset with outstanding transactions, accept a new post-reset transaction and reach a successful output completion without an intervening reset. |

FV-05 strengthened `TC04` to require current-cycle reset active; strengthened `TC11` to require a full FIFO, empty stage 2, downstream not ready, FIFO not ready to accept and global advance/input-ready high; retained `TC17`; and added separate `TC18` for a later reset with outstanding transactions followed by a new accepted post-reset transaction and successful output completion.

## General vacuity/assumption-audit covers (8 per general depth)

| Cover label | Meaning |
| --- | --- |
| `TV01_accepted_input` | The assumptions permit an accepted input handshake. |
| `TV02_accepted_output` | The assumptions permit an accepted output handshake. |
| `TV03_input_bubble_with_active_state` | Input bubbles are permitted while pipeline valid state is present. |
| `TV04_output_backpressure` | Downstream out_ready may be low while out_valid is high. |
| `TV05_active_input_backpressure` | Active-cycle input backpressure is reachable: in_valid and !in_ready with !advance. |
| `TV06_later_arbitrary_reset` | A later reset is reachable after at least one active cycle. |
| `TV07_simultaneous_input_output_fire` | Input and output acceptance can occur on the same edge. |
| `TV08_output_stall_threeplus` | out_valid with out_ready low for at least three consecutive active cycles is reachable. |

## Conditional timing covers (2 per depth)

| Cover label | Meaning |
| --- | --- |
| `TT01_first_valid_latency_witness` | The conditional timing scenario reaches the first sampled output-valid/handshake at post-reset age 3. |
| `TT02_sustained_throughput_witness` | The conditional timing scenario sustains input and output acceptance after the pipeline fills. |

## Task applicability

- General tasks: 59 assertion labels (T01–T09 plus TS01–TS12) and 26 cover labels (18 required + 8 audit).
- Timing tasks: 64 assertion labels (T01–T10 plus TS01–TS12) and 2 cover labels.
- All 15 task identities are required: general bmc/prove/cover at depths 1/3/4 plus timing prove/cover at depths 1/3/4.

Each cover goal maps to a copied VCD witness, `sby_trace` and SHA-256 in `reports/phase3a/top/results.json`; several goals may share one solver trace. Raw Sby XML per-testcase statuses, actual engine logs and raw elaboration RTLIL are in the generated evidence and review archive. The corrected v2 cover counts are 78 general goals plus 6 timing goals = 84 goals.
