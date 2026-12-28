# Phase 3A.3 formal payload integrity and ordering

This directory contains the approved **Strategy C** integrity gate for the
actual frozen `rtl/dot_product_top.sv` and `rtl/sync_fifo.sv` at
`DATA_WIDTH=18`, `FIFO_DEPTH=1/3/4`. The engineering report is
[`docs/PHASE3A_INTEGRITY_REPORT.md`](../../docs/PHASE3A_INTEGRITY_REPORT.md);
the approved design, soundness argument and Stage A cost data are in
[`docs/PHASE3A_INTEGRITY_PLAN.md`](../../docs/PHASE3A_INTEGRITY_PLAN.md).

Stage B is implemented locally and uncommitted, pending independent review and
hosted CI. The four new CI jobs are separate from the existing Phase 3A.1 and
Phase 3A.2 gates.

## Files

| File | Purpose |
| --- | --- |
| `fifo_ordering_formal.sv`, `fifo_ordering.sby` | Standalone FIFO payload-ordering lemma: symbolic single-transaction tracking, location invariant, reset epoch. |
| `comb_integrity_formal.sv`, `comb_integrity.sby` | Standalone combinational proof that the actual lane multipliers and add tree equal the independent wide-signed reference for all inputs. |
| `top_integrity_formal.sv` | Actual-top harness. Default build is Strategy M; with `-DTRANSPORT_ONLY` it records the four lane cut values for Strategy C transport. |
| `top_transport.sby` | Approved blocking Strategy C transport tasks. Flattens, verifies the four cutpoint names, cuts only `dut.lane_product0..3`, and solves at each depth. |
| `top_integrity.sby` | Strategy M monolithic exploratory probe only. Its local runs timed out at the Stage A cutoff; it is **not** a blocking gate. |
| `integrity_results.py` | Task catalog, strict SBY status/log/XML/engine parsers, summary validator, curated manifest check. |
| `integrity_instrumentation.py` | Elaboration audit of new aliases, widths, zero-initialized formal state, non-DUT interference, and memory geometry. Reuses the reviewed top-instrumentation parser by import. |

The runner is
[`scripts/run_phase3a_integrity_formal.py`](../../scripts/run_phase3a_integrity_formal.py).
It runs `comb` plus the FIFO ordering lemma and top transport tasks at each
depth (19 tasks total), or one approved shard. The independent review approved
four jobs: `integrity-comb`, `integrity-d1`, `integrity-d3`, `integrity-d4`.
No existing Phase 3A.2 job or harness was changed.

## Run

From the repository root, using the pinned Python environment:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --baseline-check
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job comb
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job d1
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job d3
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job d4
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --job all
.\.venv\Scripts\python.exe scripts\run_phase3a_integrity_formal.py --validate-only
```

`--job all` clears and rebuilds only Stage B's generated/curated evidence and
writes `reports/phase3a/integrity/results.json`, `instrumentation.json`,
`tasks/`, `witnesses/`, `README.md` and `SHA256SUMS.txt`. A partial job writes
only its own ignored generated shard results. Times are wall seconds and
include Sby startup; local times are not hosted-CI claims.

## Proof and failure semantics

- The reference decodes the 64-bit pin input directly and explicitly
  sign-extends each byte to 34-bit signed before multiplying/summing.
- The general assumptions are exactly the Phase 3A.2 set
  (`A_initial_reset`, `A_source_holds_valid`, `A_source_holds_data`), with no
  fairness/liveness assumption. `f_track_sel` is arbitrary; strengthening
  invariants are asserted, never assumed.
- Strategy C requires both the standalone combinational proof and the
  cutpoint transport proof. Transport alone is conditional; lane arithmetic
  is not assumed. Every transport task must have exactly the four expected
  cutpoint lines and zero `bvmul` occurrences in the generated SMT2.
- Cover mode is reachability only, never safety proof. The 11 transport
  covers include two extreme **input vectors**; their numeric dot-product
  values are linked to the reference by `C_T07` and `C_T01..C_T05, C_T08` in
  `comb_integrity_formal.sv`. `C_T05` covers arbitrary signed-16 product
  inputs (four arbitrary values always fit signed 18 bits).
- `BMC` bound 32 remains blocking as an independent bounded path beside the
  unbounded induction proof. Any timeout, unknown, missing/duplicate/skipped/
  errored property, bad status aggregate, bad witness hash, or altered
  cutpoint/SMT2 check fails closed.

## Tests and evidence

Synthetic negative validation tests live in
`tests/test_phase3a3_integrity_validation.py` and are collected by the root
`python -m pytest` run. Curated evidence lives under
`reports/phase3a/integrity/`; raw ignored work products are under
`reports/generated/phase3a/integrity/`. The runner validates raw evidence
before it copies sanitized logs/XML and one byte-exact VCD per cover goal into
the curated tree. The independent review ZIP is built separately and is not
staged or committed.
