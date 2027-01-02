# SiliconPilot-V ASIC feasibility tree

This directory is the master engineering tree for ASIC feasibility work. It is
separate from the frozen `v1.0.0-mvp` RTL under `rtl/`, which is only read and
must remain byte-identical.

## Phase 6A — ASIC feasibility (closed)

- [`phase6a/`](phase6a/) holds the corrected Tiny Tapeout 24-pin Variant A
  wrapper and PDK-specific Tiny Tapeout 1x2 configuration templates.
- `.github/workflows/asic-feasibility.yml` is an **opt-in** workflow for
  official Tiny Tapeout / LibreLane hardening. It is the only workflow that
  launches ASIC P&R runs.
- Curated Stage B results live under
  [`reports/asic/phase6a/`](../reports/asic/phase6a/); the human report is
  [`docs/PHASE6A_FEASIBILITY_REPORT.md`](../docs/PHASE6A_FEASIBILITY_REPORT.md).
- All Stage A exploratory scratch material is under the ignored
  `reports/generated/phase6a_stagea/` directory. Stage B cloud artifacts are
  downloaded only under the ignored `reports/generated/phase6a_stageb/`
  directory. Neither directory is tracked.
- D-09 was approved and frozen as **D-09-A4** after independent review
  (UNCONDITIONAL PASS): Variant A, pure synchronous byte bridge, no BIST,
  `ena`-qualified ready/valid, constant `uio_oe = 8'b1111_1100`, X-safe output
  mask, `FIFO_DEPTH=4`, and the six-frame serial-host saturation limit.
  **D-10 (process/tile/clock/budget) remains OPEN**; the Phase 6A
  recommendation (IHP SG13G2 1x2 primary, SKY130 HD 1x2 backup at 20 ns /
  50 MHz) is not frozen.

## Phase 6B — wrapper pin-level DV and wrapper formal (complete on branch; awaiting independent review)

- [`../docs/ASIC_SPEC.md`](../docs/ASIC_SPEC.md) is the authoritative frozen
  D-09-A4 interface contract (24-pin map, byte order, sign-extended byte 2,
  `ena`/`rst_n`, X-safe mask, seven-frame non-claim and six-frame limit).
- [`rtl/tt_um_wenda_siliconpilot.sv`](rtl/tt_um_wenda_siliconpilot.sv) is the
  promoted reviewed wrapper, byte-identical to
  [`phase6a/tt_um_wenda_siliconpilot.sv`](phase6a/tt_um_wenda_siliconpilot.sv):
  SHA-256
  `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`.
- [`verification/`](verification/) holds the pin-level cocotb DV: five directed
  scenarios and four deterministic random seeds with 2,600 completed frames
  each (10,400 completed random transactions), reusing the independent
  `reference.siliconpilot_ref` model and the Phase 2 conventions.
- [`formal/`](formal/) holds the SymbiYosys/Z3 wrapper environment
  (`tt_wrapper.sby`, 33 assertions, 15 cover witnesses) using the actual
  promoted wrapper and the untouched frozen core.
- Curated evidence is under
  [`reports/asic/phase6b/`](../reports/asic/phase6b/) with the human report
  [`docs/PHASE6B_WRAPPER_REPORT.md`](../docs/PHASE6B_WRAPPER_REPORT.md).
  The branch `phase6b-wrapper-dv-formal` is **not merged** into `main`; D-10
  remains OPEN.

The candidate is a feasibility prototype. It is not a tapeout submission and
does not modify, replace, or supersede the frozen MVP RTL.
