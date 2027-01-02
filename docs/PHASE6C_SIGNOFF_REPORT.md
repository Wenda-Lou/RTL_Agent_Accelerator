# Phase 6C — D-10 / H-03 Signoff Summary

**Status:** Phase 6C verification evidence is complete and merged on `main`;
release tag: `v1.1.0-asic-h03-ready`.

**Scope:** frozen D-10 / H-03 post-route netlist and GDS only. No LibreLane
hardening or place-and-route run was repeated for this signoff.

## 1. Frozen D-10 / H-03 provenance

D-10 is frozen as **H-03**: IHP SG13G2 1x2 at 20 ns / 50 MHz,
`PL_RESIZER_HOLD_SLACK_MARGIN=0.3`,
`GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`, and `PL_TARGET_DENSITY_PCT=60`.

| Provenance | Value |
| --- | --- |
| H-03 hardening run | [#53237875009](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53237875009) |
| Frozen GDS | `tt_um_wenda_siliconpilot.gds`, top cell `tt_um_wenda_siliconpilot` |
| GDS SHA-256 | `0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a` |
| OpenSTA stress sweep | [#53239465924](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53239465924) |

H-03 closure metrics: final instance utilization 86.2839%, Setup WS
+7.031452 ns (`nom_slow_1p08V_125C`), Hold WS +0.324308 ns
(`nom_fast_1p32V_m40C`), 485 hold buffers, zero max-slew/cap/fanout
violations, zero route/Magic DRC, Netgen LVS PASS, and zero antenna
violations.

**Hold-margin bracket (PL hold margin / GRT hold margin, ns):**

| Point | Margins (ns) | Recorded result |
| --- | ---: | --- |
| B-02 | 0.10 / 0.05 | PASS; 80.74% utilization; Hold +0.1198 ns |
| H-03 | 0.30 / 0.25 | PASS; 86.28% utilization; Hold +0.3243 ns; selected and frozen |
| H-04 | 0.40 / 0.35 | signoff-clean; 87.97% utilization (>87% ceiling) |
| H-01 | 0.50 / 0.45 | FAIL (`DPL-0033`, 707 hold buffers) |

Sources: [ASIC_SPEC.md](ASIC_SPEC.md) and
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md).

## 2. Post-route GLS — run #53248282249

- **Zero-delay functional GLS: PASS.** Smoke 9 frames; full suite 1,025
  frames; 0 X/Z errors.
- **SDF corners: functional PASS at all three corners**
  (`nom_fast_1p32V_m40C`, `nom_typ_1p20V_25C`, `nom_slow_1p08V_125C`), each
  1,025 frames and 0 X/Z errors.
- **Annotated delay entries:** 20,952/20,962 = **13,004/13,004 IOPATH +
  7,948/7,958 INTERCONNECT**.
- **Strict SDF annotation gate: FAIL.** Run #53248282249 therefore has overall
  conclusion `failure`; the SDF jobs are red on the integrity gate even
  though the functional tests pass.
  - 12 SDF ERROR lines total: 2 header metadata errors (`VOLTAGE` and
    `TEMPERATURE` lack typical values under `-T typ`), 10 interconnect
    errors, and 0 IOPATH errors.
  - The 10 unannotated constant tie-cell outputs are `uio_oe[0..7]` and
    `uio_out[0..1]` (SDF lines 7966-7975). Icarus cannot insert those
    intermodpaths because the tie cells have empty `specify` blocks.
  - Icarus Verilog 13.0 does not implement SDF `TIMINGCHECK`; all 235
    `TIMINGCHECK` sections are unsupported. The absence of timing-violation
    log lines is not evidence of timing clean.
- **This is not a timing-annotated GLS pass.** OpenSTA remains the timing and
  slack source.

## 3. KLayout DRC — run #53250781541

Tooling: KLayout 0.30.14 in the pinned LibreLane 3.1.0 container, with IHP PDK
commit `e73adb4045731ddec21634146d536380057f6a26`.

- **Primary `KLayout.DRC`: CLEAN PASS.** 0 items / 0 multiplicity across **549
  declared categories**. The run used the official `ihp-sg13g2.drc` deck
  (SHA-256
  `fe5dfdb174f1e7b70f46ef366831c3a7d2ef44bc90981f13a430d78c55426dd3`)
  with `tables=main`, `no_recommended=true`, `run_mode=deep`.
- **Supplemental `KLayout.Antenna`: CLEAN PASS.** 0 items across **31
  declared categories**.
- **Supplemental `KLayout.Density`: 6 raw items** (6 multiplicity, 6 of 13
  categories): `M2.j`, `M3.j`, `M4.j`, `M5.j`, `TM1.c`, `TM2.c`.
  All six are global full-extent metal-density markers, not local spacing,
  width, enclosure, or antenna defects:

| Category | Observed | Limit |
| --- | ---: | ---: |
| `M2.j` | 16.742% | 35.00% min |
| `M3.j` | 13.880% | 35.00% min |
| `M4.j` | 7.234% | 35.00% min |
| `M5.j` | 0.915% | 35.00% min |
| `TM1.c` | 8.136% | 25.00% min |
| `TM2.c` | 0.000% | 25.00% min |

The density deck log records `No prBoundary found. Using layout extent for
chip area: 63400.5792 um^2.` H-03 includes standard-cell filler insertion but
no metal dummy-fill step; these six global density items are expected at the
macro level and remain pending chip-level dummy metal fill at shuttle
integration. They do not change the primary `KLayout.DRC` clean pass.

`KLayout.Density` and `KLayout.Antenna` are separate LibreLane steps, not part
of `KLayout.DRC`.

## 4. Non-claims

- No power or IR-drop analysis or signoff.
- No commercial-simulator timing-check GLS. Icarus 13.0 lacks SDF
  `TIMINGCHECK` support and the strict SDF annotation gate failed; no
  timing-annotated GLS pass is claimed.
- No full-chip boundary, seal-ring, or tapeout signoff. The frozen GDS is an
  H-03 macro/tile; the six global metal-density items remain pending
  chip-level dummy metal fill.
- KLayout recommended rules were disabled by LibreLane's `KLayout.DRC` setting
  (`no_recommended=true`), and the optional PDK `sg13g2_maximal.drc` residual
  deck was not part of this run.

## 5. Evidence and workflow entry points

- GLS: [run #53248282249](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53248282249),
  workflow [ihp-h03-gls.yml](../.github/workflows/ihp-h03-gls.yml).
- KLayout DRC: [run #53250781541](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53250781541),
  workflow [ihp-h03-klayout-drc.yml](../.github/workflows/ihp-h03-klayout-drc.yml).
- D-10 closure and hold bracket:
  [PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md) and
  [ASIC_SPEC.md](ASIC_SPEC.md).

Both Phase 6C workflows are `workflow_dispatch`-only and do not run LibreLane
hardening.
