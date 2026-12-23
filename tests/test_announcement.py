"""RR-29: the draft release announcement exists, is indexed, and points at real files.

The version in the draft is read from `pyproject.toml` in the test, so a release bump that leaves
the announcement behind fails here rather than shipping a stale number.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "ANNOUNCEMENT.md"
INDEX = ROOT / "docs" / "README.md"
PYPROJECT = ROOT / "pyproject.toml"


def test_the_announcement_is_indexed_and_names_the_version_and_licence() -> None:
    text = DOC.read_text(encoding="utf-8")
    index = INDEX.read_text(encoding="utf-8")
    version = str(tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"])
    assert re.search(r"^Status:\s*\*\*reference\*\*", text, re.MULTILINE)
    assert "ANNOUNCEMENT.md" in index
    assert version in text, f"announcement does not name the tree's version {version}"
    assert "GPL-3.0" in text
    assert "### Highlights" in text


def test_the_announcement_links_the_demo_reel_and_the_console_guide() -> None:
    text = DOC.read_text(encoding="utf-8")
    for target in ("art/demo.gif", "WEBAPP_GUIDE.md", "INSTALL.md", "../LICENSE"):
        assert f"]({target})" in text, f"announcement does not link {target}"
        assert (DOC.parent / target).exists(), f"announcement links a missing file: {target}"
    assert "About panel" in text
