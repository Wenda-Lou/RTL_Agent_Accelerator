# Phase 6B curated evidence — wrapper pin-level DV and formal

**Decision status:** D-09 is frozen as **D-09-A4** (Variant A, no BIST,
`ena`-qualified ready/valid, constant `uio_oe = 8'b1111_1100`, X-safe AND
mask, `FIFO_DEPTH = 4`, six-frame serial-host saturation limit). **D-10
remains OPEN**; the Phase 6A IHP/SKY recommendation is not frozen.

**Phase 6B status:** COMPLETE on branch `phase6b-wrapper-dv-formal`, packaged
for independent review. The branch has **not** been merged into `main`.

## Contents

| Path | Meaning |
| --- | --- |
| [`results.json`](results.json) | Fail-closed consolidated record: frozen contract, wrapper/core hashes, DV aggregates, formal task states, cover witness hashes, and reproduction commands. |
| [`SHA256SUMS.txt`](SHA256SUMS.txt) | SHA-256 of every file in this curated directory except the manifest itself. |
| [`evidence/dv/`](evidence/dv/) | Per-case cocotb result payloads: five directed scenarios and four seeded random runs (2,600 completed frames per seed). |
| [`evidence/formal/tasks/`](evidence/formal/tasks/) | Raw Sby `status`, `config.sby`, `logfile.txt` and JUnit XML for the `bmc`, `prove` and `cover` tasks. Absolute host paths in the logs and XML `<system-out>` text were replaced with `[REPO]` / `[ABS_PATH]`; all other content is unchanged. |
| [`evidence/formal/witnesses/`](evidence/formal/witnesses/) | Byte-exact VCD witness copies, one named file per required cover goal. |

## Headline results

- **Wrapper promotion:** `asic/rtl/tt_um_wenda_siliconpilot.sv` is a
  byte-for-byte copy of the reviewed Phase 6A wrapper, SHA-256
  `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b`,
  7,098 bytes.
- **Directed DV:** arithmetic extremes `-65024` → `00 02 FF` and `+65536` →
  `00 00 01`; sign-extended byte 2; mid-frame synchronous reset after
  1…7 bytes; busy write rejection; `ena == 0` isolation; six-frame saturation
  state **FIFO=4, Stage2=1, Stage1=0, in_buf=1, advance=0** with the seventh
  frame refused and all six frames drained bit-exactly.
- **Seeded random DV:** seeds **6101, 6203, 6301, 6407**, 2,600 completed
  frames each = **10,400 completed random transactions**, with random
  byte-write bubbles, write-busy attempts, read backpressure, randomized
  reserved bits, and **0 arithmetic / ordering / protocol / X-state errors**.
- **Wrapper formal:** 33 assertions and 15 covers; `bmc` depth 48 PASS,
  `prove` unbounded k-induction PASS, `cover` depth 160 PASS with **15/15**
  goal witnesses. The promoted wrapper and the four frozen core RTL modules
  were elaborated unchanged by `read_slang`; no behavioral replacement was
  used.

## Validation and reproduction

Run from the repository root with the local pinned toolchain and `.venv`:

```text
python scripts/run_phase6b_wrapper_dv.py --full
python scripts/run_phase6b_wrapper_formal.py
python -m asic.phase6b_results
python scripts/check_repository.py
python -m pytest
```

Generated scratch output (ignored by git) lives under
`reports/generated/phase6b/`. The curated files in this directory are the
review record. Full manifests and logs are also included in
`SiliconPilot-V_Phase6B_Review.zip` at the repository root.

This evidence does not claim D-10 selection, physical tapeout signoff, or
gate-level simulation. The 2-state formal proof is complemented by the
4-state Icarus cocotb checks of the literal X-safe output mask; Phase 6A
Stage B remains the source of the separate place-and-route feasibility data.
