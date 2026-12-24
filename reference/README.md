# Reference model

This directory contains the independent, bit-accurate Python reference model
for the approved Phase 1 hardware contract.

## Implementation

The model is the package [`siliconpilot_ref`](siliconpilot_ref/model.py). It
uses ordinary Python integer arithmetic and does not import or inspect RTL,
reuse RTL bit-width helpers, or mirror the pipeline/adder-tree implementation.

Public operations:

- `encode_int8(value)` / `decode_int8(bits)` — signed 8-bit two's complement
  encoding and decoding;
- `pack_input(activations, weights)` — validates four signed INT8 activations
  and four signed INT8 weights and packs them into one 64-bit word;
- `unpack_input(word)` — validates a 64-bit packed word and returns the signed
  activation and weight tuples;
- `dot_product(activations, weights)` — exact mathematical sum of four
  products;
- `dot_product_from_word(word)` — decode a packed input and compute the exact
  result; and
- `encode_int18(value)` / `decode_int18(bits)` — signed 18-bit output
  encoding and decoding.

The accepted input word must be an integer in `[0, 2**64 - 1]`; operands must
be integers (booleans are rejected) in `[-128, 127]`, with exactly four
activations and four weights. The exact result range is `[-65024, 65536]`.

Example:

```python
from reference.siliconpilot_ref import dot_product, pack_input, unpack_input

word = pack_input([1, 2, 3, 4], [5, 6, 7, 8])
assert word == 0x0807060504030201
assert unpack_input(word) == ((1, 2, 3, 4), (5, 6, 7, 8))
assert dot_product([1, 2, 3, 4], [5, 6, 7, 8]) == 70
```

## Tests

[`verification/unit/test_golden_model.py`](../verification/unit/test_golden_model.py)
contains 49 passing tests. They cover zero, positive, negative and mixed-sign
vectors, lane ordering, signed encoding boundaries, full int8/int18 round
trips, maximum/minimum results, invalid operand values/types/counts, invalid
packed inputs, packing round trips, and an exhaustive `256 x 256` single-lane
INT8 arithmetic sweep.

The cocotb scoreboard uses this model for expected values derived from actual
accepted input handshakes. The model is not an RTL implementation and does not
predict pipeline timing or internal states. Phase 2 results and limits are in
[`docs/PHASE2_REPORT.md`](../docs/PHASE2_REPORT.md).
