# Phase 5 synthesis and STA support

The user approved **D-08 Option A**: pre-layout Nangate45 synthesis and
OpenSTA timing using the assumptions listed in
[the plan](../docs/PHASE5_SYNTHESIS_PLAN.md).

## Files

- `library_provenance.json` — pinned upstream Nangate45 source/commit, license,
  SHA-256, units, NAND2_X1 area, and the honest OpenSTA native-host blocker.
- `yosys_nangate45.ys.in` — mapped synthesis template:
  `read_slang` → `synth` → `dfflibmap -liberty` → `abc -liberty` → `opt` →
  `stat -liberty -json` → `write_verilog -noattr`.
- `nangate45.sdc.in` — provisional D-08 SDC assumptions for period `T`:
  uncertainty `0.05*T`, input/output delays `0.20*T`, input transition
  `0.05 ns`, output load `50 fF` (= `0.05 pF` in the library's 1 fF
  capacitance unit).
- `opensta.tcl` — reads Liberty/netlist/SDC, links `dot_product_top`, reports
  max paths/WNS/TNS and actual `report_worst_slack`; local Windows lacks
  `sta`. Opt-in Linux `.github/workflows/synthesis-sta.yml` builds pinned
  OpenSTA and executes the full sweep when manually dispatched.

`scripts/run_phase5_synthesis.py` renders the templates into ignored
`reports/generated/phase5/`, runs Yosys for top depths 1/3/4 and per-module
breakdown, and writes curated evidence under `reports/phase5/`. It never
invents timing: when OpenSTA is unavailable the timing status and sweep remain
explicitly unavailable/null.

The Nangate45 files are installed only under ignored `.tools/nangate45/` and
are not committed. The project uses the MIT License (`LICENSE`, Copyright
(c) 2026 Wenda Lou); vendor tools retain their upstream licenses.
