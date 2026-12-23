"""RR-29: `docs/art/demo.gif` is a real multi-frame console reel, not a placeholder.

The reel is built from captures of the running console on the local bench harness, so the guard
parses the GIF blocks rather than trusting the extension or a byte count.
"""

from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIF = ROOT / "docs" / "art" / "demo.gif"
WIDTH = 800
HEIGHT = 540
MIN_BYTES = 100_000
MIN_FRAMES = 5


def _frames(data: bytes) -> tuple[int, int, int]:
    """Width, height and image-descriptor count of a GIF, or an assertion."""
    assert data[:6] in (b"GIF87a", b"GIF89a"), "demo.gif is not a GIF"
    width, height = struct.unpack("<HH", data[6:10])
    packed = data[10]
    at = 13
    if packed & 0x80:
        at += 3 * (2 ** ((packed & 0x07) + 1))
    frames = 0
    while at < len(data):
        marker = data[at]
        at += 1
        if marker == 0x3B:
            break
        assert marker in (0x21, 0x2C), f"unexpected GIF block 0x{marker:02x} at {at - 1}"
        if marker == 0x21:
            at += 1  # extension label
            while at < len(data):
                length = data[at]
                at += 1
                if length == 0:
                    break
                at += length
            continue
        # Image descriptor: left, top, width, height, packed, then LZW minimum code size and data.
        image_packed = data[at + 8]
        at += 9
        if image_packed & 0x80:
            at += 3 * (2 ** ((image_packed & 0x07) + 1))
        at += 1  # LZW minimum code size
        while at < len(data):
            length = data[at]
            at += 1
            if length == 0:
                break
            at += length
        frames += 1
    return width, height, frames


def test_the_demo_reel_is_a_looping_multi_frame_console_gif() -> None:
    data = GIF.read_bytes()
    assert len(data) >= MIN_BYTES, f"demo.gif is only {len(data)} bytes"
    width, height, frames = _frames(data)
    assert (width, height) == (WIDTH, HEIGHT), f"demo.gif is {width}x{height}"
    assert frames >= MIN_FRAMES, f"demo.gif has {frames} frame(s), expected at least {MIN_FRAMES}"
    assert b"NETSCAPE2.0" in data, "demo.gif does not loop"
