"""Independent, bit-accurate Python reference model for SiliconPilot-V."""

from .model import (
    DOT_PRODUCT_MAX,
    DOT_PRODUCT_MIN,
    INT8_MAX,
    INT8_MIN,
    LANES,
    decode_int8,
    decode_int18,
    dot_product,
    dot_product_from_word,
    encode_int8,
    encode_int18,
    pack_input,
    unpack_input,
)

__all__ = [
    "DOT_PRODUCT_MAX",
    "DOT_PRODUCT_MIN",
    "INT8_MAX",
    "INT8_MIN",
    "LANES",
    "decode_int8",
    "decode_int18",
    "dot_product",
    "dot_product_from_word",
    "encode_int8",
    "encode_int18",
    "pack_input",
    "unpack_input",
]
