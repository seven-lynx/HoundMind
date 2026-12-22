"""Recovering a wedged servo controller, and the shutdown that must still happen.

The SunFounder HAT MCU generates PWM from registers the Pi writes; an interrupted I2C transfer
can wedge it and the vendor's recovery is `device.reset_mcu()` on GPIO 5. A failed servo write
must stop the queue and pulse that reset, a stop command must do the same after halting motion,
and an unhandled exception must still run the shutdown path that closes the HAL (which lies the
dog down on a real Pidog). Everything here runs on `FakeDogHAL`; nothing moves a servo.
"""

from __future__ import annotations

import logging
import time

import pytest

from houndmind_ai.core.config import Config, LoopConfig
from houndmind_ai.core.module import Module, ModuleError
from houndmind_ai.core.runtime import HoundMindRuntime, RuntimeContext
from houndmind_ai.hal.fake import FakeDogHAL
from houndmind_ai.hal.module import HalModule
from houndmind_ai.hal.motors import MotorModule
from houndmind_ai.hal.vendor import PidogHAL


class FaultyDog(FakeDogHAL):
    def __init__(self, fail_on: str) -> None:
        super().__init__()
        self.fail_on = fail_on

    def action(self, name: str, params: dict) -> None:
        if name == self.fail_on:
            raise OSError(f"i2c write for {name} failed")
        super().action(name, params)


class LieDog(FakeDogHAL):
    """Records that the shutdown path ran close(), the vendor's stop-and-lie route."""

    def __init__(self) -> None:
        super().__init__()
        self.lied_down = False

    def close(self) -> None:
        self.lied_down = True
        super().close()


def rig(dog: FakeDogHAL | None = None) -> tuple[FakeDogHAL, RuntimeContext, MotorModule]:
    hal = dog or FakeDogHAL()
    context = RuntimeContext()
    context.set(
        "settings",
        {
            "motors": {"min_action_interval_s": 0.0},
            "safety": {"emergency_stop_use_hardware_stop": True},
        },
    )
    HalModule("hal", hal=hal).start(context)
    motors = MotorModule("hal_motors")
    motors.start(context)
    return hal, context, motors


def command(context: RuntimeContext, action: str, **params: object) -> None:
    context.set("motion_command", {"canonical_action": action, "params": params})


def wait_until(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def test_a_failed_servo_write_stops_and_resets_the_mcu(caplog) -> None:
    hal = FaultyDog("sit")
    hal, context, motors = rig(hal)
    try:
        with caplog.at_level(logging.WARNING, logger="houndmind_ai.hal.motors"):
            command(context, "sit")
            motors.tick(context)

        assert hal.stop_count == 1
        assert hal.reset_mcu_count == 1
        assert "resetting the servo HAT MCU" in caplog.text
        assert "i2c write for sit failed" in caplog.text
        assert motors.status.enabled is False
    finally:
        motors.stop(context)


def test_a_failed_worker_write_also_stops_and_resets_the_mcu(caplog) -> None:
    hal = FaultyDog("stand")
    hal, context, motors = rig(hal)
    try:
        with caplog.at_level(logging.WARNING, logger="houndmind_ai.hal.motors"):
            command(context, "stand", wait=True)
            motors.tick(context)
            assert wait_until(lambda: hal.reset_mcu_count == 1)

        assert hal.stop_count == 1
        assert hal.reset_mcu_count == 1
        assert "resetting the servo HAT MCU" in caplog.text
    finally:
        motors.stop(context)


def test_a_stop_command_resets_the_mcu_after_stopping() -> None:
    hal, context, motors = rig()
    try:
        command(context, "stop")
        motors.tick(context)

        assert ("stop", {}) in hal.calls
        assert hal.reset_mcu_count == 1
    finally:
        motors.stop(context)


def test_the_hardware_stop_path_resets_the_mcu() -> None:
    hal, context, motors = rig()
    try:
        motors._hardware_stop()

        assert hal.stop_count == 1
        assert hal.reset_mcu_count == 1
    finally:
        motors.stop(context)


def test_pidog_hal_pulses_the_vendor_reset_line(monkeypatch, caplog) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "houndmind_ai.hal.vendor._pulse_mcu_reset", lambda: calls.append("reset")
    )
    hal = PidogHAL(settings={}, dog=object())

    with caplog.at_level(logging.WARNING, logger="houndmind_ai.hal.vendor"):
        assert hal.reset_mcu() is True

    assert calls == ["reset"]
    assert "MCU reset" in caplog.text
    assert "MCURST" in caplog.text


def test_a_failed_mcu_reset_is_reported_not_raised(monkeypatch, caplog) -> None:
    def fail() -> None:
        raise OSError("gpio busy")

    monkeypatch.setattr("houndmind_ai.hal.vendor._pulse_mcu_reset", fail)
    hal = PidogHAL(settings={}, dog=object())

    with caplog.at_level(logging.WARNING, logger="houndmind_ai.hal.vendor"):
        assert hal.reset_mcu() is False

    assert "MCU reset failed" in caplog.text


class BoomModule(Module):
    def __init__(self, name: str = "boom", required: bool = True) -> None:
        super().__init__(name, required=required)

    def start(self, context) -> None:
        raise RuntimeError("start failed")


def test_a_start_failure_still_closes_the_hal_and_lies_down() -> None:
    hal = LieDog()
    config = Config(loop=LoopConfig(tick_hz=1000, max_cycles=1), modules={}, settings={})
    runtime = HoundMindRuntime(config, [HalModule("hal", hal=hal), BoomModule()])

    with pytest.raises(ModuleError):
        runtime.run()

    assert hal.closed is True
    assert hal.lied_down is True


def test_an_unhandled_exception_during_a_run_still_lies_down(monkeypatch) -> None:
    hal = LieDog()
    config = Config(loop=LoopConfig(tick_hz=1000, max_cycles=10), modules={}, settings={})
    runtime = HoundMindRuntime(config, [HalModule("hal", hal=hal)])

    def boom() -> None:
        raise RuntimeError("unhandled tick failure")

    monkeypatch.setattr(runtime, "tick", boom)
    with pytest.raises(RuntimeError):
        runtime.run()

    assert hal.closed is True
    assert hal.lied_down is True


def test_shutdown_runs_in_reverse_start_order() -> None:
    calls: list[str] = []

    class Recorder(Module):
        def __init__(self, name: str) -> None:
            super().__init__(name)

        def stop(self, context) -> None:
            calls.append(self.name)
            super().stop(context)

    config = Config(loop=LoopConfig(tick_hz=1000, max_cycles=1), modules={}, settings={})
    runtime = HoundMindRuntime(config, [Recorder("first"), Recorder("second")])
    runtime.start()
    runtime.stop()

    assert calls == ["second", "first"]
