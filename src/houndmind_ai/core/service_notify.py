"""systemd readiness and watchdog heartbeats without a runtime dependency.

``Type=notify`` waits for ``READY=1`` on the notification socket, and ``WatchdogSec=`` fails the
unit with SIGABRT if ``WATCHDOG=1`` does not arrive inside the window. The protocol is one
datagram per message to ``$NOTIFY_SOCKET``, so this is stdlib ``socket`` and a no-op when the
variable is unset (a terminal run, CI, or another supervisor).

The heartbeat is **progress-gated**, not a timer that always fires: it is sent only while the
main loop is ticking, the watchdog module has completed a tick recently, and the control plane
(when it is started) still reports ``api_alive``. A live thread that has stopped doing work
therefore stops the ping, and systemd's external reset is what fails over instead of another
Python thread that shares the fault (#research 2).
"""

from __future__ import annotations

import logging
import os
import socket
import time
from collections.abc import Callable, Mapping
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "HEARTBEAT_MIN_INTERVAL_S",
    "PROGRESS_STALE_S",
    "ServiceNotifier",
    "progress_fresh",
]

# How old a progress stamp may be before it no longer proves anything. A few ticks at the 10 Hz
# Pi profile, and short enough that a stalled loop misses a `WatchdogSec=30` window comfortably.
PROGRESS_STALE_S = 5.0
# One datagram per second is plenty for a 30 s watchdog and keeps the loop cost negligible.
HEARTBEAT_MIN_INTERVAL_S = 1.0


def _fresh(value: object, now: float, stale_s: float) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return (now - float(value)) <= stale_s


def progress_fresh(context: Any, now: float, stale_s: float = PROGRESS_STALE_S) -> bool:
    """True when the loop and every started watchdog/API module have advanced recently.

    ``module_statuses`` is written by the runtime after each tick; a module that is disabled or
    not started was never expected to heartbeat and is skipped. The API is additionally gated on
    its own ``api_alive`` progress flag, because its thread can be alive while its event loop is
    wedged (#338).
    """
    if not _fresh(context.get("watchdog_heartbeat_ts"), now, stale_s):
        return False
    statuses = context.get("module_statuses")
    if statuses is None:
        return True
    if not isinstance(statuses, Mapping):
        return False
    for name in ("watchdog", "api"):
        status = statuses.get(name)
        if (
            not isinstance(status, Mapping)
            or not status.get("enabled", True)
            or not status.get("started", False)
        ):
            continue
        if not _fresh(context.get(f"module_heartbeat:{name}"), now, stale_s):
            return False
        if name == "api" and context.get("api_alive") is not True:
            return False
    return True


class ServiceNotifier:
    """The process's side of systemd readiness and watchdog support.

    `sender` is the test seam: it receives the datagram text instead of opening `AF_UNIX`.
    `socket_path` comes from `$NOTIFY_SOCKET`; empty means disabled.
    """

    def __init__(
        self,
        socket_path: str = "",
        *,
        sender: Callable[[str], None] | None = None,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        min_interval_s: float = HEARTBEAT_MIN_INTERVAL_S,
        stale_s: float = PROGRESS_STALE_S,
    ) -> None:
        self.socket_path = socket_path
        self._sender = sender
        self._clock = clock
        self._monotonic = monotonic
        self.min_interval_s = min_interval_s
        self.stale_s = stale_s
        self._last_watchdog: float | None = None
        self._send_failed = False

    @classmethod
    def from_env(cls) -> ServiceNotifier:
        return cls(os.environ.get("NOTIFY_SOCKET", ""))

    @property
    def enabled(self) -> bool:
        return bool(self.socket_path) or self._sender is not None

    def _send(self, message: str) -> bool:
        if self._sender is not None:
            try:
                self._sender(message)
            except OSError as exc:
                logger.warning("sd_notify %s failed: %s", message, exc)
                return False
            return True
        path = self.socket_path
        if not path:
            return False
        family = getattr(socket, "AF_UNIX", None)
        if family is None:
            logger.warning("sd_notify unavailable: this platform has no AF_UNIX sockets")
            return False
        # A leading '@' is systemd's abstract-namespace socket; on Linux that is a leading NUL.
        address = "\0" + path[1:] if path.startswith("@") else path
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as sock:
                sock.sendto(message.encode("utf-8"), address)
        except OSError as exc:
            if not self._send_failed:
                logger.warning("sd_notify %s failed: %s", message, exc)
                self._send_failed = True
            return False
        return True

    def ready(self) -> bool:
        ok = self._send("READY=1")
        if ok:
            self._last_watchdog = self._monotonic()
        return ok

    def stopping(self) -> bool:
        return self._send("STOPPING=1")

    def maybe_watchdog(self, context: Any) -> bool:
        """Send WATCHDOG=1 only when the loop's work is demonstrably advancing."""
        if not self.enabled:
            return False
        now_mono = self._monotonic()
        if (
            self._last_watchdog is not None
            and (now_mono - self._last_watchdog) < self.min_interval_s
        ):
            return False
        if not progress_fresh(context, self._clock(), self.stale_s):
            return False
        if not self._send("WATCHDOG=1"):
            return False
        self._last_watchdog = now_mono
        return True
