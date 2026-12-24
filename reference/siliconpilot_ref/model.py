"""Pure-Python reference model for the approved SiliconPilot-V contract.

This model is intentionally written as ordinary exact integer arithmetic. It
does not mirror the RTL pipeline, adder-tree widths, or signal timing.
"""

from __future__ import annotations

from collections.abc import Sequence

LANES = 4
INT8_MIN = -128
INT8_MAX = 127
INT18_MIN = -(1 << 17)
INT18_MAX = (1 << 17) - 1
INT18_MASK = (1 << 18) - 1
INPUT_MASK = (1 << 64) - 1

# Mathematical consequences of four exact signed INT8 products.
DOT_PRODUCT_MIN = -65024
DOT_PRODUCT_MAX = 65536


def _require_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    return value


def _require_operand_vector(values: object, name: str) -> tuple[int, ...]:
    if isinstance(values, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a sequence of integers, not {type(values).__name__}")
    if not isinstance(values, Sequence):
        raise TypeError(f"{name} must be a sequence")
    if len(values) != LANES:
        raise ValueError(f"{name} must contain exactly {LANES} operands; got {len(values)}")

    normalized: list[int] = []
    for index, value in enumerate(values):
        operand = _require_int(value, f"{name}[{index}]")
        if not INT8_MIN <= operand <= INT8_MAX:
            raise ValueError(
                f"{name}[{index}]={operand} is outside signed INT8 range "
                f"[{INT8_MIN}, {INT8_MAX}]"
            )
        normalized.append(operand)
    return tuple(normalized)


def encode_int8(value: int) -> int:
    """Encode a signed INT8 value as its unsigned 8-bit two's-complement pattern."""
    value = _require_int(value, "value")
    if not INT8_MIN <= value <= INT8_MAX:
        raise ValueError(f"INT8 value {value} is outside [{INT8_MIN}, {INT8_MAX}]")
    return value & 0xFF


def decode_int8(bits: int) -> int:
    """Decode an unsigned 8-bit pattern as a signed two's-complement INT8 value."""
    bits = _require_int(bits, "bits")
    if not 0 <= bits <= 0xFF:
        raise ValueError(f"8-bit pattern {bits} is outside [0, 255]")
    return bits - 0x100 if bits & 0x80 else bits


def encode_int18(value: int) -> int:
    """Encode a signed 18-bit value as its unsigned 18-bit two's-complement pattern."""
    value = _require_int(value, "value")
    if not INT18_MIN <= value <= INT18_MAX:
        raise ValueError(f"INT18 value {value} is outside [{INT18_MIN}, {INT18_MAX}]")
    return value & INT18_MASK


def decode_int18(bits: int) -> int:
    """Decode an unsigned 18-bit pattern as a signed two's-complement value."""
    bits = _require_int(bits, "bits")
    if not 0 <= bits <= INT18_MASK:
        raise ValueError(f"18-bit pattern {bits} is outside [0, {INT18_MASK}]")
    return bits - (1 << 18) if bits & (1 << 17) else bits


def pack_input(
    activations: Sequence[int], weights: Sequence[int]
) -> int:
    """Pack four signed activations and four signed weights into one 64-bit word.

    Activation lane ``i`` occupies bits ``8*i +: 8`` and weight lane ``i``
    occupies bits ``32 + 8*i +: 8``.
    """
    x = _require_operand_vector(activations, "activations")
    w = _require_operand_vector(weights, "weights")
    word = 0
    for index in range(LANES):
        word |= encode_int8(x[index]) << (8 * index)
        word |= encode_int8(w[index]) << (32 + 8 * index)
    return word


def unpack_input(word: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Decode a valid 64-bit packed word into signed activation and weight tuples."""
    word = _require_int(word, "word")
    if not 0 <= word <= INPUT_MASK:
        raise ValueError(f"packed input {word} is outside 64-bit unsigned range")

    activations = tuple(
        decode_int8((word >> (8 * index)) & 0xFF) for index in range(LANES)
    )
    weights = tuple(
        decode_int8((word >> (32 + 8 * index)) & 0xFF) for index in range(LANES)
    )
    return activations, weights


def dot_product(activations: Sequence[int], weights: Sequence[int]) -> int:
    """Return the exact mathematical four-lane dot product as a Python int."""
    x = _require_operand_vector(activations, "activations")
    w = _require_operand_vector(weights, "weights")
    result = sum(x[index] * w[index] for index in range(LANES))
    if not DOT_PRODUCT_MIN <= result <= DOT_PRODUCT_MAX:
        raise AssertionError(
            f"internal model error: result {result} outside mathematical range"
        )
    return result


def dot_product_from_word(word: int) -> int:
    """Decode a 64-bit packed input and return its exact signed dot product."""
    activations, weights = unpack_input(word)
    return dot_product(activations, weights)
