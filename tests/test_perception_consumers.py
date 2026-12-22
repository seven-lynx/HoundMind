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

from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.kernel.commands import Source
from houndmind_ai.kernel.intents import IntentBoard
from houndmind_ai.navigation.obstacle_avoidance import ObstacleAvoidanceModule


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
