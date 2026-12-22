"""The explore envelope bounds autonomy's `explore` mode by distance and time (#270 AU4).

`behavior/fsm.py` used to explore without a limit: `odometry.travelled_cm` and the loop clock both
existed, and nothing read them at the explore arm. These tests pin the bound, the latch, the way
out (an explicit `stop`), the unbounded default, the client's precedence, and the absent-odometry
case where a missing reading must never look like zero distance.
"""

from __future__ import annotations

import importlib

import pytest

from houndmind_ai.act.gateway import MotionGatewayModule
from houndmind_ai.act.interlock import Interlock
from houndmind_ai.behavior.fsm import BehaviorModule, BehaviorState
from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.hal.sensors import SensorReading
from houndmind_ai.kernel.commands import Source
from houndmind_ai.kernel.intents import IntentBoard

T0 = 1000.0


class Clock:
    """A clock the test moves by hand, shared with the board and the interlock."""

    def __init__(self, now: float = T0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _module(monkeypatch, clock: Clock, **behavior_settings):
    mod = BehaviorModule("behavior", enabled=True)
    ctx = RuntimeContext()
    board = IntentBoard(clock=clock)
    ctx.set("intent_board", board)
    settings = {
        "autonomy_enabled": True,
        "autonomy_modes": ["explore"],
        "autonomy_weights": {"explore": 1.0},
        "autonomy_interval_s": 0.0,
        "catalog": {"idle": ["sit"], "explore": ["forward"], "rest": ["lie"]},
    }
    settings.update(behavior_settings)
    ctx.set("settings", {"behavior": settings})
    fsm_mod = importlib.import_module("houndmind_ai.behavior.fsm")
    monkeypatch.setattr(fsm_mod.time, "time", clock)
    return mod, ctx, board


def _envelope(ctx) -> dict:
    envelope = ctx.get("explore_envelope")
    assert isinstance(envelope, dict)
    return envelope


def test_the_distance_bound_flips_explore_to_rest_and_latches(monkeypatch, caplog) -> None:
    clock = Clock()
    mod, ctx, board = _module(monkeypatch, clock, explore={"max_distance_cm": 100})
    ctx.set("odometry", {"travelled_cm": 10.0})
    with caplog.at_level("INFO"):
        mod.tick(ctx)
        assert mod.state is BehaviorState.EXPLORE
        assert _envelope(ctx)["travelled_cm"] == 0.0, "the first reading is a baseline, not travel"
        for step in range(5):
            clock.now += 0.1
            ctx.set("odometry", {"travelled_cm": 10.0 + 25.0 * (step + 1)})
            mod.tick(ctx)

    envelope = _envelope(ctx)
    assert envelope["latched"] is True
    assert envelope["bound"] == "distance"
    assert envelope["travelled_cm"] == pytest.approx(100.0)
    assert mod.state is BehaviorState.REST
    command = board.find(Source.BEHAVIOUR)
    assert command is not None and command.action == "lie"
    assert ctx.get("autonomy_choice") == {"mode": "rest", "weight": None}
    assert any(
        "Explore bound reached (distance)" in record.getMessage() for record in caplog.records
    )


def test_the_time_bound_flips_explore_to_rest_and_latches(monkeypatch) -> None:
    clock = Clock()
    mod, ctx, _board = _module(
        monkeypatch, clock, autonomy_interval_s=5.0, explore={"max_time_s": 0.25}
    )
    mod.tick(ctx)
    assert mod.state is BehaviorState.EXPLORE
    clock.now += 0.1
    mod.tick(ctx)
    assert _envelope(ctx)["elapsed_s"] == pytest.approx(0.1)
    clock.now += 0.1
    mod.tick(ctx)
    assert mod.state is BehaviorState.EXPLORE
    clock.now += 0.1
    mod.tick(ctx)

    envelope = _envelope(ctx)
    assert envelope["latched"] is True
    assert envelope["bound"] == "time"
    assert envelope["elapsed_s"] == pytest.approx(0.3)
    assert mod.state is BehaviorState.REST


def test_zero_bounds_reproduce_the_absent_key_behaviour(monkeypatch) -> None:
    """The keys ship at 0, so an install with them behaves exactly like one that predates them."""
    clock = Clock()
    shipped, shipped_ctx, shipped_board = _module(monkeypatch, clock)
    zeros, zeros_ctx, zeros_board = _module(
        monkeypatch, clock, explore={"max_distance_cm": 0, "max_time_s": 0}
    )
    for step in range(8):
        clock.now += 1.0
        travelled = 20.0 * step
        shipped_ctx.set("odometry", {"travelled_cm": travelled})
        zeros_ctx.set("odometry", {"travelled_cm": travelled})
        shipped.tick(shipped_ctx)
        zeros.tick(zeros_ctx)
        assert zeros.state is shipped.state is BehaviorState.EXPLORE
        assert zeros.last_action == shipped.last_action
        assert zeros_ctx.get("autonomy_choice") == shipped_ctx.get("autonomy_choice")
        assert (
            shipped_board.find(Source.BEHAVIOUR).action
            == zeros_board.find(Source.BEHAVIOUR).action
        )
    envelope = _envelope(zeros_ctx)
    assert envelope["latched"] is False
    assert envelope["bound"] is None
    assert envelope["travelled_cm"] == pytest.approx(140.0)


def test_the_latch_holds_across_ticks_and_a_mode_change(monkeypatch) -> None:
    clock = Clock()
    mod, ctx, _board = _module(monkeypatch, clock, explore={"max_distance_cm": 50})
    ctx.set("odometry", {"travelled_cm": 0.0})
    mod.tick(ctx)
    clock.now += 0.1
    ctx.set("odometry", {"travelled_cm": 60.0})
    mod.tick(ctx)
    assert _envelope(ctx)["latched"] is True
    assert mod.state is BehaviorState.REST

    ctx.set("runtime_mode", "manual")
    clock.now += 10.0
    mod.tick(ctx)
    assert _envelope(ctx)["latched"] is True
    assert mod.state is BehaviorState.REST

    ctx.set("runtime_mode", "idle")
    mod.tick(ctx)
    assert _envelope(ctx)["latched"] is True
    assert mod.state is BehaviorState.REST
    assert ctx.get("autonomy_choice") == {"mode": "rest", "weight": None}


def test_an_explicit_stop_clears_the_latch(monkeypatch) -> None:
    clock = Clock()
    mod, ctx, _board = _module(monkeypatch, clock, explore={"max_distance_cm": 50})
    ctx.set("odometry", {"travelled_cm": 0.0})
    mod.tick(ctx)
    clock.now += 0.1
    ctx.set("odometry", {"travelled_cm": 60.0})
    mod.tick(ctx)
    assert _envelope(ctx)["latched"] is True

    ctx.set("motion_command", {"action": "stop", "canonical_action": "stop", "source": "system"})
    ctx.set("odometry", {"travelled_cm": 0.0})
    mod.tick(ctx)

    envelope = _envelope(ctx)
    assert envelope["latched"] is False
    assert envelope["bound"] is None
    assert envelope["travelled_cm"] == 0.0
    assert mod.state is BehaviorState.EXPLORE


def test_an_absent_odometry_key_is_not_zero_distance(monkeypatch) -> None:
    clock = Clock()
    mod, ctx, _board = _module(monkeypatch, clock, explore={"max_distance_cm": 100})
    mod.tick(ctx)
    clock.now += 1.0
    mod.tick(ctx)
    clock.now += 1.0
    mod.tick(ctx)
    envelope = _envelope(ctx)
    assert envelope["travelled_cm"] == 0.0
    assert envelope["latched"] is False

    # A first reading after the gap is a new baseline: 500 cm is not 500 cm of travel this run.
    ctx.set("odometry", {"travelled_cm": 500.0})
    clock.now += 1.0
    mod.tick(ctx)
    assert _envelope(ctx)["travelled_cm"] == 0.0
    assert _envelope(ctx)["latched"] is False

    clock.now += 1.0
    ctx.set("odometry", {"travelled_cm": 560.0})
    mod.tick(ctx)
    assert _envelope(ctx)["travelled_cm"] == pytest.approx(60.0)
    assert _envelope(ctx)["latched"] is False


def test_a_client_intent_still_outranks_the_explore_arm(monkeypatch) -> None:
    clock = Clock()
    mod, ctx, board = _module(monkeypatch, clock, explore={"max_distance_cm": 50})
    ctx.set(
        "sensor_reading",
        SensorReading(
            distance_cm=100.0,
            touch="N",
            sound_detected=False,
            sound_direction=None,
            acc=None,
            gyro=None,
            timestamp=T0,
            distance_valid=True,
            touch_valid=True,
            sound_valid=True,
            imu_valid=True,
        ),
    )
    gateway = MotionGatewayModule(
        "motion_gateway",
        interlock=Interlock(now=clock),
        clock=clock,
        board=board,
    )
    gateway.start(ctx)
    ctx.set("runtime_mode", "idle")
    for step in range(4):
        clock.now += 0.1
        ctx.set("odometry", {"travelled_cm": 25.0 * (step + 1)})
        board.publish("forward", Source.CLIENT)
        gateway.tick(ctx)
        mod.tick(ctx)

    assert _envelope(ctx)["latched"] is True
    assert mod.state is BehaviorState.REST
    command = ctx.get("motion_command")
    assert isinstance(command, dict)
    assert command["canonical_action"] == "forward"
    assert command["source"] == "client"
