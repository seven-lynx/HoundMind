from __future__ import annotations

import argparse
import logging
import os
import socket
import time
from pathlib import Path

from houndmind_ai.act.gateway import MotionGatewayModule
from houndmind_ai.act.interlock import interlock_limits_from_settings
from houndmind_ai.behavior.attention import AttentionModule
from houndmind_ai.behavior.fsm import BehaviorModule
from houndmind_ai.behavior.habituation import HabituationModule
from houndmind_ai.behavior.routine_runner import RoutineRunnerModule
from houndmind_ai.board.detect import BoardInfo, detect
from houndmind_ai.calibration.workflow import CalibrationModule
from houndmind_ai.core.config import load_config
from houndmind_ai.core.instance import BusBusy, RunLock, SessionMarker
from houndmind_ai.core.logging_setup import setup_logging
from houndmind_ai.core.runtime import HoundMindRuntime
from houndmind_ai.hal.iface import DogHAL
from houndmind_ai.hal.module import HalModule
from houndmind_ai.hal.motors import MotorModule
from houndmind_ai.hal.sensors import SensorModule
from houndmind_ai.kernel.commands import CommandBus
from houndmind_ai.kernel.config_schema import ConfigError
from houndmind_ai.kernel.registry import Capability, ModuleRegistry
from houndmind_ai.logging.decision_log import DecisionLogModule
from houndmind_ai.logging.event_logger import EventLoggerModule
from houndmind_ai.logging.led_manager import LedManagerModule
from houndmind_ai.mapping.mapper import MappingModule
from houndmind_ai.mapping.room_run import RoomRunModule
from houndmind_ai.navigation.home_return import HomeReturnModule
from houndmind_ai.navigation.localization import LocalizationModule
from houndmind_ai.navigation.obstacle_avoidance import ObstacleAvoidanceModule
from houndmind_ai.navigation.odometry import OdometryModule
from houndmind_ai.navigation.orientation import OrientationModule
from houndmind_ai.navigation.place_navigator import PlaceNavigatorModule
from houndmind_ai.navigation.place_recognition import PlaceRecognitionModule
from houndmind_ai.navigation.room_context import RoomContextModule
from houndmind_ai.navigation.route_follower import RouteFollowerModule
from houndmind_ai.navigation.scanning import ScanningModule
from houndmind_ai.optional.assistant import AssistantModule
from houndmind_ai.optional.energy_emotion import EnergyEmotionModule
from houndmind_ai.optional.face_recognition import FaceRecognitionModule
from houndmind_ai.optional.semantic_labeler import SemanticLabelerModule
from houndmind_ai.optional.slam_pi4 import SlamPi4Module
from houndmind_ai.optional.vision import VisionModule
from houndmind_ai.optional.vision_pi4 import VisionPi4Module
from houndmind_ai.optional.voice import VoiceModule
from houndmind_ai.perception.fusion import PerceptionModule
from houndmind_ai.safety.balance import BalanceModule
from houndmind_ai.safety.health_monitor import HealthMonitorModule
from houndmind_ai.safety.sensor_health import SensorHealthModule
from houndmind_ai.safety.supervisor import SafetyModule
from houndmind_ai.safety.watchdog import WatchdogModule
from houndmind_ai.services.module import ControlPlaneModule

logger = logging.getLogger(__name__)


def build_registry(config, hal: DogHAL | None = None) -> ModuleRegistry:
    """Construct the module list and register capabilities.

    Registration order is tick order. The HAL module comes first because every hardware-facing
    module asks the context for `hal`; the gateway sits immediately before the motors so a
    decision made this tick is the one executed this tick; producers that run later (safety,
    watchdog, behaviour) publish intent for the *next* tick, exactly as before.

    `hal` is the test seam: pass `FakeDogHAL()` and the whole runtime runs on a scripted dog.
    """
    module_configs = config.modules or {}

    # module_configs may be a dict (from JSON) or an object; normalize to dicts
    def cfg(name: str) -> dict:
        val = module_configs.get(name, {})
        return val if isinstance(val, dict) else getattr(val, "__dict__", {})

    registry = ModuleRegistry()
    # One inbox, two ends: the control plane submits, the gateway drains. Created here so a
    # device with `modules.api.enabled: false` still has a gateway, and a test can inject its
    # own bus without touching either module's configuration.
    bus = CommandBus()
    registry.register(HalModule("hal", **cfg("hal"), hal=hal), [Capability.SAFETY])
    registry.register(SensorModule("hal_sensors", **cfg("hal_sensors")), [Capability.SENSORS])
    registry.register(
        MotionGatewayModule(
            "motion_gateway",
            **cfg("motion_gateway"),
            bus=bus,
            # The battery floor is the one envelope limit an operator may raise (#208); it can only
            # narrow the veto, never widen it, because the clamp lives beside the compiled floor.
            limits=interlock_limits_from_settings(config.settings),
        ),
        [Capability.SAFETY],
    )
    registry.register(MotorModule("hal_motors", **cfg("hal_motors")), [Capability.MOTION])
    registry.register(PerceptionModule("perception", **cfg("perception")), [Capability.PERCEPTION])
    registry.register(ScanningModule("scanning", **cfg("scanning")), [Capability.NAVIGATION])
    registry.register(OrientationModule("orientation", **cfg("orientation")), [Capability.NAVIGATION])
    # Heading first, then the steps walked along it, then the tier that decides whether to trust
    # either. `slam_pi4` is optional and registers later, so a SLAM pose is consumed on the tick
    # after the one that produced it - which is why the tier is stale-checked at all.
    registry.register(OdometryModule("odometry", **cfg("odometry")), [Capability.NAVIGATION])
    registry.register(
        LocalizationModule("localization", **cfg("localization")), [Capability.NAVIGATION]
    )
    # The room the dog can name (H1): it reads the pose `localization` published above, so the tier it
    # reports is this tick's and not the previous one. It publishes a name, never motion.
    registry.register(
        RoomContextModule("room_context", **cfg("room_context")), [Capability.NAVIGATION]
    )
    registry.register(CalibrationModule("calibration", **cfg("calibration")), [Capability.CALIBRATION])
    registry.register(MappingModule("mapping", **cfg("mapping")), [Capability.MAPPING])
    registry.register(ObstacleAvoidanceModule("navigation", **cfg("navigation")), [Capability.NAVIGATION])
    registry.register(BehaviorModule("behavior", **cfg("behavior")), [Capability.BEHAVIOUR])
    registry.register(HabituationModule("habituation", **cfg("habituation")), [Capability.BEHAVIOUR])
    registry.register(AttentionModule("attention", **cfg("attention")), [Capability.BEHAVIOUR])
    # A routine is a producer like the others: it publishes a `Source.ROUTINE` intent and the
    # gateway decides. It ticks after the gateway, so a step is resolved on the next tick — the
    # same one-tick lag every behaviour module has (`act/gateway.py::_record`).
    registry.register(
        RoutineRunnerModule("routine_runner", **cfg("routine_runner")), [Capability.BEHAVIOUR]
    )
    # A place goal is the other client-initiated producer: it publishes `Source.PLACE` intents (17,
    # under `NAVIGATION` so an obstacle always wins) and is inert until something writes
    # `place_request`. Registered here, beside the runner, because both are asked by name.
    registry.register(
        PlaceNavigatorModule("place_navigator", **cfg("place_navigator")), [Capability.NAVIGATION]
    )
    # The other half of "go to the kitchen": recognising the one you are standing in. It reads
    # `vision_frame` and publishes `place_match`, and a confirmed match is what promotes the tier to
    # `place` and re-anchors odometry (#296-#301). Ships off: a camera consumer on the default path
    # is a config change the owner asks for, not one a release makes.
    registry.register(
        PlaceRecognitionModule("place_recognition", **cfg("place_recognition")),
        [Capability.VISION],
    )
    # Return home when the pose degrades (#270 AU5): it watches the localization tier and, after a
    # sustained demotion, writes one `route_request` for `route_follower` to plan and walk at
    # `Source.ROUTE` (19 - above autonomy exploration, below a client command, below the navigator).
    # Registered just before the follower so the request is planned on the same tick; ships off.
    registry.register(
        HomeReturnModule("home_return", **cfg("home_return")),
        [Capability.NAVIGATION],
    )
    # The walk that uses the planner: a `route_request` is planned once and then followed waypoint by
    # waypoint through the gateway, at `Source.ROUTE` (19 - above a place goal, below the navigator,
    # because a plan must never outvote an obstacle). Ships off with the camera module: a new motion
    # producer on the default path is a config change the owner asks for (#306).
    registry.register(
        RouteFollowerModule("route_follower", **cfg("route_follower")),
        [Capability.NAVIGATION],
    )
    # One room run at a time (H6): the console starts it, `mapping/room_run.py` gates every step
    # through H5's region check and the gateway still judges each intent like any other hand.
    registry.register(
        RoomRunModule("room_run", **cfg("room_run")),
        [Capability.NAVIGATION],
    )
    registry.register(EventLoggerModule("event_log", **cfg("event_log")), [Capability.TELEMETRY])
    # The decision feed ticks every loop tick and does not share the event logger's settings: a
    # device with `event_log_enabled: false` still answers `/decisions`.
    registry.register(
        DecisionLogModule("decision_log", **cfg("decision_log")), [Capability.TELEMETRY]
    )
    registry.register(LedManagerModule("led_manager", **cfg("led_manager")), [Capability.TELEMETRY])
    registry.register(HealthMonitorModule("health", **cfg("health")), [Capability.DIAGNOSTICS])
    registry.register(SensorHealthModule("sensor_health", **cfg("sensor_health")), [Capability.DIAGNOSTICS])
    registry.register(WatchdogModule("watchdog", **cfg("watchdog")), [Capability.SAFETY])
    registry.register(BalanceModule("balance", **cfg("balance")), [Capability.SAFETY])
    registry.register(SafetyModule("safety", **cfg("safety")), [Capability.SAFETY])
    registry.register(EnergyEmotionModule("energy_emotion", **cfg("energy_emotion")), [Capability.BEHAVIOUR])
    registry.register(VisionModule("vision", **cfg("vision")), [Capability.VISION])
    registry.register(VisionPi4Module("vision_pi4", **cfg("vision_pi4")), [Capability.VISION])
    # The assistant registers `voice_question_handler`, so it is registered before the module that
    # calls it. It declares no capability: a capability names what a module produces, and "answers"
    # is not one of them - claiming AUDIO would make `provider(AUDIO)` ambiguous with `voice`.
    registry.register(AssistantModule("assistant", **cfg("assistant")))
    registry.register(VoiceModule("voice", **cfg("voice")), [Capability.AUDIO])
    registry.register(FaceRecognitionModule("face_recognition", **cfg("face_recognition")), [Capability.VISION])
    registry.register(SemanticLabelerModule("semantic_labeler", **cfg("semantic_labeler")), [Capability.VISION])
    registry.register(SlamPi4Module("slam_pi4", **cfg("slam_pi4")), [Capability.MAPPING])
    # Last, so `/modules` reports the control plane after the things it reports on. Disabling
    # `modules.api` leaves the dog fully operational with no network surface at all.
    registry.register(ControlPlaneModule("api", **cfg("api"), bus=bus), [Capability.CONTROL])
    return registry


def build_modules(config, hal: DogHAL | None = None) -> list:
    """The tick list. Kept as a list for the runtime; the registry holds the capabilities."""
    return build_registry(config, hal=hal).modules()


def dry_run(config, hal: DogHAL | None = None) -> list[dict[str, object]]:
    """Build the registry and report what each module would do, starting nothing (#405).

    There was no way to prove a start is motionless: the only two states were "the dog runs" and
    "the process fails". Loading and validating the config is the whole check here - the modules are
    constructed, so a config that names a module the registry cannot build fails before anything
    starts, while no `start`, no tick and no intent happens. `hal` is the seam: pass
    `FakeDogHAL()` and `hal.calls == []` afterwards is the proof.
    """
    registry = build_registry(config, hal=hal)
    return [
        {
            "name": module.name,
            "enabled": bool(module.status.enabled),
            "required": bool(module.status.required),
        }
        for module in registry.modules()
    ]


def publish_identity(context, config) -> BoardInfo:
    """Publish the board (a fact) and the profile (a decision) for `/meta` and the logs.

    Detected here rather than remembered from `load_config`: when an operator sets
    `HOUNDMIND_PROFILE`, the decision stops matching the hardware and `/meta` has to show both.
    """
    board = detect()
    context.set("board", board.kind)
    context.set("board_model", board.model)
    context.set("profile", config.profile)
    return board


def main() -> None:
    parser = argparse.ArgumentParser(description="HoundMind PiDog runtime")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to settings.jsonc",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="load and validate the config, list the modules, and exit without ticking",
    )
    args = parser.parse_args()

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        # A bad config must stop the process here, before any hardware is touched. Print the
        # problems in full: the operator cannot fix a file they cannot read the errors from.
        logger.error("%s", exc.format())
        raise SystemExit(2) from None

    context_filter = setup_logging((config.settings or {}).get("logging", {}))

    if args.dry_run:
        # A dry run ends here: the config is validated and the registry is built, and no module is
        # started, so no servo, camera or bus is touched (#405).
        verdicts = dry_run(config)
        for row in verdicts:
            logger.info(
                "%-18s %s",
                row["name"],
                "enabled" if row["enabled"] else "disabled by config",
            )
        logger.info(
            "Dry run: %d modules built, nothing started, no tick",
            len(verdicts),
        )
        return

    runtime = HoundMindRuntime(config, build_modules(config))

    # One process may own the servo bus (#213): a second one blocks inside `Pidog()` with no output
    # at all, which read as a hung tool for 150 s on the bench.
    lock = RunLock()
    try:
        lock.acquire("runtime")
    except BusBusy as exc:
        logger.error("%s; stop it before starting another", exc)
        raise SystemExit(3) from None

    # Only after the lock: a second start that is about to be refused must not overwrite the marker
    # of the session that is still running (#214). The marker answers "how did the last one end",
    # so it is written by the process that is actually going to run.
    started_at = time.time()
    trace_id = runtime.context.get("trace_id")
    if not isinstance(trace_id, str):
        trace_id = None
    session = SessionMarker()
    previous = session.begin(pid=os.getpid(), trace_id=trace_id, started_at=started_at)
    session_block: dict[str, object] = {"started_at": started_at, "trace_id": trace_id}
    if previous is not None:
        session_block.update(previous.to_dict())
    runtime.context.set("session", session_block)

    # Bind the runtime context dict into logging so runtime keys (tick, module statuses)
    # flow into all log records automatically. Use hostname as a fallback device id.
    try:
        device = (config.settings or {}).get("device", {})
        device_id = device.get("device_id") if isinstance(device, dict) else None
        if not device_id:
            device_id = socket.gethostname()
    except Exception:
        logger.exception("Failed to determine device id; using hostname fallback")
        device_id = socket.gethostname()

    # Bind the context by callable, not by dict: the filter then reads through the store's
    # lock, so a log line from a background thread cannot race the loop (H-02).
    runtime.context.set("device_id", device_id)
    board = publish_identity(runtime.context, config)
    logger.info(
        "Board %s (%s), profile %s",
        board.kind,
        board.model or "no device tree",
        config.profile,
    )
    context_filter.set_context_source(runtime.context.get)

    try:
        runtime.run()
    finally:
        # A clean stop removes the marker; leaving it would make the next start report this session
        # as a crash (#214).
        session.end()
        lock.release()


if __name__ == "__main__":
    main()
