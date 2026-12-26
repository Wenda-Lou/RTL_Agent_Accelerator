# Formal verification

This area holds formal property environments, assumptions, reproducible
SymbiYosys configurations, and evidence summaries for the approved RTL.

**Current scope (Phase 3A.1):** FIFO safety formal verification is implemented
under [fifo/](fifo/README.md). The environment instantiates the actual frozen
`rtl/sync_fifo.sv` and verifies depths 1, 3, and 4 at data width 18 using
Yosys, SymbiYosys, Yosys-SMTBMC, and Z3. See
[docs/PHASE3A_FIFO_REPORT.md](../docs/PHASE3A_FIFO_REPORT.md) for actual
results and limits.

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

Out of scope for Phase 3A.1: top-level accelerator formal verification, full
symbolic FIFO data-order proof, RTL mutation benchmarks, AI/repair/holdout
work, new architectures, and STA/PPA analysis. These remain later-phase
obligations; bounded results, unbounded proofs, vacuous proofs, and solver
timeouts must always remain distinct.

The Phase 0 one-property probe in
[`verification/smoke/formal_probe.sv`](../verification/smoke/formal_probe.sv)
remains an installation probe only and does not count toward these properties.
