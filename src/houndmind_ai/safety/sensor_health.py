from __future__ import annotations

import logging
import time

from houndmind_ai.core.module import Module

logger = logging.getLogger(__name__)

# How long a health colour stays live without being refreshed. The module rewrites the request every
# tick while the sensors are unhappy, so this only has to outlast one slow tick; it is not a hold
# that a healthy dog eventually inherits (#78).
_LED_HOLD_S = 2.0

# Front-ultrasonic plausibility. A timestamp only proves the read completed; it says nothing about
# the number (`hal/vendor.py::read` stamps `ts=now` on every completed read, valid or not). These
# three checks label a range a sensor cannot mean, a jump no gait could make, and a value repeated
# across fresh reads (a stuck-at echo). They are a badge, never a veto: the interlock owns motion
# and refuses forward on an invalid reading itself.
DISTANCE_MIN_PLAUSIBLE_CM = 2.0
DISTANCE_MAX_PLAUSIBLE_CM = 400.0
DISTANCE_MAX_RATE_CM_S = 500.0
STUCK_SAMPLES = 5


def _same_value(left: object, right: object) -> bool:
    if left is None or right is None:
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= 1e-6
    return left == right

class SensorHealthModule(Module):
    """Monitors sensor health and updates LED/logs based on config thresholds."""
    def __init__(self, name: str, enabled: bool = True, required: bool = False) -> None:
        super().__init__(name, enabled=enabled, required=required)
        self._last_status: str | None = None
        self._last_details: dict[str, str] | None = None
        self._last_led: str | None = None
        self._last_log_ts = 0.0
        # Plausibility history, advanced only by a fresh reading timestamp so a slow tick that
        # re-reads the same sample cannot invent a stuck-at run.
        self._last_sample_ts: float | None = None
        self._last_distance: float | None = None
        self._last_distance_ts: float | None = None
        self._distance_repeats = 0
        self._distance_issue: str | None = None
        self._last_imu: tuple[object, object] | None = None
        self._imu_repeats = 0
        self._imu_issue: str | None = None
    def tick(self, context) -> None:
        settings = (context.get("settings") or {}).get("sensor_health", {})
        if not settings.get("enabled", False):
            return
        now = time.time()
        # Get latest sensor readings
        sensor = context.get("sensor_reading")
        if not sensor:
            return
        # Check staleness for each sensor type
        status = "ok"
        details = {}
        warn = False
        self._observe(sensor)
        # Ultrasonic
        us_stale = now - getattr(sensor, "timestamp", 0) > float(settings.get("ultrasonic_stale_s", 1.0))
        distance_valid = getattr(sensor, "distance_valid", True)
        if us_stale or not distance_valid:
            warn = True
            details["ultrasonic"] = "stale" if us_stale else "invalid"
        elif self._distance_issue is not None:
            warn = True
            details["ultrasonic"] = self._distance_issue
        # IMU
        imu_stale = now - getattr(sensor, "timestamp", 0) > float(settings.get("imu_stale_s", 1.0))
        imu_valid = getattr(sensor, "imu_valid", True)
        if imu_stale or not imu_valid:
            warn = True
            details["imu"] = "stale" if imu_stale else "invalid"
        elif self._imu_issue is not None:
            warn = True
            details["imu"] = self._imu_issue
        # Touch
        touch_stale = now - getattr(sensor, "timestamp", 0) > float(settings.get("touch_stale_s", 1.0))
        if touch_stale or not getattr(sensor, "touch_valid", True):
            warn = True
            details["touch"] = "stale" if touch_stale else "invalid"
        # Sound
        sound_stale = now - getattr(sensor, "timestamp", 0) > float(settings.get("sound_stale_s", 1.0))
        if sound_stale or not getattr(sensor, "sound_valid", True):
            warn = True
            details["sound"] = "stale" if sound_stale else "invalid"
        # Determine status
        if warn:
            status = "warning"
        if settings.get("error_is_critical", True) and (not getattr(sensor, "distance_valid", True) or not getattr(sensor, "imu_valid", True)):
            status = "error"
        # LED color
        led_color = settings.get("led_ok_color", "green")
        if status == "warning":
            led_color = settings.get("led_warning_color", "yellow")
        if status == "error":
            led_color = settings.get("led_error_color", "red")
        # Update LED if changed. A health colour is a request like any other, so it is only live
        # while its deadline is: the deadline is refreshed every tick while the sensors are
        # unhappy, and the request is cleared when they recover. Without that, a `health` source
        # the selector can now reach would own the strip for the rest of the session (#78).
        if status == "ok":
            if self._last_led is not None:
                context.set("led_request:health", None)
                self._last_led = None
        else:
            context.set(
                "led_request:health",
                {
                    "mode": "health",
                    "color": led_color,
                    "status": status,
                    "details": dict(details),
                    # Monotonic, not the wall clock `now` above: the manager's deadlines are on the
                    # loop clock (`logging/led_manager.py`), and staleness here is wall-clock
                    # because the sensor timestamps are. Two clocks, asked separately.
                    "until_ts": time.monotonic() + _LED_HOLD_S,
                },
            )
            self._last_led = led_color
        # Log if changed or periodically
        if (
            self._last_status != status
            or self._last_details != details
            or now - self._last_log_ts > 10
        ) and settings.get("log_enabled", True):
            logger.info(f"Sensor health status: {status} details: {details}")
            self._last_log_ts = now
        self._last_status = status
        self._last_details = details

    def _observe(self, sensor) -> None:
        """Advance the plausibility history once per fresh SensorReading timestamp.

        A reading carries one timestamp for all its fields; ``hal/vendor.py::read`` stamps it even
        when the value is the same as last time, so a stuck sensor still looks fresh. Repeating the
        same distance (or the same IMU tuple) across ``STUCK_SAMPLES`` timestamps is the tell.
        Staleness and the validity flags are checked separately on every tick.
        """
        ts = getattr(sensor, "timestamp", None)
        if ts is not None and ts == self._last_sample_ts:
            return
        self._last_sample_ts = ts

        # ---- front ultrasonic ----
        if getattr(sensor, "distance_valid", False):
            distance = getattr(sensor, "distance_cm", None)
        else:
            distance = None
        if distance is None or isinstance(distance, bool):
            self._last_distance = None
            self._last_distance_ts = None
            self._distance_repeats = 0
            self._distance_issue = None
        else:
            value = float(distance)
            issue: str | None = None
            if not (DISTANCE_MIN_PLAUSIBLE_CM <= value <= DISTANCE_MAX_PLAUSIBLE_CM):
                issue = "out_of_range"
            else:
                if self._last_distance is not None and self._last_distance_ts is not None:
                    elapsed = float(ts) - self._last_distance_ts if ts is not None else 0.0
                    if elapsed > 0.0:
                        rate = abs(value - self._last_distance) / elapsed
                        if rate > DISTANCE_MAX_RATE_CM_S:
                            issue = "rate_of_change"
                if self._last_distance is not None and _same_value(value, self._last_distance):
                    self._distance_repeats += 1
                else:
                    self._distance_repeats = 1
                if self._distance_repeats >= STUCK_SAMPLES:
                    issue = "stuck"
            self._distance_issue = issue
            self._last_distance = value
            self._last_distance_ts = float(ts) if ts is not None else None

        # ---- IMU ----
        imu_valid = bool(getattr(sensor, "imu_valid", False))
        acc = getattr(sensor, "acc", None)
        gyro = getattr(sensor, "gyro", None)
        sample = (acc, gyro) if imu_valid and acc is not None and gyro is not None else None
        if sample is None:
            self._last_imu = None
            self._imu_repeats = 0
            self._imu_issue = None
        else:
            if self._last_imu is not None and sample == self._last_imu:
                self._imu_repeats += 1
            else:
                self._imu_repeats = 1
            self._imu_issue = "stuck" if self._imu_repeats >= STUCK_SAMPLES else None
            self._last_imu = sample
