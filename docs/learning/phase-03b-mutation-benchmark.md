# Phase 3B learning note — mutation benchmarks and honest credit

## Concept

A **mutation benchmark** asks a practical question about a verification suite: if the RTL has a small, realistic bug, does the suite notice? A mutant is one controlled edit to a scratch copy. It is not a proposed RTL change and never changes the frozen source.

The first distinction is **validity**:

- `invalid`: the mutant does not compile or elaborate. A syntax error is not evidence of verification strength, so it leaves the denominator.
- `eligible`: it compiles and behaves differently on real evidence (a valid simulation failure or formal counterexample). Only these count in the score.
- `equivalent`: it is semantically the same design. E01 swaps the two operands of the final equal-width signed adder. Addition is commutative, so it should pass all tests and proofs; it is excluded from the numerator and denominator. Passing it is a check against false alarms, not a kill.

The second distinction is **kill credit**. A red tool exit is not automatically a kill. Simulation credit needs the actual harness failure category and message. Formal credit needs `FAIL_WITH_CEX`, a named assertion, a nonnegative step, and a nonempty VCD trace. Timeout, tool error, unknown, and `testbench_infrastructure_error` are reported but never silently become kills.

## Why M10 stays honest

M10 removes `stage2_valid <= 0` from the synchronous reset branch. In four-state simulation the uninitialized flip-flop shows X, and the testbench cannot sample it as a known controller value. Its raw status is FAIL but its category is `testbench_infrastructure_error`. It is a real DUT defect, yet the Stage B rule withholds simulation kill credit from that category. Formal independently finds a bounded counterexample at step 2 for `T01_post_reset_clears_pipeline_valids` (and ghost conservation), so M10 is eligible from formal evidence. The simulation rate is therefore 9/10, not 10/10. That conservative bookkeeping is more trustworthy than inflating a score.

## Reading the numbers

Let E be the eligible set, here the ten M01–M10 entries. Report three separate fractions with the same declared denominator:

- simulation kills / |E| = 9/10 = 90.0%;
- formal kills / |E| = 10/10 = 100.0%;
- combined union / |E| = 10/10 = 100.0%.

A mutant detected by both is still one mutant in the denominator. A timeout is not a numerator member. Invalid/equivalent entries are in neither side. Never average the three rates or call a hand-picked set a maturity metric.

## What this Stage B does and does not say

Stage B retains ten small faults across sign extension, lane permutation, sum width, pipeline stalls/backpressure, FIFO addressing/wrap/full-pop, and reset/handshake. All compile at depths 1, 3, and 4. The fast representative simulation suite, the targeted proof/BMC probes, and the equivalent control all give a sensible sanity result. Formal localizes the failure in an assertion ID and CEX step; simulation gives a scenario-level mismatch message. In this single observed run simulation was quicker for every fault.

That does **not** prove the suite catches hard faults, random faults, deep timing faults, or a population of designs. There is no statistical confidence interval; only one equivalent control; all mutants were deliberately picked near known properties. A high kill rate on an easy suite is evidence that the plumbing works, not that verification is mature. Stage B therefore freezes the protocol, records limitations, keeps scratch raw, curates only evidenced CEXs and hashes, and proposes the optional manual workflow without adding it to required push CI.

## Reproduce mentally

1. Copy frozen RTL/formal to ignored scratch for one mutant; apply exactly one unique anchor.
2. Check original RTL hashes before and after; compile/elaborate at d1/d3/d4.
3. Run the ordered Phase 2 representative suite; classify the first real mismatch. Do not credit infrastructure errors.
4. Run the chosen Sby task. Require named assertion + CEX + VCD for credit; PASS means it survived that probe.
5. Recompute every numerator/denominator from raw evidence; compare manifest, witness hashes/sizes, and frozen hashes. Reject anything contradictory.
6. Keep E01 excluded and state the limits before showing a percentage.

See [PHASE3B_MUTATION_REPORT.md](../PHASE3B_MUTATION_REPORT.md) and [reports/phase3b/results.json](../../reports/phase3b/results.json).
