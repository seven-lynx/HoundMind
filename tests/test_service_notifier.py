"""systemd readiness and progress-gated watchdog heartbeats.

The protocol is `$NOTIFY_SOCKET` datagrams: `READY=1` for `Type=notify`, `WATCHDOG=1` inside
`WatchdogSec=`, `STOPPING=1` on an orderly stop. A heartbeat is sent only while the loop, the
watchdog module and the control plane have all ticked recently, so a wedged process goes silent
and systemd's reset is the independent recovery. No socket is opened in these tests: the
notifier's sender seam records the datagrams.
"""

from __future__ import annotations

import pytest

from houndmind_ai.core.config import Config, LoopConfig
from houndmind_ai.core.runtime import HoundMindRuntime
from houndmind_ai.core.service_notify import (
    PROGRESS_STALE_S,
    ServiceNotifier,
    progress_fresh,
)


class FakeClock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def context(
    now: float,
    *,
    loop_age: float = 0.0,
    watchdog_age: float = 0.0,
    api_age: float = 0.0,
    api_alive: bool = True,
    api_started: bool = True,
    watchdog_started: bool = True,
) -> dict:
    ctx: dict = {
        "watchdog_heartbeat_ts": now - loop_age,
        "module_statuses": {},
    }
    if watchdog_started:
        ctx["module_statuses"]["watchdog"] = {"enabled": True, "started": True}
        ctx[f"module_heartbeat:watchdog"] = now - watchdog_age
    if api_started:
        ctx["module_statuses"]["api"] = {"enabled": True, "started": True}
        ctx[f"module_heartbeat:api"] = now - api_age
        ctx["api_alive"] = api_alive
    return ctx


def test_fresh_progress_needs_the_loop_and_each_started_module() -> None:
    now = 1000.0
    assert progress_fresh(context(now), now)

    assert not progress_fresh(context(now, loop_age=PROGRESS_STALE_S + 1.0), now)
    assert not progress_fresh(context(now, watchdog_age=PROGRESS_STALE_S + 1.0), now)
    assert not progress_fresh(context(now, api_age=PROGRESS_STALE_S + 1.0), now)
    assert not progress_fresh(context(now, api_alive=False), now)


def test_a_disabled_module_is_not_required_to_heartbeat() -> None:
    now = 1000.0
    assert progress_fresh(context(now, api_started=False), now)
    assert progress_fresh(context(now, watchdog_started=False), now)


def test_ready_watchdog_and_stopping_send_the_exact_datagrams() -> None:
    clock = FakeClock()
    mono = FakeClock()
    sent: list[str] = []
    notifier = ServiceNotifier(
        "unused",
        sender=sent.append,
        clock=clock,
        monotonic=mono,
        min_interval_s=1.0,
    )

    assert notifier.ready() is True
    assert notifier.maybe_watchdog(context(clock.now)) is False  # throttled right after READY
    mono.now += 1.0
    clock.now += 1.0
    assert notifier.maybe_watchdog(context(clock.now)) is True
    assert notifier.maybe_watchdog(context(clock.now)) is False  # still inside the interval
    assert notifier.stopping() is True

    assert sent == ["READY=1", "WATCHDOG=1", "STOPPING=1"]


def test_an_unset_notify_socket_is_a_no_op(monkeypatch) -> None:
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    notifier = ServiceNotifier.from_env()
    assert notifier.enabled is False
    assert notifier.ready() is False
    assert notifier.maybe_watchdog(context(1000.0)) is False
    assert notifier.stopping() is False


@pytest.mark.parametrize(
    "changes",
    [
        {"loop_age": PROGRESS_STALE_S + 1.0},
        {"watchdog_age": PROGRESS_STALE_S + 1.0},
        {"api_age": PROGRESS_STALE_S + 1.0},
        {"api_alive": False},
    ],
)
def test_stale_or_wedged_progress_withholds_the_heartbeat(changes) -> None:
    clock = FakeClock()
    sent: list[str] = []
    notifier = ServiceNotifier(
        "unused",
        sender=sent.append,
        clock=clock,
        monotonic=clock,
        min_interval_s=0.0,
    )

    assert notifier.maybe_watchdog(context(clock.now, **changes)) is False
    assert sent == []


def test_the_runtime_loop_sends_ready_watchdog_and_stopping() -> None:
    sent: list[str] = []
    config = Config(loop=LoopConfig(tick_hz=1000, max_cycles=2), modules={}, settings={})
    runtime = HoundMindRuntime(config, [])
    runtime.notifier = ServiceNotifier("unused", sender=sent.append, min_interval_s=0.0)

    runtime.run()

    assert sent == ["READY=1", "WATCHDOG=1", "WATCHDOG=1", "STOPPING=1"]


def test_an_unhandled_failure_still_sends_stopping(monkeypatch) -> None:
    sent: list[str] = []
    config = Config(loop=LoopConfig(tick_hz=1000, max_cycles=10), modules={}, settings={})
    runtime = HoundMindRuntime(config, [])
    runtime.notifier = ServiceNotifier("unused", sender=sent.append, min_interval_s=0.0)

    def boom() -> None:
        raise RuntimeError("unhandled")

    monkeypatch.setattr(runtime, "tick", boom)
    with pytest.raises(RuntimeError):
        runtime.run()

    assert sent == ["READY=1", "STOPPING=1"]
