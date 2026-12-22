from __future__ import annotations

import logging
import time
from typing import Any

from houndmind_ai.core.module import Module


def _safe_float(val: Any, default: float) -> float:
    try:
        if val is None:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default

logger = logging.getLogger(__name__)


class AttentionModule(Module):
    """Turn head toward detected sound direction.

    Uses the PiDog sound direction sensor to orient the head within safe yaw limits.
    """

    def __init__(self, name: str, enabled: bool = True, required: bool = False) -> None:
        super().__init__(name, enabled=enabled, required=required)
        self._last_attention_ts = 0.0

    def tick(self, context) -> None:
        settings = (context.get("settings") or {}).get("attention", {})
        if not settings.get("enabled", True):
            return

        perception = context.get("perception") or {}
        # An unproven sound reading is not a cue: branch on the flag before the value.
        if not perception.get("sound") or not perception.get("sound_valid", False):
            return

        # Respect habituation: if sound events are habituated, skip attention
        if context.get("habituation:sound:habituated"):
            return

        now = time.time()
        cooldown = _safe_float(settings.get("sound_cooldown_s", 0.5), 0.5)
        if now - self._last_attention_ts < cooldown:
            return

        sound_direction = perception.get("sound_direction")
        if sound_direction is None:
            return

        # Optionally avoid head moves while scanning.
        if settings.get("respect_scanning", True):
            # A sweep owns the head for its whole duration: turning it here corrupts the reading
            # the navigator is about to act on and races the scan worker for the bus.
            if context.get("scan_in_flight"):
                return
            scan_reading = context.get("scan_reading")
            scan_ts = (
                _safe_float(getattr(scan_reading, "timestamp", 0.0), 0.0) if scan_reading else 0.0
            )
            block_s = _safe_float(settings.get("scan_block_s", 0.4), 0.4)
            if now - scan_ts < block_s:
                return

        yaw = _direction_to_yaw(
            sound_direction, _safe_float(settings.get("head_yaw_max_deg", 60.0), 60.0)
        )
        hal = context.get("hal")
        if hal is None:
            return

        try:
            # A behaviour module must never block the decision loop on a servo move (P3-2).
            hal.action(
                "head",
                {
                    "yaw": yaw,
                    "pitch": 0,
                    "speed": int(settings.get("head_turn_speed", 70)),
                    "wait": False,
                },
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Attention head move failed: %s", exc)
            return

        self._last_attention_ts = now
        context.set("attention_active_ts", now)
        context.set(
            "led_request:attention",
            {
                "timestamp": now,
                "mode": "listen",
            },
        )


def _direction_to_yaw(direction: Any, yaw_max: float) -> float:
    direction = _safe_float(direction, 0.0) % 360.0
    if direction > 180:
        yaw = (direction - 360.0) / 2.0
    else:
        yaw = direction / 2.0
    return max(-yaw_max, min(yaw_max, yaw))
