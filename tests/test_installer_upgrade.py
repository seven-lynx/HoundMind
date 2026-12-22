"""An upgrade is additive: re-running the installer keeps what the user owns (#317).

The documented update is `git pull` plus a fresh run of `scripts/install_houndmind.sh`
(`docs/INSTALL.md`, "Upgrading an install"). The new version's shipped `config/settings.jsonc`
carries the new keys; the user merges them into their file, and the installer itself writes
neither that file nor `~/.houndmind/`. A key the file carries that this build does not know is
named by the loader, never deleted. Routines, places and people are user data and survive the
run untouched, and the one write that lands in a home - the vendor sound pack - copies only
files that are not already there.
"""

from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType

import json5
import pytest

from houndmind_ai.core.config import load_config
from houndmind_ai.kernel.config_schema import ConfigError, validate_config_tree

ROOT = Path(__file__).resolve().parents[1]
SHIPPED_CONFIG = ROOT / "config" / "settings.jsonc"


@lru_cache(maxsize=1)
def _installer_core() -> ModuleType:
    """`scripts/installer_core.py`, loaded by path because it is not an importable package."""
    path = ROOT / "scripts" / "installer_core.py"
    spec = importlib.util.spec_from_file_location("_installer_core_upgrade", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _shipped() -> dict:
    return json5.loads(SHIPPED_CONFIG.read_text(encoding="utf-8"))


def _old_config(tmp_path: Path, user_brightness: float = 0.42) -> Path:
    """A config from before `home_return` existed, carrying the user's own tuning."""
    raw = _shipped()
    raw["settings"]["led"]["brightness"] = user_brightness
    raw["modules"].pop("home_return", None)
    raw["settings"].pop("home_return", None)
    path = tmp_path / "config" / "settings.jsonc"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return path


def test_an_old_config_keeps_its_values_and_the_new_keys_stay_additive(tmp_path) -> None:
    """User values stay; the new shipped keys are optional to the old file, not required."""
    path = _old_config(tmp_path)
    before = path.read_bytes()

    assert "home_return" in _shipped()["settings"], "the new build ships the new key"
    assert "home_return" not in json.loads(path.read_text(encoding="utf-8"))["settings"]

    problems = validate_config_tree(json5.loads(path.read_text(encoding="utf-8")))
    assert problems == [], "an old config without the new key is still a legal config"

    config = load_config(path)
    assert config.settings["led"]["brightness"] == 0.42

    assert path.read_bytes() == before


def test_the_installer_run_keeps_the_config_and_writes_no_user_data(tmp_path) -> None:
    """Re-running the installer leaves the user's config byte-for-byte intact."""
    config = _old_config(tmp_path)
    before = config.read_bytes()

    home = tmp_path / "home"
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "bark.wav").write_text("new bark", encoding="utf-8")

    _installer_core().print_user_data(home=home, config_path=config)
    _installer_core().install_vendor_sounds(pack, home)

    assert config.read_bytes() == before
    loaded = json5.loads(config.read_text(encoding="utf-8"))
    assert loaded["settings"]["led"]["brightness"] == 0.42
    assert "home_return" not in loaded["settings"]


def test_routines_places_and_people_survive_the_upgrade(tmp_path, capsys) -> None:
    """The three user-data kinds are reported kept and stay exactly as the user left them."""
    home = tmp_path / "home"
    data = home / ".houndmind"
    (data / "routines").mkdir(parents=True)
    routine = data / "routines" / "patrol.json"
    routine.write_text('{"name": "patrol"}', encoding="utf-8")
    places = data / "places.json"
    places.write_text('{"kitchen": {"x_cm": 10}}', encoding="utf-8")
    (data / "face").mkdir()
    person = data / "face" / "labels.json"
    person.write_text('["ada"]', encoding="utf-8")

    sounds = home / "pidog" / "sounds"
    sounds.mkdir(parents=True)
    (sounds / "bark.wav").write_text("the user's own bark", encoding="utf-8")
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "bark.wav").write_text("new bark", encoding="utf-8")
    (pack / "sit.wav").write_text("new sit", encoding="utf-8")

    config = _old_config(tmp_path)
    _installer_core().print_user_data(home=home, config_path=config)
    printed = capsys.readouterr().out
    assert "routines: kept, 1 routine(s)" in printed
    assert "places: kept" in printed
    assert "people: kept" in printed

    copied = _installer_core().install_vendor_sounds(pack, home)

    assert copied == 1, "only the file the home did not already carry"
    assert (sounds / "bark.wav").read_text(encoding="utf-8") == "the user's own bark"
    assert (sounds / "sit.wav").read_text(encoding="utf-8") == "new sit"
    assert routine.read_text(encoding="utf-8") == '{"name": "patrol"}'
    assert places.read_text(encoding="utf-8") == '{"kitchen": {"x_cm": 10}}'
    assert person.read_text(encoding="utf-8") == '["ada"]'


def test_an_unknown_key_is_reported_by_name_and_left_in_the_file(tmp_path) -> None:
    """A key from a newer build is a load error that names it, not a silent deletion."""
    path = _old_config(tmp_path)
    raw = json5.loads(path.read_text(encoding="utf-8"))
    raw["settings"]["led"]["future_knob"] = 1
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    before = path.read_bytes()

    problems = validate_config_tree(json5.loads(path.read_text(encoding="utf-8")))
    assert [problem.path for problem in problems] == ["config.settings.led.future_knob"]
    assert "unknown key" in problems[0].message

    with pytest.raises(ConfigError) as caught:
        load_config(path)
    assert "config.settings.led.future_knob" in str(caught.value)

    assert path.read_bytes() == before, "the loader reports the key; it never edits the file"
    assert "future_knob" in path.read_text(encoding="utf-8")
