# Phase 3A.2 induction diagnostic — missing pointer-bound strengthening

**Classification:** property/strengthening-set diagnostic, **not an RTL
counterexample**. This is not part of the final PASS task matrix and must not
be counted as a product bug.

The final harness on the official run proves `TS11_fifo_read_pointer_bound` and
`TS12_fifo_write_pointer_bound` for every depth. An early exploratory proof
attempt at `FIFO_DEPTH=1`, before those two strengthening assertions were
added, returned UNKNOWN: basecase PASS, induction FAIL. The induction log
names `TS03_fifo_pointer_count_relation` and
`TS05_fifo_empty_or_full_pointers_equal`.

The induction trace is an arbitrary inductive state with the one-bit
`read_ptr=write_ptr=1` and `count=1`. A pop then wraps the read pointer to
zero while the write pointer remains one and `count=0`. That pointer value is
unreachable for depth 1 because its only legal address is zero. Adding the
two proved pointer-bound invariants excludes the spurious state; the final
15-task run then passes.

`trace_induct.vcd` and `logfile_induction.txt` are the actual trace and engine
log recreated from the **corrected v2 harness with only the TS11 and TS12
assertion blocks temporarily removed**. The harness bytes were restored
exactly after this diagnostic (SHA-256
`77fc478aa5d1855863f874d32223211509246381a8ce9322f455e2070b2d2641`, the hash
recorded in the corrected official results). `manifest.json` records the
size/SHA-256 of every preserved diagnostic file; the review-archive verifier
checks these against the final ZIP.

Do not interpret this as a counterexample from reset. If a counterexample
starts from an arbitrary inductive state, first check whether it is reachable
under the real initial-reset assumption and whether a strengthening assertion
is missing. Do not weaken a property or add an assumption to suppress a
spurious induction state.
