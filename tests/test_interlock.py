"""The interlock is the only thing standing between a command and a servo.

Every case here is hardware-free and instant: the fake HAL supplies the snapshot and the
clock is injected, so nothing sleeps and nothing moves.
"""

from __future__ import annotations

import logging

import pytest

from houndmind_ai.act.interlock import (
    MIN_BATTERY_FLOOR_V,
    SAG_WINDOW_S,
    Interlock,
    InterlockLimits,
    interlock_limits_from_settings,
)
from houndmind_ai.hal.fake import FakeDogHAL
from houndmind_ai.kernel.actions import build_repertoire
from houndmind_ai.kernel.commands import Command, Source


class Clock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


def make(
    limits: InterlockLimits | None = None, repertoire: dict | None = None
) -> tuple[Interlock, Clock, FakeDogHAL]:
    clock = Clock()
    dog = FakeDogHAL(now=clock)
    loaded = build_repertoire(repertoire) if repertoire is not None else None
    return Interlock(limits or InterlockLimits(), now=clock, repertoire=loaded), clock, dog


def test_stop_is_never_vetoed() -> None:
    interlock, clock, dog = make()
    dog.set_distance(1.0)
    dog.set_imu(89.0, 89.0)
    dog.set_battery(3.0)
    verdict = interlock.evaluate(Command("stop", issued_at=clock()), dog.read())
    assert verdict.accepted is True
    assert verdict.veto is None


def test_expired_command_is_refused_with_a_reason() -> None:
    interlock, clock, dog = make()
    dog.set_distance(200.0)
    command = Command("forward", issued_at=clock(), ttl_ms=300)
    clock.t = 1000.4
    verdict = interlock.evaluate(command, dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "expired"
    assert verdict.detail


def test_unknown_action_is_refused() -> None:
    interlock, clock, dog = make()
    verdict = interlock.evaluate(Command("moonwalk", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "unknown_action"
    assert "moonwalk" in (verdict.detail or "")


def test_forward_is_refused_at_the_emergency_distance() -> None:
    interlock, clock, dog = make()
    dog.set_distance(8.0)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"


def test_trot_is_refused_at_the_emergency_distance() -> None:
    """A trot is a forward gait: the sonar gate covers it exactly as it covers `forward`."""
    interlock, clock, dog = make()
    dog.set_distance(8.0)
    verdict = interlock.evaluate(Command("trot", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"


def test_backward_is_allowed_at_the_emergency_distance() -> None:
    """Retreat must stay available when something is in front of the dog."""
    interlock, clock, dog = make()
    dog.set_distance(8.0)
    verdict = interlock.evaluate(Command("backward", issued_at=clock()), dog.read())
    assert verdict.accepted is True


@pytest.mark.parametrize("action", ["forward", "trot"])
def test_invalid_distance_refuses_the_forward_family(action: str) -> None:
    """A dead sensor must not pin the dog in place, and must not authorise a blind run.

    Forward is refused while the front sensor answers invalid or not at all; the reason is the
    obstacle veto, and it names the invalid distance rather than a measured obstacle.
    """
    interlock, clock, dog = make()
    dog.set_distance(None)
    verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"
    assert "invalid" in (verdict.detail or "")


@pytest.mark.parametrize("action", ["backward", "turn_left", "turn_right"])
def test_invalid_distance_still_allows_retreat_and_turns(action: str) -> None:
    """A dead front sensor removes forward only; retreat and the turns still leave the spot."""
    interlock, clock, dog = make()
    dog.set_distance(None)
    verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
    assert verdict.accepted is True


@pytest.mark.parametrize("distance", [0.0, -5.0])
def test_a_non_positive_distance_is_not_a_clearance(distance: float) -> None:
    interlock, clock, dog = make()
    dog.set_distance(distance)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"
    assert "out of range" in (verdict.detail or "")


def test_forward_is_allowed_past_the_emergency_distance() -> None:
    interlock, clock, dog = make()
    dog.set_distance(40.0)
    assert interlock.evaluate(Command("forward", issued_at=clock()), dog.read()).accepted


def test_tilt_latches_and_blocks_motion_until_cleared() -> None:
    interlock, clock, dog = make()
    dog.set_distance(100.0)
    dog.set_imu(60.0, 0.0)

    first = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert first.accepted is False
    assert first.veto == "tilt"
    assert interlock.tilt_latched is True

    # The dog is upright again but nobody cleared the latch: motion is still refused.
    dog.set_imu(0.0, 0.0)
    again = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert again.accepted is False
    assert again.veto == "tilt"

    interlock.clear_tilt()
    cleared = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert cleared.accepted is True
    assert interlock.tilt_latched is False


def test_invalid_imu_neither_latches_nor_clears() -> None:
    interlock, clock, dog = make()
    dog.set_distance(100.0)
    dog.set_imu(None, None)
    assert interlock.evaluate(Command("forward", issued_at=clock()), dog.read()).accepted
    assert interlock.tilt_latched is False


def test_low_voltage_blocks_motion_and_posture_but_not_non_motion() -> None:
    """The battery floor outranks everything that moves the dog, a sit included.

    A pack that cannot hold a gait should not be asked to hold a posture either. What it must still
    do is let the dog say so: `rgb`, `sound`, `speak` and `head` are `non_motion`, so a flat battery
    cannot stop it whining about the flat battery.
    """
    interlock, clock, dog = make()
    dog.set_distance(100.0)
    dog.set_battery(5.9)
    refused = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert refused.accepted is False
    assert refused.veto == "low_voltage"

    posture = interlock.evaluate(Command("lie", issued_at=clock()), dog.read())
    assert posture.accepted is False
    assert posture.veto == "low_voltage"

    for action in ("rgb", "sound", "speak", "head", "stop"):
        verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
        assert verdict.accepted is True, action


# ------------------------------------------- the loaded-reading veto (#389)


def test_a_loaded_dip_refuses_motion_while_the_pack_still_reads_above_the_floor() -> None:
    """The rail collapsed under load while a single resting reading looked healthy (#389).

    The bench pack held 7.70 V idle and fell to 7.58 V the moment the servos drew: above the 6.4 V
    compiled floor and above the shipped 7.6 V, so the reading-in-hand veto can never see it. With
    `sag_margin_v` set, the dip is the evidence, and the refusal carries both numbers.
    """
    interlock, clock, dog = make(InterlockLimits(min_battery_v=7.6, sag_margin_v=0.1))
    dog.set_distance(100.0)
    dog.set_battery(7.8)
    assert interlock.evaluate(Command("forward", issued_at=clock()), dog.read()).accepted is True

    clock.t += 0.1
    dog.set_battery(7.65)  # the gait draws the rail down, but not below the floor
    dipped = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())

    assert dipped.accepted is False
    assert dipped.veto == "sag"
    assert "7.65 V" in dipped.detail  # the loaded reading
    assert "7.70 V" in dipped.detail  # 7.6 floor + 0.1 margin, the budget it would cross
    assert 7.65 > interlock.limits.min_battery_v  # the plain floor would not have fired

    # The escape hatch and the dog's ability to complain still work.
    for action in ("stop", "rgb", "speak"):
        verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
        assert verdict.accepted is True, action


def test_the_loaded_evidence_expires_with_the_window() -> None:
    """A dip that is over must stop vetoing, or a recovered pack could never walk again."""
    interlock, clock, dog = make(InterlockLimits(min_battery_v=7.6, sag_margin_v=0.1))
    dog.set_distance(100.0)
    dog.set_battery(7.65)
    assert interlock.evaluate(Command("forward", issued_at=clock()), dog.read()).veto == "sag"

    clock.t += SAG_WINDOW_S + 0.1
    dog.set_battery(7.8)
    recovered = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())

    assert recovered.accepted is True


def test_the_margin_ships_off_and_changes_nothing() -> None:
    """`movement.sag_margin_v` at 0 is the shipped value: the same trace is accepted."""
    interlock, clock, dog = make(InterlockLimits(min_battery_v=7.6))
    dog.set_distance(100.0)
    dog.set_battery(7.65)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())

    assert verdict.accepted is True


def test_the_margin_is_headroom_the_pack_has_to_show_at_rest() -> None:
    """Setting a margin raises the effective floor by that much, and says so as `sag`.

    A pack that reads inside the band has no room for the dip the margin exists to survive, and
    the refusal names the reading, the floor and the margin rather than pretending it is the floor.
    """
    interlock, clock, dog = make(InterlockLimits(min_battery_v=7.6, sag_margin_v=0.2))
    dog.set_distance(100.0)
    dog.set_battery(7.65)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())

    assert verdict.accepted is False
    assert verdict.veto == "sag"
    assert "7.65 V" in verdict.detail
    assert "7.80 V" in verdict.detail


def test_an_invalid_reading_is_not_sag_evidence() -> None:
    """A sensor that did not answer must neither veto nor authorise on the sag rule."""
    interlock, clock, dog = make(InterlockLimits(min_battery_v=7.6, sag_margin_v=0.2))
    dog.set_distance(100.0)
    dog.set_battery(None)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())

    assert verdict.accepted is True


def test_speed_is_clamped_to_the_board_limit() -> None:
    interlock, clock, dog = make(InterlockLimits(max_speed=150))
    dog.set_distance(100.0)
    verdict = interlock.evaluate(
        Command("forward", params={"speed": 255}, issued_at=clock()), dog.read()
    )
    assert verdict.accepted is True
    assert verdict.params["speed"] == 150
    assert verdict.detail is not None


def test_clamp_is_reported_once_per_session() -> None:
    interlock, clock, dog = make(InterlockLimits(max_speed=150))
    dog.set_distance(100.0)
    first = interlock.evaluate(
        Command("forward", params={"speed": 255}, issued_at=clock()), dog.read()
    )
    second = interlock.evaluate(
        Command("forward", params={"speed": 255}, issued_at=clock()), dog.read()
    )
    assert first.detail is not None
    assert second.detail is None
    assert second.params["speed"] == 150


def test_speed_within_limit_is_untouched() -> None:
    interlock, clock, dog = make()
    dog.set_distance(100.0)
    verdict = interlock.evaluate(
        Command("forward", params={"speed": 90}, issued_at=clock()), dog.read()
    )
    assert verdict.params["speed"] == 90
    assert verdict.detail is None


def test_junk_speed_falls_back_to_the_limit() -> None:
    interlock, clock, dog = make(InterlockLimits(max_speed=120))
    dog.set_distance(100.0)
    verdict = interlock.evaluate(
        Command("forward", params={"speed": "fast"}, issued_at=clock()), dog.read()
    )
    assert verdict.accepted is True
    assert verdict.params["speed"] == 120


@pytest.mark.parametrize("action", ["lie", "sit", "stand", "stretch", "wag_tail"])
def test_postures_are_not_gated_by_distance(action: str) -> None:
    """A sit with a wall 2 cm away is still a sit. Only the forward family answers to the sonar."""
    interlock, clock, dog = make()
    dog.set_distance(2.0)
    verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
    assert verdict.accepted is True


def test_veto_beats_source_priority() -> None:
    """A system-priority command is still refused by physics."""
    interlock, clock, dog = make()
    dog.set_distance(1.0)
    verdict = interlock.evaluate(
        Command("forward", source=Source.SYSTEM, issued_at=clock()), dog.read()
    )
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"


# ------------------------------------------------------------------ the classes
# One case per class. The class, not the name, decides which limits apply
# (`kernel/actions.py`); these are the four answers it can give.


def test_a_classified_catalog_action_is_admitted() -> None:
    """A catalog gesture stops being `unknown_action` once the classification says what it is."""
    interlock, clock, dog = make(repertoire={"high five": {"class": "posture"}})
    verdict = interlock.evaluate(Command("high five", issued_at=clock()), dog.read())
    assert verdict.accepted is True


def test_an_unclassified_name_is_refused_with_a_reason() -> None:
    """The catalog is the vocabulary: a spelling nothing classifies must not reach a servo."""
    interlock, clock, dog = make(repertoire={"high five": {"class": "posture"}})
    verdict = interlock.evaluate(Command("moonwalk", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "unknown_action"


def test_expression_is_not_gated_by_sonar_but_is_by_battery_and_tilt() -> None:
    """A bark needing clear sonar in front of it would not be a bark."""
    interlock, clock, dog = make()
    dog.set_distance(2.0)
    assert interlock.evaluate(Command("bark", issued_at=clock()), dog.read()).accepted is True

    dog.set_battery(5.0)
    battery = interlock.evaluate(Command("bark", issued_at=clock()), dog.read())
    assert battery.accepted is False
    assert battery.veto == "low_voltage"

    dog.set_battery(7.4)
    dog.set_imu(70.0, 0.0)
    tilted = interlock.evaluate(Command("bark", issued_at=clock()), dog.read())
    assert tilted.accepted is False
    assert tilted.veto == "tilt"


def test_tilt_latches_from_a_posture_command_too() -> None:
    """The latch is a property of the dog, not of the action that happened to notice the tilt."""
    interlock, clock, dog = make()
    dog.set_imu(60.0, 0.0)
    verdict = interlock.evaluate(Command("sit", issued_at=clock()), dog.read())
    assert verdict.veto == "tilt"
    assert interlock.tilt_latched is True


@pytest.mark.parametrize("action", ["backward", "turn_left", "turn_right"])
def test_retreat_and_turns_stay_available_at_the_emergency_distance(action: str) -> None:
    """Only the forward family answers to the sonar; the way out of a corner is not blocked."""
    interlock, clock, dog = make()
    dog.set_distance(8.0)
    assert interlock.evaluate(Command(action, issued_at=clock()), dog.read()).accepted is True


def test_non_motion_still_spends_its_deadman() -> None:
    """A stale LED request is as wrong as a stale gait."""
    interlock, clock, dog = make()
    command = Command("rgb", issued_at=clock(), ttl_ms=300)
    clock.t = 1000.4
    verdict = interlock.evaluate(command, dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "expired"


def test_non_motion_is_never_vetoed_by_a_sensor() -> None:
    """Distance, tilt and voltage are all hostile here; none may block a non-motion action."""
    interlock, clock, dog = make()
    dog.set_distance(1.0)
    dog.set_imu(89.0, 89.0)
    dog.set_battery(3.0)
    for action in ("rgb", "sound", "speak", "head", "rpy"):
        verdict = interlock.evaluate(Command(action, issued_at=clock()), dog.read())
        assert verdict.accepted is True, action


def test_the_locomotion_floor_survives_a_config_that_tries_to_weaken_it() -> None:
    """A class map is not a way to switch the obstacle stop off."""
    interlock, clock, dog = make(repertoire={"forward": {"class": "non_motion"}})
    dog.set_distance(5.0)
    verdict = interlock.evaluate(Command("forward", issued_at=clock()), dog.read())
    assert verdict.accepted is False
    assert verdict.veto == "obstacle"


# -------------------------------------- the one configurable limit (#208)


def test_the_battery_floor_defaults_to_the_compiled_one() -> None:
    assert interlock_limits_from_settings({}).min_battery_v == MIN_BATTERY_FLOOR_V


def test_an_operator_may_raise_the_floor() -> None:
    """A tired pack wants a higher floor, and narrowing the envelope is always allowed."""
    limits = interlock_limits_from_settings({"movement": {"min_battery_v": 7.2}})

    assert limits.min_battery_v == 7.2


def test_a_lower_value_cannot_widen_the_veto(caplog) -> None:
    """The schema refuses it at load; this is the second line of defence (#208)."""
    with caplog.at_level(logging.WARNING, logger="houndmind_ai.act.interlock"):
        limits = interlock_limits_from_settings({"movement": {"min_battery_v": 6.0}})

    assert limits.min_battery_v == MIN_BATTERY_FLOOR_V
    assert any("widen" in record.getMessage() for record in caplog.records)


@pytest.mark.parametrize(
    "settings",
    [None, {}, {"movement": None}, {"movement": {"min_battery_v": "high"}}, {"movement": []}],
)
def test_an_unusable_section_still_yields_the_floor(settings) -> None:
    """A runtime built without validation must not end up with a wider veto by accident."""
    assert interlock_limits_from_settings(settings).min_battery_v == MIN_BATTERY_FLOOR_V


def test_the_other_limits_stay_compiled_in() -> None:
    """Only the battery floor is config: the rest describe the hardware, not this pack."""
    limits = interlock_limits_from_settings(
        {"movement": {"min_battery_v": 7.0, "max_speed": 255, "emergency_stop_cm": 1.0}}
    )

    assert limits.max_speed == InterlockLimits().max_speed
    assert limits.emergency_stop_cm == InterlockLimits().emergency_stop_cm


def test_the_sag_margin_ships_at_zero_and_is_read_from_the_same_section() -> None:
    """#389's key: off by default, and only a margin when it is a non-negative number."""
    assert interlock_limits_from_settings({}).sag_margin_v == 0.0
    assert interlock_limits_from_settings({"movement": {"sag_margin_v": 0.4}}).sag_margin_v == 0.4
    limits = interlock_limits_from_settings(
        {"movement": {"min_battery_v": 7.6, "sag_margin_v": 0.3}}
    )
    assert (limits.min_battery_v, limits.sag_margin_v) == (7.6, 0.3)


@pytest.mark.parametrize("raw", [-0.1, "lots", None, float("nan"), []])
def test_an_unusable_margin_leaves_the_veto_off(raw) -> None:
    """A negative margin would ask the veto to accept a rail below the floor it protects."""
    limits = interlock_limits_from_settings({"movement": {"sag_margin_v": raw}})

    assert limits.sag_margin_v == 0.0

