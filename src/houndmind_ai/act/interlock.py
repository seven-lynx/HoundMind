"""The mandatory interlock.

Safety is not a module here. It is the last thing every command passes through before it
reaches a servo, and it cannot be disabled from configuration. Every refusal returns a
reason: a silent refusal is a bug, because the operator then has no way to know why the dog
did not move.

The *class* of the action decides how much of the envelope applies. The classification is data
(`config/actions.jsonc`, loaded by `kernel/actions.py`), not a second list in Python, and a class
never edits a limit — it only selects which of them apply. Checks, in order:

1. ``stop`` is always accepted — the escape hatch can never be vetoed.
2. Unknown action → refused.
3. Past its TTL → refused (deadman). Every class spends its deadman, an LED included: a stale
   colour request is as wrong as a stale gait.
4. ``non_motion`` → accepted here. A dog at 6.3 V must still be able to whine about it.
5. Tilt beyond the latch threshold → refused until cleared.
6. Low battery → refused: the reading in hand below ``min_battery_v``, or — once
   ``movement.sag_margin_v`` is set — the lowest reading of the last ``SAG_WINDOW_S`` below
   ``min_battery_v`` plus that margin. The second is the *loaded* rule, for the pack that reads
   fine at rest and collapses under a gait (#389).
7. ``locomotion`` with the forward family (`FORWARD_ACTIONS`) requires a valid front distance:
   an invalid or absent reading is refused as an obstacle — "blind" is not "clear" — and a valid
   distance at or below the emergency distance is refused too. Retreat and turn-in-place stay
   available: blocking them at 8 cm would freeze the dog against the obstacle.
8. Speed clamped to the board limit.

Obstacle and tilt checks use validity flags, so a broken sensor cannot veto motion forever
and a stale good value cannot authorise it. A front sensor that answers but is invalid refuses
forward and leaves retreat and the turns available.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from houndmind_ai.hal.iface import SensorSnapshot, as_int
from houndmind_ai.kernel.actions import Repertoire
from houndmind_ai.kernel.commands import FORWARD_ACTIONS, ActionClass, Command, Verdict

logger = logging.getLogger(__name__)

__all__ = [
    "Interlock",
    "InterlockLimits",
    "MIN_BATTERY_FLOOR_V",
    "SAG_WINDOW_S",
    "interlock_limits_from_settings",
]

# The compiled floor for the battery veto: the lowest value a config may set, not the value this
# build ships. A 2S pack spans 6.0-8.4 V, so 6.4 V is about 3.2 V per cell - essentially empty - and
# on the bench dog the rail collapsed long before the veto could fire: `sensors.battery_v` read
# 7.70 V after a full charge and the kernel logged undervoltage at 7.58 V under servo load (#208).
# `settings.movement.min_battery_v` may only **raise** this floor, so a config edit can narrow the
# envelope but never widen it; the shipped file sits above it at 7.6 V, because a gait took the rail
# down at 7.85 V twice (#292). Do not lower this constant to make a tired pack walk.
MIN_BATTERY_FLOOR_V = 6.4

# How long one battery reading stays evidence for the sag veto. The gateway calls `evaluate` once
# per tick, so during a gait two seconds is a gait's worth of loaded rail - which is the whole
# point of the window: the reading that matters is the one taken while the servos are drawing, not
# the idle value that made the pack look healthy. Time-bound rather than count-bound, so a slow
# loop widens the sample spacing instead of the memory, and a dip that is over stops vetoing.
SAG_WINDOW_S = 2.0


def interlock_limits_from_settings(settings: Any) -> InterlockLimits:
    """The envelope this runtime runs with, from settings plus the compiled floor (#208).

    Two battery limits are configurable, and only upwards: the floor, and the sag margin that
    widens it for a *loaded* reading (#389). The other three stay compiled in: they describe the
    hardware (`max_speed`, the geometry of the obstacle rule), not the pack a user happens to have
    fitted.

    A value that is out of range - or not a number at all - is replaced by the compiled default
    with one warning. The schema refuses such a value at load, so this is the second line of
    defence for a caller that builds a runtime without validation.
    """
    section = settings.get("movement") if isinstance(settings, dict) else None
    if not isinstance(section, dict):
        section = {}
    return InterlockLimits(
        min_battery_v=_battery_floor(section),
        sag_margin_v=_sag_margin(section),
    )


def _battery_floor(section: dict[str, Any]) -> float:
    """`movement.min_battery_v`, or the compiled floor when it would widen the veto."""
    raw = section.get("min_battery_v")
    if raw is None:
        return MIN_BATTERY_FLOOR_V
    try:
        value = float(raw)
    except (TypeError, ValueError):
        logger.warning(
            "movement.min_battery_v=%r is not a number; using the %.2f V floor",
            raw,
            MIN_BATTERY_FLOOR_V,
        )
        return MIN_BATTERY_FLOOR_V
    if value != value or value < MIN_BATTERY_FLOOR_V:
        logger.warning(
            "movement.min_battery_v=%r would widen the battery veto; using the %.2f V floor",
            raw,
            MIN_BATTERY_FLOOR_V,
        )
        return MIN_BATTERY_FLOOR_V
    return value


def _sag_margin(section: dict[str, Any]) -> float:
    """`movement.sag_margin_v`, or 0.0 - which switches the loaded-reading rule off entirely.

    Only a non-negative number is a margin. Anything else is dropped to 0.0 with one warning
    rather than guessed at, because a negative value would ask the veto to accept a rail below
    the floor it exists to protect.
    """
    raw = section.get("sag_margin_v")
    if raw is None:
        return 0.0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        logger.warning("movement.sag_margin_v=%r is not a number; the sag veto stays off", raw)
        return 0.0
    if value != value or value < 0.0:
        logger.warning("movement.sag_margin_v=%r is not a margin; the sag veto stays off", raw)
        return 0.0
    return value


@dataclass(frozen=True)
class InterlockLimits:
    """Per-board safety envelope.

    Every field ships at the value the board needs; the two battery limits are the only ones a
    `settings.movement` key may replace, and only by narrowing (#208, #389).
    """

    max_speed: int = 200
    emergency_stop_cm: float = 12.0
    tilt_latch_deg: float = 45.0
    min_battery_v: float = MIN_BATTERY_FLOOR_V
    # 0.0 switches the loaded-reading rule off, which is what lets `movement.sag_margin_v` ship
    # behaviour-neutral: with no margin the veto judges the reading in hand only, exactly as before.
    sag_margin_v: float = 0.0


class Interlock:
    def __init__(
        self,
        limits: InterlockLimits | None = None,
        now: Callable[[], float] | None = None,
        repertoire: Repertoire | None = None,
    ) -> None:
        self.limits = limits or InterlockLimits()
        self._now = now or time.monotonic
        # With nothing loaded, the built-in classification still answers coherently: a gateway
        # built without config (a unit test, an embedding) is not a gateway without an envelope.
        self._repertoire = repertoire or Repertoire.builtin()
        self._tilt_latched = False
        self._clamp_reported = False
        # (timestamp, volts) for the last SAG_WINDOW_S, oldest first.
        self._sag_samples: deque[tuple[float, float]] = deque()

    # ---- state -------------------------------------------------------------

    @property
    def tilt_latched(self) -> bool:
        return self._tilt_latched

    def clear_tilt(self) -> None:
        """A human has confirmed the dog is upright again."""
        self._tilt_latched = False

    def set_repertoire(self, repertoire: Repertoire | None) -> None:
        """Install the classification this runtime is running with.

        Called once by the gateway at start, from the runtime's settings. This is the whole point
        of the classes being config: adding an action to `config/actions.jsonc` classifies it. It
        cannot weaken the envelope, because `build_repertoire` re-applies the locomotion floor.
        """
        self._repertoire = repertoire or Repertoire.builtin()

    # ---- evaluation --------------------------------------------------------

    def evaluate(self, command: Command, snapshot: SensorSnapshot) -> Verdict:
        action = command.action
        params = dict(command.params)

        if action == "stop":
            return Verdict(accepted=True, action=action, params=params)

        spec = self._repertoire.spec(action)
        if spec is None:
            return Verdict(
                accepted=False,
                action=action,
                params=params,
                veto="unknown_action",
                detail=f"'{action}' is not in the action catalog",
            )

        now = self._now()
        if command.expired(now):
            return Verdict(
                accepted=False,
                action=action,
                params=params,
                veto="expired",
                detail=f"command exceeded its {command.ttl_ms} ms deadman",
            )

        if spec.action_class is ActionClass.NON_MOTION:
            # A sound, an LED or a head angle must not be gated on a flat battery or a wall in
            # front of the dog. An expression that can be blocked is how a pet stops feeling
            # alive — and it is how the dog cannot report that it is in trouble.
            return Verdict(accepted=True, action=action, params=params)

        # Everything below this line moves the dog, however slightly.

        # Tilt latch. Evaluated from a valid IMU only; an invalid IMU neither latches nor
        # clears, so a flaky sensor cannot silently authorise motion.
        if snapshot.tilted:
            pitch = abs(snapshot.pitch_deg or 0.0)
            roll = abs(snapshot.roll_deg or 0.0)
            if max(pitch, roll) >= self.limits.tilt_latch_deg:
                self._tilt_latched = True
        if self._tilt_latched:
            return Verdict(
                accepted=False,
                action=action,
                params=params,
                veto="tilt",
                detail="dog is tilted; right it and clear the latch",
            )

        if snapshot.battery_valid and snapshot.battery_v is not None:
            volts = snapshot.battery_v
            if volts < self.limits.min_battery_v:
                return Verdict(
                    accepted=False,
                    action=action,
                    params=params,
                    veto="low_voltage",
                    detail=f"{volts:.2f} V below {self.limits.min_battery_v:.2f} V",
                )
            sagged = self._loaded_low(now, volts)
            if sagged is not None:
                budget = self.limits.min_battery_v + self.limits.sag_margin_v
                return Verdict(
                    accepted=False,
                    action=action,
                    params=params,
                    veto="sag",
                    detail=(
                        f"{sagged:.2f} V in the last {SAG_WINDOW_S:.0f} s would cross "
                        f"{budget:.2f} V ({self.limits.min_battery_v:.2f} V floor + "
                        f"{self.limits.sag_margin_v:.2f} V margin)"
                    ),
                )

        # The obstacle rule is the forward family, not the whole locomotion class: `backward` and
        # the turns are how the dog gets out of a corner, and a turn-in-place refused at 8 cm is a
        # dog frozen facing a wall. `trot` carries the dog forward, so it is in the family.
        # A forward step needs a valid front range to be safe: an answering-but-invalid sensor or a
        # missing reading is not clearance, so it refuses forward rather than failing open. The
        # retreat and turns above stay available, which is how the dog still leaves a corner.
        if action in FORWARD_ACTIONS:
            distance = snapshot.distance_cm
            if not snapshot.distance_valid or distance is None:
                return Verdict(
                    accepted=False,
                    action=action,
                    params=params,
                    veto="obstacle",
                    detail="front distance invalid; forward refused until the sensor answers",
                )
            if distance <= 0:
                return Verdict(
                    accepted=False,
                    action=action,
                    params=params,
                    veto="obstacle",
                    detail=f"front distance {distance:.1f} cm out of range; forward refused",
                )
            if distance <= self.limits.emergency_stop_cm:
                return Verdict(
                    accepted=False,
                    action=action,
                    params=params,
                    veto="obstacle",
                    detail=f"{distance:.1f} cm at sensor (limit {self.limits.emergency_stop_cm:.1f} cm)",
                )

        return self._clamp(action, params)

    def _loaded_low(self, now: float, volts: float) -> float | None:
        """Record one valid reading; answer the loaded low when the sag rule fires (#389).

        The window is what makes this a *loaded* rule: the gateway asks the interlock once per tick
        while a gait runs, so the readings behind the next command are the rail under servo load
        rather than the idle value that made the pack look healthy. Two seconds bounds the memory,
        so an idle dog starts from nothing and a dip that is over stops vetoing. With
        `sag_margin_v` at 0 there is no rule to fire and the window is not consulted - which is
        exactly why the key can ship behaviour-neutral.
        """
        horizon = now - SAG_WINDOW_S
        while self._sag_samples and self._sag_samples[0][0] <= horizon:
            self._sag_samples.popleft()
        self._sag_samples.append((now, volts))
        if self.limits.sag_margin_v <= 0.0:
            return None
        loaded = min(value for _, value in self._sag_samples)
        budget = self.limits.min_battery_v + self.limits.sag_margin_v
        return loaded if loaded < budget else None

    def _clamp(self, action: str, params: dict[str, object]) -> Verdict:
        if "speed" not in params:
            return Verdict(accepted=True, action=action, params=params)

        raw = params.get("speed")
        requested = as_int(raw, self.limits.max_speed)
        clamped = max(0, min(requested, self.limits.max_speed))
        # Rewrite the value when it was clamped *or* when it was not an int to begin with,
        # so a junk value ("fast") can never reach the servo bus.
        needs_rewrite = clamped != requested or not isinstance(raw, int) or isinstance(raw, bool)
        if not needs_rewrite:
            return Verdict(accepted=True, action=action, params=params)

        clamped_params = dict(params)
        clamped_params["speed"] = clamped
        detail = None
        if clamped != requested and not self._clamp_reported:
            # Report a genuine clamp once per session so the log is not flooded at tick rate.
            self._clamp_reported = True
            detail = f"speed clamped {requested} -> {clamped}"
        return Verdict(accepted=True, action=action, params=clamped_params, detail=detail)