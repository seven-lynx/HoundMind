"""RR-26: the console's committed screenshots are real, current and reachable.

The PNGs under `docs/screenshots/` are captured from the real web console (its own static root
and control plane on loopback against the fake dog), one 1280x800 image per registered panel.
There is no browser in this suite; the guard reads the panel registry, the PNG headers and the
guide text, so it fails the moment a panel is added without an image, an image is replaced with
something that is not a 1280x800 PNG, or the gallery is unlinked.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "houndmind_ai" / "services" / "web"
SHOTS = ROOT / "docs" / "screenshots"
GUIDE = ROOT / "docs" / "WEBAPP_GUIDE.md"
INDEX = ROOT / "docs" / "README.md"
PANELS = WEB / "panels" / "index.js"

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WIDTH = 1280
HEIGHT = 800
MIN_BYTES = 20_000
# The fleet art baseline asks a UI surface for these two viewport captures beside the panels.
BASELINE = {"desktop": (1440, 900), "mobile": (390, 844)}


def panel_ids() -> list[str]:
    """The `id`s the panel registry exports, in rail order."""
    text = PANELS.read_text(encoding="utf-8")
    body = text.split("export const panels = [", 1)[1].split("];", 1)[0]
    return re.findall(r"^\s*([a-z][a-z0-9_]*),\s*$", body, re.MULTILINE)


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == PNG_SIGNATURE, f"{path.name} is not a PNG"
    assert data[12:16] == b"IHDR", f"{path.name} has no IHDR chunk"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def test_every_registered_panel_has_a_real_screenshot() -> None:
    ids = panel_ids()
    assert len(ids) >= 14, f"the panel registry lists only {len(ids)} panel(s): {ids}"
    problems: list[str] = []
    for name in ids:
        shot = SHOTS / f"{name}.png"
        if not shot.is_file():
            problems.append(f"missing {shot.name}")
            continue
        if shot.stat().st_size < MIN_BYTES:
            problems.append(f"{shot.name} is only {shot.stat().st_size} bytes (blank or placeholder?)")
        width, height = png_size(shot)
        if (width, height) != (WIDTH, HEIGHT):
            problems.append(f"{shot.name} is {width}x{height}, expected {WIDTH}x{HEIGHT}")
    assert problems == [], "; ".join(problems)


def test_no_orphan_screenshot_lacks_a_panel() -> None:
    ids = set(panel_ids()) | set(BASELINE)
    orphans = sorted(path.name for path in SHOTS.glob("*.png") if path.stem not in ids)
    assert orphans == [], f"screenshot with no registered panel: {orphans}"


def test_the_baseline_viewport_screenshots_exist_at_their_sizes() -> None:
    problems: list[str] = []
    for name, size in BASELINE.items():
        shot = SHOTS / f"{name}.png"
        if not shot.is_file():
            problems.append(f"missing {shot.name}")
            continue
        if shot.stat().st_size < MIN_BYTES:
            problems.append(f"{shot.name} is only {shot.stat().st_size} bytes (blank or placeholder?)")
        width, height = png_size(shot)
        if (width, height) != size:
            problems.append(f"{shot.name} is {width}x{height}, expected {size[0]}x{size[1]}")
    assert problems == [], "; ".join(problems)


def test_every_screenshot_is_linked_from_the_webapp_guide() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    missing = [name for name in panel_ids() if f"(screenshots/{name}.png)" not in guide]
    assert missing == [], f"panel screenshot(s) not linked from docs/WEBAPP_GUIDE.md: {missing}"
    assert "## 5. The panels" in guide, "docs/WEBAPP_GUIDE.md lost its panels section"


def test_the_baseline_viewport_shots_are_linked_from_the_webapp_guide() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    missing = [name for name in BASELINE if f"(screenshots/{name}.png)" not in guide]
    assert missing == [], f"baseline screenshot(s) not linked from docs/WEBAPP_GUIDE.md: {missing}"


def test_the_gallery_is_named_in_the_docs_index() -> None:
    index = INDEX.read_text(encoding="utf-8")
    assert "(screenshots/)" in index, "docs/README.md does not link the screenshots gallery"
    assert "WEBAPP_GUIDE.md" in index, "docs/README.md does not index the web console guide"
