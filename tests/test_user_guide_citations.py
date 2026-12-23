"""The user guide's line citations resolve to the lines its claims describe.

`docs/user-guide.md` quotes source lines by number. The guide is prose, so nothing else notices
when an asset shifts a cited line upward; this guard pins the citations the guide still depends on
and fails when the guide points at a stale line or the cited line changes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "user-guide.md"

CITED_LINES = {
    ("README.md", 5): "Release: v2026.11.16",
    ("README.md", 7): "all features require real PiDog hardware",
    ("pyproject.toml", 7): 'version = "2026.11.16"',
    ("pyproject.toml", 15): 'requires-python = ">=3.11,<3.14"',
    ("pyproject.toml", 22): 'dependencies = ["json5", "aiohttp>=3.9,<4"]',
    ("pyproject.toml", 40): 'houndmind = "houndmind_ai.main:main"',
    ("src/houndmind_ai/main.py", 225): '"--config"',
    ("src/houndmind_ai/main.py", 231): '"--dry-run"',
    ("src/houndmind_ai/main.py", 243): "raise SystemExit(2)",
    ("src/houndmind_ai/main.py", 272): "raise SystemExit(3)",
    ("docs/INSTALL.md", 183): "Optional flags:",
    ("docs/INSTALL.md", 200): "RUN_I2SAMP=1",
    ("docs/FEATURES_GUIDE.md", 1076): "9 MB an hour",
    ("docs/LOGGING.md", 22): "9 MB/hour at 10 Hz",
}

GUIDE_CITATIONS = [
    "`README.md:5`",
    "`README.md:7`",
    "`pyproject.toml:15`",
    "`pyproject.toml:22`",
    "`pyproject.toml:24-37`",
    "`pyproject.toml:40`",
    "`docs/INSTALL.md:183-196`",
    "`docs/INSTALL.md:200`",
    "`docs/FEATURES_GUIDE.md:1076`",
    "`main.py:225,231`",
    "`main.py:243`",
    "`main.py:272`",
    "`src/houndmind_ai/main.py:225,231`",
    "`src/houndmind_ai/main.py:243`",
    "`src/houndmind_ai/main.py:272`",
]

STALE_CITATIONS = [
    "`README.md:3`",
    "`pyproject.toml:13`",
    "`pyproject.toml:20`",
    "`pyproject.toml:23-34`",
    "`pyproject.toml:38`",
    "`main.py:216,222`",
    "`main.py:234`",
    "`main.py:263`",
    "`src/houndmind_ai/main.py:216,222`",
    "`src/houndmind_ai/main.py:234`",
    "`src/houndmind_ai/main.py:263`",
    "`docs/INSTALL.md:162-198`",
    "`docs/INSTALL.md:188`",
    "`docs/FEATURES_GUIDE.md:1010`",
]


def test_cited_lines_still_contain_their_claims() -> None:
    problems: list[str] = []
    for (relative, number), expected in CITED_LINES.items():
        lines = (ROOT / relative).read_text(encoding="utf-8").splitlines()
        if number > len(lines) or expected not in lines[number - 1]:
            found = lines[number - 1].strip() if number <= len(lines) else "(past EOF)"
            problems.append(f"{relative}:{number} expected {expected!r}, found {found!r}")
    assert problems == [], "; ".join(problems)


def test_guide_cites_the_corrected_lines() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    missing = [citation for citation in GUIDE_CITATIONS if citation not in guide]
    assert missing == [], f"user guide lost corrected citation(s): {missing}"


def test_guide_drops_the_stale_citations() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    stale = [citation for citation in STALE_CITATIONS if citation in guide]
    assert stale == [], f"user guide still cites stale line(s): {stale}"
