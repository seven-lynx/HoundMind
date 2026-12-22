"""The client-facing snapshot says who is driving and what the watchdog is doing.

`GET /api/v1/state` and the WS `state` message are the only things a phone renders, so the fields
that answer "why did the dog do that" belong here, not in a log the client cannot read.
"""

from __future__ import annotations

from types import SimpleNamespace

from houndmind_ai.behavior.routine_runner import RoutineRun
from houndmind_ai.core.runtime import RuntimeContext
from houndmind_ai.kernel.decisions import DecisionRecord
from houndmind_ai.services.state import build_state


def test_actuators_name_the_source_that_won_the_tick() -> None:
    context = RuntimeContext()
    context.set(
        "motion_command",
        {
            "action": "forward",
            "canonical_action": "forward",
            "source": "watchdog",
            "issued_at": 10.0,
        },
    )
    context.set("motion_verdict", {"accepted": True})

    state = build_state(context, now=11.0)

    assert state["actuators"]["last_command"] == "forward"
    assert state["actuators"]["source"] == "watchdog"
    assert state["actuators"]["since_s"] == 1.0


def test_a_veto_is_reported_with_its_reason() -> None:
    context = RuntimeContext()
    context.set("motion_verdict", {"accepted": False, "veto": "obstacle", "detail": "8.0 cm"})

    actuators = build_state(context, now=0.0)["actuators"]

    assert actuators["vetoed"] is True
    assert actuators["veto"] == "obstacle"


def test_a_silent_tick_is_not_a_veto_and_says_which_it_was() -> None:
    """`silent` and `undecided` were both `null` before #270; a client could not tell them apart."""
    silent = RuntimeContext()
    silent.set("motion_verdict", {"accepted": False, "status": "silent", "sources": []})
    actuators = build_state(silent, now=0.0)["actuators"]
    assert actuators["verdict"] == "silent"
    assert actuators["vetoed"] is False

    undecided = RuntimeContext()
    undecided.set(
        "motion_verdict",
        {"accepted": False, "status": "undecided", "sources": ["navigation"]},
    )
    actuators = build_state(undecided, now=0.0)["actuators"]
    assert actuators["verdict"] == "undecided"
    # Something asked and was refused, so this is a veto even though no intent won the tick.
    assert actuators["vetoed"] is True


def test_displaced_counts_the_intents_that_lost() -> None:
    context = RuntimeContext()
    context.set("motion_cancel", [{"action": "forward"}, {"action": "sit"}])

    assert build_state(context, now=0.0)["actuators"]["displaced"] == 2


def test_the_supervisor_block_is_quiet_by_default() -> None:
    supervisor = build_state(RuntimeContext(), now=0.0)["supervisor"]

    assert supervisor == {
        "holding": False,
        "reason": None,
        "restarts": [],
        "failed": [],
        "exempt": {},
    }


def test_the_supervisor_block_names_the_modules_it_will_not_restart() -> None:
    """`api` ships exempt, so "no API" must be distinguishable from "API healthy" (#25)."""
    context = RuntimeContext()
    context.set(
        "watchdog_status",
        {"restart": [], "failed": [], "exempt": {"api": "exempt by settings.watchdog.ignore_modules"}},
    )

    assert build_state(context, now=0.0)["supervisor"]["exempt"] == {
        "api": "exempt by settings.watchdog.ignore_modules"
    }


def test_the_supervisor_block_reports_a_hold_and_a_restart() -> None:
    context = RuntimeContext()
    context.set("watchdog_hold", {"reason": "sensor stale", "timestamp": 5.0})
    context.set("watchdog_status", {"restart": ["scanning"], "failed": ["api"]})

    supervisor = build_state(context, now=6.0)["supervisor"]

    assert supervisor["holding"] is True
    assert supervisor["reason"] == "sensor stale"
    assert supervisor["restarts"] == ["scanning"]
    assert supervisor["failed"] == ["api"]


def test_the_snapshot_carries_the_decision_record() -> None:
    """One record, four surfaces: this is the one a client renders without a socket."""
    context = RuntimeContext()
    context.set(
        "decision_record",
        DecisionRecord(ts=7.0, mode="patrol", intent="forward", source="navigation"),
    )

    decision = build_state(context, now=8.0)["decision"]

    assert decision["ts"] == 7.0
    assert decision["intent"] == "forward"
    assert decision["confidence"] is None, "unmeasured is null, never 0.0"


def test_no_decision_yet_is_null_not_an_empty_record() -> None:
    """Before the first tick the dog has decided nothing; an empty object would claim it had."""
    assert build_state(RuntimeContext(), now=0.0)["decision"] is None


def test_the_snapshot_carries_the_running_routine() -> None:
    """One object, three surfaces: `GET /routines`' `current`, this block, and the `routine` event.

    A client that was told `202` by `POST /routines/{id}/run` needs to see whether the run actually
    started and how far it got, without a second route in the loop.
    """
    context = RuntimeContext()
    context.set(
        "routine_run",
        RoutineRun(
            routine_id="morning",
            name="Morning greeting",
            total=3,
            index=1,
            action="sit",
            started_at=5.0,
        ),
    )

    routines = build_state(context, now=6.0)["routines"]

    assert routines["id"] == "morning"
    assert routines["name"] == "Morning greeting"
    assert routines["index"] == 1
    assert routines["total"] == 3
    assert routines["state"] == "running"
    assert routines["action"] == "sit"


def test_no_routine_yet_is_null_not_an_empty_run() -> None:
    """`null` is "nothing has been played"; an empty object would be a run with no steps."""
    assert build_state(RuntimeContext(), now=0.0)["routines"] is None


def test_the_snapshot_carries_the_loop_budget() -> None:
    """`runtime_performance` was published every tick and read by nothing (#124)."""
    context = RuntimeContext()
    context.set(
        "runtime_performance",
        {
            "tick_hz_target": 5,
            "tick_hz_actual": 4.8,
            "tick_duration_s": 0.04,
            "tick_duration_avg_s": 0.0412,
            "tick_overrun_s": 0.0,
            "loop_delay_s": 0.2,
        },
    )

    perf = build_state(context, now=0.0)["perf"]

    assert perf["tick_hz_target"] == 5.0
    assert perf["tick_ms"] == 41.2
    assert perf["tick_overrun_ms"] == 0.0
    assert perf["loop_delay_ms"] == 200.0


def test_no_performance_record_is_null_not_zero() -> None:
    """Before the loop's first tick there is no measurement, and 0 ms would claim a free loop."""
    assert build_state(RuntimeContext(), now=0.0)["perf"] == {
        "tick_hz_target": None,
        "tick_hz_actual": None,
        "tick_ms": None,
        "tick_overrun_ms": None,
        "loop_delay_ms": None,
    }


def test_the_safety_block_says_whether_safety_is_overriding() -> None:
    context = RuntimeContext()

    assert build_state(context, now=0.0)["safety"] == {"active": False, "emergency_stop": False}

    context.set("safety_active", True)
    context.set("emergency_stop_active", True)

    assert build_state(context, now=0.0)["safety"] == {"active": True, "emergency_stop": True}


def test_nav_reports_whether_the_heading_was_calibrated() -> None:
    """A calibrated heading and a drifting one look the same in `decision` (#125)."""
    context = RuntimeContext()

    assert build_state(context, now=0.0)["nav"]["heading_calibrated"] is False

    context.set("orientation_calibration_ok", True)

    assert build_state(context, now=0.0)["nav"]["heading_calibrated"] is True


def test_health_reports_the_session_high_water_marks() -> None:
    context = RuntimeContext()
    context.set("health_high_water", {"temp_c": 71.5, "gpu_temp_c": 68.0, "junk": "n/a"})

    high_water = build_state(context, now=0.0)["health"]["high_water"]

    assert high_water == {"temp_c": 71.5, "gpu_temp_c": 68.0}
    assert build_state(RuntimeContext(), now=0.0)["health"]["high_water"] == {}

# ------------------------------------------------------------- the head sweep (#169)


def test_no_scan_yet_is_an_absent_block_not_zeros() -> None:
    """`null` and "a sweep that measured nothing" are different answers."""
    context = RuntimeContext()

    assert build_state(context, now=0.0)["scan"] is None


def test_a_sweep_is_summarised_with_its_bearing_count() -> None:
    context = RuntimeContext()
    context.set(
        "scan_latest",
        {
            "mode": "sweep",
            "timestamp": 4211.9,
            "angles": {"-45": 120.0, "0": 88.0, "45": 140.0},
        },
    )

    scan = build_state(context, now=4212.0)["scan"]

    assert scan == {"mode": "sweep", "timestamp": 4211.9, "samples": 3, "valid_samples": None}
    assert "angles" not in scan, "the bearings are a separate read, not part of the 10 Hz frame"


def test_a_three_way_scan_counts_only_the_bearings_that_read() -> None:
    context = RuntimeContext()
    context.set(
        "scan_latest",
        {"mode": "three_way", "timestamp": 5.0, "forward": 90.0, "right": 40.0},
    )

    scan = build_state(context, now=6.0)["scan"]

    assert scan == {"mode": "three_way", "timestamp": 5.0, "samples": 2, "valid_samples": None}


def test_a_scan_reports_how_many_bearings_were_actually_measured() -> None:
    """#400: the count of valid bearings is a number, and `null` when nothing says (#400)."""
    context = RuntimeContext()
    context.set(
        "scan_latest",
        {
            "mode": "sweep",
            "timestamp": 7.0,
            "angles": {"0": 0.0, "90": 55.0},
            "valid": {"0": False, "90": True},
        },
    )

    scan = build_state(context, now=8.0)["scan"]

    assert scan == {"mode": "sweep", "timestamp": 7.0, "samples": 2, "valid_samples": 1}


def test_a_reading_with_no_mode_or_timestamp_is_not_reported() -> None:
    context = RuntimeContext()
    context.set("scan_latest", {"mode": "", "timestamp": 5.0})

    assert build_state(context, now=6.0)["scan"] is None


def test_the_imu_flag_follows_the_hal_not_the_tilt_table() -> None:
    """`tilt_warning` is written only by `safety`, which ships disabled (#206).

    The HAL fills `SensorSnapshot.imu_valid` on a successful read (`hal/vendor.py`), and that is
    the measurement. A snapshot that consulted the tilt table alone called a working IMU invalid
    on every default install — the bench dog answered `hardware_checkup --skip-motion` with real
    acc/gyro values while `/state` reported `imu_valid: false`.
    """
    context = RuntimeContext()
    context.set("sensor_reading", SimpleNamespace(imu_valid=True))

    sensors = build_state(context, now=0.0)["sensors"]

    assert sensors["imu_valid"] is True
    # The vendor layer does not compute attitude, so the angles stay absent rather than zero.
    assert sensors["pitch_deg"] is None
    assert sensors["roll_deg"] is None


def test_a_tilt_table_still_counts_as_a_valid_imu() -> None:
    """The other direction: an attitude that exists was computed from a valid IMU."""
    context = RuntimeContext()
    context.set("tilt_warning", {"pitch": 1.5, "roll": -0.5})

    sensors = build_state(context, now=0.0)["sensors"]

    assert sensors["imu_valid"] is True
    assert sensors["pitch_deg"] == 1.5
    assert sensors["roll_deg"] == -0.5


def test_no_imu_reading_and_no_tilt_is_invalid() -> None:
    """Absence is absence: neither source spoke, so the client is told the IMU did not answer."""
    assert build_state(RuntimeContext(), now=0.0)["sensors"]["imu_valid"] is False


def test_no_session_block_is_null_not_a_clean_start() -> None:
    """A runtime built without a `SessionMarker` recorded nothing (#214).

    Reporting that as a clean start would be inventing evidence, so it is null.
    """
    assert build_state(RuntimeContext(), now=0.0)["session"] is None


def test_the_session_block_reports_how_the_last_run_ended() -> None:
    context = RuntimeContext()
    context.set(
        "session",
        {
            "started_at": 100.0,
            "trace_id": "abc",
            "previous_ending": "reboot",
            "previous_started_at": 50.0,
            "previous_pid": 4242,
            "boot_changed": True,
            "throttled": "0x50000",
        },
    )

    assert build_state(context, now=200.0)["session"] == {
        "started_at": 100.0,
        "trace_id": "abc",
        "previous_ending": "reboot",
        "previous_started_at": 50.0,
        "previous_pid": 4242,
        "boot_changed": True,
        "throttled": "0x50000",
    }


def test_the_room_block_is_null_until_a_room_is_named() -> None:
    """`null` means the room module has not answered, not that the dog is outside every room."""
    assert build_state(RuntimeContext(), now=0.0)["room"] is None


def test_the_room_block_is_the_published_room() -> None:
    context = RuntimeContext()
    context.set(
        "current_room",
        {"id": "kitchen", "name": "Kitchen", "valid": False, "source": "place", "reason": "no_rooms"},
    )

    assert build_state(context, now=0.0)["room"] == {
        "id": "kitchen",
        "name": "Kitchen",
        "valid": False,
        "source": "place",
        "reason": "no_rooms",
    }


def test_a_malformed_session_block_is_normalised_not_trusted() -> None:
    context = RuntimeContext()
    context.set(
        "session",
        {"started_at": "yesterday", "trace_id": 7, "previous_pid": True, "boot_changed": 1},
    )

    assert build_state(context, now=0.0)["session"] == {
        "started_at": None,
        "trace_id": None,
        "previous_ending": None,
        "previous_started_at": None,
        "previous_pid": None,
        "boot_changed": True,
        "throttled": None,
    }


def test_the_explore_block_is_null_until_autonomy_explores() -> None:
    assert build_state(RuntimeContext(), now=0.0)["explore"] is None


def test_the_explore_block_carries_the_envelope_and_names_the_bound() -> None:
    context = RuntimeContext()
    context.set(
        "explore_envelope",
        {
            "travelled_cm": 118.4,
            "elapsed_s": 12.5,
            "max_distance_cm": 300.0,
            "max_time_s": 0.0,
            "latched": True,
            "bound": "distance",
        },
    )

    assert build_state(context, now=0.0)["explore"] == {
        "travelled_cm": 118.4,
        "elapsed_s": 12.5,
        "max_distance_cm": 300.0,
        "max_time_s": 0.0,
        "latched": True,
        "bound": "distance",
    }


def test_an_explore_block_with_junk_is_normalised() -> None:
    context = RuntimeContext()
    context.set(
        "explore_envelope",
        {
            "travelled_cm": "far",
            "elapsed_s": True,
            "max_distance_cm": None,
            "max_time_s": 5.0,
            "latched": 1,
            "bound": "sideways",
        },
    )

    assert build_state(context, now=0.0)["explore"] == {
        "travelled_cm": None,
        "elapsed_s": None,
        "max_distance_cm": None,
        "max_time_s": 5.0,
        "latched": True,
        "bound": None,
    }


def test_the_home_return_block_is_null_until_the_module_ticks() -> None:
    assert build_state(RuntimeContext(), now=0.0)["home_return"] is None


def test_the_home_return_block_carries_the_watch() -> None:
    context = RuntimeContext()
    context.set(
        "home_return",
        {
            "state": "returning",
            "tier": "dead_reckoning",
            "demoted_ticks": 10,
            "demotion_ticks": 10,
            "fired": True,
            "published": 1,
            "goal_cm": {"x_cm": 0.0, "y_cm": 0.0},
            "reason": None,
        },
    )

    assert build_state(context, now=0.0)["home_return"] == {
        "state": "returning",
        "tier": "dead_reckoning",
        "demoted_ticks": 10.0,
        "demotion_ticks": 10.0,
        "fired": True,
        "published": 1.0,
        "goal_cm": {"x_cm": 0.0, "y_cm": 0.0},
        "reason": None,
    }
