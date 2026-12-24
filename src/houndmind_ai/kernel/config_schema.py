"""A real schema for `config/settings.jsonc`.

The previous validator was ~170 lines of ``warnings.append(...)`` that only logged. Nothing
was rejected, so ``tick_hz: "fast"`` loaded, a misspelled key vanished without a word, and —
worst of all — any key placed under ``modules.<name>`` beyond ``enabled``/``required`` was
silently discarded by the config model while still being documented as if it worked.

This module makes a bad config a load-time error with a path and a suggestion, before any
hardware is touched. It is deliberately dependency-free: specs are plain dataclasses, so
validation costs nothing on a Pi and adds nothing to the install.

Scope: `loop`, `modules` and `profiles` are strict today. `settings` is validated
structurally only (it must be a table) and grows section by section.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Any
from urllib.parse import urlparse

# The action classes are the command vocabulary's own enum, so the schema and the interlock cannot
# disagree about the four strings. `kernel/commands.py` imports nothing but the stdlib, which is
# what keeps this module's "dependency-free" promise intact.
from houndmind_ai.kernel.commands import ActionClass

__all__ = [
    "AnyValue",
    "Bool",
    "ConfigError",
    "FloatSpec",
    "IntSpec",
    "json_schema",
    "KNOWN_MODULES",
    "ListOf",
    "MapOf",
    "Problem",
    "Section",
    "StrSpec",
    "inference_tier_problems",
    "validate_config_tree",
    "validate_settings_section",
]


@dataclass(frozen=True)
class Problem:
    """One reason a config file was rejected."""

    path: str
    message: str
    hint: str | None = None

    def __str__(self) -> str:
        suffix = f" (did you mean '{self.hint}'?)" if self.hint else ""
        return f"{self.path}: {self.message}{suffix}"


class ConfigError(ValueError):
    """Raised when a config file cannot be accepted."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = list(problems)
        super().__init__(self.format())

    def format(self) -> str:
        if not self.problems:
            return "configuration is invalid"
        lines = [f"configuration has {len(self.problems)} problem(s):"]
        lines.extend(f"  - {problem}" for problem in self.problems)
        return "\n".join(lines)


# --------------------------------------------------------------------------- specs


class Spec:
    """Base spec. Subclasses return (normalised_value, problems)."""

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        raise NotImplementedError


@dataclass(frozen=True)
class AnyValue(Spec):
    """Pass-through, for sections that are only checked for being the right shape."""

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        return value, []


@dataclass(frozen=True)
class Bool(Spec):
    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if isinstance(value, bool):
            return value, []
        return value, [Problem(path, f"expected true or false, got {value!r}")]


@dataclass(frozen=True)
class IntSpec(Spec):
    minimum: int | None = None
    maximum: int | None = None
    allow_none: bool = False

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if value is None and self.allow_none:
            return None, []
        # bool is an int subclass; `"enabled": true` is not a tick rate.
        if isinstance(value, bool) or not isinstance(value, int):
            return value, [Problem(path, f"expected an integer, got {value!r}")]
        if self.minimum is not None and value < self.minimum:
            return value, [Problem(path, f"must be >= {self.minimum}, got {value}")]
        if self.maximum is not None and value > self.maximum:
            return value, [Problem(path, f"must be <= {self.maximum}, got {value}")]
        return value, []


@dataclass(frozen=True)
class FloatSpec(Spec):
    minimum: float | None = None
    maximum: float | None = None
    exclusive_minimum: bool = False
    allow_none: bool = False

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if value is None and self.allow_none:
            return None, []
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value, [Problem(path, f"expected a number, got {value!r}")]
        number = float(value)
        if number != number:  # NaN
            return value, [Problem(path, "must be a real number, got NaN")]
        if self.minimum is not None:
            if self.exclusive_minimum and number <= self.minimum:
                return value, [Problem(path, f"must be > {self.minimum}, got {number}")]
            if not self.exclusive_minimum and number < self.minimum:
                return value, [Problem(path, f"must be >= {self.minimum}, got {number}")]
        if self.maximum is not None and number > self.maximum:
            return value, [Problem(path, f"must be <= {self.maximum}, got {number}")]
        return number, []


@dataclass(frozen=True)
class StrSpec(Spec):
    choices: tuple[str, ...] = ()
    allow_none: bool = False

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if value is None and self.allow_none:
            return None, []
        if not isinstance(value, str):
            return value, [Problem(path, f"expected a string, got {value!r}")]
        if self.choices and value not in self.choices:
            suggestion = get_close_matches(value, self.choices, n=1)
            return value, [
                Problem(
                    path,
                    f"must be one of {', '.join(self.choices)}, got {value!r}",
                    suggestion[0] if suggestion else None,
                )
            ]
        return value, []


@dataclass(frozen=True)
class ListOf(Spec):
    item: Spec = field(default_factory=AnyValue)
    # Fixed-length lists exist: `mapping.grid_size` is indexed as `[0]` and `[1]`.
    length: int | None = None
    allow_none: bool = False

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if value is None and self.allow_none:
            return None, []
        if not isinstance(value, list):
            return value, [Problem(path, f"expected a list, got {value!r}")]
        problems: list[Problem] = []
        if self.length is not None and len(value) != self.length:
            return value, [
                Problem(path, f"expected {self.length} entries, got {len(value)}")
            ]
        out: list[Any] = []
        for index, entry in enumerate(value):
            normalised, found = self.item.validate(entry, f"{path}[{index}]")
            out.append(normalised)
            problems.extend(found)
        return out, problems


@dataclass(frozen=True)
class MapOf(Spec):
    """A table whose keys the file chooses: profile names, and `modules` when `known` pins them."""

    value: Spec = field(default_factory=AnyValue)
    # When set, the keys are not user-chosen after all: `modules` takes only names this build
    # registers, so a retired name or a typo cannot load and be silently ignored (#392).
    known: frozenset[str] | None = None

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if not isinstance(value, dict):
            return value, [Problem(path, f"expected a table, got {value!r}")]
        problems: list[Problem] = []
        out: dict[str, Any] = {}
        for key, entry in value.items():
            if not isinstance(key, str):
                problems.append(Problem(path, f"keys must be strings, got {key!r}"))
                continue
            if self.known is not None and key not in self.known:
                problems.append(_module_name_problem(f"{path}.{key}", key))
                continue
            normalised, found = self.value.validate(entry, f"{path}.{key}")
            out[key] = normalised
            problems.extend(found)
        return out, problems


# The module names `main.build_registry` registers. Validation runs before the registry is
# built, so this list is static - and `tests/test_config_schema.py` fails when the two drift
# apart, which is the only thing that keeps a copied list honest.
KNOWN_MODULES: frozenset[str] = frozenset(
    {
        "api",
        "assistant",
        "attention",
        "balance",
        "behavior",
        "calibration",
        "decision_log",
        "energy_emotion",
        "event_log",
        "face_recognition",
        "habituation",
        "hal",
        "home_return",
        "hal_motors",
        "hal_sensors",
        "health",
        "led_manager",
        "localization",
        "mapping",
        "motion_gateway",
        "navigation",
        "odometry",
        "orientation",
        "perception",
        "place_navigator",
        "place_recognition",
        "room_context",
        "room_run",
        "route_follower",
        "routine_runner",
        "safety",
        "scanning",
        "semantic_labeler",
        "sensor_health",
        "slam_pi4",
        "vision",
        "vision_pi4",
        "voice",
        "watchdog",
    }
)

# Names that used to be modules, and what replaced them (`None`: nothing did). A retired name
# is not a typo, so it is answered with its replacement rather than a fuzzy guess.
_RETIRED_MODULES: dict[str, str | None] = {
    "telemetry_dashboard": "api",  # the control plane's web app took over the dashboard
    "wifi_localization": None,
}


def _module_name_problem(path: str, name: str) -> Problem:
    """Why `modules.<name>` was refused, and the name it was probably meant to be.

    A typo matters more than it looks: `modules.watchdg` would disable a guard without a word,
    which is exactly the mistake the strict sections exist to catch.
    """
    if name in _RETIRED_MODULES:
        replacement = _RETIRED_MODULES[name]
        message = (
            f"module was retired; '{replacement}' replaces it"
            if replacement
            else "module was retired; nothing replaces it, so delete the entry"
        )
        return Problem(path, message)
    suggestion = get_close_matches(name, sorted(KNOWN_MODULES), n=1)
    return Problem(
        path,
        "unknown module name; no module of that name is registered",
        suggestion[0] if suggestion else None,
    )


@dataclass(frozen=True)
class Section(Spec):
    """A fixed-shape table. Unknown keys are an error, with a suggestion."""

    fields: dict[str, Spec] = field(default_factory=dict)
    allow_extra: bool = False

    def validate(self, value: Any, path: str) -> tuple[Any, list[Problem]]:
        if not isinstance(value, dict):
            return value, [Problem(path, f"expected a table, got {value!r}")]
        problems: list[Problem] = []
        out: dict[str, Any] = {}
        known = list(self.fields)
        for key, entry in value.items():
            if key not in self.fields:
                if self.allow_extra:
                    out[key] = entry
                    continue
                suggestion = get_close_matches(str(key), known, n=1)
                problems.append(
                    Problem(
                        f"{path}.{key}",
                        "unknown key; it would be ignored",
                        suggestion[0] if suggestion else None,
                    )
                )
                continue
            normalised, found = self.fields[key].validate(entry, f"{path}.{key}")
            out[key] = normalised
            problems.extend(found)
        return out, problems


# ------------------------------------------------------------------ tree schema

_LOOP = Section(
    fields={
        "tick_hz": IntSpec(minimum=1, maximum=100),
        # None means "run until stopped", which is the only sane default for a service.
        "max_cycles": IntSpec(minimum=1, allow_none=True),
    }
)

_MODULE_ENTRY = Section(fields={"enabled": Bool(), "required": Bool()})

# ------------------------------------------------------------- settings sections
#
# `settings` used to be checked only for being a table, so a typo in a section name read as
# `{}` at every consumer and the value was re-coerced ad hoc where it was finally used (H-08).
# Each section below is a transcription of what its consumers actually read — the key set is
# the union of the shipped file and the code — so a key nothing reads, or a value of the wrong
# type, is rejected at load instead of at 3 a.m. on the dog.

# Reusable bounds. A servo speed is a PWM duty in percent, a yaw limit is a head angle, a
# filter coefficient is a fraction. Naming them once keeps the sections readable.
_FRACTION = FloatSpec(minimum=0.0, maximum=1.0)
_ALPHA = FloatSpec(minimum=0.0, maximum=1.0, exclusive_minimum=True)
_NON_NEGATIVE = FloatSpec(minimum=0.0)
_POSITIVE = FloatSpec(minimum=0.0, exclusive_minimum=True)
_SERVO_SPEED = IntSpec(minimum=0, maximum=255)
_NAMES = ListOf(StrSpec())
_NULLABLE_STR = StrSpec(allow_none=True)

# `hal/sensors.py` — SensorService reads one key per knob, each through `as_float`/
# `as_int`, so ints are accepted where a float is wanted and normalised here.
_SENSORS = Section(
    fields={
        "poll_hz": _POSITIVE,
        "history_size": IntSpec(minimum=1),
        "enable_ultrasonic": Bool(),
        "enable_touch": Bool(),
        "enable_sound": Bool(),
        "enable_imu": Bool(),
        # Pack voltage is an ADC read on the bus the servos share, so it has its own cadence.
        "battery_poll_s": _NON_NEGATIVE,
        "distance_samples": IntSpec(minimum=1),
        "distance_sample_delay_s": _NON_NEGATIVE,
        "distance_use_median": Bool(),
        "distance_debounce_s": _NON_NEGATIVE,
        "distance_min_cm": _NON_NEGATIVE,
        "distance_max_cm": _NON_NEGATIVE,
        "distance_outlier_reject_z": _NON_NEGATIVE,
        "distance_ema_alpha": _FRACTION,
        "touch_debounce_s": _NON_NEGATIVE,
        "sound_direction_on_detect": Bool(),
        "imu_lpf_alpha": _FRACTION,
    }
)

# `hal/motors.py` — the action cooldown and the head-follow behaviour.
_MOTORS = Section(
    fields={
        "min_action_interval_s": _NON_NEGATIVE,
        "head_turn_follow_enabled": Bool(),
        "head_turn_follow_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "head_turn_follow_speed": _SERVO_SPEED,
        "head_turn_follow_hold_s": _NON_NEGATIVE,
        "head_turn_follow_respect_scanning": Bool(),
        "head_turn_follow_scan_block_s": _NON_NEGATIVE,
        "head_turn_follow_respect_attention": Bool(),
        "head_turn_follow_attention_block_s": _NON_NEGATIVE,
    }
)

# `safety/sensor_health.py` — stale thresholds and the LED colours it asks for.
_SENSOR_HEALTH = Section(
    fields={
        "enabled": Bool(),
        "led_ok_color": StrSpec(),
        "led_warning_color": StrSpec(),
        "led_error_color": StrSpec(),
        "log_enabled": Bool(),
        "ultrasonic_stale_s": _NON_NEGATIVE,
        "imu_stale_s": _NON_NEGATIVE,
        "touch_stale_s": _NON_NEGATIVE,
        "sound_stale_s": _NON_NEGATIVE,
        "error_is_critical": Bool(),
    }
)

# `safety/watchdog.py` + `kernel/supervisor.py`. One policy for "the machine is not well": hold
# motion when the data is stale, restart modules that stopped ticking with exponential backoff.
# `restart_cooldown_s` is the *base* delay of that backoff, not a flat one.
_WATCHDOG = Section(
    fields={
        "enabled": Bool(),
        "sensor_timeout_s": _POSITIVE,
        "scan_timeout_s": _POSITIVE,
        "module_timeout_s": _POSITIVE,
        "monitor_modules": _NAMES,
        "ignore_modules": _NAMES,
        "restart_cooldown_s": _NON_NEGATIVE,
        "restart_backoff_factor": FloatSpec(minimum=1.0),
        "restart_max_delay_s": _NON_NEGATIVE,
        "max_restarts": IntSpec(minimum=0),
        "healthy_after_s": _NON_NEGATIVE,
        "startup_grace_s": _NON_NEGATIVE,
    }
)

# `safety/balance.py` — posture compensation while walking.
_BALANCE = Section(
    fields={
        "enabled": Bool(),
        "update_hz": _NON_NEGATIVE,
        "compensation_scale": _NON_NEGATIVE,
        "max_pitch_deg": _POSITIVE,
        "max_roll_deg": _POSITIVE,
        "lpf_alpha": _ALPHA,
        "active_when_moving": Bool(),
        "active_actions": _NAMES,
    }
)

# `safety/supervisor.py` — the veto thresholds, plus the override precedence list whose
# entries are the producers the supervisor clears, so an unknown name there is dead text.
_SAFETY = Section(
    fields={
        "too_close_cm": _NON_NEGATIVE,
        "emergency_stop_enabled": Bool(),
        "emergency_stop_cm": _NON_NEGATIVE,
        "emergency_stop_action": StrSpec(),
        "emergency_stop_cooldown_s": _NON_NEGATIVE,
        "emergency_stop_use_hardware_stop": Bool(),
        "tilt_threshold_deg": _POSITIVE,
        "tilt_action": StrSpec(),
        "tilt_cooldown_s": _NON_NEGATIVE,
        "override_priority": ListOf(
            StrSpec(choices=("safety", "watchdog", "navigation", "place", "behavior"))
        ),
        "override_clear_lower": Bool(),
    }
)

# `core/logging_setup.py` + `logging/event_logger.py` + `safety/health_monitor.py`. The
# legacy aliases (`log_file`, `level`, `backup_count`, `context`) are still accepted by
# `setup_logging` for direct callers, but they are not config keys any more: the shipped
# names are the documented ones, and a file using an old spelling gets a did-you-mean.
_LOGGING = Section(
    fields={
        "enable_console": Bool(),
        "enable_file": Bool(),
        "log_dir": StrSpec(),
        "log_file_name": StrSpec(),
        "console_level": StrSpec(choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")),
        "log_level": StrSpec(choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")),
        "log_file_max_mb": IntSpec(minimum=1),
        "log_file_backups": IntSpec(minimum=0),
        "log_max_entries": IntSpec(minimum=1),
        "status_log_enabled": Bool(),
        "status_log_interval_s": _NON_NEGATIVE,
        "event_log_enabled": Bool(),
        "event_log_interval_s": _NON_NEGATIVE,
        "event_log_max_entries": IntSpec(minimum=1),
        "event_log_file_enabled": Bool(),
        "event_log_path": StrSpec(),
        "event_log_max_mb": IntSpec(minimum=1),
        # The decision feed: its own flag and file, because `/decisions` must keep working on a
        # device that turned the event log off. The file defaults to off there (9 MB/hour at
        # 10 Hz); the ring in memory does not.
        "decision_log_enabled": Bool(),
        "decision_log_file_enabled": Bool(),
        "decision_log_max_entries": IntSpec(minimum=1),
        "decision_log_path": StrSpec(),
        "decision_log_max_mb": IntSpec(minimum=1),
    }
)

# `core/runtime.py`, `navigation/scanning.py`, `safety/health_monitor.py`. `runtime_ema_alpha`
# was read by the runtime but shipped nowhere, which is how a knob becomes folklore; it is a
# real key now, spelled out in the shipped file. `health_actions` names the levers
# `health_monitor` knows how to pull, so the choices mirror that branch.
_PERFORMANCE = Section(
    fields={
        "scan_interval_min_s": _NON_NEGATIVE,
        "scan_interval_max_s": _NON_NEGATIVE,
        "sensor_poll_hz_max": _POSITIVE,
        "health_load_per_core_warn_multiplier": _POSITIVE,
        "health_temp_warn_c": _POSITIVE,
        "health_gpu_temp_warn_c": _POSITIVE,
        "health_mem_used_warn_pct": FloatSpec(minimum=0.0, maximum=100.0),
        "health_monitor_interval_s": _POSITIVE,
        "health_scan_interval_multiplier": _POSITIVE,
        "health_scan_interval_abs_delta": _NON_NEGATIVE,
        "health_vision_frame_interval_multiplier": _POSITIVE,
        "health_vision_frame_interval_abs_delta": _NON_NEGATIVE,
        "health_actions": ListOf(StrSpec(choices=("throttle_scans", "throttle_vision"))),
        "safe_mode_enabled": Bool(),
        "safe_mode_scan_interval_s": _POSITIVE,
        "safe_mode_turn_speed": _SERVO_SPEED,
        "runtime_tick_warn_s": _POSITIVE,
        "runtime_ema_alpha": _ALPHA,
    }
)

# `behavior/fsm.py` — the low-battery override. Both thresholds may be null, which means
# "do not threshold on this signal".
_BATTERY = Section(
    fields={
        "enabled": Bool(),
        "low_voltage_v": FloatSpec(minimum=0.0, allow_none=True),
        "low_percent": FloatSpec(minimum=0.0, maximum=100.0, allow_none=True),
        "behavior_override": StrSpec(),
    }
)

# `core/runtime.py` + `navigation/scanning.py` + `hal/motors.py` — the night window and the
# slower intervals that apply inside it.
# Routine files are user data outside the tracked tree (`kernel/routine_store.py` owns the reader).
# The key exists so a device can point the runner at a different directory without editing code.
_ROUTINES = Section(fields={"dir": StrSpec()})

# The places file is the same kind of thing — user data outside the tree, one JSON file this time
# (`kernel/place_store.py` owns it). A place is taught, never inferred, so the file has no content
# knobs; the rest is how the dog walks to one (`navigation/place_navigator.py`), and every key here
# is a bound on a guess rather than a tuning surface: `step_cm` is the one number that has to be
# measured on a device (PL7) instead of assumed.
_PLACES = Section(
    fields={
        # The file itself.
        "path": StrSpec(),
        # The anchor a place must have been taught against to be reachable in this run. A goal
        # taught from a different reference pose is refused by name, not walked on a stale vector.
        "anchor": StrSpec(),
        # How close is close enough: an arrival inside this many cm of the stored distance counts.
        "tolerance_cm": _NON_NEGATIVE,
        # How far off the heading the dog may be before it still counts as facing the place.
        "turn_tolerance_deg": FloatSpec(minimum=0.0, maximum=180.0),
        # Dead reckoning: what one accepted `forward` is believed to cover. A device measurement.
        "step_cm": _POSITIVE,
        # Give up after this long. 0 means never, which is a choice a user may make for a place
        # that is genuinely far away rather than an accident.
        "timeout_s": _NON_NEGATIVE,
        # How much one arrival raises (or one failed approach lowers) a place's confidence.
        "confidence_step": _FRACTION,
    }
)


_QUIET_MODE = Section(
    fields={
        "enabled": Bool(),
        "start_hour": IntSpec(minimum=0, maximum=23),
        "end_hour": IntSpec(minimum=0, maximum=23),
        "scan_interval_s": _POSITIVE,
        "behavior_action_cooldown_s": _NON_NEGATIVE,
        "motor_min_action_interval_s": _NON_NEGATIVE,
    }
)

# `behavior/attention.py` — how far the head may turn towards a sound.
_ATTENTION = Section(
    fields={
        "enabled": Bool(),
        "sound_cooldown_s": _NON_NEGATIVE,
        "head_yaw_max_deg": FloatSpec(minimum=0.0, maximum=90.0, exclusive_minimum=True),
        "head_turn_speed": _SERVO_SPEED,
        "respect_scanning": Bool(),
        "scan_block_s": _NON_NEGATIVE,
    }
)

# `navigation/scanning.py`, `navigation/obstacle_avoidance.py`.
# The largest section, and the one where a typo costs the most: the scan and avoidance knobs
# are the difference between "walks past the sofa" and "walks into it". Choices are the names
# `obstacle_avoidance.py` branches on (`scan_mode`, `avoidance_strategies`,
# `retreat_turn_direction`); the rest are numbers whose consumer clamps or coerces them.
_NAVIGATION = Section(
    fields={
        "min_distance_cm": _NON_NEGATIVE,
        "emergency_stop_cm": _NON_NEGATIVE,
        "safe_distance_cm": _NON_NEGATIVE,
        "avoid_action": StrSpec(),
        "safe_action": StrSpec(),
        "scan_interval_s": _POSITIVE,
        "scan_interval_min_s": _NON_NEGATIVE,
        "scan_interval_max_s": _POSITIVE,
        "scan_mode": StrSpec(choices=("sweep", "three_way")),
        "scan_continuous": Bool(),
        "scan_history_size": IntSpec(minimum=1),
        "scan_samples": IntSpec(minimum=1),
        # `scan_stale_s` was retired (#22): scan freshness is one rule, in
        # `navigation/scanning.py::scan_freshness_window_s`, with `watchdog.scan_timeout_s` as its
        # floor. A second knob for the same question is how the navigator and the watchdog came
        # to disagree about the same timestamp.
        "scan_yaw_max_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "scan_step_deg": FloatSpec(minimum=1.0, maximum=180.0),
        "scan_settle_s": _NON_NEGATIVE,
        "scan_between_reads_s": _NON_NEGATIVE,
        "scan_min_valid_points": IntSpec(minimum=1),
        "scan_min_valid_ratio": _ALPHA,
        "baseline_ema": _FRACTION,
        "min_gap_width_deg": FloatSpec(minimum=0.0, maximum=360.0),
        "min_score_cm": _NON_NEGATIVE,
        "confirm_window": IntSpec(minimum=1),
        "confirm_threshold": IntSpec(minimum=1),
        "turn_confidence_min": _ALPHA,
        "low_confidence_cooldown_s": _NON_NEGATIVE,
        "scan_retry_limit": IntSpec(minimum=0),
        "no_go_enabled": Bool(),
        "no_go_window_s": _POSITIVE,
        "no_go_repeat_threshold": IntSpec(minimum=1),
        "head_scan_speed": _SERVO_SPEED,
        "approach_delta_cm": _NON_NEGATIVE,
        "approach_delta_pct": _FRACTION,
        "approach_confirm_window": IntSpec(minimum=1),
        "approach_confirm_threshold": IntSpec(minimum=1),
        "approach_cooldown_s": _NON_NEGATIVE,
        "backup_steps": IntSpec(minimum=0, maximum=20),
        "turn_degrees_on_gap": FloatSpec(minimum=0.0, maximum=180.0),
        "retreat_turn_direction": StrSpec(choices=("auto", "left", "right")),
        "turn_cooldown_s": _NON_NEGATIVE,
        "clear_path_streak_min": IntSpec(minimum=0),
        "clear_path_skip_scans": Bool(),
        "use_mapping_bias": Bool(),
        "mapping_bias_weight": _FRACTION,
        "mapping_bias_min_confidence": _ALPHA,
        "mapping_bias_cooldown_s": _NON_NEGATIVE,
        "use_grid_map": Bool(),
        "grid_cell_size_cm": _POSITIVE,
        "grid_influence_depth_cm": _POSITIVE,
        "grid_bias_weight": _FRACTION,
        "slam_nav_enabled": Bool(),
        "slam_nav_override": Bool(),
        "slam_nav_min_confidence": _ALPHA,
        "log_decision_enabled": Bool(),
        "log_decision_raw_angles": Bool(),
        "stuck_time_window_s": _POSITIVE,
        "stuck_movement_threshold": _POSITIVE,
        "stuck_min_samples": IntSpec(minimum=1),
        "stuck_cooldown_s": _NON_NEGATIVE,
        "stuck_strategy_repeat_window_s": _NON_NEGATIVE,
        "stuck_strategy_repeat_threshold": IntSpec(minimum=1),
        "avoidance_strategies": ListOf(
            StrSpec(choices=("smart_turn", "backup_turn", "zigzag", "reverse_escape"))
        ),
        # Read by the module but shipped nowhere until now: the gentle-recovery counters were
        # the example in B-07 of documentation describing a knob nothing loaded.
        "gentle_recovery_stuck_count": IntSpec(minimum=1),
        "gentle_recovery_cooldown_s": _NON_NEGATIVE,
        "led_enabled": Bool(),
        "led_patrol_color": StrSpec(),
        "led_turn_color": StrSpec(),
        "led_obstacle_color": StrSpec(),
        "led_retreat_color": StrSpec(),
    }
)

# `mapping/mapper.py` — openings, the occupancy grid and safe-path scoring.
_MAPPING = Section(
    fields={
        "enabled": Bool(),
        "sample_history_max": IntSpec(minimum=1),
        "sample_max_age_s": _NON_NEGATIVE,
        "home_map_enabled": Bool(),
        "home_map_max_samples": IntSpec(minimum=0),
        "home_map_max_age_s": _NON_NEGATIVE,
        "home_map_save_interval_s": _NON_NEGATIVE,
        "home_map_path": StrSpec(),
        # Read back at start (`mapping/home_map.py`). Empty means "do not load", which is the
        # shipped default: a map from somebody else's room is worse than no map.
        "home_map_load_path": StrSpec(),
        # Upper bound on persisted cells. 0 disables the cap; the writer keeps the strongest hits.
        "home_map_max_cells": IntSpec(minimum=0),
        "cell_size_cm": _POSITIVE,
        "grid_enabled": Bool(),
        # Indexed as [0] and [1]; a third entry or a scalar is a broken map, not a big one.
        "grid_size": ListOf(IntSpec(minimum=1), length=2),
        "opening_min_width_cm": _NON_NEGATIVE,
        "opening_max_width_cm": _NON_NEGATIVE,
        "opening_cell_conf_min": _FRACTION,
        "safe_path_min_width_cm": _NON_NEGATIVE,
        "safe_path_max_width_cm": _NON_NEGATIVE,
        "safe_path_cell_conf_min": _FRACTION,
        "safe_path_score_weight_width": _FRACTION,
        "safe_path_score_weight_distance": _FRACTION,
        # Routing across the grid (`mapping/planner.py`, #305). The mapper records hits, never free
        # space, so `occupied_hits` is the threshold that turns a count into an obstacle: one echo is
        # noise, two in the same cell is a thing. `clearance_cells` is the room a waypoint would like
        # and `clearance_weight` is what the planner pays for entering a tighter cell - it is a
        # preference, never a ban, because a doorway is narrow by definition.
        "occupied_hits": _POSITIVE,
        "clearance_cells": _NON_NEGATIVE,
        "clearance_weight": _NON_NEGATIVE,
    }
)

# `hal/motors.py` + `core/config.py`. `speed_normal` never reaches a servo: it is the walking
# reference the turn speeds are compared against, which is why it stays a plain number.
_MOVEMENT = Section(
    fields={
        "turn_degrees_per_step": FloatSpec(minimum=0.0, maximum=180.0),
        "speed_normal": _SERVO_SPEED,
        "speed_turn_slow": _SERVO_SPEED,
        "speed_turn_normal": _SERVO_SPEED,
        "speed_turn_fast": _SERVO_SPEED,
        # How long a navigation followup stays worth running (`hal/motors.py`). It describes the step
        # that just happened, so a stale one is dropped rather than executed late.
        "followup_ttl_s": _NON_NEGATIVE,
        # The hard motion veto on pack voltage (#208). The minimum is the compiled floor in
        # `act/interlock.py::MIN_BATTERY_FLOOR_V`, on purpose: the key may only *narrow* the
        # envelope by raising it, so a config edit cannot widen the one safety limit the pack makes
        # dangerous to widen. A 2S pack spans 6.0-8.4 V, hence the ceiling.
        "min_battery_v": FloatSpec(minimum=6.4, maximum=8.4),
        # The loaded-rail margin (#389). At 0 - the shipped value - the veto judges the reading
        # in hand only, so this key changes nothing until it is set. Raised, motion is also refused
        # when the lowest reading of the last two seconds would cross `min_battery_v` plus this,
        # which is the pack that reads fine at rest and collapses under a gait: on the bench dog the
        # rail read 7.70 V idle and fell to 7.58 V under servo load. Like the floor it may only
        # narrow the envelope; the 1.0 V ceiling is a footgun guard, not a safety limit - a typo of
        # `30` for `0.3` would otherwise refuse every gait with no hint why.
        "sag_margin_v": FloatSpec(minimum=0.0, maximum=1.0),
    }
)

# `navigation/orientation.py` + `hal/motors.py`. `gyro_scale` and `bias_z` are signed on
# purpose: a negative scale is how an inverted IMU mount gets corrected.
_ORIENTATION = Section(
    fields={
        "gyro_scale": FloatSpec(),
        "bias_z": FloatSpec(),
        "calibration_enabled": Bool(),
        "calibration_settle_s": _NON_NEGATIVE,
        "calibration_duration_s": _POSITIVE,
        "calibration_samples": IntSpec(minimum=1),
        "calibration_max_bias_abs": _NON_NEGATIVE,
        "initial_heading_deg": FloatSpec(minimum=0.0, maximum=360.0),
        "turn_tolerance_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "turn_timeout_s": _POSITIVE,
    }
)

# `navigation/odometry.py`. The dog has no encoders, so a step is one issued linear command and
# `step_cm` is the calibrated constant that turns steps into centimetres. It is a guess until
# someone measures it, which is why nothing downstream treats the pose as absolute.
_ODOMETRY = Section(
    fields={
        "step_cm": FloatSpec(minimum=0.1, maximum=200.0),
        # `tools.step_calibrate` measures these. An empty `surface` means the assumed `step_cm`
        # applies, and the published pose says so instead of looking measured.
        "surface": StrSpec(),
        "surface_step_cm": MapOf(FloatSpec(minimum=0.1, maximum=200.0)),
        "track_backward": Bool(),
    }
)

# `navigation/localization.py`. The ladder's expiry rules: how long a SLAM pose stays believable and
# above what confidence, how far and how long dead reckoning stays believable, and the floor below
# which the pose is withdrawn entirely and only the reactive tier is left.
_LOCALIZATION = Section(
    fields={
        "slam_max_age_s": _NON_NEGATIVE,
        "slam_min_confidence": _FRACTION,
        "dead_reckoning_scale_m": _POSITIVE,
        "dead_reckoning_horizon_s": _POSITIVE,
        "confidence_floor": _FRACTION,
        # How long a confirmed place match keeps the `place` tier. Long, because standing still in a
        # room is not evidence against it; the fix is replaced by the next match, not by the clock.
        "place_max_age_s": _NON_NEGATIVE,
    }
)

# `navigation/route_follower.py` (#306). A route is planned once from the map and then walked
# waypoint by waypoint. `tolerance_cm` is the radius that counts as arrival - generous, because a
# waypoint is a cell centre and the pose is a dead-reckoned estimate; `heading_tolerance_deg` is how
# far off the bearing the dog may be before it spends a tick turning instead of walking.
_ROUTE_FOLLOWER = Section(
    fields={
        "tolerance_cm": _NON_NEGATIVE,
        "heading_tolerance_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "timeout_s": _NON_NEGATIVE,
    }
)

# `navigation/home_return.py` (#270 AU5). Ships off with `route_follower`: it can publish a walk, so
# an install turns it on deliberately. `demotion_ticks` is the sustained demotion Q1 asks for (ten
# at 5 Hz is two seconds). Home is a point in the planner's `(forward_cm, left_cm)` frame; the
# shipped default is the map origin the pose and the odometry counter share.
_HOME_RETURN = Section(
    fields={
        "demotion_ticks": IntSpec(minimum=1),
        "home_x_cm": FloatSpec(),
        "home_y_cm": FloatSpec(),
    }
)

# `navigation/place_recognition.py` + `perception/place_views.py` (#296-#301). A view is user data
# under `~/.houndmind/places/views`, which is why `views_dir` is a path and not a content knob; the
# rest are bounds on a guess: `min_score` below ~0.4 starts calling two doorways one room, and
# `confirm_frames` is what makes a single good frame insufficient to move the pose.
_PLACE_RECOGNITION = Section(
    fields={
        "views_dir": StrSpec(),
        "min_score": _FRACTION,
        "confirm_frames": _POSITIVE,
        "interval_s": _NON_NEGATIVE,
    }
)

# `calibration/workflow.py` + `hal/motors.py`. `servo_zero_offsets` is user data written by
# the calibration workflow: signed degrees, never defaulted here. `request` is compared against
# the four workflow names, so a typo used to produce a silent "unknown" status.
_CALIBRATION = Section(
    fields={
        "servo_zero_offsets": MapOf(FloatSpec()),
        "auto_apply_servo_offsets": Bool(),
        "persist_enabled": Bool(),
        "persist_path": StrSpec(),
        "request": StrSpec(
            choices=("servo_zero", "wall_follow", "corner_seek", "landmark_align"),
            allow_none=True,
        ),
        "wall_follow_target_distance_cm": _POSITIVE,
        "corner_seek_turn_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "landmark_alignment_confidence_min": _ALPHA,
        "localization_confidence_bump": _FRACTION,
    }
)

# `main.py` — the identity stamped on every log record and reported by `GET /api/v1/meta`.
# The runtime read this key and the file shipped nothing, so an operator had no way to set it
# and the schema would have rejected it the moment the file did ship one.
_DEVICE = Section(
    fields={
        # Empty means "use the hostname", which is the fallback the runtime already applied.
        "device_id": StrSpec(),
    }
)

# `perception/fusion.py`.
_PERCEPTION = Section(
    fields={
        "obstacle_cm": _NON_NEGATIVE,
        "fusion": Section(
            fields={
                "fusion_anchor_distance_cm": _POSITIVE,
                "fusion_min_confidence": _ALPHA,
            }
        ),
        # `perception/fusion.py` — the occupancy hysteresis (P4 PL3). Three keys, all bounds on a
        # camera's evidence rather than a tuning surface for behaviour; the bias that reads them
        # lives in `settings.behavior.social_*`.
        "occupancy": Section(
            fields={
                "max_age_s": _NON_NEGATIVE,
                "min_frames": IntSpec(minimum=1),
                "release_frames": IntSpec(minimum=1),
            }
        ),
    }
)

# `behavior/habituation.py` — the stimulus names index the `perception` dict, so they are
# free-form by design rather than an enum.
_HABITUATION = Section(
    fields={
        "enabled": Bool(),
        "stimuli": _NAMES,
        "window_s": _POSITIVE,
        "threshold": IntSpec(minimum=1),
        "recovery_s": _NON_NEGATIVE,
    }
)

# `behavior/fsm.py` — the autonomy bias multipliers, each a 0-1 trait.
_PERSONALITY = Section(
    fields={
        "curiosity": _FRACTION,
        "sociability": _FRACTION,
        "activity": _FRACTION,
        "apply_to_autonomy": Bool(),
    }
)

# `behavior/fsm.py` + `optional/energy_emotion.py`.
_ENERGY = Section(
    fields={
        "enabled": Bool(),
        "initial": _FRACTION,
        "min": _FRACTION,
        "max": _FRACTION,
        "decay_per_tick": _NON_NEGATIVE,
        "boost_touch": _NON_NEGATIVE,
        "boost_sound": _NON_NEGATIVE,
        "boost_obstacle": _NON_NEGATIVE,
        "speed_slow_threshold": _FRACTION,
        "speed_fast_threshold": _FRACTION,
    }
)

# `optional/energy_emotion.py` + `logging/led_manager.py`.
_EMOTION = Section(
    fields={
        "led_enabled": Bool(),
        "led_cooldown_s": _NON_NEGATIVE,
        "led_colors": MapOf(StrSpec()),
    }
)

# `logging/led_manager.py`. Colours and effect names are the vendor's vocabulary, which lives
# behind the HAL, so they stay free-form strings here; only the priority order is ours.
_LED = Section(
    fields={
        "enabled": Bool(),
        # The order *is* the precedence: `led_manager._select_request` walks this list front to back
        # and the first live request owns the strip, so `safety` first is the §15 guarantee rather
        # than a coincidence of the default. Reordering is allowed and deliberately overrides that
        # guarantee — a user who puts `emotion` ahead of `safety` gets what they configured. The
        # numeric `priority` the producers stamp on a request is not consulted at all.
        # `health` is `safety/sensor_health.py`, which ships disabled: the slot only means anything
        # once a user enables that module (#78).
        "priority": ListOf(
            StrSpec(choices=("safety", "health", "navigation", "attention", "emotion"))
        ),
        "cooldown_s": _NON_NEGATIVE,
        "brightness": _FRACTION,
        "default_color": StrSpec(),
        "safety_color": StrSpec(),
        "safety_mode": StrSpec(),
        "attention_color": StrSpec(),
        "attention_mode": StrSpec(),
        # The effect a sensor-health colour runs at; the colour itself is the request's, because
        # only the module that read the sensors knows which one (`health_mode`, #78).
        "health_mode": StrSpec(),
        "nav_mode": StrSpec(),
        "nav_turn_mode": StrSpec(),
        "nav_obstacle_mode": StrSpec(),
        "nav_retreat_mode": StrSpec(),
        "emotion_mode": StrSpec(),
        "emotion_color": StrSpec(),
        # The rate an effect runs at, per source (`{"safety": 4}`). Absent means "use the HAL's
        # default", which is what every effect did before P3 L1; a request may carry its own `bps`.
        "bps": MapOf(_NON_NEGATIVE),
        # What the strip falls back to when the request that owned it expires and nothing else is
        # live — §5.2's "then back to idle" — paired with `default_color`.
        "idle_mode": StrSpec(),
    }
)

# `behavior/fsm.py::BehaviorState`, fixed here rather than imported: the schema is the layer that has
# to load even when the behaviour package cannot, and a state name is the schema's business anyway.
_BEHAVIOR_STATES = (
    "idle",
    "alert",
    "avoiding",
    "patrol",
    "explore",
    "interact",
    "play",
    "rest",
)

# One expression per state, fired once when the FSM enters it (`behavior/fsm.py::_entry_beat`), with
# an optional `sound` cue played alongside it (`_entry_cue`). A fixed-shape table rather than a free
# map, so a typo in a state name is a suggestion at load instead of a beat that never fires; a state
# left out simply has no beat. Nested so a cue can ride the entry without a format change.
_STATE_EXPRESSIONS = Section(
    fields={
        state: Section(fields={"action": StrSpec(), "sound": StrSpec()})
        for state in _BEHAVIOR_STATES
    }
)

# `behavior/training.py` — cue/reward timing and marker pairing from the animal-learning
# evidence. The 0.5 s defaults keep cue -> outcome and response -> reward inside one or two
# ticks at 10 Hz; teaching mode refuses a cue whose state entry has no outcome action.
_TRAINING = Section(
    fields={
        "cue_outcome_max_gap_s": _NON_NEGATIVE,
        "reward_max_latency_s": _NON_NEGATIVE,
        "teaching_mode": Bool(),
        "marker_requires_pairing": Bool(),
        "paired_markers": _NAMES,
    }
)

# `behavior/fsm.py` — the state machine's whole repertoire. `catalog` and `action_classes` are
# replaced at load from `config/actions.jsonc` (see `core/config.py`), so they validate as a map of
# action lists and a map of classifications respectively.
_BEHAVIOR = Section(
    fields={
        "idle_action": StrSpec(),
        "touch_action": StrSpec(),
        "sound_action": StrSpec(),
        "avoid_action": StrSpec(),
        "explore_action": StrSpec(),
        "interact_action": StrSpec(),
        "patrol_action": StrSpec(),
        "actions_file": StrSpec(),
        "action_sets": MapOf(StrSpec()),
        "random_idle_chance": _FRACTION,
        "action_cooldown_s": _NON_NEGATIVE,
        "micro_idle_enabled": Bool(),
        "micro_idle_actions": _NAMES,
        "micro_idle_interval_s": _POSITIVE,
        "micro_idle_chance": _FRACTION,
        # Idle variety (L4). `idle_variety_interval_s` paces how often the idle action may change;
        # `action_reuse_cooldown_s` is how long an action is excluded after it was used, which is the
        # one that keeps a 14-entry bucket from cycling through two of them. 0 disables either.
        "idle_variety_interval_s": _NON_NEGATIVE,
        "action_reuse_cooldown_s": _NON_NEGATIVE,
        # Energy band (L5): above this reading `idle` draws from its own bucket only; below it, `rest`
        # actions join the pool and outrank it, saturating at `autonomy_rest_energy_max`. 0 turns the
        # band off; a config that predates the key gets the 0.5 default.
        "energy_bias_start": _FRACTION,
        # Social bias (PL3): the `interact` weight multiplier at full presence, and how long the
        # interest survives once the sight is lost. Both are inert without an occupancy reading.
        "social_bias_enabled": Bool(),
        "social_bias_peak": _POSITIVE,
        "social_decay_s": _NON_NEGATIVE,
        "habituation_enabled": Bool(),
        "habituation_threshold": IntSpec(minimum=1),
        "habituation_recovery_s": _NON_NEGATIVE,
        "transition_guard_enabled": Bool(),
        "transition_min_dwell_s": _NON_NEGATIVE,
        "transition_confirm_ticks": IntSpec(minimum=1),
        "transition_immediate_states": _NAMES,
        "state_expressions": _STATE_EXPRESSIONS,
        # The cue a state entry plays (`behavior/fsm.py::_entry_cue`). `cue_sounds` documents the twelve
        # effects a stock build has; nothing validates a cue against it, because a custom build may
        # ship its own. Whether the vendor can find the file is the HAL's question and the HAL's
        # report (`hal/vendor.py::_warn_missing_sound`) - one owner, one wording (#90).
        "cue_volume": IntSpec(minimum=0, maximum=100),
        "cue_sounds": _NAMES,
        "training": _TRAINING,
        "autonomy_enabled": Bool(),
        "autonomy_interval_s": _POSITIVE,
        "autonomy_modes": _NAMES,
        "autonomy_weights": MapOf(_FRACTION),
        "autonomy_rest_energy_max": _FRACTION,
        "autonomy_play_energy_min": _FRACTION,
        # Exploration envelope (AU4, #270): how far and how long autonomy's `explore` mode may
        # run before it flips to `rest` and latches. 0 disables either bound. Distinct from
        # `action_sets.explore`, which is the set of actions the mode draws from.
        "explore": Section(
            fields={
                "max_distance_cm": _NON_NEGATIVE,
                "max_time_s": _NON_NEGATIVE,
            }
        ),
        "idle_choices": _NAMES,
        "behavior_selection_mode": StrSpec(choices=("weighted", "sequential")),
        "behavior_weights": MapOf(_FRACTION),
        "catalog": MapOf(ListOf(StrSpec())),
        # One class per action, `{"class": "expression", "params": ["volume"]}`. The shape is
        # checked here; membership is cross-checked against the catalog by `kernel/actions.py`,
        # which is where a bucket name with no class becomes a load-time error with a did-you-mean.
        "action_classes": MapOf(
            Section(
                fields={
                    "class": StrSpec(choices=tuple(action_class.value for action_class in ActionClass)),
                    "params": _NAMES,
                }
            )
        ),
    }
)

# ===================================================================== optional modules
#
# These sections belong to modules that ship disabled (`optional/`). They are validated for
# the same reason as the rest: the moment a user flips one on, the config is the only thing
# standing between them and a module that starts with a half-understood settings table.

# The optional modules have no HTTP surfaces of their own any more. Each one used to carry an
# `http` block with its own bind address, port and (for telemetry) a token; all four servers are
# gone and the control plane in `services/api.py` is the only listener. The key is deliberately
# *not* accepted here, so an existing config fails at load with a did-you-mean instead of
# starting a module that ignores it.

# `optional/vision_pi4.py` + `optional/vision_preprocessing.py`. `backend` is compared against
# "picamera2" and everything else opens `cv2.VideoCapture`, so those are the two spellings.
# `preprocessing` and `inference_scheduler_enabled` are shipped now: they used to be read by the
# module and absent from the file. The scheduler starts nothing unless a model is wired, because
# the placeholder thread it used to start was a sleep loop returning `{"result": "ok"}` (M-03).
_VISION_PI4 = Section(
    fields={
        "enabled": Bool(),
        "backend": StrSpec(choices=("picamera2", "opencv")),
        "device_index": IntSpec(minimum=0),
        "frame_interval_s": _POSITIVE,
        "inference_scheduler_enabled": Bool(),
        "preprocessing": Section(
            fields={
                "resize": ListOf(IntSpec(minimum=1), length=2),
                "normalize": Bool(),
                "roi": ListOf(IntSpec(minimum=0), length=4, allow_none=True),
                "mean": ListOf(FloatSpec(), length=3),
                "std": ListOf(FloatSpec(), length=3),
            }
        ),
    }
)

# `optional/assistant.py` - a language model behind the voice question handler. The credential is
# deliberately absent: `api_key_env` names an environment variable and `api_key_path` a 0600 file, so
# a key cannot be typed into this tracked config.
_ASSISTANT = Section(
    fields={
        "enabled": Bool(),
        "backend": StrSpec(choices=("none", "openai_compatible")),
        "base_url": StrSpec(),
        "model": StrSpec(),
        "system_prompt": StrSpec(),
        "max_tokens": IntSpec(minimum=1),
        "timeout_s": _POSITIVE,
        "requests_per_minute": IntSpec(minimum=0),
        "max_failures": IntSpec(minimum=1),
        # A busy provider is retried this many times before the utterance is dropped; rate limits are
        # not counted as failures (#250).
        "max_transient_retries": IntSpec(minimum=0),
        "api_key_env": StrSpec(),
        "api_key_path": StrSpec(),
    }
)

# `optional/voice.py`. The backend names are the ones its docstring documents and the ones the
# recogniser selection branches on. `tts` is read too: `enabled` gates every utterance, and
# `backend` picks the engine - the vendor engines speak through the Robot HAT speaker and `auto`
# falls back to pyttsx3, while an explicit value disables every other path (#8). `pidog` is kept as
# the compatibility name for the vendor path, because `Pidog.speak()` takes a preset sound name
# rather than text and could never speak a sentence (#245).
_VOICE = Section(
    fields={
        "enabled": Bool(),
        "cooldown_s": _NON_NEGATIVE,
        "stt": Section(
            fields={
                "enabled": Bool(),
                # Whisper-class names are listed so the loader's tier check can refuse them
                # with the measured reason instead of a generic unknown-choice error.
                "backend": StrSpec(
                    choices=(
                        "auto",
                        "vosk",
                        "speech_recognition",
                        "whisper",
                        "whisper_cpp",
                        "faster_whisper",
                    )
                ),
                "vosk_model_path": StrSpec(),
            }
        ),
        "tts": Section(
            fields={
                "enabled": Bool(),
                "backend": StrSpec(
                    choices=("auto", "pidog", "piper", "edge", "espeak", "pico2wave", "pyttsx3")
                ),
                # Piper needs a model before it can speak; the engine is skipped while this is
                # empty rather than raising `Model not set` on every utterance (#249).
                "piper_model": StrSpec(),
            }
        ),
        "command_map": MapOf(StrSpec()),
        "aliases": MapOf(StrSpec()),
    }
)

# `optional/face_recognition.py` — three backends, each of which fails differently when a
# dependency is missing, which is why the choice is explicit rather than guessed.
_FACE_RECOGNITION = Section(
    fields={
        "enabled": Bool(),
        "backend": StrSpec(choices=("stub", "opencv", "face_recognition")),
        "scale_factor": _POSITIVE,
        "min_neighbors": IntSpec(minimum=1),
        "min_face_px": IntSpec(minimum=1),
        "opencv_haar_path": StrSpec(),
        "lbph": Section(
            fields={
                "enabled": Bool(),
                "model_path": StrSpec(),
                "dataset_dir": StrSpec(),
                "label_map_path": StrSpec(),
                "confidence_threshold": _NON_NEGATIVE,
            }
        ),
        "embeddings_path": StrSpec(),
        "match_threshold": _FRACTION,
    }
)

# `optional/semantic_labeler.py` — a stub and one real backend.
_SEMANTIC_LABELER = Section(
    fields={
        "enabled": Bool(),
        "backend": StrSpec(choices=("stub", "opencv_dnn")),
        "interval_s": _POSITIVE,
        "model_path": StrSpec(),
        "config_path": StrSpec(),
        "labels_path": StrSpec(),
        "input_width": IntSpec(minimum=1),
        "input_height": IntSpec(minimum=1),
        "confidence_threshold": _FRACTION,
    }
)

# `optional/slam_pi4.py`. `rtabmap` itself is a vendor tuning surface (it takes hundreds of
# keys), so that one sub-table allows extra keys; everything this repo reads is named.
_SLAM_PI4 = Section(
    fields={
        "enabled": Bool(),
        "backend": StrSpec(choices=("rtabmap", "stub")),
        "interval_s": _POSITIVE,
        "gyro_scale": FloatSpec(),
        "stub_confidence": _FRACTION,
        "nav_hint_enabled": Bool(),
        "nav_target_heading_deg": FloatSpec(allow_none=True),
        "nav_deadband_deg": FloatSpec(minimum=0.0, maximum=180.0),
        "max_buffer_s": _NON_NEGATIVE,
        "max_process_per_tick": IntSpec(minimum=1),
        "map_export_interval_s": _NON_NEGATIVE,
        "map_export_path": _NULLABLE_STR,
        "map_export_format": StrSpec(choices=("json", "ply")),
        "rtabmap": Section(
            fields={
                "database_path": StrSpec(),
                "frame_width": IntSpec(minimum=1, allow_none=True),
                "frame_height": IntSpec(minimum=1, allow_none=True),
                "rgbd_enabled": Bool(),
                "parameters": MapOf(),
            },
            allow_extra=True,
        ),
    }
)

# `services/api.py` — the control plane (D7). Every key here is read by
# `services/settings.py::ApiSettings.from_settings`; a key that is not read is not listed, which
# is the whole point of the strict schema.
_API = Section(
    fields={
        # Reachable on the LAN by design: the token is the security boundary, not the bind
        # address. `127.0.0.1` is a legitimate choice, and disabling `modules.api` removes the
        # surface entirely.
        "host": StrSpec(),
        "port": IntSpec(minimum=1, maximum=65535),
        # The install-issued token. Referenced by path, never pasted (D8).
        "token_path": StrSpec(),
        # TLS (#18): off serves plaintext HTTP on every interface, on serves HTTPS with a
        # self-signed pair generated on first start when neither file exists.
        "tls_enabled": Bool(),
        "tls_cert": StrSpec(),
        "tls_key": StrSpec(),
        "static_root": _NULLABLE_STR,
        "state_hz": FloatSpec(minimum=1.0, maximum=50.0),
        "pairing_enabled": Bool(),
        "pairing_attempts_per_minute": IntSpec(minimum=1, maximum=60),
        "command_queue": IntSpec(minimum=1, maximum=1024),
        "command_ack_timeout_s": FloatSpec(minimum=0.05, maximum=5.0),
        "link_loss_s": FloatSpec(minimum=1.0, maximum=60.0),
        "max_clients": IntSpec(minimum=1, maximum=64),
        "log_tail": IntSpec(minimum=1, maximum=5000),
        # mDNS (#38): the control plane is findable by name on the LAN. A convenience, so it
        # degrades to a log line rather than a boot failure when multicast is blocked.
        "discovery_enabled": Bool(),
        "discovery_name": StrSpec(),
        # Cross-origin reads for a second console on another origin (#202). Empty by default; an
        # origin named here is echoed back, and a `*` entry is ignored rather than honoured, because
        # it would let any page on the LAN read a plane whose token it happens to hold.
        "cors_origins": ListOf(StrSpec()),
    }
)

# Sections audited against their consumers so far. A section absent from this table is
# accepted unvalidated, so the migration stays reviewable one group at a time.
_SETTINGS_SECTIONS: dict[str, Spec] = {
    "api": _API,
    "attention": _ATTENTION,
    "balance": _BALANCE,
    "battery": _BATTERY,
    "behavior": _BEHAVIOR,
    "assistant": _ASSISTANT,
    "calibration": _CALIBRATION,
    "device": _DEVICE,
    "emotion": _EMOTION,
    "energy": _ENERGY,
    "face_recognition": _FACE_RECOGNITION,
    "habituation": _HABITUATION,
    "home_return": _HOME_RETURN,
    "led": _LED,
    "localization": _LOCALIZATION,
    "logging": _LOGGING,
    "mapping": _MAPPING,
    "motors": _MOTORS,
    "movement": _MOVEMENT,
    "navigation": _NAVIGATION,
    "odometry": _ODOMETRY,
    "orientation": _ORIENTATION,
    "perception": _PERCEPTION,
    "performance": _PERFORMANCE,
    "personality": _PERSONALITY,
    "place_recognition": _PLACE_RECOGNITION,
    "route_follower": _ROUTE_FOLLOWER,
    "places": _PLACES,
    "quiet_mode": _QUIET_MODE,
    "routines": _ROUTINES,
    "safety": _SAFETY,
    "semantic_labeler": _SEMANTIC_LABELER,
    "sensor_health": _SENSOR_HEALTH,
    "sensors": _SENSORS,
    "slam_pi4": _SLAM_PI4,
    "vision_pi4": _VISION_PI4,
    "voice_assistant": _VOICE,
    "watchdog": _WATCHDOG,
}

# Every section the repo ships is in the table above, so `settings` no longer tolerates an
# unknown section: a typo such as `settings.voice` instead of `settings.voice_assistant` is
# now an error with a suggestion instead of a table nothing reads.
_SETTINGS = Section(fields=_SETTINGS_SECTIONS)

_PROFILES = MapOf(
    Section(
        fields={
            "loop": _LOOP,
            "modules": MapOf(_MODULE_ENTRY, known=KNOWN_MODULES),
            "settings": _SETTINGS,
        }
    )
)

_TOP = Section(
    fields={
        "profile": StrSpec(),
        "profiles": _PROFILES,
        "loop": _LOOP,
        "modules": MapOf(_MODULE_ENTRY, known=KNOWN_MODULES),
        "settings": _SETTINGS,
    }
)


def _describe(spec: Spec) -> dict[str, Any]:
    """The JSON Schema fragment for one spec node."""
    if isinstance(spec, AnyValue):
        return {}
    if isinstance(spec, Section):
        return {
            "type": "object",
            "properties": {name: _describe(child) for name, child in spec.fields.items()},
            # The validator refuses an unknown key unless the section allows extras, and the
            # document has to say the same thing or an editor would accept what the dog rejects.
            "additionalProperties": bool(spec.allow_extra),
        }
    if isinstance(spec, MapOf):
        node: dict[str, Any] = {"type": "object", "additionalProperties": _describe(spec.value)}
        if spec.known is not None:
            # The loader refuses any other name, so the document has to list the ones it takes.
            node["propertyNames"] = {"enum": sorted(spec.known)}
        return node
    if isinstance(spec, ListOf):
        list_node: dict[str, Any] = {"type": "array", "items": _describe(spec.item)}
        if spec.length is not None:
            list_node["minItems"] = spec.length
            list_node["maxItems"] = spec.length
        if spec.allow_none:
            list_node["type"] = ["array", "null"]
        return list_node
    if isinstance(spec, Bool):
        return {"type": "boolean"}
    if isinstance(spec, IntSpec):
        int_node: dict[str, Any] = {
            "type": ["integer", "null"] if spec.allow_none else "integer"
        }
        if spec.minimum is not None:
            int_node["minimum"] = spec.minimum
        if spec.maximum is not None:
            int_node["maximum"] = spec.maximum
        return int_node
    if isinstance(spec, FloatSpec):
        float_node: dict[str, Any] = {
            "type": ["number", "null"] if spec.allow_none else "number"
        }
        if spec.minimum is not None:
            float_node["exclusiveMinimum" if spec.exclusive_minimum else "minimum"] = (
                spec.minimum
            )
        if spec.maximum is not None:
            float_node["maximum"] = spec.maximum
        return float_node
    if isinstance(spec, StrSpec):
        str_node: dict[str, Any] = {
            "type": ["string", "null"] if spec.allow_none else "string"
        }
        if spec.choices:
            str_node["enum"] = list(spec.choices)
        return str_node
    return {}


def json_schema() -> dict[str, Any]:
    """The settings tree as a JSON Schema draft 2020-12 document.

    Generated from the same specs :func:`validate_config_tree` enforces, so an editor and the
    loader cannot disagree about a key, its type or its bounds. `python -m tools.schema_export`
    writes it; nothing here touches the filesystem.
    """
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "HoundMind settings",
        "description": (
            "Runtime configuration for HoundMind, generated from kernel/config_schema.py. "
            "Unknown keys are refused by the loader, so an editor reports them too."
        ),
        **_describe(_TOP),
    }


def validate_config_tree(raw: Any) -> list[Problem]:
    """Validate and normalise a parsed settings tree.

    Returns the list of problems found. Non-empty means the config must not be used: callers
    raise :class:`ConfigError` so the process stops before it can move a servo.
    """
    _, problems = _TOP.validate(raw, "config")
    return problems


def _endpoint_is_this_device(url: str) -> bool:
    raw = url.strip().lower()
    if raw.startswith(("localhost", "127.0.0.1", "0.0.0.0", "[::1]", "::1")):
        return True
    try:
        host = (urlparse(url).hostname or "").strip().lower()
    except ValueError:
        return False
    if not host:
        return False
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return True
    local = socket.gethostname().strip().lower()
    return bool(local) and host in {local, f"{local}.local"}


def inference_tier_problems(settings: Any) -> list[Problem]:
    """Refuse a host-tier model configured to run on the Pi itself (research brief 1).

    A Pi 4 has no NPU and runs a 7B llama-class model at about 1 token/s on 8 GB (far slower on
    4 GB), while whisper.cpp tiny/base takes 7.9/16.3 s to encode a 30 s chunk - slower than real
    time. Those belong on a LAN host or cloud; speech on the Pi is Vosk small + Piper, not Whisper.
    """
    problems: list[Problem] = []
    if not isinstance(settings, dict):
        return problems
    assistant = settings.get("assistant")
    if isinstance(assistant, dict):
        backend = str(assistant.get("backend", "none") or "").strip().lower()
        base_url = str(assistant.get("base_url", "") or "").strip()
        model = str(assistant.get("model", "") or "").strip()
        if (
            backend == "openai_compatible"
            and model
            and base_url
            and _endpoint_is_this_device(base_url)
        ):
            problems.append(
                Problem(
                    "config.settings.assistant.base_url",
                    "host-tier language model configured to run on the Pi itself; run the model "
                    "on a LAN host or cloud and point base_url there (a Pi 4 runs a 7B "
                    "Llama-class model at about 1 token/s, and ~10 s/token on a 4 GB board)",
                )
            )
    voice = settings.get("voice_assistant")
    stt = voice.get("stt") if isinstance(voice, dict) else None
    if isinstance(stt, dict):
        backend = str(stt.get("backend", "") or "").strip().lower()
        model_path = str(stt.get("vosk_model_path", "") or "").strip().lower()
        if "whisper" in backend or "llama" in backend:
            problems.append(
                Problem(
                    "config.settings.voice_assistant.stt.backend",
                    "Whisper-class speech recognition is host-tier; whisper.cpp tiny/base on a "
                    "Pi 4 takes 7.9/16.3 s to encode a 30 s chunk (slower than real time). Use "
                    "vosk on the Pi or send audio to a host",
                )
            )
        elif "whisper" in model_path or "ggml-" in model_path:
            problems.append(
                Problem(
                    "config.settings.voice_assistant.stt.vosk_model_path",
                    "Whisper-class model configured on the Pi itself; whisper.cpp is slower than "
                    "real time on a Pi 4. Use Vosk small on the Pi or host Whisper",
                )
            )
    return problems


def validate_settings_section(name: str, table: Any) -> list[Problem]:
    """Validate one `settings.<name>` table against the spec that section is loaded against.

    The control plane's live-config route uses this so an HTTP write is refused by the same specs
    that refuse a config file, instead of storing a string in a numeric key and wedging whichever
    module reads it on every tick (#123). A section that is not in `_SETTINGS_SECTIONS` is accepted
    unvalidated, exactly as it is in a file.
    """
    spec = _SETTINGS_SECTIONS.get(name)
    if spec is None:
        return []
    if not isinstance(table, dict):
        return [Problem(f"config.settings.{name}", f"expected a table, got {table!r}")]
    _, problems = spec.validate(table, f"config.settings.{name}")
    if name in ("assistant", "voice_assistant"):
        problems = list(problems) + inference_tier_problems({name: table})
    return problems