# Formal verification

This area holds formal property environments, assumptions, reproducible
SymbiYosys configurations, and evidence summaries for the approved RTL.

**Current scope:** Phase 3A.1 FIFO safety formal verification is approved,
merged, and hosted-CI validated under [fifo/](fifo/README.md). It instantiates
the actual frozen `rtl/sync_fifo.sv` and verifies depths 1, 3, and 4 at data
width 18 using Yosys, SymbiYosys, Yosys-SMTBMC, and Z3. See
[docs/PHASE3A_FIFO_REPORT.md](../docs/PHASE3A_FIFO_REPORT.md) for actual
results and limits.

**Local Phase 3A.2 scope:** [top/](top/README.md) instantiates the actual
`rtl/dot_product_top.sv` and its children and proves pipeline, streaming,
FIFO-integration and conditional timing properties at `FIFO_DEPTH` 1, 3 and 4.
That work returned CONDITIONAL PASS on independent review; corrected
FV-04–FV-06 evidence is pending independent re-review and remains uncommitted
on `phase3a2-top-formal`. See
[docs/PHASE3A_TOP_REPORT.md](../docs/PHASE3A_TOP_REPORT.md) and
[docs/PHASE3A_TOP_REVIEW.md](../docs/PHASE3A_TOP_REVIEW.md).

Formal FIFO tasks:

```text
make formal-fifo-bmc
make formal-fifo-prove
make formal-fifo-cover
make formal-fifo-check
```

Windows equivalents invoke
`scripts/run_phase3a_fifo_formal.py --mode {bmc,prove,cover,all}` with the
repository virtual environment.

The Phase 3A.2 top-level matrix is reproducible with:

```text
make formal-top-baseline
make formal-top-check
```

Windows equivalents invoke `scripts/run_phase3a_top_formal.py --baseline-check`
or `--all` with the repository virtual environment.

Out of scope for Phase 3A.1/3A.2: full symbolic FIFO data-order/payload proof
(Phase 3A.3), RTL mutation benchmarks, AI/repair/holdout work, new
architectures, and STA/PPA analysis. T04 does not prove arithmetic equivalence
against an independent model. These remain later-phase obligations; bounded
results, unbounded proofs, vacuous proofs, and solver timeouts must always
remain distinct.

The Phase 0 one-property probe in
[`verification/smoke/formal_probe.sv`](../verification/smoke/formal_probe.sv)
remains an installation probe only and does not count toward these properties.
