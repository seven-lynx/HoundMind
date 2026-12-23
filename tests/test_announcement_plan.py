"""RR-33: the release announcement plan names a first-days support owner and channels.

The plan is only useful to the next maintainer if the owner, window, channels and index row
cannot quietly disappear, so this guard pins them against `docs/ANNOUNCEMENT_PLAN.md`.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "ANNOUNCEMENT_PLAN.md"
INDEX = ROOT / "docs" / "README.md"


def test_the_announcement_plan_is_indexed_with_a_status_header() -> None:
    text = DOC.read_text(encoding="utf-8")
    index = INDEX.read_text(encoding="utf-8")
    assert "Status: **guide**" in text
    assert "](ANNOUNCEMENT_PLAN.md)" in index
    assert "(ANNOUNCEMENT_PLAN.md)" in index


def test_the_plan_names_the_support_owner_window_and_channels() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "seven-lynx" in text, "the first-days support owner is not named"
    assert "repository maintainer" in text
    assert "first 14 calendar days" in text, "the first-days support window is not named"
    assert "GitHub Issues" in text, "the public support channel is not named"
    assert "security advisory" in text, "the private security channel is not named"
    assert "SECURITY.md" in text


def test_the_plan_carries_the_announcement_sequence_and_correction_path() -> None:
    text = DOC.read_text(encoding="utf-8")
    for heading in (
        "## Who covers first-days support",
        "## Announcement sequence",
        "## Before announcing",
        "## Correction plan",
    ):
        assert heading in text, f"announcement plan lost its section: {heading}"
    assert "GPL-3.0" in text
    assert "[`RELEASE_GOALS.md`](RELEASE_GOALS.md)" in text
