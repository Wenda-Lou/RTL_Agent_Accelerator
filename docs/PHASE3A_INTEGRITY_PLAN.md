# SiliconPilot-V — Phase 3A.3 integrity plan (approved design)

**Status:** Stage A approved on all four review questions (Strategy C,
separate depth-sharded CI, Z3 with proposed caps, blocking BMC32). This
design record is retained; implementation results are in
[PHASE3A_INTEGRITY_REPORT.md](PHASE3A_INTEGRITY_REPORT.md). Stage B is
implemented locally and uncommitted, pending independent review and hosted
CI. The runtime table and reached-step samples in §§5–6 below are Stage A
probe observations; the Stage B curated `results.json` and report are the
authoritative final local run.

**Baseline:** `6a83821bb287429dec7d2eae924eebcbc4abefb1`, local branch
`phase3a3-formal-integrity`, created without a commit from that baseline.

**Goal.** Prove that every accepted output is the exact signed 18-bit dot
product of the oldest still-outstanding input accepted in the current reset
epoch, where an independent reference model computes that value. This is a
safety property. With no fairness assumption it does not assert that every
accepted input is eventually emitted.

The actual frozen `rtl/sync_fifo.sv`, `rtl/int8_multiply_lanes.sv`,
`rtl/dot_product_add_tree.sv`, and `rtl/dot_product_top.sv` are the only DUT
sources. No prior proof file, RTL file, report, tag, or Phase 3A.1/3A.2 gate
was modified.

## 1. Proof architecture

### 1.1 Independent reference model

The reference functions in `top_integrity_formal.sv` and the standalone
combinational harness decode the pin-level vector directly:

```
x_i = in_data[8*i +: 8]
w_i = in_data[32 + 8*i +: 8]
```

Each byte is explicitly sign-extended to a **34-bit signed** value before a
wide multiply. The four wide products are summed in a 34-bit signed
accumulator. The functions do not instantiate or call either RTL datapath
module and are not copies of the RTL's 16-bit multiply/17-bit balanced-tree
expressions. The mathematical bounds are:

```
-128 * 127 * 4 = -65024  <= ref_dot(data) <= 65536 = (-128)*(-128)*4
```

`C_T06_reference_range` asserts those bounds for every 64-bit input, including
when no transaction is tracked. `C_T07_reference_extreme_constants` pins the
two constants used by the extreme-value covers:

```
ref_dot(64'h8080808080808080) =  65536
ref_dot(64'h7f7f7f7f80808080) = -65024
```

### 1.2 Environment assumptions

Both general-mode prototypes contain exactly the Phase 3A.2 general set and
nothing else:

| Assumption | Behaviour |
| --- | --- |
| `A_initial_reset` | At the first sampled edge, `rst_n=0`. |
| `A_source_holds_valid` | If the previous sampled cycle was an active stalled offered input, `in_valid` stays high until accepted or cancelled by current reset. |
| `A_source_holds_data` | Under the same antecedent, `in_data` is held. |

The antecedent is the same as Phase 3A.2:
`$past(rst_n) && $past(in_valid) && !$past(in_ready) && rst_n`.
**Assumption diff from the Phase 3A.2 general set: empty.** There is no timing
mode and no fairness/liveness assumption. `f_track_sel` is unconstrained;
there is no assumption on it. After the initial reset, resets remain
arbitrary. Every strengthening invariant in this plan is an `assert`, never an
`assume`.

### 1.3 State initialization and reset

All formal-only state is initialized to zero: tracking, recorded payload/wide
cut lanes, counters, and cover witnesses. Reset clears tracking and the ghost
count. A reset sampled low while a tracker is live cancels that tracker. The
location assertions that relate a live tracker to storage are guarded by
`rst_n` so that the synchronous-reset cycle itself is not treated as an
active payload observation; the next sampled state is covered by the reset
ending assertions.

## 2. FIFO ordering lemma (standalone real `sync_fifo`)

`formal/integrity/fifo_ordering.sby` elaborates `fifo_ordering_formal.sv`
with `DATA_WIDTH=18` and `DEPTH=1/3/4`, with the actual `rtl/sync_fifo.sv`.

### 2.1 Symbolic single-transaction tracking

`f_track_sel` is an arbitrary formal input. On an active edge where
`ext_push && f_track_sel && !f_tracking`, the tracker records the pushed
18-bit data and:

```
f_trk_ahead <= fifo_count - ext_pop
```

That is the number of older transactions still ahead immediately after the
same edge. On each later active pop, `ahead==0` ends tracking (the tracked
item leaves); otherwise `ahead` decrements. Pushes of younger transactions
after starting do not alter `ahead`. Reset clears all tracker state. A new
tracker can be selected only after the previous tracker ends.

### 2.2 Main assertions (L)

| ID | Assertion |
| --- | --- |
| `L01_tracked_head_valid` | While active, tracking, and `ahead==0`, `out_valid` is high. |
| `L01_tracked_head_data` | In that state, `out_data == f_trk_data`. |
| `L02_tracked_ahead_lt_count` | While tracking, `ahead < fifo_count`. |
| `L03_reset_ends_tracking` | After a sampled reset, tracking is cleared. |

### 2.3 Strengthening invariants (S_F, all asserted)

The control invariants below are re-proved inside this harness rather than
borrowed as assumptions: `S_F01_count_bound`, `S_F02_no_underflow`,
`S_F03_no_overflow`, `S_F04_read_pointer_bound`,
`S_F05_write_pointer_bound`, `S_F06_pointer_count_relation`,
`S_F07_partial_pointers_differ`, `S_F08_empty_full_pointers_equal`,
`S_F11_push_matches_external`, `S_F12_pop_matches_external`,
`S_F13_ready_equation`, `S_F14_valid_equation`,
`S_F15_push_only_increments`, `S_F16_pop_only_decrements`,
`S_F17_simultaneous_holds`, `S_F18_idle_holds`,
`S_F19_write_ptr_advances`, `S_F20_write_ptr_holds`,
`S_F21_read_ptr_advances`, `S_F22_read_ptr_holds`, and
`S_F23_reset_clears_control`.

The new payload-location invariant is:

```
S_F10_tracked_memory_location:
    tracking && rst_n
      -> dut.memory[(read_ptr + f_trk_ahead) mod DEPTH] == f_trk_data
```

The modulo is explicit and works for the non-power-of-two depth 3:
`(read_ptr + ahead) >= DEPTH ? sum - DEPTH : sum`. The address is not inferred
from a power-of-two pointer truncation.

### 2.4 Why arbitrary selection is universal

The proof quantifies over every value of the unconstrained `f_track_sel`, so
it holds whichever accepted transaction is selected to be tracked. For that
arbitrary transaction, `ahead` is exactly the number of older outstanding
entries; younger entries do not affect it. The memory-location invariant
places the recorded value in the slot at `read_ptr+ahead`, and `L02` keeps
that position inside occupied storage. When `ahead==0`, the tracked entry is
at the FIFO head and `L01` fixes both its validity and data. A pop when
`ahead==0` removes it and ends tracking; it cannot be emitted again from this
tracking epoch. Pops before that remove older entries and reduce `ahead` by
one. Therefore each delivered FIFO output is the exact payload of the head
transaction and outputs follow push order.

Combined with the proved occupancy conservation/count invariants, an entry is
outstanding from acceptance until its single pop: delivery is in order and
exactly once for every handshake that is actually delivered. Eventual
delivery is not claimed because the environment may apply backpressure, or
stop presenting/consuming transactions, indefinitely. The same argument
applies to the top-level tracker below.

## 3. End-to-end top-level integrity

`top_integrity_formal.sv` instantiates the actual `dot_product_top` and all
three frozen datapath children. A new independent ghost counter is declared
in this harness:

```
ghost_next = ghost_count + top_in_fire - top_out_fire
```

with reset to zero and width enough for `capacity = FIFO_DEPTH + 2`.
It uses only external `in_valid/in_ready` and `out_valid/out_ready`.

The top tracker starts on `rst_n && top_in_fire && f_track_sel && !f_tracking`,
records the 64-bit input and:

```
g_trk_ahead <= ghost_count - top_out_fire
```

Later active `top_out_fire` decrements it (or ends tracking when zero);
pushes of younger inputs do not change it; reset clears it.

### 3.1 Main end-to-end assertions

| ID | Assertion |
| --- | --- |
| `E01_tracked_output_payload` (Strategy M) | While tracking and `ahead==0`, `out_valid -> out_data == ref_dot(f_trk_data)`. |
| `E01_reference_in_range` (Strategy M) | The tracked reference value is in `[-65024, 65536]`. |
| `E01_transport_output_payload` (Strategy C) | While tracking and `ahead==0`, `out_valid -> out_data == ref_sum4(f_trk_lane0,..,f_trk_lane3)` where the four recorded values are the cut lane nets captured at acceptance. |
| `E02_tracked_ahead_lt_ghost` | While tracking, `ahead < ghost_count`. |
| `E03_reset_ends_tracking` | After a sampled reset, `!f_tracking && ghost_count==0`. |

`E03` states the reset-epoch argument: reset clears both the tracker and the
independent outstanding counter. A new tracked acceptance after reset sets
`ahead` from the then-current cleared-epoch ghost count, so its position is
measured only against post-reset acceptances. Older pre-reset data cannot be
at `ahead==0` for this new tracker. Because each post-reset accepted item can
be selected by the arbitrary `f_track_sel`, the first/oldest outstanding item
is always covered; `E01/E02` plus the FIFO and stage location invariants rule
out a pre-reset output being attributed to a post-reset tracker. The same
position-counting argument proves that a reset boundary cannot mix epochs in
the payload comparison. The proof is still safety-only; no delivery is
assumed within a finite time.

### 3.2 Location-mapping strengthening (S_T)

Let `n_f = obs_fifo_count`, `s2 = obs_stage2_valid`,
`s1 = obs_stage1_valid`. These are asserted on active cycles while tracking:

| ID | Consequent |
| --- | --- |
| `S_T05` | if `ahead < n_f`: `signed(dut.u_output_fifo.memory[(read_ptr+ahead) mod D]) == ref_dot(trk)` in M, or `== ref_sum4(recorded lanes)` in C |
| `S_T06` | if `ahead == n_f && s2`: `signed(sum_q) == ref_dot(trk)` in M, or equals the wide recorded-lane sum in C |
| `S_T07` | if `ahead == n_f+s2`: `s1` and each `product_i_q` equals `ref_lane_i(trk)` in M, or the corresponding recorded cut lane in C |
| `S_T08` | `ahead < n_f + s2 + s1` while tracking |

`S_T01_ghost_conservation` re-establishes
`ghost_count == n_f + s1 + s2`; `S_T02_ghost_capacity_bound`,
`S_T03_no_output_without_outstanding`, and `S_T04_ghost_next_in_range`
complete the ghost invariants. `S_TF01`..`S_TF07` re-prove the FIFO count
bound, pointer/count relation, pointer bounds, partial/full pointer
characterization, and head data equation inside this harness.
`S_T09_recorded_lane*_matches_ref` is M-only and links the recorded lane
registers to the reference; it is replaced by the Strategy C composition
obligation below.

### 3.3 Combinational datapath lemmas (C)

Asserted every active cycle in the top harness, and again in the standalone
combinational harness over **all unconstrained inputs**:

| ID | Assertion |
| --- | --- |
| `C_T01`..`C_T04` | `lane_product_i == ref_lane_i(in_data)` |
| `C_T05_sum_comb_matches_reference_sum` | `signed(sum_comb) == wide signed sum of product0_q..product3_q`, written as four explicit 34-bit sign extensions |
| `C_T06_reference_range` | `ref_dot(in_data)` in `[-65024,65536]` |
| `C_T07_reference_extreme_constants` | the two extrema evaluate to `65536` and `-65024` |
| `C_T08_reference_dot_matches_lane_sum` (comb harness) | `ref_dot(in_data) == ref_sum4(lane0,lane1,lane2,lane3)` |

`C_T05` in the standalone proof deliberately takes four **unconstrained**
signed-16 inputs (`add_product0..3`) and checks the actual add tree against
their wide signed sum. Four arbitrary signed-16 values always sum in
`[-131072, 131068]`, inside the signed-18 result range. This makes the proof a
real add-tree equivalence obligation rather than a check limited to products
the lane module happens to produce.

The add-tree reference is a flat wide-sign-extended sum, not the RTL's
16/17-bit balanced tree expressions. In Strategy C, the standalone
`comb_integrity_formal` harness instantiates the real
`int8_multiply_lanes` and `dot_product_add_tree`; its adder-tree input
products are unconstrained top-level formals, so it covers every product
vector, not only vectors produced by the lane module.

## 4. Strategy C soundness and composition

Strategy M (monolithic) was attempted first. It was over the Stage A probe
budget: see §5. Strategy C therefore consists of two separately checked
obligations; neither is allowed to borrow the other as an assumption.

1. **Lane/reference lemma (standalone `comb_integrity_formal`).** For every
   64-bit input, each actual signed lane product equals its independent
   wide reference lane product, and the actual add tree equals the
   independent wide signed sum of arbitrary signed-16 products. The
   reference range and reference-dot decomposition are also checked here.
2. **Transport proof (`top_transport.sby`).** After `prep -flatten`, Yosys
   `cutpoint` frees exactly four nets:
   `dut.lane_product0..3`. The cut values are non-deterministic
   (`$anyseq`). The harness records those four free cut values at the tracked
   input acceptance edge and proves that the downstream valid bits, product
   registers, stage-2 sum, FIFO memory, and final output carry the signed
   wide sum of those recorded values. `S_T05..S_T07` and
   `E01_transport_output_payload` are all over the free cut values.

A cutpoint is an over-approximation for safety: replacing a net by an
arbitrary input adds behaviours and removes none. Every actual behaviour of
the real multipliers is therefore included in the transport proof's set of
behaviours. Applying the standalone lemma to the accepted input fixes the
four free values to `ref_lane_i(in_data)`. Chaining:

```
out_data
 = ref_sum4(cut_lane0, cut_lane1, cut_lane2, cut_lane3)  (transport, every cut assignment)
 = ref_sum4(ref_lane_0(in_data), ..., ref_lane_3(in_data)) (comb proof at the same acceptance)
 = ref_dot(in_data)                                       (definition/C_T08)
```

gives the required direct end-to-end payload statement. Reset clearing and
order are established inside the transport proof against the actual FIFO and
stage registers; the cutpoint applies only to lane arithmetic.

Structural evidence from the generated Stage A model: the cutpoint listing
contains exactly the four `dut.lane_product*` nets, and the generated
transport SMT2 contains **zero `bvmul` occurrences**. Thus the transport
proof cannot be silently assuming the original multiplier logic. It is
deliberately conditional: a lane fault will pass transport alone and fail the
standalone combinational proof. Both obligations and the cutpoint check must
be mandatory in Stage B's fail-closed gate.

## 5. Strategy M probe and measured solver costs

### 5.1 Environment

Local Windows host, pinned OSS CAD Suite snapshot 2026-12-23:
Yosys `0.72+113` GNU build, SBY `v0.72`, Z3 `4.15.5`. Also present and
version-checked: Bitwuzla `0.9.1`, Boolector `3.2.4`, Yices `2.8.0` (the
last two were not selected). All reported rows below use `smtbmc z3` unless
explicitly named otherwise. Times are measured local wall seconds for the
complete `sby` invocation, including elaboration/prep; they are not hosted
CI results. Runtime sum includes SBY/solver overhead but excludes analysis
and report generation.

### 5.2 Strategy M (monolithic, real multipliers, no cutpoint)

Initial probe: depth-1 BMC bound 8 with Z3 did not finish within an
exploratory ~100 s (it had only reached assertion step 4); the same bound
with Bitwuzla did not finish within 150.18 s (last visible assertion step
4). A controlled sweep then ran all nine nominal Strategy M tasks (BMC depth
32, prove depth 20, cover depth 50) with a **60 s per-task cutoff**:

| Depth | M BMC Z3 | M prove Z3 | M cover Z3 |
| ---: | --- | --- | --- |
| 1 | TIMEOUT 60.15 s; last assertion-check step 4 | TIMEOUT 60.12 s; no basecase completion | PASS 1.04 s, 11/11 goals |
| 3 | TIMEOUT 60.11 s; last step 3 | TIMEOUT 60.13 s; last induction candidate 18 | PASS 1.32 s, 11/11 goals |
| 4 | TIMEOUT 60.17 s; last step 3 | TIMEOUT 60.15 s; last induction candidate 18 | PASS 1.42 s, 11/11 goals |

These timeouts are **not PASS** and no safety claim rests on the cover-mode
passes. The results show monolithic proof is not competitive for the target
CI budget; M cover is cheap only because cover mode searches for witnesses
rather than proving assertions. Bitwuzla did not improve the small
monolithic probe. Strategy C with Z3 was therefore selected.

### 5.3 Recommended Strategy C task matrix

`P` = PASS. The 19 passing rows are one standalone combinational proof, plus
the FIFO ordering lemma and the frozen-RTL transport proof at each depth.
BMC rows are bound 32 (steps 0..31); prove rows use a 20-step basecase and
try induction from step 20 down. All proof rows report temporal induction
successful at **step 18**.

| Target | Mode | Depth 1 | Depth 3 | Depth 4 |
| --- | --- | ---: | ---: | ---: |
| Comb lane/add-tree (once) | prove, depth 1 | P 0.97 s | — | — |
| FIFO ordering lemma | BMC bound 32 | P 5.28 s | P 23.38 s | P 23.05 s |
| FIFO ordering lemma | unbounded prove | P 1.37 s, induction 18 | P 3.75 s, induction 18 | P 4.19 s, induction 18 |
| FIFO ordering lemma | cover | P 0.56 s, 3/3 | P 0.65 s, 3/3 | P 0.66 s, 3/3 |
| Top transport (Strategy C) | BMC bound 32 | P 99.64 s | P 304.34 s | P 290.33 s |
| Top transport (Strategy C) | unbounded prove | P 18.29 s, induction 18 | P 44.97 s, induction 18 | P 43.48 s, induction 18 |
| Top transport (Strategy C) | cover | P 0.83 s, 11/11 | P 1.02 s, 11/11 | P 1.24 s, 11/11 |

Local totals (not including a future runner's validation/report overhead):

- depth 1: FIFO 7.21 s + transport 118.76 s = **125.97 s**;
- depth 3: FIFO 27.78 s + transport 350.33 s = **378.11 s**;
- depth 4: FIFO 27.90 s + transport 335.05 s = **362.95 s**;
- standalone combinational proof: **0.97 s**. All 19 checked SBY tasks report
  `PASS`, status 0 errors. The harnesses are prototypes, not yet the
  Stage B fail-closed runner.

BMC progress measured from each successful engine log (cumulative solver
clock when starting assertion checking for the shown step):

| Target / depth | step 8 | step 16 | step 24 | step 31 | final wall |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIFO d1 | 0 s | 0 s | 2 s | 4 s | 5.28 s |
| FIFO d3 | 0 s | 1 s | 6 s | 21 s | 23.38 s |
| FIFO d4 | 0 s | 1 s | 7 s | 21 s | 23.05 s |
| Transport d1 | 2 s | 10 s | 40 s | 96 s | 99.64 s |
| Transport d3 | 3 s | 23 s | 101 s | 300 s | 304.34 s |
| Transport d4 | 3 s | 22 s | 96 s | 281 s | 290.33 s |

BMC is not needed to extend the unbounded safety conclusion: the k-induction
rows prove the assertions for all reachable states from reset under the
stated assumptions. Bound 32 remains useful as an independent solver path
that does not rely on induction, localizes shallow failures, and guards
against invariant mistakes or configuration regression. Keep it as a
blocking bounded check in the proposed matrix; it adds bounded evidence, not
more unbounded coverage.

### 5.4 Recommended engine and CI layout

Use **Z3** only for the Stage B integrity gate. It completed every Strategy C
task; Bitwuzla was slower on the one monolithic comparison. No new non-Z3
engine log dialect is proposed. If another engine is introduced later it
must have its own fail-closed log/status validation.

Do not add these tasks to the existing 28m25s hosted Phase 3A.2 job and do
not change that gate. Propose separate jobs (or a depth-sharded matrix):

1. `integrity-comb` — standalone combinational proof, timeout 300 s.
2. `integrity-d1`, `integrity-d3`, `integrity-d4` — each runs the FIFO lemma
   and Strategy C transport matrix for that depth (BMC, proof, cover), with
   the same three general-mode assumptions.

Depth-sharding is intentional. Using the observed main-run scale of roughly
1.8x local→hosted and a conservative 2x estimate, plus about one minute of
checkout/setup per hosted job:

| Proposed job | Local task sum | Projected hosted wall, 2x + setup |
| --- | ---: | ---: |
| integrity-d1 | 125.97 s | ~5.2 min |
| integrity-d3 | 378.11 s | ~13.6 min |
| integrity-d4 | 362.95 s | ~13.1 min |
| integrity-comb | 0.97 s | <1 min + setup |

Every projected job is far below 30 min. Suggested per-task timeout caps:

- FIFO ordering at every depth: BMC 120 s, prove 120 s, cover 60 s.
- Transport: BMC d1 360 s, d3 840 s, d4 840 s; prove d1 180 s, d3/d4 240 s;
  cover 90 s.
- Standalone comb proof: 300 s. Set a 30-min job timeout as a backstop and
  require every solver task, cutpoint check, and cover inventory check to
  pass; timeout/unknown/error is never PASS. The proposed caps sum to well
  under 30 min for each depth's serial task list, leaving room for setup.

## 6. Non-vacuity cover inventory

All covers run with no timing assumptions; they are in the transport-only
top harness, which still uses the actual frozen RTL with only the four lane
nets cut free for proof. They are not safety assumptions. The 11 transport
goals and their reached sample steps (depth 1 / 3 / 4) are:

| ID | Witness goal | d1 | d3 | d4 |
| --- | --- | ---: | ---: | ---: |
| `CV_T01_tracked_delivery_zero_ahead` | tracked delivery with 0 ahead | 5 | 5 | 5 |
| `CV_T02_tracked_at_max_ahead` | tracked while ahead is `capacity-1` | 5 | 7 | 8 |
| `CV_T03_tracked_delivery_after_max_ahead` | eventually delivered after having been at max ahead | 7 | 11 | 13 |
| `CV_T04_tracked_accept_full_fifo_simultaneous_pop` | tracked accepted while FIFO full with simultaneous pop/fire | 5 | 7 | 8 |
| `CV_T05_tracked_pushed_at_last_addr` | tracked pushed when write pointer was LAST_ADDR (wrap) | 5 | 7 | 8 |
| `CV_T06_tracked_popped_after_wrap` | tracked item delivered after that wrap | 5 | 7 | 8 |
| `CV_T07_tracked_two_consecutive_global_stalls` | tracked state survives at least two consecutive global stalls | 6 | 8 | 9 |
| `CV_T08_tracked_delivered_after_two_output_stalls` | tracked head delivered after at least two output-stall cycles | 7 | 7 | 7 |
| `CV_T09_tracked_delivery_65536` | extreme input vector `0x8080808080808080` tracked and delivered | 5 | 5 | 5 |
| `CV_T10_tracked_delivery_minus65024` | extreme input vector `0x7f7f7f7f80808080` tracked and delivered | 5 | 5 | 5 |
| `CV_T11_tracking_cancelled_occupied_reset_then_delivery` | live tracked epoch cancelled by reset, then a new post-reset tracked item delivered | 8 | 8 | 8 |

`CV_T07` uses the registered count of prior consecutive global-stall cycles
and the current `!advance`; reaching it therefore witnesses at least two
consecutive stalled samples while the same tracker is held. `CV_T03` uses a
sticky witness flag set when `ahead==capacity-1`, so it is not merely the
same cycle as the max-ahead cover. `CV_T05/T06` together record both the
write-pointer wrap event and later delivery after it. `CV_T11` uses a
two-bit formal-only recovery FSM; it only detects a reset sampled while
tracking is live, then requires a new acceptance and its delivery.

In `TRANSPORT_ONLY` mode the lane values are free cutpoints, so these two
covers establish only that the extreme input vectors can be tracked and
delivered. The arithmetic values `65536` and `-65024` are tied to those
vectors by `C_T07_reference_extreme_constants` in
`comb_integrity_formal.sv`, together with `C_T01..C_T05` and `C_T08`; no
transport cover is used as an arithmetic value proof.

The FIFO-only harness also has three non-vacuity goals per depth:
`CV_F01_tracking_started`, `CV_F02_tracked_delivery_at_head`, and
`CV_F03_tracked_ahead_max`. They reach at steps:

- d1: 3 / 3 / 3; d3: 3 / 3 / 5; d4: 3 / 3 / 6.

All 11 top covers were reached at every depth in both the transport and
standalone Strategy M cover-mode probes (M's independent quick cover-mode
result does not replace a proof).

## 7. Sensitivity checks (prototype only)

Temporary copies of the frozen RTL were made only under the ignored
`reports/generated/phase3a3_sensitivity/` tree; `rtl/` was never written.
The original four SHA-256 hashes were rechecked after the probes and were
unchanged. These are targeted sanity checks, not a mutation score.

| Fault injected in scratch copy | Harness / task | Result and failed new assertion | CEX step | VCD |
| --- | --- | --- | ---: | --- |
| FIFO head read from `read_ptr+1` (wrapped) | FIFO ordering, BMC d4 bound 32 | **FAIL** — `L01_tracked_head_data` | 3 | `sensitivity/fifo_head_read_next.vcd` in the review ZIP |
| `w` operands zero-extended instead of sign-extended | comb proof | **FAIL** — `C_T01`..`C_T04` and `C_T08` | combinational (step 0) | `sensitivity/w_zero_extend.vcd` in the review ZIP |
| `w3` bytes of lanes 0 and 1 swapped in the copied wiring | comb proof | **FAIL** — `C_T01`, `C_T02`, `C_T08` | combinational (step 0) | `sensitivity/swap_w_lane_0_1.vcd` in the review ZIP |
| Stage-1 product registers update on every active edge including global stall | transport, BMC d4 bound 32 | **FAIL** — `S_T07_tracked_stage1_recorded_lane1` | 9 | `sensitivity/stage1_product_stall_update.vcd` in the review ZIP |

The two lane faults are deliberately expected to pass the cutpoint transport
check in isolation and fail the independent comb proof; this is the central
compositional dependency and a reason Stage B must require both. The FIFO
head fault and stall-register fault are caught by new ordering/location
assertions without needing the lane proof. Earlier preliminary runs that
tripped reset-cycle/empty-output observations after fault injection were
discarded; the assertions were scoped to active reset/valid semantics before
recording the table above. No real-RTL counterexample was found.

## 8. Instrumentation and RTLIL audit

`formal/integrity/integrity_instrumentation.py` imports the reviewed
`formal.top.top_instrumentation.parse_instrumentation_rtlil` checker and
injects the new alias/state catalogs without editing the old module. It
elaborates each harness at each depth and checks:

- every expected observation alias exists exactly once, with matching width,
  source driver, and a single alias buffer driver;
- all 4 FIFO formal-only state signals and all 14 top formal-only state
  signals are zero-initialized;
- no formal-only state reaches a DUT-owned DFF input or named DUT wire;
- the direct FIFO memory reference has width 18 and size 1/3/4 respectively.

The final audit is **PASS** for all six elaborations
(`fifo_d{1,3,4}` and `top_transport_d{1,3,4}`): 5/5 FIFO aliases, 17/17 top
aliases, zero DUT hits, and correct memory geometry. The audit artifact is
`reports/generated/phase3a3_stagea/instrumentation_audit.json`. The new
memory references are the only hierarchical accesses not represented as
scalar aliases: `dut.memory` in the FIFO harness and
`dut.u_output_fifo.memory` in the top harness; their RTLIL `memory width 18
size D` declarations and memory-read cells are checked. In the transport
proof, `src/cutpoints.txt` records exactly the four intended lane nets.

## 9. Risks and open questions for review

1. **Approve Strategy C as the Stage B proof route.** No single-seed M proof
   completed; the end-to-end claim is a composition of two separately checked
   mechanized obligations, not a direct one-task proof. Both must be
   mandatory and their names/results must be distinct in the report.
2. **Approve separate CI layout.** A new standalone comb job plus three
   depth-sharded integrity jobs is proposed rather than touching the existing
   Phase 3A.2 job. Hosted timings are projections from local data until
   Stage B measures them; no new CI job is claimed here.
3. **Approve Z3-only for this gate and the timeout caps.** Bitwuzla did not
   improve the small monolithic probe; Boolector/Yices were not benchmarked.
   Any future non-Z3 engine needs equally strict log validation.
4. **Confirm BMC is required in each depth job.** Induction is already
   unbounded; BMC is an independent bounded cross-check and costs most of
   d3/d4 wall time. If the budget is tightened later it could be a separate
   scheduled job, but it should not be removed silently from the retest
   matrix.
5. **Fail-closed runner is Stage B.** These are prototype SBY statuses and
   logs only. Stage B still needs XML/log parsers that enumerate every
   assertion and cover, reject timeout/unknown/skipped/error, cross-check
   cutpoints and memory geometry, validate the two-part Strategy C result,
   and include negative parser tests. No mutation score is claimed.
6. **Scope limits.** Only FIFO_DEPTH 1/3/4 and DATA_WIDTH 18 are proved.
   Async reset, multi-clock, liveness/fairness, arbitrary parameter values,
   payload-identity mutation benchmarking, repair, synthesis/STA/PPA, and
   Phase 3B are out of scope. The tracker is an observation model only; the
   audit proves it cannot feed the DUT.

## 10. Stage A files and Stage B follow-on

The Stage A prototypes remain new and uncommitted. Stage B adds the
fail-closed `integrity_results.py`, `scripts/run_phase3a_integrity_formal.py`,
negative tests, curated `reports/phase3a/integrity/`, the four CI jobs and the
Stage B report; it changes no frozen RTL or Phase 3A.1/3A.2 gate.

The Stage A files were:

- `formal/integrity/fifo_ordering_formal.sv`, `fifo_ordering.sby`
- `formal/integrity/top_integrity_formal.sv`, `top_integrity.sby` (Strategy M)
- `formal/integrity/top_transport.sby` (Strategy C cutpoint build of the same
  transport harness using `-DTRANSPORT_ONLY`)
- `formal/integrity/comb_integrity_formal.sv`, `comb_integrity.sby`
- `formal/integrity/integrity_instrumentation.py`
- this plan, and `formal/integrity/README.md`

Historical Stage A generated probe evidence remains under
`reports/generated/phase3a3_stagea/` (individual `status`, XML, engine logs,
SMT2/model artifacts, `stage_a_results.json`, instrumentation audit) and
`reports/generated/phase3a3_sensitivity/` (fault copies and counterexample
VCDs). The Stage B official runner writes raw work under
`reports/generated/phase3a/integrity/` and curated evidence under
`reports/phase3a/integrity/`. No commit, push, or tag has been produced.
