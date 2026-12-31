# Phase 6A Stage B — curated dual-PDK post-P&R evidence

This directory is the sanitized, owner-review evidence from the real official
Tiny Tapeout Dockerized LibreLane hardening runs. It is not a tapeout order or
foundry signoff. The full engineering narrative and D-09/D-10 recommendations
are in [`docs/PHASE6A_FEASIBILITY_REPORT.md`](../../../docs/PHASE6A_FEASIBILITY_REPORT.md).

## Run provenance

- Stage B feature-branch workflow commit: `429bf4b50bd9f2d069550e50f79a8ef1841f7d2b`
- GitHub Actions run: [#52863922116](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/52863922116)
  (run attempt 1, event `push`, conclusion `success`).
- Only **B-01** (`sky130A`) and **B-02** (`ihp-sg13g2`) were executed: 2 of the
  <=7-run hardening budget. No 40 ns fallback was needed; both pass at 20 ns.
  B-03/B-04 were not run (B-01 has max-slew warnings and Variant B remains
  blocked by RV-6A-02 unless separately revived).
- Candidate: Variant A with RV-6A-01 corrected `ena` gating,
  `FIFO_DEPTH=4`, wrapper SHA-256
  `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`.
- Pinned Tiny Tapeout support tools: `c32fff6af67e5c959a4ffdd608e95bfa8bf3b199`;
  official templates: SKY `9b7c4c5441c83268b3e53596b471a4e92a3e2ab5`,
  IHP `3b87b05b738e62103995470f655c4d218d6407fb`;
  `tt-gds-action` flow reference: `cb8b42247b1281559588339aa31dc0229e10a273`.
- LibreLane `3.1.0`; container `ghcr.io/librelane/librelane:3.1.0`, index
  digest `sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830`.
  Container PATH records OpenROAD `26.4.post5`, OpenSTA `2026-09-26`,
  Yosys `0.72`, Magic `8.3.706`, Netgen `1.5.336`, KLayout `0.30.14`,
  Verilator `5.054`, Icarus `13.0`.
- PDK versions: SKY130A open_pdks `18519922fbe66f4bb44388c662ab9bb1daa19f53`;
  IHP SG13G2 IHP-Open-PDK `e73adb4045731ddec21634146d536380057f6a26`.

## Measured headline

| Metric | B-01 SKY130 HD 1x2 | B-02 IHP SG13G2 1x2 |
| --- | ---: | ---: |
| Flow result at `CLOCK_PERIOD=20 ns` | success | success |
| OpenDP global-placement utilization | **67.012%** | **76.935%** |
| Final instance utilization (`design__instance__utilization`) | **67.4739%** | **80.7419%** |
| Std-cell area excluding fill/decap (µm²) | 23,113.4 | 48,533.4 |
| Pure logic area excluding tap/antenna/fill (µm²) | 22,537.8482 | 48,533.4 |
| Sequential FFs | 235 | 235 |
| Worst setup slack across all configured corners (ns) | **6.0792** | **7.8911** |
| Worst hold slack across all configured corners (ns) | **0.1144** | **0.1198** |
| Setup / hold WNS and TNS | 0 / 0 | 0 / 0 |
| Corners evaluated by official flow | 9 | 3 |
| Route DRC / Magic DRC violations | 0 / 0 | 0 / 0 |
| KLayout DRC | not run (`RUN_KLAYOUT_DRC=0`) | not run (`RUN_KLAYOUT_DRC=0`) |
| Netgen LVS | PASS (`Circuits match uniquely.`) | PASS (`Circuits match uniquely.`) |
| Antenna violations | 0 | 0 |
| Max-slew violations (all corners) | **254** (slow corners only) | 0 |
| Routed wirelength (µm) / vias | 56,173 / 17,622 | 100,757 / 23,723 |
| GDS bytes | 4,857,540 | 3,106,142 |
| GDS SHA-256 | `8a09e28198ff88d2c28c43bcdb34e85bc39355ec594737787e86f92a7d8ba50c` | `1111bcdc1e5aa361dc3494b96b37a883d0d76e32678dfca0a11a857f1add47e9` |

The Stage A NAND2-ratio utilization proxies (51.68% SKY / 56.94% IHP) were
optimistic: actual final standard-cell utilization is 15.79 pp and 23.80 pp
higher. The RV-6A-01 corrected local remeasurement proxies were 51.75% /
57.03%; actual pure-logic area is 1.27x / 1.42x the corrected proxy. See
`results.json` and the report for the per-class sequential, combinational,
buffer/clock, tap/decap/filler breakdown and full per-corner timing.

## Files

- `results.json`: complete curated numeric record, provenance, cell/area
  breakdown, timing by corner, signoff statuses and comparisons.
- `SHA256SUMS.txt`: SHA-256 manifest of every file in this directory except
  itself; paths are relative to this directory.
- `evidence/sky130A/` and `evidence/ihp-sg13g2/`: the official
  `final/metrics.csv` and `phase6a_stats.txt` values (line endings normalized
  to LF for the repository), derived netlist
  `cell_types.csv`, a sanitized configuration summary, and `gds_digest.json`.

No GDS, DEF, or other giant raw binaries are committed here. Their exact GDS
byte sizes and SHA-256 digests are recorded above and in `results.json` /
`gds_digest.json`. Full raw logs and the downloaded GDS files remain under
ignored `reports/generated/phase6a_stageb/` and the GitHub Actions artifact.
KLayout DRC was intentionally disabled by the official template config; Magic
DRC was executed and found zero violations. This is recorded honestly as a
not-run check, not as a zero count.

Validate this evidence with:

```text
python scripts/run_phase6a_feasibility.py --validate-only
```
