# SiliconPilot-V ASIC feasibility tree

This directory is the master engineering tree for ASIC feasibility work. It is
separate from the frozen `v1.0.0-mvp` RTL under `rtl/`, which is only read and
must remain byte-identical.

## Phase 6A

- [`phase6a/`](phase6a/) holds the corrected Tiny Tapeout 24-pin Variant A
  wrapper and PDK-specific Tiny Tapeout 1x2 configuration templates.
- `.github/workflows/asic-feasibility.yml` is an **opt-in** workflow for
  official Tiny Tapeout / LibreLane hardening. It is the only workflow that
  launches ASIC P&R runs.
- Curated Stage B results, when present, live under
  [`reports/asic/phase6a/`](../reports/asic/phase6a/); the human report is
  [`docs/PHASE6A_FEASIBILITY_REPORT.md`](../docs/PHASE6A_FEASIBILITY_REPORT.md).

All Stage A exploratory scratch material is under the ignored
`reports/generated/phase6a_stagea/` directory. Stage B cloud artifacts are
downloaded only under the ignored `reports/generated/phase6a_stageb/`
directory. Neither directory is tracked. D-09 (pin contract, Variant A/B,
FIFO depth) and D-10 (process/tile/clock/budget) remain unfrozen until the
owner reviews the real Stage B evidence.

The candidate is a feasibility prototype. It is not a tapeout submission and
does not modify, replace, or supersede the frozen MVP RTL.
