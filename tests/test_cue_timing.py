"""Cue timing, reward contingency, marker pairing and per-cue habituation (brief 3).

The protocol is the behavior-side timing model: cue -> outcome and response -> reward must stay
inside the configurable ~500 ms bound, reward needs a response, a marker needs pairing, and
habituation is counted per cue rather than pooled under "sound".
"""

from __future__ import annotations

import pytest

from houndmind_ai.behavior.training import (
    DEFAULT_CUE_OUTCOME_MAX_GAP_S,
    DEFAULT_REWARD_MAX_LATENCY_S,
    CueHabituation,
    CueKind,
    TrainingProtocol,
)
from houndmind_ai.kernel.config_schema import validate_config_tree


def protocol(**training) -> TrainingProtocol:
    return TrainingProtocol.from_settings({"training": training})


def test_the_defaults_are_the_half_second_bound() -> None:
    settings = protocol()
    assert settings.cue_outcome_max_gap_s == DEFAULT_CUE_OUTCOME_MAX_GAP_S == 0.5
    assert settings.reward_max_latency_s == DEFAULT_REWARD_MAX_LATENCY_S == 0.5


def test_a_cue_and_its_outcome_on_the_next_tick_are_inside_the_bound() -> None:
    p = protocol(cue_outcome_max_gap_s=0.5)
    assert p.cue("single_bark_1", 1000.0, has_outcome=True) is True
    assert p.outcome("head_up_down", 1000.1) is True
    assert p.last_cue_outcome_gap_s == pytest.approx(0.1)
    assert p.state()["last_cue"] == "single_bark_1"
    assert p.state()["last_outcome"] == "head_up_down"
    assert p.state()["last_cue_outcome_gap_s"] == pytest.approx(0.1)


def test_an_outcome_past_the_bound_is_refused() -> None:
    p = protocol(cue_outcome_max_gap_s=0.5)
    assert p.cue("single_bark_1", 1000.0) is True
    assert p.outcome("head_up_down", 1000.6) is False
    assert p.last_refusal is not None and "outside 0.500 s" in p.last_refusal
    assert p.last_cue_outcome_gap_s is None


def test_a_response_then_reward_within_the_bound_is_recorded() -> None:
    p = protocol(reward_max_latency_s=0.5)
    p.response(2000.0)
    assert p.reward(2000.1) is True
    assert p.last_response_reward_gap_s == pytest.approx(0.1)
    assert p.state()["last_response_reward_gap_s"] == pytest.approx(0.1)


def test_reward_without_a_response_or_late_is_refused() -> None:
    p = protocol(reward_max_latency_s=0.5)
    assert p.reward(2000.0) is False
    assert "without a response" in (p.last_refusal or "")

    p.response(2000.0)
    assert p.reward(2000.6) is False
    assert "outside 0.500 s" in (p.last_refusal or "")
    # The response window was spent by the refused, late reward; a second reward cannot pay it.
    assert p.reward(2000.7) is False


def test_a_teaching_cue_without_an_outcome_is_refused_only_in_teaching_mode() -> None:
    p = protocol(teaching_mode=True)
    assert p.cue("single_bark_1", 3000.0, has_outcome=False) is False
    assert "has no outcome" in (p.last_refusal or "")

    p = protocol(teaching_mode=False)
    assert p.cue("single_bark_1", 3000.0, has_outcome=False) is True


def test_a_marker_is_refused_until_it_is_paired() -> None:
    p = protocol(marker_requires_pairing=True)
    assert p.cue("click", 4000.0, kind=CueKind.MARKER) is False
    assert "not paired" in (p.last_refusal or "")
    p.pair_marker("click")
    assert p.cue("click", 4000.1, kind=CueKind.MARKER) is True


def test_habituation_is_counted_per_cue_with_its_own_recovery() -> None:
    hab = CueHabituation(threshold=3, recovery_s=10.0)
    assert [hab.observe("single_bark_1", t) for t in (0.0, 1.0, 2.0)] == [
        False,
        False,
        True,
    ]
    assert hab.count("single_bark_1") == 3
    # A different cue starts its own count; the first cue's count does not habituate it.
    assert hab.observe("woohoo", 3.0) is False
    assert hab.count("woohoo") == 1
    assert hab.count("single_bark_1") == 3
    # Recovery is per cue as well: a long quiet period resets only the observed cue.
    assert hab.observe("single_bark_1", 20.0) is False
    assert hab.count("single_bark_1") == 1
    assert hab.count("woohoo") == 1


def test_the_training_schema_rejects_negative_timing() -> None:
    problems = validate_config_tree(
        {"settings": {"behavior": {"training": {"cue_outcome_max_gap_s": -0.1}}}}
    )
    assert [problem.path for problem in problems] == [
        "config.settings.behavior.training.cue_outcome_max_gap_s"
    ]
