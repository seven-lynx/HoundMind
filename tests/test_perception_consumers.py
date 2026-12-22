"""Consumers of the fused perception snapshot branch on the flag before the value.

`tests/test_perception_validity.py` pins the producer side: `perception/fusion.py` publishes
`obstacle_valid`, `distance_valid`, `touch_valid` and `sound_valid` beside the values. This file pins
the consumer side, so "the sensor did not answer" cannot become "nothing is there" again:

- the navigator holds `safe_action` when the obstacle reading is unproven and retreats only on a
  valid distance, while a validated reading keeps today's behaviour;
- the behaviour consumers spend no reaction, boost, emotion, attention cue or habituation count on
  an unproven touch, sound or obstacle reading.

Contexts are the repo's bare-idiom `RuntimeContext`/dummy pair; hardware-free, no wall-clock timing.
"""

from __future__ import annotations

from types import SimpleNamespace

from houndmind_ai.behavior.attention import AttentionModule
from houndmind_ai.behavior.fsm import BehaviorModule, BehaviorState
from houndmind_ai.behavior.habituation import HabituationModule
from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.hal.fake import FakeDogHAL
from houndmind_ai.kernel.commands import Source
from houndmind_ai.kernel.intents import IntentBoard
from houndmind_ai.navigation.obstacle_avoidance import ObstacleAvoidanceModule
from houndmind_ai.optional.energy_emotion import EnergyEmotionModule


def nav_context(
    perception: dict,
    *,
    sensor_reading: object | None = None,
    navigation: dict | None = None,
):
    context = RuntimeContext()
    board = IntentBoard()
    context.set("intent_board", board)
    context.set("settings", {"navigation": dict(navigation or {})})
    context.set("perception", perception)
    if sensor_reading is not None:
        context.set("sensor_reading", sensor_reading)
    return context, board


def nav_action(module: ObstacleAvoidanceModule, context, board) -> str:
    module.tick(context)
    command = board.find(Source.NAVIGATION)
    assert command is not None, "the navigator publishes a standing intent on every tick"
    return command.action


# --------------------------------------------------------------- the navigator


def test_the_navigator_holds_safe_action_when_the_obstacle_is_unproven() -> None:
    """A silent sonar reads `obstacle: False, obstacle_valid: False`: unproven, never clear."""
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context(
        {
            "obstacle": False,
            "obstacle_valid": False,
            "distance": 100.0,
            "distance_valid": False,
        },
        navigation={"clear_path_streak_min": 1},
    )
    # Even with a clear-path streak already earned, an unproven snapshot cannot extend it.
    module._clear_path_streak = 5

    assert nav_action(module, context, board) == "stand"
    assert module._clear_path_streak == 5, "an unproven tick must not count as clear"


def test_a_validated_clear_range_still_walks() -> None:
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context(
        {
            "obstacle": False,
            "obstacle_valid": True,
            "distance": 100.0,
            "distance_valid": True,
        },
        navigation={"clear_path_streak_min": 1},
    )
    module._clear_path_streak = 5

    assert nav_action(module, context, board) == "forward"


def test_a_validated_close_range_still_avoids() -> None:
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context(
        {
            "obstacle": True,
            "obstacle_valid": True,
            "distance": 10.0,
            "distance_valid": True,
        }
    )

    assert nav_action(module, context, board) == "backward"


def test_an_invalid_close_range_does_not_trigger_the_retreat() -> None:
    """A close but unproven distance is not proof of a wall; the dog holds instead of reversing."""
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context(
        {"obstacle": True, "obstacle_valid": False},
        sensor_reading=SimpleNamespace(distance_cm=10.0, distance_valid=False),
    )

    assert nav_action(module, context, board) == "stand"


def test_a_close_reading_without_a_flag_is_not_trusted() -> None:
    """A producer that answers without saying whether it measured anything measured nothing."""
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context({}, sensor_reading=SimpleNamespace(distance_cm=10.0))

    assert nav_action(module, context, board) == "stand"


def test_a_valid_close_reading_triggers_the_retreat() -> None:
    module = ObstacleAvoidanceModule("avoid_test")
    context, board = nav_context(
        {},
        sensor_reading=SimpleNamespace(distance_cm=10.0, distance_valid=True),
    )

    assert nav_action(module, context, board) == "backward"


# ------------------------------------------------------- behaviour and attention

def behavior_context(settings: dict | None = None):
    context = RuntimeContext()
    board = IntentBoard()
    context.set("intent_board", board)
    context.set("settings", {"behavior": dict(settings or {})})
    return context, board


def test_attention_does_not_turn_on_an_unproven_sound() -> None:
    context = RuntimeContext()
    hal = FakeDogHAL()
    context.set("hal", hal)
    context.set("settings", {"attention": {"enabled": True, "respect_scanning": False}})
    context.set("perception", {"sound": True, "sound_valid": False, "sound_direction": 90})

    AttentionModule("attention").tick(context)

    assert not [name for name, _ in hal.calls if name == "head"]


def test_fsm_spends_no_reaction_on_an_unproven_touch() -> None:
    context, _board = behavior_context()
    context.set("perception", {"touch": "P", "touch_valid": False})
    module = BehaviorModule("behavior")

    module.tick(context)

    assert module.state is BehaviorState.IDLE


def test_fsm_reacts_to_a_validated_touch() -> None:
    context, _board = behavior_context()
    context.set("perception", {"touch": "P", "touch_valid": True})
    module = BehaviorModule("behavior")

    module.tick(context)

    assert module.state is BehaviorState.ALERT


def test_fsm_spends_no_reaction_on_an_unproven_sound() -> None:
    context, _board = behavior_context()
    context.set("perception", {"sound": True, "sound_valid": False})
    module = BehaviorModule("behavior")

    module.tick(context)

    assert module.state is BehaviorState.IDLE


def test_fsm_spends_no_avoid_reaction_on_an_unproven_obstacle() -> None:
    context, _board = behavior_context()
    context.set("perception", {"obstacle": True, "obstacle_valid": False})
    module = BehaviorModule("behavior")

    module.tick(context)

    assert module.state is not BehaviorState.AVOIDING


def test_fsm_avoids_a_validated_obstacle() -> None:
    context, _board = behavior_context()
    context.set("perception", {"obstacle": True, "obstacle_valid": True})
    module = BehaviorModule("behavior")

    module.tick(context)

    assert module.state is BehaviorState.AVOIDING


def test_energy_is_not_boosted_by_unproven_stimuli() -> None:
    context = RuntimeContext()
    context.set(
        "settings",
        {
            "behavior": {},
            "energy": {
                "enabled": True,
                "initial": 0.5,
                "decay_per_tick": 0.0,
                "boost_touch": 0.1,
                "boost_sound": 0.1,
                "boost_obstacle": 0.1,
            },
        },
    )
    context.set(
        "perception",
        {
            "touch": "P",
            "touch_valid": False,
            "sound": True,
            "sound_valid": False,
            "obstacle": True,
            "obstacle_valid": False,
        },
    )

    BehaviorModule("behavior").tick(context)

    assert context.get("energy_level") == 0.5


def test_habituation_does_not_count_an_unproven_stimulus(monkeypatch) -> None:
    monkeypatch.setattr("houndmind_ai.behavior.habituation.time.time", lambda: 100.0)
    context = RuntimeContext()
    context.set(
        "settings",
        {
            "habituation": {
                "enabled": True,
                "stimuli": ["sound"],
                "window_s": 1.0,
                "threshold": 2,
                "recovery_s": 5.0,
            }
        },
    )
    context.set("perception", {"sound": True, "sound_valid": False})
    module = HabituationModule("habituation")
    module.tick(context)
    module.tick(context)
    assert context.get("habituation:sound:habituated") is False

    context.set("perception", {"sound": True, "sound_valid": True})
    module.tick(context)
    module.tick(context)
    assert context.get("habituation:sound:habituated") is True


def test_emotion_is_not_alerted_by_unproven_stimuli() -> None:
    context = RuntimeContext()
    context.set("settings", {"energy": {"enabled": False}, "emotion": {"led_enabled": False}})
    context.set("energy_level", 0.5)
    context.set(
        "perception",
        {"obstacle": True, "obstacle_valid": False, "sound": True, "sound_valid": False},
    )

    EnergyEmotionModule("energy_emotion").tick(context)

    assert context.get("emotion_state") == "calm"


def test_emotion_is_alerted_by_a_validated_stimulus() -> None:
    context = RuntimeContext()
    context.set("settings", {"energy": {"enabled": False}, "emotion": {"led_enabled": False}})
    context.set("energy_level", 0.5)
    context.set("perception", {"sound": True, "sound_valid": True})

    EnergyEmotionModule("energy_emotion").tick(context)

    assert context.get("emotion_state") == "alert"
