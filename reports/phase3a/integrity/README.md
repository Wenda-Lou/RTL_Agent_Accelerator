# Phase 3A.3 integrity formal evidence

Generated UTC: `2026-12-28T06:48:47+00:00`

**Status:** PASS; **19 passed tasks**; 42 cover goals; 0 validation errors.

This directory is the curated evidence from the fail-closed runner. The runner validates the raw SBY status, JUnit XML, engine logs and witness bytes before copying sanitized text logs and one byte-exact VCD per cover goal here.

Machine-readable details are in `results.json`; the instrumentation audit is `instrumentation.json`; all curated files except `SHA256SUMS.txt` itself are covered by `SHA256SUMS.txt`.

## Strategy C tasks

| Task | Kind | Mode | Depth | Result | Runtime (s) |
| --- | --- | --- | ---: | --- | ---: |
| `comb` | comb | prove | — | PASS | 0.902 |
| `fifo_bmc_d1` | fifo | bmc | 1 | PASS | 4.702 |
| `fifo_prove_d1` | fifo | prove | 1 | PASS | 1.244 |
| `fifo_cover_d1` | fifo | cover | 1 | PASS | 0.535 |
| `transport_bmc_d1` | transport | bmc | 1 | PASS | 95.410 |
| `transport_prove_d1` | transport | prove | 1 | PASS | 16.586 |
| `transport_cover_d1` | transport | cover | 1 | PASS | 0.815 |
| `fifo_bmc_d3` | fifo | bmc | 3 | PASS | 21.075 |
| `fifo_prove_d3` | fifo | prove | 3 | PASS | 3.474 |
| `fifo_cover_d3` | fifo | cover | 3 | PASS | 0.546 |
| `transport_bmc_d3` | transport | bmc | 3 | PASS | 276.602 |
| `transport_prove_d3` | transport | prove | 3 | PASS | 44.512 |
| `transport_cover_d3` | transport | cover | 3 | PASS | 0.995 |
| `fifo_bmc_d4` | fifo | bmc | 4 | PASS | 21.679 |
| `fifo_prove_d4` | fifo | prove | 4 | PASS | 3.564 |
| `fifo_cover_d4` | fifo | cover | 4 | PASS | 0.535 |
| `transport_bmc_d4` | transport | bmc | 4 | PASS | 251.662 |
| `transport_prove_d4` | transport | prove | 4 | PASS | 43.835 |
| `transport_cover_d4` | transport | cover | 4 | PASS | 1.245 |

## Witnesses

- FIFO ordering: 9/9 goals, 9 curated VCDs, 38367 bytes.
- Top transport: 33/33 goals, 33 curated VCDs, 675430 bytes.
- Total: 42/42 goals, 42 curated VCDs, 713797 bytes.

Each goal has one named VCD copy (the solver may reuse the same trace for multiple goals; `witness_sha256` and `solver_trace_sha256` in `results.json` expose that reuse transparently).

The transport tasks further record the exact four cutpoint nets and zero `bvmul` occurrences in the generated SMT2. Strategy C is valid only as the combination of the standalone comb proof, FIFO ordering lemma, and top transport proof. Strategy M is an exploratory timed-out probe only and is not a gate.

See `docs/PHASE3A_INTEGRITY_REPORT.md` for the engineering report and `docs/PHASE3A_INTEGRITY_PLAN.md` for the approved design.
