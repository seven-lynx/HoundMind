"""One navigator decision pass per tick (#469).

`ObstacleAvoidanceModule.tick` held two complete decision blocks: the second shadowed the first,
published a second intent, and counted stuck and clear-path events twice. These tests pin that one
tick publishes one intent, increments each counter once, keeps the grid bias on the turn and the
decision it emits, and still runs the approach retreat.
"""

from __future__ import annotations

from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.kernel.commands import Source
from houndmind_ai.kernel.intents import IntentBoard
from houndmind_ai.navigation.obstacle_avoidance import ObstacleAvoidanceModule


def context_with(
    navigation: dict | None = None,
    perception: dict | None = None,
    **extra: object,
) -> tuple[RuntimeContext, IntentBoard]:
    context = RuntimeContext()
    board = IntentBoard()
    context.set("intent_board", board)
    context.set("settings", {"navigation": dict(navigation or {})})
    context.set(
        "perception",
        perception
        if perception is not None
        else {
            "obstacle": False,
            "obstacle_valid": True,
            "distance": 100.0,
            "distance_valid": True,
        },
    )
    for key, value in extra.items():
        context.set(key, value)
    return context, board


def test_a_tick_publishes_one_navigation_intent(monkeypatch) -> None:
    module = ObstacleAvoidanceModule("nav_single_pass")
    monkeypatch.setattr(module, "_scan_open_space", lambda ctx, s, n: ("left", 5.0, True, 1.0))
    context, board = context_with()

    module.tick(context)

    assert board.published == 1
    command = board.find(Source.NAVIGATION)
    assert command is not None
    assert command.action == "turn_left"


def test_a_clear_path_tick_counts_once(monkeypatch) -> None:
    module = ObstacleAvoidanceModule("nav_single_pass")
    monkeypatch.setattr(module, "_scan_open_space", lambda ctx, s, n: ("forward", 5.0, True, 1.0))
    context, board = context_with(
        {"clear_path_streak_min": 1, "clear_path_skip_scans": True}
    )
    module._clear_path_streak = 1

    module.tick(context)

    assert module._clear_path_streak == 2
    assert board.published == 1
    command = board.find(Source.NAVIGATION)
    assert command is not None
    assert command.action == "forward"
    decision = context.get("navigation_decision")
    assert decision is not None
    assert decision["direction"] == "forward"
    assert decision["confidence"] is None


def test_grid_bias_reaches_the_turn_and_the_decision(monkeypatch) -> None:
    module = ObstacleAvoidanceModule("nav_single_pass")
    monkeypatch.setattr(module, "_scan_open_space", lambda ctx, s, n: ("left", 5.0, True, 1.0))
    context, board = context_with(
        {
            "use_grid_map": True,
            "grid_cell_size_cm": 10,
            "grid_influence_depth_cm": 100,
            "grid_bias_weight": 0.7,
            "use_mapping_bias": False,
        },
        mapping_state={"grid": {"cells": {"-2,1": 5, "-1,1": 3, "1,1": 0, "2,1": 0}}},
    )

    module.tick(context)

    turn = context.get("navigation_turn")
    assert turn is not None
    assert turn["direction"] == "right"
    decision = context.get("navigation_decision")
    assert decision is not None
    assert decision["direction"] == "right"
    assert board.published == 1
    command = board.find(Source.NAVIGATION)
    assert command is not None
    assert command.action == "turn_left"


def test_a_stuck_tick_counts_once(monkeypatch) -> None:
    module = ObstacleAvoidanceModule("nav_single_pass")
    monkeypatch.setattr(module, "_scan_open_space", lambda ctx, s, n: ("forward", 5.0, True, 1.0))
    monkeypatch.setattr(module, "_check_stuck", lambda ctx, s, n: True)
    monkeypatch.setattr(module, "_apply_avoidance_strategy", lambda ctx, s, a: None)
    monkeypatch.setattr(module, "_record_avoidance", lambda n: None)
    context, _board = context_with({"gentle_recovery_stuck_count": 3})

    module.tick(context)

    assert module._stuck_count == 1
    stuck = context.get("stuck_recovery")
    assert stuck is not None
    assert stuck["count"] == 1
    assert context.get("gentle_recovery_active") is False


def test_approach_retreat_still_publishes_once(monkeypatch) -> None:
    module = ObstacleAvoidanceModule("nav_single_pass")
    module._baseline_cm[0] = 100.0
    monkeypatch.setattr(module, "_scan_open_space", lambda ctx, s, n: ("forward", 5.0, True, 1.0))
    context, board = context_with(
        {
            "approach_delta_cm": 10,
            "approach_confirm_window": 1,
            "approach_confirm_threshold": 1,
            "approach_cooldown_s": 100.0,
        },
        perception={
            "obstacle": False,
            "obstacle_valid": True,
            "distance": 80.0,
            "distance_valid": True,
        },
    )

    module.tick(context)

    assert board.published == 1
    command = board.find(Source.NAVIGATION)
    assert command is not None
    assert command.action == "backward"
    followup = context.get("navigation_followup")
    assert followup is not None
    assert followup["type"] == "retreat_turn"
    assert isinstance(followup["timestamp"], float)
    assert context.get("navigation_decision") is None
