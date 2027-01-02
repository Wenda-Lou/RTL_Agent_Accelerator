#!/usr/bin/env python3
"""Host-side UART verification client for SiliconPilot-V on ZCU102 (Option B).

Drives the untouched tt_um_wenda_siliconpilot (D-09-A4) via the PL UART bridge
and checks every transaction against the independent golden model in
reference/siliconpilot_ref/model.py.

Usage:
  pip install pyserial
  python fpga/zcu102/host_test_zcu102.py --port COM5 --baud 115200 --random-frames 1000
"""

from __future__ import annotations

import argparse
import collections
import random
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "reference"))

from siliconpilot_ref.model import dot_product  # noqa: E402

try:
    import serial  # type: ignore
except ImportError as exc:
    raise SystemExit("pyserial is required: pip install pyserial") from exc


def to_s8(val: int) -> int:
    val &= 0xFF
    return val - 256 if val >= 128 else val


def pack_frame_bytes(xs: list[int], ws: list[int]) -> list[int]:
    return [v & 0xFF for v in xs] + [v & 0xFF for v in ws]


def sign_ext_24(val: int) -> int:
    val &= 0xFFFFFF
    return val - (1 << 24) if (val & 0x800000) else val


class ZCU102Bridge:
    def __init__(self, port: str, baud: int, timeout: float = 2.0) -> None:
        self.ser = serial.Serial(port=port, baudrate=baud, timeout=timeout)
        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()

    def close(self) -> None:
        self.ser.close()

    def _xfer(self, b0: int, b1: int, b2: int) -> tuple[int, int, int]:
        self.ser.write(bytes([b0 & 0xFF, b1 & 0xFF, b2 & 0xFF]))
        resp = self.ser.read(3)
        if len(resp) != 3:
            raise RuntimeError(f"UART timeout: sent ({b0:#x},{b1:#x},{b2:#x}), got {len(resp)} bytes")
        return resp[0], resp[1], resp[2]

    def ping(self) -> tuple[int, int]:
        op, uio_oe, ctrl = self._xfer(0x03, 0x00, 0x00)
        if op != 0x5A:
            raise RuntimeError(f"Bad PING reply opcode: {op:#x}")
        return uio_oe, ctrl

    def set_ctrl(self, rst_n: int, ena: int) -> tuple[int, int]:
        ctrl = (rst_n & 1) | ((ena & 1) << 1)
        op, uo, uio = self._xfer(0x02, ctrl, 0x00)
        if op != 0xA2:
            raise RuntimeError(f"Bad SET_CTRL reply opcode: {op:#x}")
        return uo, uio

    def reset_pulse(self, cycles: int = 4) -> tuple[int, int]:
        op, uo, uio = self._xfer(0x04, max(1, min(255, cycles)), 0x00)
        if op != 0xA4:
            raise RuntimeError(f"Bad RESET_PULSE reply opcode: {op:#x}")
        return uo, uio

    def step(self, ui_in: int, wr_en: int, rd_en: int, reserved: int = 0) -> tuple[int, int]:
        uio_in = (wr_en & 1) | ((rd_en & 1) << 1) | ((reserved & 0x3F) << 2)
        op, uo, uio = self._xfer(0x01, ui_in, uio_in)
        if op != 0x01:
            raise RuntimeError(f"Bad STEP reply opcode: {op:#x}")
        return uo, uio


def write_frame(br: ZCU102Bridge, xs: list[int], ws: list[int], rng: random.Random | None = None) -> None:
    for byte in pack_frame_bytes(xs, ws):
        while True:
            _, uio = br.set_ctrl(1, 1)
            wr_ready = (uio >> 2) & 1
            if wr_ready:
                break
            br.step(0xA5, 0, 0, rng.randrange(64) if rng else 0)
        br.step(byte, 1, 0, rng.randrange(64) if rng else 0)


def read_frame(br: ZCU102Bridge, rng: random.Random | None = None) -> int:
    raw = []
    while len(raw) < 3:
        uo, uio = br.set_ctrl(1, 1)
        rd_valid = (uio >> 3) & 1
        if rd_valid:
            raw.append(uo)
            br.step(0, 0, 1, rng.randrange(64) if rng else 0)
        else:
            br.step(0, 0, 0, rng.randrange(64) if rng else 0)
    return sign_ext_24(raw[0] | (raw[1] << 8) | (raw[2] << 16))


def run_directed(br: ZCU102Bridge) -> None:
    print("[1/5] PING & constant uio_oe == 0xFC ...")
    uio_oe, _ = br.ping()
    assert uio_oe == 0xFC, f"Expected uio_oe=0xFC, got {uio_oe:#x}"

    print("[2/5] Reset + arithmetic extremes ...")
    br.reset_pulse(4)
    vectors = [
        ([-128, -128, -128, -128], [-128, -128, -128, -128]),  # +65536
        ([-128, -128, -128, -128], [127, 127, 127, 127]),      # -65024
        ([-128, 0, 0, 0], [1, 0, 0, 0]),                       # -128
        ([0, 0, 0, 0], [0, 0, 0, 0]),                          # 0
        ([127, -128, 5, -7], [127, 127, -12, 3]),
    ]
    for xs, ws in vectors:
        exp = dot_product(xs, ws)
        write_frame(br, xs, ws)
        got = read_frame(br)
        assert got == exp, f"Mismatch for {xs}.{ws}: got {got}, expected {exp}"
    print(f"      PASS ({len(vectors)}/{len(vectors)} vectors)")

    print("[3/5] Mid-frame synchronous reset (1..7 bytes) ...")
    for partial in range(1, 8):
        br.reset_pulse(4)
        for i in range(partial):
            br.step(0x55 + i, 1, 0)
        br.reset_pulse(4)
        xs, ws = [partial, 2, 3, 4], [1, 1, 1, 1]
        write_frame(br, xs, ws)
        got = read_frame(br)
        exp = dot_product(xs, ws)
        assert got == exp, f"Post-reset mismatch at partial={partial}: got {got}, exp {exp}"
    print("      PASS (7/7 partial lengths)")

    print("[4/5] ena == 0 isolation ...")
    br.reset_pulse(4)
    xs, ws = [10, 20, 30, 40], [1, 2, 3, 4]
    write_frame(br, xs, ws)
    # Wait until rd_valid asserts.
    for _ in range(12):
        _, uio = br.step(0, 0, 0)
        if (uio >> 3) & 1:
            break
    _, uio = br.set_ctrl(1, 0)
    assert ((uio >> 2) & 1) == 0 and ((uio >> 3) & 1) == 0, f"Handshake not masked while ena=0: {uio:#x}"
    for _ in range(4):
        _, uio = br.step(0xAA, 1, 1)
        assert ((uio >> 2) & 1) == 0 and ((uio >> 3) & 1) == 0
    br.set_ctrl(1, 1)
    got = read_frame(br)
    exp = dot_product(xs, ws)
    assert got == exp, f"ena resume mismatch: got {got}, exp {exp}"
    print("      PASS")

    print("[5/5] Six-frame saturation & 7th-frame refusal ...")
    br.reset_pulse(4)
    sat_vecs = [
        ([1, 2, 3, 4], [5, 6, 7, 8]),
        ([10, -2, 4, 1], [1, -3, 2, 4]),
        ([-128, -128, -128, -128], [127, 127, 127, 127]),
        ([-128, -128, -128, -128], [-128, -128, -128, -128]),
        ([-128, 0, 0, 0], [1, 0, 0, 0]),
        ([127, 0, 0, 0], [127, 0, 0, 0]),
    ]
    for idx, (xs, ws) in enumerate(sat_vecs, start=1):
        write_frame(br, xs, ws)
        if idx < 6:
            # Give core a cycle to accept the completed buffer into FIFO.
            br.step(0, 0, 0)
    # 7th frame must be refused (wr_ready == 0).
    for _ in range(6):
        _, uio = br.step(0xA5, 1, 0)
        assert ((uio >> 2) & 1) == 0, f"Expected wr_ready=0 at 6-frame saturation, got uio={uio:#x}"
    for xs, ws in sat_vecs:
        got = read_frame(br)
        exp = dot_product(xs, ws)
        assert got == exp, f"Saturation drain mismatch: got {got}, exp {exp}"
    print("      PASS (6 accepted, 7th refused, drained in FIFO order)")


def run_random(br: ZCU102Bridge, num_frames: int, seed: int) -> None:
    print(f"[RAND] Running {num_frames} random frames (seed={seed}) ...")
    rng = random.Random(seed)
    br.reset_pulse(4)
    q: collections.deque[int] = collections.deque()
    cur_bytes: list[int] = []
    cur_rd: list[int] = []
    sent = 0
    done = 0

    while done < num_frames:
        uo_before, uio = br.set_ctrl(1, 1)
        wr_ready = (uio >> 2) & 1
        rd_valid = (uio >> 3) & 1

        do_wr = 1 if (sent < num_frames and len(q) < 6 and rng.random() < 0.75) else 0
        do_rd = 1 if (rng.random() < 0.55) else 0
        next_byte = rng.randrange(256)

        br.step(next_byte, do_wr, do_rd, rng.randrange(64))

        if do_wr and wr_ready:
            cur_bytes.append(next_byte)
            if len(cur_bytes) == 8:
                xs = [to_s8(b) for b in cur_bytes[:4]]
                ws = [to_s8(b) for b in cur_bytes[4:]]
                q.append(dot_product(xs, ws))
                cur_bytes.clear()
                sent += 1

        if do_rd and rd_valid:
            cur_rd.append(uo_before)
            if len(cur_rd) == 3:
                got = sign_ext_24(cur_rd[0] | (cur_rd[1] << 8) | (cur_rd[2] << 16))
                exp = q.popleft()
                assert got == exp, f"Random frame {done} mismatch: got {got}, exp {exp}"
                cur_rd.clear()
                done += 1

    print(f"       PASS ({done}/{num_frames} frames matched golden model)")


def main() -> int:
    parser = argparse.ArgumentParser(description="ZCU102 UART host test for SiliconPilot-V")
    parser.add_argument("--port", required=True, help="Serial port (e.g. COM5 or /dev/ttyUSB2)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--random-frames", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20270102)
    args = parser.parse_args()

    br = ZCU102Bridge(args.port, args.baud)
    try:
        run_directed(br)
        if args.random_frames > 0:
            run_random(br, args.random_frames, args.seed)
    finally:
        br.close()
    print("ALL ZCU102 HARDWARE TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
