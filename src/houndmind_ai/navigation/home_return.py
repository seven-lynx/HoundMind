"""Return home when the pose degrades past a sustained demotion (#270 AU5).

`navigation/localization.py` publishes the tier the dog's pose comes from. A fresh absolute fix
(`slam`, `place` or `user`) is the dog's best idea of where it is; when that drops back to
`dead_reckoning` the pose is a guess again. This module watches that ladder: after an absolute tier
has been seen, a run of `demotion_ticks` consecutive `dead_reckoning` ticks is a sustained demotion,
and the module publishes one `route_request` for home.

Three rules shape it.

1. **A request, not a second walker.** Home is reached through `navigation/route_follower.py`: the
   module writes the same `route_request` a client writes and the follower plans the map route
   (`mapping/planner.py::plan_route`, which owns the clearance, keep-out and region rules) and walks
   it at `Source.ROUTE` (19). That rank is D2 of the autonomy envelope plan: above autonomy's
   exploration (`Source.BEHAVIOUR` 10) and below a client command (`Source.CLIENT` 30), and under
   `Source.NAVIGATION` (20) so a hazard still wins the tick.
2. **A demotion is not a tier that was never high.** A dog that boots at `dead_reckoning` has lost
   nothing; only a drop from `slam`/`place`/`user` arms the counter. A recovery resets it, and the
   request latches so one episode publishes once rather than every tick.
3. **No pose, no return.** `reactive` has no pose to plan from, so nothing is requested; a route
   already walking (or a request already pending) is left alone, because two destinations in one
   slot take turns and the dog stutters between them.

Home is `settings.home_return.home_x_cm` / `home_y_cm` in the planner's `(forward_cm, left_cm)`
frame; the default is the map origin the pose and the odometry counter share. Ships `enabled: false`
(`modules.home_return`), like `route_follower`: it can publish a walk, so an install asks for it.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from houndmind_ai.core.module import Module

logger = logging.getLogger(__name__)

__all__ = ["DEFAULT_DEMOTION_TICKS", "HomeReturnModule"]

#: Q1 of the autonomy envelope plan: ten ticks of `dead_reckoning` after an absolute fix.
DEFAULT_DEMOTION_TICKS = 10
#: The tiers that know where the dog is; losing one of these is the demotion this module answers.
ABSOLUTE_TIERS = frozenset({"slam", "place", "user"})
#: The first tier below an absolute fix; it still carries a pose, so a route can be planned from it.
DEMOTED_TIER = "dead_reckoning"


def _safe_float(value: Any, default: float) -> float:
    """A finite number from config, or the default. A bool is not a distance and NaN is not one."""
    if value is None or isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


class HomeReturnModule(Module):
    """Watch the localization tier and ask for one route home on a sustained demotion."""

    def __init__(
        self, name: str, enabled: bool = True, required: bool = False, **kwargs: object
    ) -> None:
        super().__init__(name, enabled=enabled, required=required)
        self._seen_absolute = False
        self._demoted_ticks = 0
        self._fired = False
        self._published = 0

    def _section(self, context) -> dict:
        settings = context.get("settings") or {}
        section = settings.get("home_return", {}) if isinstance(settings, dict) else {}
        return section if isinstance(section, dict) else {}

    @staticmethod
    def _limit(section: dict) -> int:
        raw = section.get("demotion_ticks")
        if isinstance(raw, bool) or not isinstance(raw, int):
            return DEFAULT_DEMOTION_TICKS
        # The schema refuses a value below 1; a direct caller gets the default, not a zero-tick trigger.
        return raw if raw >= 1 else DEFAULT_DEMOTION_TICKS

    def tick(self, context) -> None:
        section = self._section(context)
        limit = self._limit(section)
        home_x = _safe_float(section.get("home_x_cm"), 0.0)
        home_y = _safe_float(section.get("home_y_cm"), 0.0)
        localization = context.get("localization")
        data = localization if isinstance(localization, dict) else {}
        raw_tier = data.get("tier")
        tier = raw_tier if isinstance(raw_tier, str) and raw_tier else None

        reason: str | None = None
        if tier in ABSOLUTE_TIERS:
            self._seen_absolute = True
            self._demoted_ticks = 0
            self._fired = False
            state = "watching"
        elif tier == DEMOTED_TIER and self._seen_absolute:
            if self._fired:
                state = "returning"
            else:
                self._demoted_ticks += 1
                if self._demoted_ticks >= limit:
                    route = context.get("route")
                    walking = isinstance(route, dict) and route.get("state") == "walking"
                    pending = isinstance(context.get("route_request"), dict)
                    if walking or pending:
                        state = "demoting"
                        reason = (
                            "a route is already walking"
                            if walking
                            else "a route request is already pending"
                        )
                    else:
                        # Publish the request once: the latch holds until an absolute tier returns.
                        context.set(
                            "route_request",
                            {"goal_cm": {"x_cm": home_x, "y_cm": home_y}},
                        )
                        self._fired = True
                        self._published += 1
                        state = "returning"
                        logger.info(
                            "Return home requested: tier %s for %d tick(s), goal (%.0f, %.0f) cm",
                            DEMOTED_TIER,
                            self._demoted_ticks,
                            home_x,
                            home_y,
                        )
                else:
                    state = "demoting"
        elif tier == "reactive":
            self._demoted_ticks = 0
            state = "returning" if self._fired else "no_pose"
        else:
            self._demoted_ticks = 0
            state = "returning" if self._fired else ("watching" if self._seen_absolute else "idle")

        context.set(
            "home_return",
            {
                "state": state,
                "tier": tier,
                "demoted_ticks": self._demoted_ticks,
                "demotion_ticks": limit,
                "fired": self._fired,
                "published": self._published,
                "goal_cm": {"x_cm": home_x, "y_cm": home_y},
                "reason": reason,
            },
        )
