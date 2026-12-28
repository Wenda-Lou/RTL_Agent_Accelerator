# Phase 3A.3 — payload integrity, ordering, and compositional formal proof

This note explains the ideas behind the Phase 3A.3 Stage B prototype. The
measured evidence is in
[PHASE3A_INTEGRITY_REPORT.md](../PHASE3A_INTEGRITY_REPORT.md); the approved
design and Stage A cost probes are in
[PHASE3A_INTEGRITY_PLAN.md](../PHASE3A_INTEGRITY_PLAN.md).

## 1. What was missing after Phase 3A.2?

Phase 3A.1 proved that the FIFO control signals preserve occupancy: for
example, a full FIFO is not overwritten and a pop occurs only when valid.
Phase 3A.2 proved top-level safety, accounting, and streaming protocol
properties. Neither answers this question:

> When `out_valid` is high, is `out_data` the exact signed dot product of
> the oldest accepted input that is still outstanding in this reset epoch?

Occupancy conservation does not distinguish correct A-then-B output order
from swapped B-then-A payload order. Phase 3A.3 adds the data identity and
ordering statement.

## 2. Track one arbitrary transaction — then quantify over the choice

`f_track_sel` is an unconstrained formal input. At an accepted push, the
FIFO tracker records the 18-bit payload and stores:

```
ahead = count - pop
```

This is the number of older transactions still ahead immediately after the
acceptance edge. Later pops decrement `ahead`; a pop with `ahead==0` means
the tracked item left. Younger pushes do not change `ahead`. Reset clears the
tracker because entries from a previous reset epoch must not mix with the new
epoch.

Why does one symbolic transaction prove something about every transaction?
The proof never assigns `f_track_sel` a particular value. Both values are
allowed at every acceptance, so the universal proof covers choosing any one
accepted transaction. Since the choice is arbitrary, all accepted
transactions have the ordering argument.

The FIFO lemma writes `S_F10_tracked_memory_location`:

```
tracking && rst_n
  -> memory[(read_ptr + ahead) mod DEPTH] == tracked_data
```

For depth 3 the address uses an explicit sum/subtract wrap, not a
power-of-two bit-mask. Together with `ahead < count`, this places the tracked
payload in its exact queue slot. At `ahead==0`, the tracker is at the FIFO
head, so `out_valid` and `out_data==tracked_data` follow. A pop at that point
ends tracking; the entry cannot be emitted twice. Older entries are popped
one at a time before it. Newer entries can never bypass it.

This is an in-order, exactly-once **safety** argument for items that are
actually delivered. It is not a liveness proof: without a fairness
assumption on `out_ready` or on the offering source, formal logic cannot
claim that an item is eventually emitted. The proof quantifies over all
allowed backpressure and input gap patterns.

## 3. Location mapping: make induction see the payload

Pure safety claims often need strengthening invariants that are stronger than
the desired conclusion but inductive. At the top level, let:

```
n_f = FIFO count, s1 = stage1_valid, s2 = stage2_valid
```

The tracked input can be in one of four places:

- `ahead < n_f`: in the FIFO at `(read_ptr + ahead) mod D`;
- `ahead == n_f && s2`: captured in `sum_q`;
- `ahead == n_f + s2`: the next valid stage is stage 1, whose four product
  registers equal the reference lane products;
- always `ahead < n_f + s2 + s1` while tracking.

These mappings tie the queue position to the actual datapath. They are
asserted and proved, not assumed. A failed invariant is a failed proof, even
when the main payload assertion would have passed in a bounded run.

The top tracker records the input vector at acceptance and counts its
position using an independently declared ghost outstanding counter. Reset
clears both the counter and the tracker. A post-reset tracked item therefore
has its `ahead` measured from the cleared epoch. `E01` states that at
`ahead==0`, a valid output carries the tracked reference value; `E02` keeps
`ahead < ghost_count`; `E03` records the reset epoch boundary.

## 4. Independent reference: decode pins, widen before multiplying

The reference model is not an instance of the RTL arithmetic modules. It
decodes the 64-bit pin vector directly:

```
x_i = in_data[8*i +: 8]
w_i = in_data[32 + 8*i +: 8]
```

Each byte is explicitly sign-extended to a 34-bit signed value before
multiplying and summing in that wide type. Its range is:

```
-65024 <= ref_dot(data) <= 65536
```

A narrow 16-bit product register is still adequate: one INT8 product is in
`[-16256, 16384]`, and four signed-16 products always sum into signed 18 bits
(`[-131072, 131068]`). The standalone combinational harness checks the actual
adder tree over **unconstrained** signed-16 product inputs, not just values
that happen to come out of the lane multipliers.

The independent reference is not automatically the same as the DUT. Fault
injection is a quick sanity check: zero-extending a multiplier operand or
swapping two weight bytes makes `C_T01..C_T04` and related reference claims
fail. Those sensitivity checks are not a mutation score.

## 5. Strategy C: cutpoint composition over-approximates

The monolithic Strategy M proof puts the RTL and reference multipliers in the
same bit-vector query. It did not finish within the Stage A exploratory
budget. Strategy C splits the proof into two separately checked obligations:

1. `comb_integrity_formal` proves for every pin input that each real lane
   product equals its independent reference lane value and that the real
   adder tree equals the independent wide sum of arbitrary signed-16
   products.
2. `top_transport` flattens the real top, then Yosys `cutpoint` replaces
   exactly `dut.lane_product0..3` by nondeterministic `$anyseq` values. The
   harness records those cut values at acceptance and proves that downstream
   valid bits, product registers, sum, FIFO memory, and output carry their
   signed wide sum.

Why is this sound? A cutpoint adds behaviours; it never removes a behaviour
of the real circuit. If a safety property holds for **every** free cut value,
it holds for the values the actual multipliers produce. The first obligation
fixes those actual values to the reference lanes. Chaining:

```
out_data = sum(recorded cut lanes)                  (transport)
         = sum(ref_lane_i(in_data))                 (comb proof)
         = ref_dot(in_data)                         (reference definition)
```

gives the required end-to-end identity. The transport proof alone is not an
end-to-end proof. The generated transport SMT2 must contain the actual
downstream logic but zero `bvmul` instances; otherwise the cutpoint did not
do its job. The runner enforces exactly four cutpoint names and zero
`bvmul` occurrences on every transport task.

This "assume the interface relation, prove the transport" pattern is standard
compositional verification. Its price is an explicit obligation record:
both proofs must run, pass, and be reported as one composed result.

## 6. Reference-range covers in transport mode

In transport-only mode the actual lane values are cut free. The top covers
`CV_T09_tracked_delivery_65536` and
`CV_T10_tracked_delivery_minus65024` establish that the extreme input vectors
`0x8080808080808080` and `0x7f7f7f7f80808080` can be tracked and delivered.
They do not, by themselves, prove those vectors yield the numbers 65536 and
-65024. That arithmetic link is made in `comb_integrity_formal.sv` by
`C_T07_reference_extreme_constants`, together with `C_T01..C_T05` and
`C_T08`: each lane product, the add tree, and the reference sum are tied to
the independent 34-bit reference. Keep these claims distinct when reading
results.

## 7. Why keep a BMC32 task if induction passes?

For safety, successful k-induction already covers all reachable states from
reset under the stated assumptions. A separate bound-32 BMC run does not add
unbounded reachability. It is useful as an independent solver path:

- it does not rely on the induction step or on the strengthening invariants
  as hypotheses;
- it gives a simpler bounded trace if a change breaks a shallow invariant;
- it checks the harness, assume/assert roles, solver setup, and cover split
  independently of the proof run.

The BMC and unbounded tasks are therefore both blocking in the approved
matrix. Timeouts or unknown results never count as PASS, and covers are
never used as safety proof. The four new jobs are separate from the existing
Phase 3A.2 job: formal growth must not hide behind a larger timeout or
silently alter an approved gate.

## 8. Evidence reading checklist

- Is the assertion an `assert` and the environment an explicit `assume`?
- Does the reference decode the pin input independently and widen before
  multiplying?
- Which reset epoch does a tracker belong to?
- For Strategy C, did both combinational and transport obligations pass?
- Were exactly the four lane nets cut, and did the SMT formula remove
  `bvmul`?
- Did every required cover reach at every depth, and are its witness bytes
  mapped to the exact solver trace?
- Did role separation, tool pinning, aggregate counts, and negative tests all
  reject malformed evidence?
- What remains outside scope: liveness/fairness, arbitrary depths/widths,
  asynchronous reset, and an exhaustive mutation benchmark?
