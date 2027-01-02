# Phase 6B wrapper formal verification

[`tt_wrapper.sby`](tt_wrapper.sby) defines three SymbiYosys tasks using the
pinned `smtbmc z3` engine:

| Task | Mode | Bound |
| --- | --- | --- |
| `bmc` | bounded model checking | depth 48 |
| `prove` | base case + k-induction | depth 20 |
| `cover` | reachability covers | depth 160 |

The formal harness [`tt_wrapper_formal.sv`](tt_wrapper_formal.sv) instantiates
the promoted wrapper
[`asic/rtl/tt_um_wenda_siliconpilot.sv`](../rtl/tt_um_wenda_siliconpilot.sv)
and all four frozen core RTL modules unchanged. `read_slang --formal`
resolves the hierarchical observations; no behavioral replacement, cutpoint,
or copied datapath is used. The only environment assumption is an initial
synchronous reset edge (`A_initial_reset`). Afterwards `rst_n`, `ena`,
`ui_in`, and all `uio_in` bits (including reserved bits) are unconstrained on
every cycle. There is no fairness or liveness assumption.

## Properties

The complete inventory is in
[`tt_wrapper_results.py`](tt_wrapper_results.py). The proof establishes:

- `uio_oe` is always `8'b1111_1100` (`A01`), plus the frozen pin mapping
  (`A02`, `A03`) and ready/valid/status equations (`A04`–`A07`).
- `core_in_valid` cannot be high before eight accepted host write bytes
  (`A12`, `A12a`–`A12c`, `A09`, `A09b`, `A10`).
- A stalled core input keeps valid and data stable (`A13`, `A14`).
- `core_out_ready` fires only for the byte-2 read handshake (`A15`, `A15b`,
  `A05`, `A11`).
- A sampled reset edge clears `wr_idx_q`, `rd_idx_q`, and `in_buf_valid_q`
  (`A16`–`A18`).
- `ena == 0` or `rst_n == 0` masks every exposed handshake/status pin
  (`A19`), busy writes are refused (`A20`), write/read phase indices only move
  on their pin handshakes (`A21`, `A22`), and a core handoff clears the input
  buffer (`A23`).
- The selected result byte, sign-extended int24 byte 2, and zero output while
  invalid are asserted structurally (`A25`, `A26a`–`A26c`).

Fifteen cover goals (`C01`–`C15`) witness non-vacuity, including eight-byte
frame completion, core handshake/stall, all three read-byte handshakes,
`ena == 0` suppression with a pending result, busy write rejection, mid-frame
reset, six-frame saturation, seventh-frame refusal, and post-reset recovery.

## Running and evidence

From the repository root:

```text
sby -f -d reports/generated/phase6b/formal/work/bmc   asic/formal/tt_wrapper.sby bmc
sby -f -d reports/generated/phase6b/formal/work/prove asic/formal/tt_wrapper.sby prove
sby -f -d reports/generated/phase6b/formal/work/cover asic/formal/tt_wrapper.sby cover
```

or run the fail-closed wrapper:

```text
python scripts/run_phase6b_wrapper_formal.py
```

The runner validates Sby status, the `DONE (PASS, rc=0)` log marker, the JUnit
XML assertion/cover inventory and per-mode states, and copies one named VCD
witness per required cover. Curated results are in
[`reports/asic/phase6b/results.json`](../../reports/asic/phase6b/results.json)
and the task artifacts/witnesses are under
[`reports/asic/phase6b/evidence/formal/`](../../reports/asic/phase6b/evidence/formal/).

Formal is 2-state; the X-safe mask is additionally exercised in 4-state Icarus
cocotb. The proof is a wrapper-contract proof over the real frozen core, not a
replacement for the Phase 3A core proofs, gate-level simulation, or physical
signoff.
