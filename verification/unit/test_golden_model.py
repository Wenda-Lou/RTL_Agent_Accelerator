"""Unit tests for the independent pure-Python SiliconPilot-V golden model."""

from __future__ import annotations

import itertools

import pytest

from reference.siliconpilot_ref import (
    DOT_PRODUCT_MAX,
    DOT_PRODUCT_MIN,
    INT8_MAX,
    INT8_MIN,
    decode_int8,
    decode_int18,
    dot_product,
    dot_product_from_word,
    encode_int8,
    encode_int18,
    pack_input,
    unpack_input,
)


def test_zero_operands() -> None:
    assert dot_product([0, 0, 0, 0], [0, 0, 0, 0]) == 0
    assert dot_product_from_word(pack_input([0] * 4, [0] * 4)) == 0


def test_positive_operands() -> None:
    assert dot_product([1, 2, 3, 4], [5, 6, 7, 8]) == 70


def test_negative_operands() -> None:
    assert dot_product([-1, -2, -3, -4], [-5, -6, -7, -8]) == 70


def test_mixed_signs() -> None:
    assert dot_product([-1, -2, -3, -4], [5, -6, 7, -8]) == 18
    assert dot_product([-128, 127, -1, 64], [127, 127, -128, 127]) == 8129


def test_lane_ordering_and_known_packed_word() -> None:
    word = pack_input([1, 2, 3, 4], [5, 6, 7, 8])
    assert word == 0x0807060504030201
    assert unpack_input(word) == ((1, 2, 3, 4), (5, 6, 7, 8))
    assert dot_product_from_word(word) == 70

    for lane in range(4):
        x = [0, 0, 0, 0]
        w = [0, 0, 0, 0]
        x[lane] = lane + 1
        w[lane] = 5 + lane
        assert unpack_input(pack_input(x, w)) == (tuple(x), tuple(w))
        assert dot_product_from_word(pack_input(x, w)) == (lane + 1) * (5 + lane)


def test_lane_byte_positions() -> None:
    x = [-128, -127, -1, 127]
    w = [0, 1, 126, -2]
    word = pack_input(x, w)
    assert word.to_bytes(8, "little") == bytes(
        [0x80, 0x81, 0xFF, 0x7F, 0x00, 0x01, 0x7E, 0xFE]
    )
    assert unpack_input(word) == (tuple(x), tuple(w))


@pytest.mark.parametrize(
    ("value", "bits"),
    [
        (-128, 0x80),
        (-127, 0x81),
        (-1, 0xFF),
        (0, 0x00),
        (1, 0x01),
        (126, 0x7E),
        (127, 0x7F),
    ],
)
def test_signed_int8_encoding_boundaries(value: int, bits: int) -> None:
    assert encode_int8(value) == bits
    assert decode_int8(bits) == value


def test_signed_int8_round_trips_over_full_domain() -> None:
    for value in range(INT8_MIN, INT8_MAX + 1):
        bits = encode_int8(value)
        assert 0 <= bits <= 0xFF
        assert decode_int8(bits) == value
    assert [decode_int8(bits) for bits in range(256)] == (
        list(range(128)) + list(range(-128, 0))
    )


def test_signed_int18_encoding_boundaries() -> None:
    cases = [(-131072, 0x20000), (-1, 0x3FFFF), (0, 0x00000),
             (65536, 0x10000), (131071, 0x1FFFF)]
    for value, bits in cases:
        assert encode_int18(value) == bits
        assert decode_int18(bits) == value
    for value in range(-131072, 131072):
        assert decode_int18(encode_int18(value)) == value


def test_maximum_and_minimum_math_results() -> None:
    assert dot_product([-128] * 4, [-128] * 4) == 65536 == DOT_PRODUCT_MAX
    assert dot_product([-128] * 4, [127] * 4) == -65024 == DOT_PRODUCT_MIN
    assert decode_int18(encode_int18(65536)) == 65536
    assert decode_int18(encode_int18(-65024)) == -65024


def test_all_nine_operand_sign_combinations() -> None:
    representatives = {"negative": -7, "zero": 0, "positive": 9}
    for x_sign, w_sign in itertools.product(representatives, repeat=2):
        result = dot_product(
            [representatives[x_sign]] * 4, [representatives[w_sign]] * 4
        )
        product = representatives[x_sign] * representatives[w_sign]
        assert result == 4 * product


def test_cancellation_produces_zero() -> None:
    assert dot_product([1, -1, 1, -1], [1, 1, 1, 1]) == 0
    assert dot_product([-128, 127, -128, 127], [1, 1, 1, 1]) == -2


@pytest.mark.parametrize("bad_value", [-129, 128, 1000, -1000])
def test_invalid_operand_values(bad_value: int) -> None:
    with pytest.raises(ValueError):
        dot_product([bad_value, 0, 0, 0], [0, 0, 0, 0])
    with pytest.raises(ValueError):
        dot_product([0, 0, 0, 0], [0, 0, 0, bad_value])
    with pytest.raises(ValueError):
        pack_input([bad_value, 0, 0, 0], [0, 0, 0, 0])


@pytest.mark.parametrize("bad_value", [1.0, True, False, "1", None, [1], {"x": 1}])
def test_invalid_operand_types(bad_value: object) -> None:
    with pytest.raises(TypeError):
        dot_product([bad_value, 0, 0, 0], [0, 0, 0, 0])
    with pytest.raises(TypeError):
        pack_input([0, 0, 0, 0], [bad_value, 0, 0, 0])


@pytest.mark.parametrize("count", [0, 1, 3, 5, 8])
def test_invalid_operand_counts(count: int) -> None:
    with pytest.raises(ValueError):
        dot_product([0] * count, [0] * 4)
    with pytest.raises(ValueError):
        dot_product([0] * 4, [0] * count)
    with pytest.raises(ValueError):
        pack_input([0] * count, [0] * 4)


@pytest.mark.parametrize("bad_value", ["123", b"123", 1.5, True, None])
def test_invalid_operand_sequence_types(bad_value: object) -> None:
    with pytest.raises(TypeError):
        dot_product(bad_value, [0, 0, 0, 0])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        pack_input([0, 0, 0, 0], bad_value)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_word", [-1, 1 << 64, (1 << 64) + 1, 1.5, True, "0"])
def test_invalid_packed_inputs(bad_word: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        unpack_input(bad_word)  # type: ignore[arg-type]
    with pytest.raises((TypeError, ValueError)):
        dot_product_from_word(bad_word)  # type: ignore[arg-type]


def test_packing_round_trips() -> None:
    vectors = [
        ([0, 0, 0, 0], [0, 0, 0, 0]),
        ([1, -1, 127, -128], [2, -2, -128, 127]),
        ([-127, -126, 126, 1], [127, 0, -1, -128]),
        ([-128, -128, -128, -128], [127, 127, 127, 127]),
    ]
    for activations, weights in vectors:
        word = pack_input(activations, weights)
        assert 0 <= word < (1 << 64)
        assert unpack_input(word) == (tuple(activations), tuple(weights))
        assert dot_product_from_word(word) == dot_product(activations, weights)


def test_exhaustive_single_lane_int8_arithmetic_domain() -> None:
    """Exercise all 256 x 256 signed input pairs through encode, pack, and decode."""
    for x in range(INT8_MIN, INT8_MAX + 1):
        for w in range(INT8_MIN, INT8_MAX + 1):
            word = pack_input([x, 0, 0, 0], [w, 0, 0, 0])
            decoded_x, decoded_w = unpack_input(word)
            assert decoded_x == (x, 0, 0, 0)
            assert decoded_w == (w, 0, 0, 0)
            assert dot_product_from_word(word) == x * w
            assert -16256 <= x * w <= 16384


def test_int18_invalid_values() -> None:
    with pytest.raises(ValueError):
        encode_int18(1 << 17)
    with pytest.raises(ValueError):
        encode_int18(-(1 << 17) - 1)
    with pytest.raises(ValueError):
        decode_int18(-1)
    with pytest.raises(ValueError):
        decode_int18(1 << 18)
    with pytest.raises(TypeError):
        encode_int18(1.0)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        decode_int18(True)


def test_int8_invalid_values() -> None:
    with pytest.raises(ValueError):
        encode_int8(128)
    with pytest.raises(ValueError):
        encode_int8(-129)
    with pytest.raises(ValueError):
        decode_int8(-1)
    with pytest.raises(ValueError):
        decode_int8(256)
    with pytest.raises(TypeError):
        encode_int8(True)
    with pytest.raises(TypeError):
        decode_int8("0")  # type: ignore[arg-type]
