# SiliconPilot-V ASIC Interface Specification — D-09-A4 Frozen 24-Pin Contract

**Decision status:** **D-09 is APPROVED and FROZEN as `D-09-A4`** ("keep it
simple"): Variant A, pure 8-bit synchronous byte bridge, **no BIST**;
`ena`-qualified `wr_ready` and `rd_valid`; constant `uio_oe = 8'b1111_1100`;
X-safe bitwise-AND output mask; and `FIFO_DEPTH = 4`.

**D-10 is APPROVED and FROZEN as H-03.** The frozen target is IHP SG13G2 1x2
primary, with SKY130 HD 1x2 as an un-frozen fallback only, at 20 ns / 50 MHz,
using `PL_RESIZER_HOLD_SLACK_MARGIN=0.3`,
`GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`, and `PL_TARGET_DENSITY_PCT=60`. The
closure record and B-02/H-03/H-04/H-01 bracket are in
[PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md). The 24-pin
contract below remains independent of the target selection.

This document is the authoritative interface contract for the promoted ASIC
wrapper. It is frozen by the D-09-A4 decision and is the contract that Phase 6B
pin-level DV and wrapper formal verification check.

| Item | Frozen identity |
| --- | --- |
| Promoted wrapper | [`asic/rtl/tt_um_wenda_siliconpilot.sv`](../asic/rtl/tt_um_wenda_siliconpilot.sv) |
| Wrapper SHA-256 | `3dc3878cc2f0cd6fc8ca75590f0428999ee6dc8c923dc14aa26cef35f30d9a3b` |
| Wrapper size | 7,098 bytes |
| Promotion source | [`asic/phase6a/tt_um_wenda_siliconpilot.sv`](../asic/phase6a/tt_um_wenda_siliconpilot.sv), approved Stage B RV-6A-01 Variant A |
| Promotion rule | Byte-for-byte identical copy (same SHA-256 as the reviewed source); logic unchanged |
| Underlying core | The four frozen [`rtl/`](../rtl/) modules, unchanged from `v1.0.0-mvp` |
| `FIFO_DEPTH` | **4** (frozen D-09-A4 configuration) |

The promoted wrapper instantiates the untouched `dot_product_top` core. The
core files and their reviewed SHA-256 values are:

| Frozen core file | SHA-256 |
| --- | --- |
| `rtl/sync_fifo.sv` | `7fc3aa925b8f9aae5139d28cc7fc1f417f8c100bedbd1baa9dfb3153882c864b` |
| `rtl/int8_multiply_lanes.sv` | `d8328f100eb48b146b6b6543e82a2c266d371782936e41c5bc8e41553a11c620` |
| `rtl/dot_product_add_tree.sv` | `14434e66d9a3601786664fe1eda31205f1e9dc85667b084d75b750b6fa6f6b72` |
| `rtl/dot_product_top.sv` | `d3bf7d6c1652e2837aa695d98754a485753895c6f117d989d46f3b24f34d760c` |

This is an ASIC feasibility prototype contract, not a tapeout submission. It
does not modify or supersede the frozen MVP RTL.

## 1. Module and 24-pin interface

The Tiny Tapeout wrapper module and frozen parameterization are:

```systemverilog
module tt_um_wenda_siliconpilot #(
    parameter int FIFO_DEPTH = 4
) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
```

The 24 I/O pins are the 8 dedicated inputs `ui_in[7:0]`, the 8 dedicated
outputs `uo_out[7:0]`, and the 8 bidirectional pins `uio_in[7:0]` /
`uio_out[7:0]` with direction fixed by `uio_oe[7:0]`. The three remaining
Tiny Tapeout pins are `ena`, `clk`, and `rst_n`.

| Pin(s) | Direction | Frozen D-09-A4 function |
| --- | --- | --- |
| `ui_in[7:0]` | input | Host write data byte for the current write beat. Sampled only on an accepted write byte. |
| `uo_out[7:0]` | output | Selected result byte, masked by `core_out_valid` (see §3). Valid to sample only on a read byte transfer. |
| `uio_in[0]` | input | `wr_en` — host write-byte enable. A write transfer is exactly `wr_en && wr_ready` at a rising edge. |
| `uio_in[1]` | input | `rd_en` — host read-byte enable. A read transfer is exactly `rd_en && rd_valid` at a rising edge. |
| `uio_in[7:2]` | input | Reserved. Ignored; the wrapper has no function on these inputs. |
| `uio_oe[7:0]` | output | **Constant `8'b1111_1100`** on every cycle, including reset and `ena == 0`. Bits 0–1 are inputs; bits 7–2 are outputs. |
| `uio_out[0]` | output | Constant `0`. Its output enable is always 0. |
| `uio_out[1]` | output | Constant `0`. Its output enable is always 0. |
| `uio_out[2]` | output | `wr_ready = rst_n && ena && !in_buf_valid_q`. |
| `uio_out[3]` | output | `rd_valid = rst_n && ena && core_out_valid`. |
| `uio_out[4]` | output | `in_frame_start = wr_ready && (wr_idx_q == 3'd0)` (first-byte status hint). |
| `uio_out[5]` | output | `out_byte0 = rd_valid && (rd_idx_q == 2'd0)` (first-result-byte status hint). |
| `uio_out[6]` | output | Diagnostic `core_in_ready` (the core's `in_ready`; equals `rst_n && core_advance`). Not qualified by `ena`. |
| `uio_out[7]` | output | Diagnostic `in_buf_valid_q`: 1 while a completed 64-bit host frame is held for core acceptance. |
| `ena` | input | Host-side handshake enable (see §4). |
| `clk` | input | All wrapper state is synchronous to the rising edge of `clk`. |
| `rst_n` | input | Synchronous active-low reset (see §5). |

The status/diagnostic byte is therefore the exact ordered concatenation

```text
uio_out[7:0] = {in_buf_valid_q, core_in_ready, out_byte0, in_frame_start,
                rd_valid, wr_ready, 2'b00}
```

`uio_out[7:6]` and the status hints are observable implementation definitions
frozen by D-09-A4; they are not extra handshake signals. The only host byte
transfer conditions are `wr_en && wr_ready` and `rd_en && rd_valid`.

## 2. Host write frame and byte order

A 64-bit input frame is written **least-significant byte first** through
`ui_in`, one byte per accepted write beat:

| Write byte index (`wr_idx_q`) | `ui_in[7:0]` content | 64-bit frame bits |
| --- | --- | --- |
| 0 | signed INT8 `x0` | `[7:0]` |
| 1 | signed INT8 `x1` | `[15:8]` |
| 2 | signed INT8 `x2` | `[23:16]` |
| 3 | signed INT8 `x3` | `[31:24]` |
| 4 | signed INT8 `w0` | `[39:32]` |
| 5 | signed INT8 `w1` | `[47:40]` |
| 6 | signed INT8 `w2` | `[55:48]` |
| 7 | signed INT8 `w3` | `[63:56]` |

The frame word is the same packing as
[`reference/siliconpilot_ref/model.py`](../reference/siliconpilot_ref/model.py)
`pack_input(activations, weights)`: activation lane `i` occupies bits
`8*i +: 8` and weight lane `i` occupies bits `32 + 8*i +: 8`. Each operand is
an 8-bit two's-complement signed INT8 value.

Write protocol:

1. On a rising edge with `rst_n == 1`, a byte is accepted exactly when
   `wr_en && wr_ready`. It is stored into `in_buf_q[8*wr_idx_q +: 8]` and
   `wr_idx_q` advances (wrapping from 7 to 0).
2. After the eighth accepted byte (`wr_idx_q == 7` on that edge), the complete
   frame is marked by `in_buf_valid_q = 1` and `wr_idx_q = 0`.
3. The wrapper then offers the frame to the core with
   `core_in_valid = in_buf_valid_q` and `core_in_data = in_buf_q`. The core
   handoff is `core_in_valid && core_in_ready`; it clears `in_buf_valid_q`.
4. While `in_buf_valid_q == 1`, `wr_ready == 0`. A host write offered in that
   state is **ignored**: it does not change `wr_idx_q`, `in_buf_q`, or
   `in_buf_valid_q`. A new frame can begin only after the core takes the
   buffer and `wr_ready` returns high.
5. A frame is **accepted** at the pin level only when its eighth write byte is
   accepted. A partial frame is not a transaction and produces no result.

`uio_in[0]` and `ui_in` are not part of any combinational path into the core
multiplier lanes: the core input is the registered `in_buf_q` qualified by
`in_buf_valid_q`.

## 3. Host read frame and arithmetic result

The core result `r` is an 18-bit signed two's-complement value equal to the
exact dot product of the four signed INT8 activation/weight pairs:

```text
r = x0*w0 + x1*w1 + x2*w2 + x3*w3
```

The mathematically attainable range is **-65,024 to +65,536**, and the core
datapath is 18-bit signed as verified in the frozen baseline. The wrapper
returns the complete sign-extended 24-bit representation of `r` as three
bytes, least-significant byte first:

| Read byte index (`rd_idx_q`) | `uo_out[7:0]` when valid | Definition |
| --- | --- | --- |
| 0 | result bits `[7:0]` | `core_out_data[7:0]` |
| 1 | result bits `[15:8]` | `core_out_data[15:8]` |
| 2 | sign-extended int24 MSB byte | `{{6{core_out_data[17]}}, core_out_data[17:16]}` |

Byte 2 is therefore a sign-extended int24 MSB byte, not a zero-extended
18-bit byte. Examples:

| Result `r` | 24-bit read pattern | Byte 0 | Byte 1 | Byte 2 |
| --- | --- | --- | --- | --- |
| `-65024` (`-0xFE00`) | `0xFF0200` | `0x00` | `0x02` | `0xFF` |
| `+65536` (`0x10000`) | `0x010000` | `0x00` | `0x00` | `0x01` |
| `-128` | `0xFFFF80` | `0x80` | `0xFF` | `0xFF` |
| `0` | `0x000000` | `0x00` | `0x00` | `0x00` |

Read protocol:

1. On a rising edge with `rst_n == 1`, a result byte is accepted exactly when
   `rd_en && rd_valid`. `rd_idx_q` advances from 0 to 1 to 2 and wraps to 0
   after byte 2.
2. `core_out_ready` is asserted **only** for the byte-2 read handshake:
   `core_out_ready = rd_valid && rd_en && (rd_idx_q == 2'd2)`. That handshake
   pops the core output FIFO. Reads of byte 0 and byte 1 do not pop the FIFO.
3. A read offered while `rd_valid == 0` is ignored; it does not change
   `rd_idx_q` and does not pop the FIFO.
4. The first result presented corresponds to the oldest accepted input frame;
   results are delivered in strict acceptance (FIFO) order. The wrapper adds no
   reordering, bypass, or speculative output register: it slices the core
   FIFO's stable head result combinationally. Only the 2-bit read phase is
   registered.
5. The `rd_idx_q == 2'd3` case in the byte mux is defensive only; normal
   operation wraps after byte 2, and a reachable read phase is always 0, 1, or
   2.

The output mask is the literal X-safe expression:

```systemverilog
assign uo_out = selected_byte & {8{core_out_valid}};
```

Thus `uo_out == 8'h00` whenever `core_out_valid == 0`, including while the
unreset core FIFO storage would otherwise expose an unknown value. `uo_out` is
**not** additionally qualified by `ena` or `rd_valid`: when the core has a
valid result but `ena == 0`, `rd_valid` is low while `uo_out` may still show
the selected byte. A host must use `rd_valid == 1` as the sole read-data
valid indication, and must sample `uo_out` only on an actual read transfer
(`rd_en && rd_valid`) or while holding a stalled valid byte.

When `rd_valid == 1` and `rd_en == 0` (and `ena` and `rst_n` remain high), the
selected byte and `rd_valid` remain stable until the read byte is accepted or
reset/`ena` masking occurs.

## 4. `ena` semantics

`ena` qualifies only the exposed host handshake:

- `ena == 0` forces `wr_ready = 0`, `rd_valid = 0`, `in_frame_start = 0`, and
  `out_byte0 = 0`. A host transfer is impossible because both transfer
  conditions require the corresponding ready/valid pin to be high.
- Host write/read phase registers do not advance from host activity while
  `ena == 0`. The complete internal pipeline and the `in_buf_valid_q`/core
  handoff may still continue, so an internally completed result may wait
  until `ena` returns.
- `ena` does not clear wrapper or core state. When `ena` returns high, a
  partial write frame resumes at its saved `wr_idx_q`, and a queued result is
  presented again with `rd_valid` (subject to `rst_n` and the core output
  still being valid).
- `uio_oe` remains `8'b1111_1100` and `uio_out[1:0]` remain `0` while
  `ena == 0`.
- Diagnostics `uio_out[7:6]` are not host handshakes and are not required to be
  zero while `ena == 0`.

This is the RV-6A-01 corrected behavior: `wr_ready` and `rd_valid` are
`ena`-qualified, so `wr_en && wr_ready` and `rd_en && rd_valid` are the exact
pin-level transfer conditions. The internal core handoff is deliberately not
`ena`-gated.

## 5. Reset semantics

`rst_n` is a **synchronous active-low reset**:

- On a rising edge with `rst_n == 0`, `wr_idx_q`, `rd_idx_q`, and
  `in_buf_valid_q` are cleared to zero, and the frozen core clears its
  pipeline valid bits and output-FIFO occupancy/pointers. Any partial write
  frame, in-flight frames, and unread results are discarded. `in_buf_q` is
  intentionally not reset; it is invisible because `in_buf_valid_q == 0`.
- Combinational pin masking while `rst_n == 0` forces `wr_ready = 0`,
  `rd_valid = 0`, `in_frame_start = 0`, `out_byte0 = 0`, and
  `core_out_ready = 0`; `uio_oe` stays `8'b1111_1100`. `uio_out[6]`
  (`core_in_ready`) is also 0 because the core masks `in_ready` with `rst_n`.
  `uio_out[7]` is the registered `in_buf_valid_q` and may still reflect its
  pre-reset value until the next rising edge; it is cleared by the reset edge.
- A reset pulse between rising edges only masks the combinational handshakes;
  it does **not** clear synchronous state. Resetting a partial frame or
  discarding queued results requires `rst_n == 0` across a rising clock edge.
- After a reset edge, the wrapper is idle: `wr_idx_q == 0`, `rd_idx_q == 0`,
  `in_buf_valid_q == 0`, `wr_ready` returns high when `rst_n && ena`, and no
  ghost result from before the reset can appear.

## 6. Capacity and the six-frame serial-host saturation limit

The frozen configuration is `FIFO_DEPTH = 4`. The core has a two-stage
compute pipeline and a four-entry output FIFO; the wrapper adds one 64-bit
registered input holding buffer.

**Host-reachable maximum in flight = six accepted frames.** This is a frozen
D-09-A4 contract truth and must be stated in any tapeout, software, or
verification claim: **at most six simultaneously accepted 8-byte frames** can
be outstanding when the host stops reading (`rd_en == 0`) at `FIFO_DEPTH = 4`.

At the measured saturation point the occupancy is exactly:

| Storage | Frames | Evidence |
| --- | ---: | --- |
| Core output FIFO (`u_output_fifo.count`) | 4 | `FIFO = 4` |
| Core stage 2 (`stage2_valid`) | 1 | `Stage2 = 1` |
| Core stage 1 (`stage1_valid`) | 0 | `Stage1 = 0` |
| Wrapper input holding register (`in_buf_valid_q`) | 1 | `in_buf = 1` |
| Core `advance` | 0 | core stalled |
| Host `wr_ready` | 0 | seventh frame refused |

**Total = 4 + 1 + 0 + 1 = 6 frames.** The seventh offered frame is refused
(`wr_ready == 0`) until the host reads results and frees space.

The theoretical seventh slot that would sum `FIFO(4) + Stage2(1) +
Stage1(1) + in_buf(1)` is **not host-reachable** through this serial
`uio` handshake. A frame needs eight accepted byte writes; while
`in_buf_valid_q == 1`, `wr_ready == 0`, so the host must wait for the core to
take the buffer and then spend at least eight more cycles filling the next
one. The core consumes its stages between those slow frame arrivals. When the
FIFO finally fills, the pending frame is taken into stage 2 and the next
serial frame sits in `in_buf_q`, but stage 1 has already emptied and is never
presented with another complete frame before the core stalls. Do not claim
seven simultaneously accepted frames.

The wrapper scoreboard used in Phase 6B enqueues on the eighth accepted write
byte (so the input holding buffer is included in the pin-level outstanding
count) and rejects any accounting above six frames. After saturation is
drained, the wrapper returns to `wr_ready == 1` and accepts new frames in the
same order.

## 7. Host obligations and valid sampling

- Count a DUT write byte only when `wr_en && wr_ready` is sampled high at a
  rising edge with `rst_n == 1`.
- Count a DUT read byte only when `rd_en && rd_valid` is sampled high at a
  rising edge with `rst_n == 1`.
- Sample `uo_out` only when `rd_valid` is high (and for a transfer, when
  `rd_en && rd_valid`); do not treat `uo_out` as valid when `core_out_valid`
  is not exposed and `rd_valid` is low.
- `uio_in[7:2]` are reserved and ignored; do not assign them a function.
- A host may hold or withdraw an unaccepted write/read request. Only the
  handshake conditions above advance wrapper state.
- If a host observes `wr_ready == 0` (busy input buffer) or `rd_valid == 0`
  (no result), it must not count or consume a byte.

## 8. Frozen D-09-A4 decision record and change control

D-09-A4, as approved by the owner after Phase 6A independent review, freezes:

1. **Variant A only** — a pure 8-bit synchronous byte bridge with **no BIST**.
   Variant B is not part of this contract.
2. **`ena`-qualified ready/valid** — `wr_ready = rst_n && ena &&
   !in_buf_valid_q` and `rd_valid = rst_n && ena && core_out_valid`.
3. **Constant `uio_oe = 8'b1111_1100`** on every cycle, including reset and
   `ena == 0`.
4. **X-safe bitwise-AND output mask** — `uo_out = selected_byte &
   {8{core_out_valid}}`.
5. **`FIFO_DEPTH = 4`** and the measured **six-frame serial-host saturation
   limit** documented in §6.

**D-10 (process, tile geometry, clock/budget) — APPROVED and FROZEN as H-03.**
The owner approved D-10 on the H-03 configuration:

- Primary target: IHP SG13G2 1x2 at `CLOCK_PERIOD=20 ns` (50 MHz), Variant A +
  `FIFO_DEPTH=4`.
- Backup: SKY130 HD 1x2 is an un-frozen fallback only; its slow-corner
  max-slew warnings remain open, so it must not be promoted to primary without
  resolving and re-hardening them.
- H-03 process overrides: `PL_RESIZER_HOLD_SLACK_MARGIN=0.3`,
  `GRT_RESIZER_HOLD_SLACK_MARGIN=0.25`, `PL_TARGET_DENSITY_PCT=60`.
- Validated provenance: hardening run
  [#53237875009](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53237875009),
  OpenSTA stress-sweep run
  [#53239465924](https://github.com/Wenda-Lou/RTL_Agent_Accelerator/actions/runs/53239465924),
  GDS SHA-256
  `0598dfb6d6a6e004830b37769dd009103c8c7985f4ce16976e552ca294fd8f3a`.
  H-03 final instance utilization is 86.2839%, Setup WS +7.031452 ns
  (`nom_slow_1p08V_125C`), Hold WS +0.324308 ns (`nom_fast_1p32V_m40C`), with
  485 hold buffers, zero max-slew/cap/fanout violations, zero route/Magic DRC,
  Netgen LVS PASS, and zero antenna violations.
- Bracketed search: B-02 `0.10/0.05` PASS (80.74% utilization, Hold +0.1198 ns);
  H-03 `0.30/0.25` PASS (86.28%, Hold +0.3243 ns, selected); H-04 `0.40/0.35`
  signoff-clean but 87.97% utilization (>87% ceiling); H-01 `0.50/0.45` FAIL
  (`DPL-0033`, 707 hold buffers). The full closure record is in
  [PHASE6A_FEASIBILITY_REPORT.md](PHASE6A_FEASIBILITY_REPORT.md).

D-10 is frozen without changing the D-09-A4 24-pin contract. The following
items remain outside this document's freeze:

- Any additional board-level or shuttle integration behavior outside the
  24-pin wrapper contract.

Any change to the pin map, byte order, status-bit equations, `ena`/`rst_n`
semantics, output mask, FIFO depth, or capacity claim is a new revision of
this contract. It requires a new D-09 decision, fresh pin-level DV evidence,
and updated formal proofs before it can be called frozen.

## 9. Verification traceability

| Contract area | Pin-level DV (Phase 6B) | Wrapper formal (Phase 6B) |
| --- | --- | --- |
| 24-pin map, constant `uio_oe`, status pins | Every cycle of all directed/random tests checks `uio_oe == 8'hFC`, `uio_out[1:0] == 0`, ready/valid masking and status equations | `A01`–`A08`, `A25`–`A26c` |
| Write byte order and 8-byte acceptance | Directed arithmetic/interior cases and 10,400 completed random frames | `A09`–`A12c`, `A09b` |
| Busy write rejection and four/six-frame capacity | Busy-write and six-frame saturation directed tests, scoreboard capacity six | `A20`, `A21` and cover `C12`/`C13` |
| Arithmetic extrema and sign-extended byte 2 | `-65024` → `00 02 FF`, `+65536` → `00 00 01`, plus `-128` sign-extension checks | `A26a`–`A26c` slice/sign-extension assertions |
| `ena` isolation and resume | Directed `ena==0` isolation with internally valid pending result and partial write | `A04`, `A05`, `A19`, `A20` |
| Synchronous reset and mid-frame discard | Reset after every partial count 1…7, then clean frame and no ghost result | `A16`–`A18` and covers `C11`, `C14`, `C15` |
| Output backpressure and ordered delivery | Random read backpressure and scoreboard FIFO-order checking; directed drain in order | `A15`/`A15b`, covers `C08`, and core Phase 3A proofs |

The measured Phase 6B evidence is in
[`reports/asic/phase6b/results.json`](../reports/asic/phase6b/results.json);
the human report is
[`docs/PHASE6B_WRAPPER_REPORT.md`](PHASE6B_WRAPPER_REPORT.md). This contract
and the promoted wrapper are subject to the repository's protected-baseline
and frozen-RTL rules.
