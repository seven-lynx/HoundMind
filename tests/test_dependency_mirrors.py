"""The `requirements*.txt` mirrors against the extras they mirror.

`40-delivery.md` calls these files pinned mirrors for installs that bypass extras, which is only
true while they agree. They did not: `requirements.txt` was missing `pyttsx3` and `vosk` (#127), so
an install that followed it got a voice stack that could neither speak nor listen, and
`requirements-dev.txt` carried a bare `ruff` against the exact pin `pyproject.toml` keeps on
purpose. Nothing tested either, which is why both drifted unnoticed.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# `name[extras]>=1.2` -> `name`. The spec suffix is stripped on purpose: this compares which
# packages a mirror carries, not which versions, except for the one pin `test_the_ruff_pin` names.
_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


def _extras() -> dict[str, list[str]]:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        project = tomllib.load(handle)["project"]
    return project["optional-dependencies"]


def _mirror(name: str) -> list[str]:
    """The requirement lines of one mirror, comments and blank lines removed."""
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def _names(specs: list[str]) -> set[str]:
    """Normalised package names: `SpeechRecognition` and `speech-recognition` are one package."""
    names: set[str] = set()
    for spec in specs:
        match = _NAME.match(spec)
        assert match, f"{spec!r} does not start with a package name"
        names.add(re.sub(r"[-_.]+", "-", match.group(1)).lower())
    return names


def test_the_full_extra_and_its_mirror_carry_the_same_packages() -> None:
    assert _names(_mirror("requirements.txt")) == _names(_extras()["full"])


def test_the_dev_extra_and_its_mirror_carry_the_same_packages() -> None:
    assert _names(_mirror("requirements-dev.txt")) == _names(_extras()["dev"])


def test_the_ruff_pin_is_identical_in_both_files() -> None:
    """A bare `ruff` in the mirror is the drift the exact pin exists to prevent."""
    pinned = [spec for spec in _extras()["dev"] if _names([spec]) == {"ruff"}]
    assert pinned == ["ruff==0.17.8"]
    assert "ruff==0.17.8" in _mirror("requirements-dev.txt")


def test_the_lite_extra_stays_empty() -> None:
    """`lite` is deliberately empty: json5 and aiohttp are core dependencies, not extras."""
    assert _extras()["lite"] == []
    assert _mirror("requirements-lite.txt") == []


# The two bounds the camera stack holds against each other (#242). `requirements.txt:9-13` explains
# the numpy one and `requirements.txt:20-22` the opencv one; `tests/test_installer_verify.py` carries
# the same strings as fixtures for the version parser, which is not a guard on either manifest.
_FROZEN_MAJORS = {
    "numpy": ((2,), "requirements.txt:9-13"),
    "opencv-contrib-python": ((4, 12), "requirements.txt:20-22"),
}

_SPEC = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\s*(?:\(?([<>=!~][^;]*))?")
_BOUND = re.compile(r"<\s*(=)?\s*([0-9]+(?:\.[0-9]+)*)")


def _upper_bound(spec: str) -> tuple[tuple[int, ...], bool]:
    """The `<N` or `<=N` bound of one spec: its segments and whether it excludes N.

    Segments, not a float (#505): `4.100` orders after `4.12`, `4.1.99` parses at all, and the
    operator survives, so `<=4.12` cannot pass for `<4.12`. No bound is a failure.
    """
    match = _SPEC.match(spec)
    assert match, f"{spec!r} does not start with a package name"
    clause = match.group(1) or ""
    bounds = _BOUND.findall(clause)
    assert bounds, f"{spec!r} carries no upper bound"
    equals, version = bounds[-1]
    return tuple(int(part) for part in version.split(".")), not equals


# The shapes the float parser got wrong (#505): `<=` at the ceiling admits the version the
# freeze forbids, `4.100` sorts before `4.12` once it is a float, and a third segment does not
# parse at all. Each row is a verdict the parser owes, not a manifest it must agree with.
@pytest.mark.parametrize(
    ("spec", "segments", "is_exclusive"),
    [
        ("numpy<2", (2,), True),
        ("numpy<=2", (2,), False),
        ("opencv-contrib-python<4.1.99", (4, 1, 99), True),
        ("opencv-contrib-python<4.100", (4, 100), True),
        ("opencv-contrib-python>=1.0,<4.12", (4, 12), True),
    ],
)
def test_the_upper_bound_keeps_the_operator_and_every_segment(
    spec: str, segments: tuple[int, ...], is_exclusive: bool
) -> None:
    assert _upper_bound(spec) == (segments, is_exclusive)


@pytest.mark.parametrize(
    ("spec", "name"),
    [
        # A ceiling reached inclusively is inside the range the freeze forbids: 4.12+ declares
        # numpy>=2, and numpy 2 is the dtype-size break itself (#242).
        ("numpy<=2", "numpy"),
        ("opencv-contrib-python<=4.12", "opencv-contrib-python"),
        # A ceiling above the frozen one, as a later major and as a later segment of the same one.
        ("numpy<3", "numpy"),
        ("opencv-contrib-python<5.2", "opencv-contrib-python"),
        ("opencv-contrib-python<4.100", "opencv-contrib-python"),
    ],
)
def test_a_bound_that_admits_the_frozen_version_fails(spec: str, name: str) -> None:
    with pytest.raises(AssertionError, match="#242"):
        _frozen([spec], name, "a probe")


def _frozen(specs: list[str], name: str, where: str) -> None:
    ceiling, reason = _FROZEN_MAJORS[name]
    pinned = [spec for spec in specs if _names([spec]) == {name}]
    assert pinned, f"{where} carries no {name} spec ({reason})"
    segments, is_exclusive = _upper_bound(pinned[0])
    width = max(len(segments), len(ceiling))
    padded = segments + (0,) * (width - len(segments))
    held = ceiling + (0,) * (width - len(ceiling))
    # `<4.12` holds; `<=4.12` does not, because 4.12 itself is the version #242 froze out.
    holds = padded < held or (padded == held and is_exclusive)
    clause = "<" if is_exclusive else "<="
    version = ".".join(str(part) for part in segments)
    ceiling_text = ".".join(str(part) for part in ceiling)
    assert holds, (
        f"{where} allows {name} {clause}{version}, which does not stay below {ceiling_text}: "
        f"that undoes #242 ({reason})"
    )


def test_the_camera_stack_bounds_hold_in_the_full_extra() -> None:
    """Dependabot's ignore rules stop the bot; they do not stop a person raising either pin."""
    for name in _FROZEN_MAJORS:
        _frozen(_extras()["full"], name, "pyproject.toml's full extra")


def test_the_camera_stack_bounds_hold_in_the_mirror() -> None:
    """`requirements.txt` is the install path that bypasses extras, so it needs the same bound."""
    for name in _FROZEN_MAJORS:
        _frozen(_mirror("requirements.txt"), name, "requirements.txt")


def _update_blocks() -> dict[str, str]:
    """One entry per `updates` block, keyed by its ecosystem, from the committed text.

    No YAML parser: `pyyaml` is not a dependency of this tree, and the shape asserted below is
    two levels of indentation that a parser would only re-expose.
    """
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    blocks: dict[str, str] = {}
    for block in text.split("  - package-ecosystem:")[1:]:
        blocks[block.splitlines()[0].strip().strip('"')] = block
    return blocks


def _ignore_rules(block: str) -> list[str]:
    """The `ignore` list of one `updates` block, one stripped line per rule key."""
    lines = block.splitlines()
    if "    ignore:" not in lines:
        return []
    rules: list[str] = []
    for line in lines[lines.index("    ignore:") + 1 :]:
        if line.strip() == "":
            continue
        if not line.startswith("      "):
            break
        rules.append(line.strip().removeprefix("- "))
    return rules


def test_dependabot_watches_actions_and_python_weekly() -> None:
    """The Python manifests need the same update watch the action pins already have."""
    ecosystems = _update_blocks()
    for name, block in ecosystems.items():
        assert 'interval: "weekly"' in block, f"{name} is not on a weekly schedule"
        assert 'directory: "/"' in block, f"{name} does not watch the repository root"
    assert {"github-actions", "pip"} <= set(ecosystems)
    assert "groups:" in ecosystems["pip"] and 'patterns: ["*"]' in ecosystems["pip"]


def test_dependabot_stops_proposing_the_two_frozen_majors() -> None:
    """numpy 2.x and opencv 4.12+ undo each other on the target device (#242, #501).

    The weekly pip watch groups every update into one pull request, so a major it proposes on
    either pin rides on top of a mergeable patch bump and the group cannot land at all: PR #500
    did exactly that. The rules below are the majors alone, so a patch or minor still arrives.
    """
    block = _update_blocks()["pip"]
    assert "#242" in block, "the ignore rules do not say why the majors are held back"
    assert _ignore_rules(block) == [
        'dependency-name: "numpy"',
        'update-types: ["version-update:semver-major"]',
        'dependency-name: "opencv-contrib-python"',
        'update-types: ["version-update:semver-major"]',
    ]
