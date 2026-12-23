# RTL

This directory contains the approved Phase 1 synthesizable SystemVerilog
implementation of the four-lane signed INT8 streaming dot-product accelerator.
The normative behavior is [SPEC.md](../docs/SPEC.md); the rationale and
cycle-level explanation are in [ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## Modules

| File / module | Purpose |
| --- | --- |
| `sync_fifo.sv` (`sync_fifo`) | Reusable single-clock ready/valid FIFO with `DATA_WIDTH` and `DEPTH` parameters. It uses a register array with registered writes and a combinational read port, explicit pointer wrap, occupancy counting, and simultaneous push/pop support, including when full. |
| `int8_multiply_lanes.sv` (`int8_multiply_lanes`) | Combinational four-lane signed INT8 multiplier datapath. It extracts lane bytes, explicitly sign-extends each operand, and produces four signed 16-bit products. |
| `dot_product_add_tree.sv` (`dot_product_add_tree`) | Combinational balanced adder tree: sign-extends the four products to 17 bits, forms two signed 17-bit pair sums, then sign-extends and adds them to a signed 18-bit result. |
| `dot_product_top.sv` (`dot_product_top`) | Top-level streaming wrapper. It holds the two-stage pipeline registers and valid bits, implements the global stall and input-ready logic, and instantiates the output FIFO. |

## Top-level interface

`dot_product_top #(parameter int FIFO_DEPTH = 4)` exposes exactly:

```text
input  logic               clk
input  logic               rst_n
input  logic               in_valid
output logic               in_ready
input  logic [63:0]        in_data
output logic               out_valid
input  logic               out_ready
output logic signed [17:0] out_data
```

`in_data[8*i +: 8]` is signed activation `x[i]`; `in_data[32 + 8*i +: 8]` is
signed weight `w[i]`, for `i = 0..3`. The output is the exact signed
`x0*w0 + x1*w1 + x2*w2 + x3*w3`; no saturation or `tlast` is implemented.

## Major control signals in `dot_product_top`

- `advance = !stage2_valid || fifo_in_ready` enables both compute stages.
  When it is low, both stage valid registers and their data hold. `in_ready`
  is `rst_n && advance`, so it is independent of `in_valid` and masked during
  reset.
- `stage1_valid` qualifies the four registered product words. `stage2_valid`
  qualifies the registered 18-bit result word. Under advance, the old
  `stage1_valid` moves to `stage2_valid`; bubbles advance the same way.
- `fifo_in_ready` comes from the output FIFO. It accounts for free space and
  for the allowed full-FIFO push when a valid pop occurs on the same edge.
- `out_valid` and `out_ready` belong to the FIFO's independent output
  handshake. FIFO draining is not gated by the compute-stage advance signal.
- `rst_n` is active-low synchronous reset. At a rising edge with reset low,
  both pipeline valid bits and the FIFO pointers/occupancy clear. Handshake
  outputs are also masked low while reset is asserted.

See [verification/README.md](../verification/README.md) for the directed test
runner and [reports/phase1/README.md](../reports/phase1/README.md) for the
recorded evidence. No testbench or generated artifact belongs in `rtl/`.
