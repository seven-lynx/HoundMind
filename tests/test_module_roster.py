"""The shipped module roster in the docs is the roster the runtime builds.

`main.dry_run` reports each module's enabled flag from its registry status; the docs state the
same roster by hand. These guards derive the total and both sets from the shipped config and
`build_modules`, so a module added, removed or flipped in `config/settings.jsonc` fails the pages
that name the roster.
"""

from __future__ import annotations

import re
from pathlib import Path

from houndmind_ai.core.config import load_config
from houndmind_ai.hal.fake import FakeDogHAL
from houndmind_ai.main import dry_run

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "docs" / "INSTALL.md"
MODULE_NAME = re.compile(r"`([a-z][a-z0-9_]*)`")


def roster() -> tuple[list[str], list[str]]:
    """The shipped runtime's enabled and disabled module names, sorted."""
    rows = dry_run(load_config(), hal=FakeDogHAL())
    enabled = sorted(row["name"] for row in rows if row["enabled"])
    disabled = sorted(row["name"] for row in rows if not row["enabled"])
    return enabled, disabled


def install_section() -> str:
    """The `## What ships enabled` section, up to the next level-two heading."""
    text = INSTALL.read_text(encoding="utf-8")
    marker = "## What ships enabled"
    start = text.index(marker)
    end = text.index("\n## ", start + len(marker))
    return text[start:end]


def table_row(section: str, label: str) -> str:
    matches = [line for line in section.splitlines() if line.startswith(f"| **{label}** |")]
    assert len(matches) == 1, f"docs/INSTALL.md needs one {label} row"
    return matches[0]


def test_install_states_the_shipped_module_count() -> None:
    enabled, disabled = roster()
    section = install_section()
    expected = f"**{len(enabled)} of the {len(enabled) + len(disabled)} modules**"
    assert expected in section, (
        f"docs/INSTALL.md ships-enabled count is not {expected}; the runtime roster says so"
    )


def test_install_on_and_off_rows_match_the_runtime_roster() -> None:
    enabled, disabled = roster()
    section = install_section()
    on_row = table_row(section, "On")
    off_row = table_row(section, "Off")
    assert sorted(MODULE_NAME.findall(on_row)) == enabled, (
        "docs/INSTALL.md On row does not name the modules the shipped config enables"
    )
    assert sorted(MODULE_NAME.findall(off_row)) == disabled, (
        "docs/INSTALL.md Off row does not name the modules the shipped config disables"
    )
