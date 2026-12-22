"""Return home when the pose degrades past a sustained demotion (#270 AU5).

`navigation/home_return.py` watches `localization.tier`: after an absolute fix (`slam`/`place`/`user`)
a run of `dead_reckoning` ticks is a demotion, and at `demotion_ticks` it publishes one
`route_request` for home. The follower plans it over the stored map and walks it at `Source.ROUTE`,
which sits above autonomy exploration and below a client command. These tests pin the trigger, the
latch, the fixture-map route, the client pre-emption and the shipped default (off).
"""

from __future__ import annotations

from pathlib import Path

import json5
import pytest

from houndmind_ai.act.gateway import MotionGatewayModule
from houndmind_ai.act.interlock import Interlock
from houndmind_ai.core.config import load_config
from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.hal.sensors import SensorReading
from houndmind_ai.kernel.commands import Source
from houndmind_ai.kernel.intents import IntentBoard
from houndmind_ai.main import build_modules
from houndmind_ai.navigation.home_return import HomeReturnModule
from houndmind_ai.navigation.route_follower import RouteFollowerModule

T0 = 1000.0
REPO_ROOT = Path(__file__).resolve().parents[1]

# A wall across the straight line from the dog at (forward 60, left 0) cm to home at the origin;
# a route has to go round it, so a planned waypoint list is not just the dropped start cell.
FIXTURE_CELLS = {"-1,3": 2, "0,3": 2, "1,3": 2}


class Clock:
    def __init__(self, now: float = T0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _localization(tier: str, x_cm: float = 60.0, y_cm: float = 0.0, yaw_deg: float = 0.0) -> dict:
    if tier == "reactive":
        return {"tier": tier, "pose": None, "frame": None}
    return {"tier": tier, "pose": {"x": x_cm, "y": y_cm, "yaw_deg": yaw_deg}}


def _context(
    *,
    tier: str = "place",
    x_cm: float = 60.0,
    y_cm: float = 0.0,
    yaw_deg: float = 0.0,
    cells: dict | None = None,
    **home_settings: object,
) -> tuple[HomeReturnModule, RuntimeContext, IntentBoard, Clock]:
    clock = Clock()
    module = HomeReturnModule("home_return", enabled=True)
    context = RuntimeContext()
    context.set(
        "settings",
        {
            "home_return": {
                "demotion_ticks": 10,
                "home_x_cm": 0.0,
                "home_y_cm": 0.0,
                **home_settings,
            },
            "route_follower": {"tolerance_cm": 12.0, "timeout_s": 300.0},
            "mapping": {"cell_size_cm": 10.0, "grid_size": [100, 100]},
        },
    )
    board = IntentBoard(clock=clock)
    context.set("intent_board", board)
    context.set(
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
    context.set("localization", _localization(tier, x_cm, y_cm, yaw_deg))
    context.set("mapping_state", {"grid": {"cells": dict(FIXTURE_CELLS if cells is None else cells)}})
    return module, context, board, clock


def _set_tier(
    context: RuntimeContext, tier: str, x_cm: float = 60.0, y_cm: float = 0.0, yaw_deg: float = 0.0
) -> None:
    context.set("localization", _localization(tier, x_cm, y_cm, yaw_deg))


def _demote(module: HomeReturnModule, context: RuntimeContext, ticks: int) -> None:
    for _ in range(ticks):
        _set_tier(context, "dead_reckoning")
        module.tick(context)


def test_a_sustained_demotion_publishes_the_request_once() -> None:
    module, context, _board, _clock = _context()
    module.tick(context)  # an absolute fix arms the watch
    assert context.get("route_request") is None

    _demote(module, context, 9)
    assert context.get("route_request") is None
    assert context.get("home_return")["state"] == "demoting"

    _set_tier(context, "dead_reckoning")
    module.tick(context)

    assert context.get("route_request") == {"goal_cm": {"x_cm": 0.0, "y_cm": 0.0}}
    home = context.get("home_return")
    assert home["state"] == "returning"
    assert home["fired"] is True
    assert home["published"] == 1

    # The follower consumes the request; a further demoted tick must not publish a second one.
    context.set("route_request", None)
    module.tick(context)
    assert context.get("route_request") is None
    assert context.get("home_return")["published"] == 1


def test_a_short_demotion_does_not_publish() -> None:
    module, context, _board, _clock = _context(demotion_ticks=10)
    module.tick(context)

    _demote(module, context, 9)

    assert context.get("route_request") is None
    home = context.get("home_return")
    assert home["state"] == "demoting"
    assert home["demoted_ticks"] == 9


def test_boot_time_dead_reckoning_is_not_a_demotion() -> None:
    """A dog that starts at dead reckoning has not fallen from a better tier."""
    module, context, _board, _clock = _context(tier="dead_reckoning")

    for _ in range(20):
        module.tick(context)

    assert context.get("route_request") is None
    home = context.get("home_return")
    assert home["state"] == "idle"
    assert home["demoted_ticks"] == 0
    assert home["fired"] is False


def test_recovery_resets_the_counter_and_rearms_after_a_return() -> None:
    module, context, _board, _clock = _context()
    module.tick(context)  # place

    _demote(module, context, 9)
    _set_tier(context, "slam")
    module.tick(context)
    assert context.get("home_return")["demoted_ticks"] == 0
    assert context.get("home_return")["state"] == "watching"

    _demote(module, context, 9)
    assert context.get("route_request") is None
    _set_tier(context, "dead_reckoning")
    module.tick(context)
    assert context.get("route_request") is not None

    # A fresh absolute fix re-arms, so a later episode can return again.
    context.set("route_request", None)
    _set_tier(context, "user")
    module.tick(context)
    assert context.get("home_return")["fired"] is False
    _demote(module, context, 10)
    assert context.get("home_return")["published"] == 2


def test_reactive_has_no_pose_and_never_requests() -> None:
    module, context, _board, _clock = _context()
    module.tick(context)  # place

    _demote(module, context, 5)
    _set_tier(context, "reactive")
    module.tick(context)
    home = context.get("home_return")
    assert home["state"] == "no_pose"
    assert home["demoted_ticks"] == 0

    # The counter starts again: five before and five after is not ten consecutive ticks.
    _demote(module, context, 5)
    assert context.get("route_request") is None


def test_a_fixture_map_and_a_forced_demotion_plan_a_route_home() -> None:
    module, context, board, clock = _context()
    follower = RouteFollowerModule("route_follower", enabled=True)
    follower._clock = clock
    module.tick(context)  # place

    for _ in range(10):
        _set_tier(context, "dead_reckoning")
        module.tick(context)
        follower.tick(context)

    route = context.get("route")
    assert route is not None
    assert route["state"] == "walking"
    assert route["goal_cm"] == {"x_cm": 0.0, "y_cm": 0.0}
    assert route["total"] >= 1
    assert route["waypoints"][-1]["x_cm"] == pytest.approx(0.0)
    assert route["waypoints"][-1]["y_cm"] == pytest.approx(0.0)
    home = context.get("home_return")
    assert home["state"] == "returning"
    assert home["published"] == 1

    command = board.find(Source.ROUTE)
    assert command is not None
    assert command.action in {"forward", "turn_left", "turn_right"}

    # The follow-up ticks keep walking the planned route; they do not request a second one.
    context.set("route_request", None)
    _set_tier(context, "dead_reckoning")
    module.tick(context)
    follower.tick(context)
    assert context.get("home_return")["published"] == 1
    assert context.get("route")["ts"] == route["ts"]


def test_a_client_command_pre_empts_the_return_home_route() -> None:
    module, context, board, clock = _context()
    follower = RouteFollowerModule("route_follower", enabled=True)
    follower._clock = clock
    gateway = MotionGatewayModule(
        "motion_gateway",
        interlock=Interlock(now=clock),
        clock=clock,
        board=board,
    )
    gateway.start(context)
    context.set("runtime_mode", "idle")
    module.tick(context)  # place

    for _ in range(10):
        _set_tier(context, "dead_reckoning")
        module.tick(context)
        follower.tick(context)

    assert context.get("route")["state"] == "walking"
    assert board.find(Source.ROUTE) is not None

    board.publish("forward", Source.CLIENT)
    gateway.tick(context)

    command = context.get("motion_command")
    assert isinstance(command, dict)
    assert command["source"] == "client"
    assert command["canonical_action"] == "forward"


def test_an_in_flight_route_is_not_replaced() -> None:
    module, context, _board, _clock = _context()
    context.set(
        "route",
        {
            "state": "walking",
            "index": 0,
            "total": 1,
            "waypoints": [{"x_cm": 100.0, "y_cm": 0.0, "clearance_cm": None}],
            "goal_cm": {"x_cm": 100.0, "y_cm": 0.0},
            "refusal": None,
            "detail": None,
            "place": None,
            "ts": 0.0,
        },
    )
    module.tick(context)  # place

    _demote(module, context, 10)

    assert context.get("route_request") is None
    home = context.get("home_return")
    assert home["fired"] is False
    assert home["reason"] == "a route is already walking"

    context.set("route", {"state": "done"})
    _set_tier(context, "dead_reckoning")
    module.tick(context)
    assert context.get("route_request") == {"goal_cm": {"x_cm": 0.0, "y_cm": 0.0}}


def test_the_shipped_config_ships_home_return_off_at_the_origin() -> None:
    raw = json5.loads((REPO_ROOT / "config" / "settings.jsonc").read_text(encoding="utf-8"))
    assert raw["modules"]["home_return"]["enabled"] is False
    section = raw["settings"]["home_return"]
    assert section["demotion_ticks"] == 10
    assert section["home_x_cm"] == 0
    assert section["home_y_cm"] == 0

    modules = {module.name: module for module in build_modules(load_config())}
    assert modules["home_return"].status.enabled is False
