"""RR-29: the About panel reports the version and licence from `/meta`.

The two facts have one source - `GET /api/v1/meta` - so the panel cannot drift from the release or
from the licence the repository ships under. There is no browser in this suite, so the guard reads
the registry, the markup, the panel module, the contract row and the captured screenshot.
"""

from __future__ import annotations

import re
import struct
import tomllib
from pathlib import Path

from houndmind_ai.kernel.commands import CommandBus
from houndmind_ai.services.api import ControlPlane
from houndmind_ai.services.settings import ApiSettings

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "houndmind_ai" / "services" / "web"
GUIDE = ROOT / "docs" / "WEBAPP_GUIDE.md"
SHOT = ROOT / "docs" / "screenshots" / "about.png"
PYPROJECT = ROOT / "pyproject.toml"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class DummyContext:
    def __init__(self) -> None:
        self.data: dict = {"settings": {}, "module_statuses": {}, "trace_id": "trace123"}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def make_plane(tmp_path) -> ControlPlane:
    settings = ApiSettings(
        host="127.0.0.1",
        port=0,
        token_path=str(tmp_path / "api_token"),
        pairing_enabled=False,
    )
    return ControlPlane(DummyContext(), settings, CommandBus())


def test_meta_reports_the_pyproject_version_and_the_gpl_licence(tmp_path) -> None:
    expected = str(tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"])
    meta = make_plane(tmp_path).meta()
    assert meta["version"] == expected
    assert meta["license"] == "GPL-3.0"


def test_the_panel_is_registered_and_reads_meta() -> None:
    registry = (WEB / "panels" / "index.js").read_text(encoding="utf-8")
    assert 'from "./about.js"' in registry
    assert re.search(r"^\s*about,\s*$", registry, re.MULTILINE)
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'data-panel="about"' in html
    module = (WEB / "panels" / "about.js").read_text(encoding="utf-8")
    assert "meta.version" in module and "meta.license" in module
    assert 'label: "About"' in module


def test_the_guide_links_the_about_panel_and_its_screenshot() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    assert "### About" in guide
    assert "(screenshots/about.png)" in guide
    data = SHOT.read_bytes()
    assert data[:8] == PNG_SIGNATURE
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1280, 800)
    assert len(data) >= 20_000, f"about.png is only {len(data)} bytes"
