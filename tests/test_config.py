"""The config check refuses a host-tier inference model configured on the Pi itself.

Research brief 1 measured that a Pi 4 has no NPU, runs a 7B llama-class model at about 1
token/s on 8 GB (~10 s/token on 4 GB) and whisper.cpp tiny/base at 7.9/16.3 s to encode a 30 s
chunk (slower than real time). The LLM belongs behind a LAN/cloud `base_url`; speech on the Pi is
Vosk small, not Whisper.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from houndmind_ai.core.config import load_config
from houndmind_ai.kernel.config_schema import (
    ConfigError,
    inference_tier_problems,
    validate_settings_section,
)


def write_config(tmp_path: Path, settings: dict) -> Path:
    path = tmp_path / "settings.jsonc"
    path.write_text(json.dumps({"settings": settings}), encoding="utf-8")
    return path


def test_the_shipped_config_has_no_host_tier_problems() -> None:
    assert inference_tier_problems(load_config().settings) == []


@pytest.mark.parametrize(
    "base_url",
    [
        "http://127.0.0.1:11434/v1",
        "http://localhost:11434/v1",
        "http://[::1]:11434/v1",
        "http://0.0.0.0:11434/v1",
    ],
)
def test_an_llm_served_on_the_pi_itself_is_refused(tmp_path: Path, base_url: str) -> None:
    path = write_config(
        tmp_path,
        {
            "assistant": {
                "backend": "openai_compatible",
                "base_url": base_url,
                "model": "llama3.1:8b",
            }
        },
    )
    with pytest.raises(ConfigError) as caught:
        load_config(path)

    paths = [problem.path for problem in caught.value.problems]
    assert paths == ["config.settings.assistant.base_url"]
    assert "host-tier language model" in caught.value.problems[0].message


@pytest.mark.parametrize(
    "base_url",
    ["http://192.168.1.20:11434/v1", "https://api.openai.com/v1"],
)
def test_a_lan_or_cloud_llm_is_allowed(tmp_path: Path, base_url: str) -> None:
    path = write_config(
        tmp_path,
        {
            "assistant": {
                "backend": "openai_compatible",
                "base_url": base_url,
                "model": "qwen3.5:4b",
            }
        },
    )
    config = load_config(path)
    assert config.settings["assistant"]["base_url"] == base_url


def test_a_whisper_class_stt_backend_is_refused(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        {"voice_assistant": {"stt": {"enabled": True, "backend": "whisper"}}},
    )
    with pytest.raises(ConfigError) as caught:
        load_config(path)

    paths = [problem.path for problem in caught.value.problems]
    assert paths == ["config.settings.voice_assistant.stt.backend"]
    assert "Whisper-class" in caught.value.problems[0].message


def test_a_whisper_model_path_is_refused_even_with_auto_backend(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        {
            "voice_assistant": {
                "stt": {"backend": "vosk", "vosk_model_path": "models/ggml-base.en.bin"}
            }
        },
    )
    with pytest.raises(ConfigError) as caught:
        load_config(path)

    paths = [problem.path for problem in caught.value.problems]
    assert paths == ["config.settings.voice_assistant.stt.vosk_model_path"]
    assert "Whisper-class" in caught.value.problems[0].message


def test_vosk_small_on_the_pi_is_allowed(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        {
            "voice_assistant": {
                "stt": {
                    "enabled": True,
                    "backend": "vosk",
                    "vosk_model_path": "~/.houndmind/vosk/model-small-en-us-0.15",
                }
            }
        },
    )
    config = load_config(path)
    assert config.settings["voice_assistant"]["stt"]["backend"] == "vosk"


def test_a_live_config_write_is_refused_by_the_same_rule() -> None:
    problems = validate_settings_section(
        "assistant",
        {
            "backend": "openai_compatible",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "llama3.1:8b",
        },
    )
    assert [problem.path for problem in problems] == ["config.settings.assistant.base_url"]
