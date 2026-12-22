from __future__ import annotations

import logging
import random
import time
from enum import StrEnum

from houndmind_ai.behavior.library import BehaviorLibrary, BehaviorLibraryConfig
from houndmind_ai.behavior.registry import BehaviorRegistry
from houndmind_ai.behavior.training import CueHabituation, CueKind, TrainingProtocol
from houndmind_ai.core.module import Module
from houndmind_ai.kernel.actions import ActionClass, repertoire_from_settings
from houndmind_ai.kernel.commands import Source

logger = logging.getLogger(__name__)

# A cue is a transition marker, not an event: it ships quieter than the HAL's own 70 so an entry
# does not startle the room. `behavior.cue_volume` overrides it.
_CUE_VOLUME_DEFAULT = 60
# How much a rest action may outrank an idle one at the bottom of the energy band (L5). Saturation,
# not a knob: three times a fresh idle action, so a tired dog dozes off often without the bucket
# disappearing (`behavior.energy_bias_start` decides how far up the band opens).
_ENERGY_BIAS_PEAK = 3.0
# How much more likely `interact` is with somebody in front of the dog (PL3). Lower than the energy
# peak on purpose: presence is a reason to prefer company, not a reason to stop doing anything else,
# and the autonomy draw keeps five other modes in the table beside it.
_SOCIAL_BIAS_PEAK = 2.5
# Seconds for the social level to fall from full to nothing once the sight is lost, so a dog that
# loses you mid-step looks for you instead of snapping back to being alone.
_SOCIAL_DECAY_S = 5.0


class BehaviorState(StrEnum):
    IDLE = "idle"
    ALERT = "alert"
    AVOIDING = "avoiding"
    PATROL = "patrol"
    EXPLORE = "explore"
    INTERACT = "interact"
    PLAY = "play"
    REST = "rest"


class BehaviorModule(Module):
    def __init__(self, name: str, enabled: bool = True, required: bool = False) -> None:
        super().__init__(name, enabled=enabled, required=required)
        self.state = BehaviorState.IDLE
        self.last_action: str | None = None
        self._last_action_ts = 0.0
        self._last_state_ts = 0.0
        self._candidate_state: BehaviorState | None = None
        self._candidate_ticks = 0
        self._last_micro_ts = 0.0
        self._last_autonomy_ts = 0.0
        self._autonomy_mode: str | None = None
        # Explore envelope (AU4): the previous explore tick's clock and odometer reading. The
        # visible accumulator is the `explore_envelope` context key; only the deltas' baseline is
        # private, because a total without its predecessor cannot say how far this tick went.
        self._explore_last_ts: float | None = None
        self._explore_last_travelled_cm: float | None = None
        # Idle variety: when the bucket was last drawn from, and what it returned. Held separately
        # from `last_action` so entering `idle` from another state shows an idle action rather than
        # repeating whatever the previous state published.
        self._last_idle_draw_ts = 0.0
        self._last_idle_action: str | None = None
        # Energy band (L5): the reading this tick saw, and the behaviour settings the idle picker
        # needs. Both are stashed because `idle_behavior` is a registry handler, and a handler is
        # called with no arguments.
        self._energy_level: float | None = None
        self._idle_settings: dict = {}
        # Social drive (PL3): how interesting the room currently is, 0..1, and when it was last
        # updated — a level without its timestamp cannot decay, and a bias that never decays would
        # leave the dog greeting an empty room for the rest of the run.
        self._social_level = 0.0
        self._social_ts: float | None = None
        self.library: BehaviorLibrary | None = None
        self.registry: BehaviorRegistry | None = None
        # Entry beats that were refused, so a typo in `behavior.state_expressions` is one warning
        # rather than one per transition.
        self._warned_beats: set[str] = set()
        # Teaching cues without a configured outcome expression warn once per state.
        self._warned_cue_outcomes: set[str] = set()
        # Cue timing / reward protocol and per-cue habituation (research brief 3).
        self._training = TrainingProtocol()
        self._cue_habituation = CueHabituation()
        # habituation tracking: counts and last timestamp per stimulus type
        self._stim_counts: dict[str, int] = {}
        self._stim_last_ts: dict[str, float] = {}

    def tick(self, context) -> None:
        now = time.time()
        self._clear_explore_envelope_on_stop(context)
        # Perception is fused upstream; behavior maps it to actions.
        perception = context.get("perception") or {}
        # Branch on the validity flag before the value: a pad or microphone that did not answer
        # is not a stimulus, and an unproven obstacle is not an obstacle reaction to spend.
        obstacle = (
            perception.get("obstacle", False)
            if perception.get("obstacle_valid", False)
            else False
        )
        touch = (
            perception.get("touch", "N")
            if perception.get("touch_valid", False)
            else "N"
        )
        sound = (
            perception.get("sound", False)
            if perception.get("sound_valid", False)
            else False
        )

        # Habituation: suppress repeated stimuli if enabled and threshold reached.
        # Settings: habituation_enabled (bool), habituation_threshold (int),
        # habituation_recovery_s (float) - time without stimulus to reset count.
        hab_settings = (context.get("settings") or {}).get("behavior", {})
        hab_enabled = bool(hab_settings.get("habituation_enabled", False))
        suppressed = False
        if hab_enabled:
            now = time.time()
            # decay / recovery: clear counts if enough quiet time has passed
            recovery_s = float(hab_settings.get("habituation_recovery_s", 30.0))
            recovered = False
            for k, last in list(self._stim_last_ts.items()):
                try:
                    if (now - last) >= recovery_s:
                        self._stim_counts.pop(k, None)
                        self._stim_last_ts.pop(k, None)
                        recovered = True
                except Exception:
                    self._stim_counts.pop(k, None)
                    self._stim_last_ts.pop(k, None)
                    recovered = True

            # update counts for current stimuli and possibly suppress reactions
            threshold = int(hab_settings.get("habituation_threshold", 3))
            if touch != "N":
                cnt = self._stim_counts.get("touch", 0) + 1
                self._stim_counts["touch"] = cnt
                self._stim_last_ts["touch"] = now
                if cnt >= threshold:
                    # treat as no touch when habituated
                    touch = "N"
                    suppressed = True
                    context.set("behavior_habituation", {"stimulus": "touch", "count": cnt})
            if sound:
                cnt = self._stim_counts.get("sound", 0) + 1
                self._stim_counts["sound"] = cnt
                self._stim_last_ts["sound"] = now
                if cnt >= threshold:
                    sound = False
                    suppressed = True
                    context.set("behavior_habituation", {"stimulus": "sound", "count": cnt})

            # If we recovered from habituation (quiet period elapsed), clear
            # last action so the next matching stimulus will be emitted again.
            if recovered:
                try:
                    self.last_action = None
                except Exception:
                    pass

        # Behavior settings are centralized in settings.json for easy tuning.
        settings = (context.get("settings") or {}).get("behavior", {})
        self._training.configure(settings)
        self._cue_habituation.configure(
            threshold=int(settings.get("habituation_threshold", 3)),
            recovery_s=float(settings.get("habituation_recovery_s", 30.0)),
        )
        # The idle picker runs later through the registry, with no arguments, so it reads these two.
        self._idle_settings = settings
        # Energy / internal state: initialize, apply stimulus boosts, decay, and persist.
        # One producer, by construction: `energy_level` is written here and nowhere else in the tree,
        # and `settings.energy.enabled` is the switch. `optional/energy_emotion.py` reads the reading
        # and derives a speed hint, an emotion label and an LED request from it - two decays per tick
        # was the bug that arrangement replaced (#85).
        energy_settings = (context.get("settings") or {}).get("energy", {})
        energy_enabled = bool(energy_settings.get("enabled", False))
        if energy_enabled:
            try:
                initial_energy = float(energy_settings.get("initial", 0.6))
            except Exception:
                initial_energy = 0.6
            try:
                decay_per_tick = float(energy_settings.get("decay_per_tick", 0.01))
            except Exception:
                decay_per_tick = 0.01
            try:
                boost_touch = float(energy_settings.get("boost_touch", 0.08))
            except Exception:
                boost_touch = 0.08
            try:
                boost_sound = float(energy_settings.get("boost_sound", 0.05))
            except Exception:
                boost_sound = 0.05
            try:
                boost_obstacle = float(energy_settings.get("boost_obstacle", 0.02))
            except Exception:
                boost_obstacle = 0.02
            try:
                energy_min = float(energy_settings.get("min", 0.0))
            except Exception:
                energy_min = 0.0
            try:
                energy_max = float(energy_settings.get("max", 1.0))
            except Exception:
                energy_max = 1.0

            energy = context.get("energy_level")
            if energy is None:
                energy = initial_energy

            # Only apply boosts for non-habituated stimuli (touch/sound may have been suppressed above)
            if touch != "N":
                energy = min(energy_max, energy + boost_touch)
            if sound:
                energy = min(energy_max, energy + boost_sound)
            # An obstacle is a startle, not a stimulus with a habit: the module that used to add this
            # boost kept it separate from habituation, and moving it here must not change that.
            if obstacle:
                energy = min(energy_max, energy + boost_obstacle)

            # Apply decay and clamp
            try:
                energy = float(energy) - decay_per_tick
            except Exception:
                pass
            energy = max(energy_min, min(energy_max, energy))
            context.set("energy_level", energy)
        # Whatever produced the reading — this module's own block above, or
        # `optional/energy_emotion.py` on an earlier tick — the idle band reads the key, the same way
        # `_select_autonomy_mode` does.
        self._energy_level = context.get("energy_level")
        # PL3: the same pattern for the other measured input. The level is stashed here so the
        # autonomy draw can read it without knowing which module produced it.
        self._update_social_level(perception, settings)
        idle_action = settings.get("idle_action", "stand")
        touch_action = settings.get("touch_action", "wag tail")
        sound_action = settings.get("sound_action", "shake head")
        avoid_action = settings.get("avoid_action", "backward")
        patrol_action = settings.get("patrol_action", "forward")
        explore_action = settings.get("explore_action", "forward")
        interact_action = settings.get("interact_action", "wag tail")

        # Initialize the behavior library once with action sets from config.
        if self.library is None:
            action_sets = settings.get("action_sets", {})
            catalog = settings.get("catalog", {})
            self.library = BehaviorLibrary(
                BehaviorLibraryConfig(
                    idle_actions=catalog.get(
                        action_sets.get("idle", "idle"), [idle_action]
                    ),
                    alert_actions=catalog.get(
                        action_sets.get("alert", "alert"), [touch_action, sound_action]
                    ),
                    avoid_actions=catalog.get(
                        action_sets.get("avoid", "avoid"), [avoid_action]
                    ),
                    play_actions=catalog.get(
                        action_sets.get("play", "play"), ["stretch"]
                    ),
                    rest_actions=catalog.get(action_sets.get("rest", "rest"), ["lie"]),
                    patrol_actions=catalog.get(
                        action_sets.get("patrol", "patrol"), [patrol_action]
                    ),
                    explore_actions=catalog.get(
                        action_sets.get("explore", "explore"), [explore_action]
                    ),
                    interact_actions=catalog.get(
                        action_sets.get("interact", "interact"), [interact_action]
                    ),
                    reuse_cooldown_s=float(settings.get("action_reuse_cooldown_s", 0.0)),
                )
            )
        if self.registry is None:
            self.registry = BehaviorRegistry()
            self.registry.register("idle_behavior", self._pick_idle_action)
            self.registry.register("rest_behavior", self.library.pick_rest_action)
            self.registry.register("play_behavior", self.library.pick_play_action)
            self.registry.register("patrol_behavior", self.library.pick_patrol_action)
            self.registry.register("explore_behavior", self.library.pick_explore_action)
            self.registry.register(
                "interact_behavior", self.library.pick_interact_action
            )

        battery_settings = (context.get("settings") or {}).get("battery", {})
        if battery_settings.get("enabled", False):
            voltage = context.get("battery_voltage")
            percent = context.get("battery_percent")
            try:
                voltage = float(voltage) if voltage is not None else None
            except Exception:
                voltage = None
            try:
                percent = float(percent) if percent is not None else None
            except Exception:
                percent = None
            low_voltage = battery_settings.get("low_voltage_v")
            low_percent = battery_settings.get("low_percent")
            try:
                low_voltage = float(low_voltage) if low_voltage is not None else None
            except Exception:
                low_voltage = None
            try:
                low_percent = float(low_percent) if low_percent is not None else None
            except Exception:
                low_percent = None

            low = False
            if (
                voltage is not None
                and low_voltage is not None
                and voltage <= low_voltage
            ):
                low = True
            if (
                percent is not None
                and low_percent is not None
                and percent <= low_percent
            ):
                low = True

            if low:
                context.set(
                    "battery_low",
                    {
                        "timestamp": time.time(),
                        "voltage": voltage,
                        "percent": percent,
                        "low_voltage_v": low_voltage,
                        "low_percent": low_percent,
                    },
                )
                if context.get("behavior_override") is None:
                    override_name = battery_settings.get(
                        "behavior_override", "rest_behavior"
                    )
                    context.set("behavior_override", override_name)

        desired_state: BehaviorState
        desired_action: str
        # The state this tick *entered*, or None. Set at the one place each transition is decided
        # and read once below, so entry gets an edge from the FSM's own bookkeeping rather than a
        # second detector watching `behavior_state`.
        entered_state: BehaviorState | None = None

        override = context.get("behavior_override")
        if override:
            desired_state = BehaviorState.IDLE
            desired_action = self._resolve_override(override)
        elif obstacle:
            desired_state = BehaviorState.AVOIDING
            desired_action = (
                self.library.pick_avoid_action() if self.library else avoid_action
            )
        elif touch != "N":
            desired_state = BehaviorState.ALERT
            desired_action = (
                self.library.pick_alert_action() if self.library else touch_action
            )
        elif sound:
            desired_state = BehaviorState.ALERT
            desired_action = (
                self.library.pick_alert_action() if self.library else sound_action
            )
        else:
            # Opt-in, and the fallback matches the shipped `false`: a config that predates the key
            # must not walk on start either (#390). Autonomous motion is a decision, never a default.
            if settings.get("autonomy_enabled", False):
                mode = self._select_autonomy_mode(settings, context)
                if mode == "patrol":
                    desired_state = BehaviorState.PATROL
                    desired_action = (
                        self.library.pick_patrol_action()
                        if self.library
                        else patrol_action
                    )
                elif mode == "explore":
                    if self._explore_envelope_reached(settings, context, now):
                        self._publish_autonomy(context, "rest", None)
                        desired_state = BehaviorState.REST
                        desired_action = (
                            self.library.pick_rest_action()
                            if self.library
                            else "lie"
                        )
                    else:
                        desired_state = BehaviorState.EXPLORE
                        desired_action = (
                            self.library.pick_explore_action()
                            if self.library
                            else explore_action
                        )
                elif mode == "interact":
                    desired_state = BehaviorState.INTERACT
                    desired_action = (
                        self.library.pick_interact_action()
                        if self.library
                        else interact_action
                    )
                elif mode == "play":
                    desired_state = BehaviorState.PLAY
                    desired_action = (
                        self.library.pick_play_action() if self.library else "stretch"
                    )
                elif mode == "rest":
                    desired_state = BehaviorState.REST
                    desired_action = (
                        self.library.pick_rest_action() if self.library else "lie"
                    )
                else:
                    desired_state = BehaviorState.IDLE
                    desired_action = (
                        self._select_idle_behavior(settings)
                        if self.library
                        else idle_action
                    )
            else:
                desired_state = BehaviorState.IDLE
                desired_action = (
                    self._select_idle_behavior(settings)
                    if self.library
                    else idle_action
                )

        transition_guard_enabled = bool(
            settings.get("transition_guard_enabled", False)
        )
        if transition_guard_enabled:
            immediate_states = settings.get(
                "transition_immediate_states", ["avoiding", "alert"]
            )
            min_dwell_s = float(settings.get("transition_min_dwell_s", 0.6))
            confirm_ticks = int(settings.get("transition_confirm_ticks", 2))
            if desired_state != self.state:
                if override or desired_state.value in immediate_states:
                    self._candidate_state = None
                    self._candidate_ticks = 0
                    self.state = desired_state
                    self._last_state_ts = now
                    entered_state = desired_state
                else:
                    if self._candidate_state != desired_state:
                        self._candidate_state = desired_state
                        self._candidate_ticks = 1
                    else:
                        self._candidate_ticks += 1
                    if (now - self._last_state_ts) < min_dwell_s or (
                        self._candidate_ticks < confirm_ticks
                    ):
                        desired_state = self.state
                        desired_action = self._pick_action_for_state(
                            self.state,
                            settings,
                            idle_action,
                            touch_action,
                            sound_action,
                            avoid_action,
                            patrol_action,
                            explore_action,
                            interact_action,
                            touch,
                            sound,
                        )
                    else:
                        self._candidate_state = None
                        self._candidate_ticks = 0
                        self.state = desired_state
                        self._last_state_ts = now
                        entered_state = desired_state
        else:
            if desired_state != self.state:
                self.state = desired_state
                self._last_state_ts = now
                entered_state = desired_state

        # Published after the transition block and before the habituated-stimulus return
        # below, which can end the tick on the very tick the state changed. The gateway reads
        # this on its next tick to name the state that raised the intents.
        context.set("behavior_state", self.state.value)

        # Optional micro-idle behaviors for lifelike idle without affecting core logic.
        micro_enabled = bool(settings.get("micro_idle_enabled", False))
        micro_actions = settings.get("micro_idle_actions", [])
        micro_interval_s = float(settings.get("micro_idle_interval_s", 12.0))
        micro_chance = float(settings.get("micro_idle_chance", 0.2))
        if (
            micro_enabled
            and self.state == BehaviorState.IDLE
            and not override
            and isinstance(micro_actions, list)
            and micro_actions
            and (now - self._last_micro_ts) >= micro_interval_s
            and random.random() <= micro_chance
        ):
            try:
                desired_action = str(random.choice(micro_actions))
                self._last_micro_ts = now
            except Exception:
                pass

        # If a stimulus was habituated this tick, avoid emitting an idle action
        # to prevent swapping to a default idle action in place of the suppressed reaction.
        if suppressed and not override and desired_state == BehaviorState.IDLE:
            return

        action = desired_action

        if action != self.last_action:
            cooldown = float(settings.get("action_cooldown_s", 0.0))
            quiet = (context.get("settings") or {}).get("quiet_mode", {})
            if context.get("quiet_mode_active"):
                try:
                    quiet_cooldown = float(quiet.get("behavior_action_cooldown_s", 0.0))
                except Exception:
                    quiet_cooldown = 0.0
                cooldown = max(cooldown, quiet_cooldown)
            if cooldown > 0 and (now - self._last_action_ts) < cooldown:
                # Keep asking for the action that is already in force. Returning here used to
                # be harmless because the legacy key kept its last value; an intent expires
                # unless it is refreshed, so silence would stop the dog for the cooldown.
                action = self.last_action or action
            else:
                self.last_action = action
                self._last_action_ts = now
                logger.info("Behavior -> %s (%s)", action, self.state)

        # The entry beat is the last write before the publish, deliberately: the cooldown block
        # above and the micro-idle block before it both rewrite `action`, so a beat applied at the
        # transition site would be replaced on any transition into `idle` — micro-idle ships enabled.
        # Recording it as `last_action` is what lets `action_cooldown_s` hold it for a window; at the
        # shipped 0.0 the beat is one tick and the vendor plays the action once.
        #
        # The cue rides the same command. The gateway resolves exactly one winner per tick
        # (`act/gateway.py:200-254`), so a cue on a source of its own would take the entry tick from
        # the beat — and from the step, on entry to `patrol` or `explore`. Attached here, it costs
        # neither: `hal_motors` plays it and strips it before the vendor sees anything.
        params: dict[str, object] | None = None
        if entered_state is not None:
            beat = self._entry_beat(settings, entered_state, action)
            if beat is not None:
                action = beat
                self.last_action = beat
                self._last_action_ts = now
                logger.info("Behavior entry beat -> %s (%s)", beat, entered_state.value)
            cue = self._entry_cue(
                settings, entered_state, bool(context.get("quiet_mode_active"))
            )
            if cue is not None:
                cue = self._cue_after_habituation(context, settings, cue, now)
            if cue is not None:
                params = {"cue": cue}
                self._note_entry_cue(context, entered_state, cue, action, now)

        self._publish(context, action, params)

    def _entry_beat(
        self, settings: dict, state: BehaviorState, current_action: str
    ) -> str | None:
        """The action this state's entry asks for, or None.

        One lookup per transition from `behavior.state_expressions`. Nothing is guessed in either
        direction: an action the repertoire cannot classify is refused with one warning (a name that
        reaches a servo on the strength of a spelling is the `unknown action` bug this repo already
        paid for), and a locomotion action is refused on either side — a beat must not stand in for
        a step, and the table is not a second way to make the dog walk.
        """
        table = settings.get("state_expressions")
        if not isinstance(table, dict):
            return None
        entry = table.get(state.value)
        if not isinstance(entry, dict):
            return None
        beat = entry.get("action")
        if not isinstance(beat, str) or not beat.strip():
            return None

        repertoire = repertoire_from_settings({"behavior": settings})
        spec = repertoire.spec(beat)
        if spec is None or spec.action_class is ActionClass.LOCOMOTION:
            if beat not in self._warned_beats:
                self._warned_beats.add(beat)
                logger.warning(
                    "Entry beat %r for state %s ignored: %s",
                    beat,
                    state.value,
                    "not an action this repertoire knows"
                    if spec is None
                    else "locomotion is not an expression",
                )
            return None

        if repertoire.classify(current_action) is ActionClass.LOCOMOTION:
            logger.debug(
                "Entry beat %s skipped for %s: %s is locomotion, not an expression",
                beat,
                state.value,
                current_action,
            )
            return None
        return beat

    def _entry_cue(
        self, settings: dict, state: BehaviorState, quiet: bool
    ) -> dict[str, object] | None:
        """The sound this state's entry asks for, or None.

        A cue is a transition marker, not an action: it is attached to whatever the entry already
        publishes, so a state with no beat (a locomotion state) still gets one, and nothing waits a
        tick for it. `quiet_mode_active` is the one thing that stops it — a dog told to be quiet does
        not announce itself. The gate lives here rather than in the HAL because it is a behaviour
        decision, and the timer that owns it is the runtime's (`core/runtime.py:147`).

        Whether the build *has* the sound is not this module's question. `behavior.cue_sounds` names
        a stock build's effects and nothing more; the HAL answers what is actually on disk
        (`hal/vendor.py::_warn_missing_sound`, #81), and it is the only thing that can. A second
        check here warned about a healthy custom build's own effects and reported a genuine typo
        twice in two wordings (#90).
        """
        table = settings.get("state_expressions")
        if not isinstance(table, dict):
            return None
        entry = table.get(state.value)
        if not isinstance(entry, dict):
            return None
        sound = entry.get("sound")
        if not isinstance(sound, str) or not sound.strip():
            return None
        if quiet:
            return None

        # Teaching mode refuses a cue with no outcome expression configured: a cue that predicts
        # nothing teaches nothing, and the animal learns latent inhibition instead of the pairing.
        training = settings.get("training")
        if isinstance(training, dict) and training.get("teaching_mode", False):
            outcome = entry.get("action")
            if not isinstance(outcome, str) or not outcome.strip():
                if state.value not in self._warned_cue_outcomes:
                    self._warned_cue_outcomes.add(state.value)
                    logger.warning(
                        "Teaching cue for state %s refused: no outcome action configured",
                        state.value,
                    )
                return None

        name = sound.strip()
        try:
            volume = int(settings.get("cue_volume", _CUE_VOLUME_DEFAULT))
        except (TypeError, ValueError):
            volume = _CUE_VOLUME_DEFAULT
        return {"name": name, "volume": max(0, min(100, volume))}

    def _cue_after_habituation(
        self, context, settings: dict, cue: dict[str, object], now: float
    ) -> dict[str, object] | None:
        """Count and suppress one cue by name; a different cue keeps its own count."""
        if not bool(settings.get("habituation_enabled", False)):
            return cue
        name = str(cue.get("name", "")).strip()
        if not name:
            return cue
        self._cue_habituation.configure(
            threshold=int(settings.get("habituation_threshold", 3)),
            recovery_s=float(settings.get("habituation_recovery_s", 30.0)),
        )
        habituated = self._cue_habituation.observe(name, now)
        context.set(f"habituation:cue:{name}:habituated", bool(habituated))
        if not habituated:
            return cue
        context.set(
            "behavior_habituation",
            {
                "stimulus": f"cue:{name}",
                "cue": name,
                "count": self._cue_habituation.count(name),
            },
        )
        return None

    def _note_entry_cue(
        self,
        context,
        state: BehaviorState,
        cue: dict[str, object],
        outcome: str,
        now: float,
    ) -> None:
        """Record the cue and its same-tick outcome in the training protocol."""
        name = str(cue.get("name", ""))
        accepted = self._training.cue(
            name, now, kind=CueKind.TEACHING, has_outcome=True
        )
        if accepted:
            self._training.outcome(str(outcome), now)
        record = self._training.state()
        record["state"] = state.value
        context.set("training_state", record)
        if not accepted:
            logger.warning(
                "Training cue %r refused: %s", name, self._training.last_refusal
            )
    def _publish(
        self, context, action: str, params: dict[str, object] | None = None
    ) -> None:
        """Offer `action` to the gateway as the behaviour source, with any entry cue attached."""
        board = context.get("intent_board")
        if board is None:
            logger.debug("No intent board; behaviour intent %s not published", action)
            return
        board.publish(str(action), Source.BEHAVIOUR, params)

    def _resolve_override(self, override: object) -> str:
        if self.registry is None:
            return str(override)
        name = str(override)
        if self.registry.has(name):
            result = self.registry.run(name)
            if result:
                return result
        return name

    def _select_idle_behavior(self, settings) -> str:
        """What the dog does in `idle`, paced by `idle_variety_interval_s` and drawn from the bucket.

        Two decisions live here rather than in the library, because both need the tick clock and a
        memory of what idle last showed:

        - **how often idle changes** (`idle_variety_interval_s`, ships 8 s). Without it a uniform draw
          would rewrite the action every tick — ~2 Hz of twitching — and `action_cooldown_s` cannot
          pace it, because that one holds *every* change, including a reaction to a touch.
        - **whether it changes at all this time** (`random_idle_chance`, checked once per interval;
          `0` never re-draws). This is the knob #37 found had no visible effect: it used to be
          checked inside the picker, where both branches could only return one of two actions.

        While it is not due, the last idle action is held — not `idle_actions[0]`, and not whatever
        the previous state published.
        """
        now = time.time()
        try:
            interval = float(settings.get("idle_variety_interval_s", 8.0))
        except (TypeError, ValueError):
            interval = 8.0
        try:
            chance = float(settings.get("random_idle_chance", 0.6))
        except (TypeError, ValueError):
            chance = 0.6
        chance = max(0.0, min(1.0, chance))

        if self._last_idle_action is not None:
            if (now - self._last_idle_draw_ts) < max(0.0, interval):
                return self._last_idle_action
            if random.random() > chance:
                return self._last_idle_action

        action = self._draw_idle_action(settings)
        self._last_idle_action = action
        self._last_idle_draw_ts = now
        return action

    def _draw_idle_action(self, settings) -> str:
        """The weighted behaviour-item choice, then the library's recency-weighted bucket draw."""
        choices = settings.get("idle_choices", ["idle_behavior"])
        selection_mode = settings.get("behavior_selection_mode", "weighted")
        weights = settings.get("behavior_weights", {})
        if self.registry is None:
            return self._pick_idle_action()
        if selection_mode == "sequential":
            choice = self.registry.pick_sequential(list(choices))
        else:
            choice = self.registry.pick_weighted(list(choices), weights)
        if choice:
            result = self.registry.run(choice)
            if result:
                return result
        return self._pick_idle_action()

    def _pick_idle_action(self) -> str:
        """The `idle_behavior` item: the library's draw with the energy band applied.

        Registered as this module's method rather than as `self.library.pick_idle_action` because a
        registry handler takes no arguments and the band needs the reading and the catalog. It is also
        the fallback `_draw_idle_action` uses, so both paths carry the same weight table.
        """
        if self.library is None:
            return "stand"
        extra, bias = self._idle_energy_bias(self._idle_settings)
        return self.library.pick_idle_action(extra=extra, bias=bias)

    def _idle_energy_bias(self, settings) -> tuple[list[str], dict[str, float] | None]:
        """Which actions a tired dog may add to `idle`, and how much they outrank the bucket (L5).

        Inert three ways — no `energy_level` reading, `energy_bias_start` at 0, or an energy above the
        band — and each returns `([], None)`, i.e. exactly L4's draw. The band saturates at
        `autonomy_rest_energy_max`, the threshold the autonomy gate uses to move the dog to `rest`, so
        one notion of "tired" drives both; it opens *earlier* (0.5 by default) because under autonomy
        the rest state wins at 0.35 and a bias confined below that would never be seen — which is the
        whole reason this segment is not a no-op.

        No mirror for high energy on purpose: `idle` and `play` share no action, so boosting play
        actions inside `idle` would be config that does nothing, and a refreshed dog already reaches
        the `play` state through `_select_autonomy_mode`.
        """
        energy = self._energy_level
        if energy is None:
            return [], None
        try:
            energy = float(energy)
            start = float(settings.get("energy_bias_start", 0.5))
            floor = float(settings.get("autonomy_rest_energy_max", 0.35))
        except (TypeError, ValueError):
            return [], None
        if start <= 0.0 or energy >= start:
            return [], None

        rest_bucket = (settings.get("catalog") or {}).get("rest") or []
        extras = [name for name in rest_bucket if isinstance(name, str) and name.strip()]
        if not extras:
            return [], None

        span = max(start - floor, 1e-9)
        frac = max(0.0, min(1.0, (start - max(energy, floor)) / span))
        factor = 1.0 + frac * (_ENERGY_BIAS_PEAK - 1.0)
        return extras, {name: factor for name in extras}

    def _update_social_level(self, perception, settings, now: float | None = None) -> None:
        """How interesting the room is right now, 0..1. Raises with presence, decays without it.

        Presence is evidence and raises the level at once; losing sight of somebody — or losing the
        *reading*, which is not the same thing — lets it fall. Unknown decays rather than holding,
        because a bias a dropped frame could keep alive is a claim nothing measured (PL3).

        `now` is injectable so a test can age the level instead of sleeping through the decay.
        """
        stamp = time.time() if now is None else now
        config = settings if isinstance(settings, dict) else {}
        if not bool(config.get("social_bias_enabled", True)):
            self._social_level = 0.0
            self._social_ts = stamp
            return
        try:
            decay_s = float(config.get("social_decay_s", _SOCIAL_DECAY_S))
        except (TypeError, ValueError):
            decay_s = _SOCIAL_DECAY_S

        elapsed = 0.0 if self._social_ts is None else max(0.0, stamp - self._social_ts)
        self._social_ts = stamp

        seen = perception if isinstance(perception, dict) else {}
        if seen.get("occupancy_valid") is True and seen.get("occupancy") is True:
            self._social_level = 1.0
            return
        if decay_s <= 0.0:
            self._social_level = 0.0
            return
        self._social_level = max(0.0, self._social_level - elapsed / decay_s)

    def _interact_social_factor(self, settings) -> float:
        """The multiplier presence adds to the `interact` weight. 1.0 when nothing measured it."""
        config = settings if isinstance(settings, dict) else {}
        if not bool(config.get("social_bias_enabled", True)):
            return 1.0
        try:
            peak = float(config.get("social_bias_peak", _SOCIAL_BIAS_PEAK))
        except (TypeError, ValueError):
            peak = _SOCIAL_BIAS_PEAK
        peak = max(1.0, peak)
        level = min(1.0, max(0.0, float(self._social_level or 0.0)))
        return 1.0 + level * (peak - 1.0)

    def _pick_action_for_state(
        self,
        state: BehaviorState,
        settings: dict,
        idle_action: str,
        touch_action: str,
        sound_action: str,
        avoid_action: str,
        patrol_action: str,
        explore_action: str,
        interact_action: str,
        touch: str,
        sound: bool,
    ) -> str:
        if state == BehaviorState.AVOIDING:
            return self.library.pick_avoid_action() if self.library else avoid_action
        if state == BehaviorState.ALERT:
            if touch != "N":
                return self.library.pick_alert_action() if self.library else touch_action
            if sound:
                return self.library.pick_alert_action() if self.library else sound_action
            return self.library.pick_alert_action() if self.library else sound_action
        if state == BehaviorState.PATROL:
            return self.library.pick_patrol_action() if self.library else patrol_action
        if state == BehaviorState.EXPLORE:
            return self.library.pick_explore_action() if self.library else explore_action
        if state == BehaviorState.INTERACT:
            return self.library.pick_interact_action() if self.library else interact_action
        if state == BehaviorState.PLAY:
            return self.library.pick_play_action() if self.library else "stretch"
        if state == BehaviorState.REST:
            return self.library.pick_rest_action() if self.library else "lie"
        return (
            self._select_idle_behavior(settings)
            if self.library
            else idle_action
        )

    def _select_autonomy_mode(self, settings, context) -> str:
        now = time.time()
        # A latched explore envelope is the mode's own stop: no draw is spent while it holds, and
        # the next fresh choice can only be made once an explicit stop clears the latch (AU4).
        if self._explore_envelope_latched(context):
            return self._publish_autonomy(context, "rest", None)
        interval = float(settings.get("autonomy_interval_s", 8.0))
        energy = context.get("energy_level")
        try:
            energy = float(energy) if energy is not None else None
        except Exception:
            energy = None

        rest_max = float(settings.get("autonomy_rest_energy_max", 0.35))
        play_min = float(settings.get("autonomy_play_energy_min", 0.75))
        if energy is not None and energy <= rest_max:
            return self._publish_autonomy(context, "rest", None)
        if energy is not None and energy >= play_min:
            return self._publish_autonomy(context, "play", None)

        if self._autonomy_mode and (now - self._last_autonomy_ts) < interval:
            return self._autonomy_mode

        modes = settings.get("autonomy_modes", ["idle", "patrol", "play", "rest"])
        if not isinstance(modes, list) or not modes:
            modes = ["idle"]
        base_weights = settings.get("autonomy_weights", {})

        # Apply personality multipliers (if configured) to bias selection.
        personality = (context.get("settings") or {}).get("personality", {})
        apply_personality = bool(personality.get("apply_to_autonomy", True))
        curiosity = float(personality.get("curiosity", 0.5))
        sociability = float(personality.get("sociability", 0.5))
        activity = float(personality.get("activity", 0.5))

        weights: dict[str, float] = {}
        social = self._interact_social_factor(settings)
        for m in modes:
            w = float(base_weights.get(m, 1.0))
            if apply_personality:
                if m == "explore":
                    w *= curiosity
                elif m == "interact":
                    w *= sociability
                elif m in ("patrol", "play"):
                    w *= activity
            if m == "interact":
                # Presence is a measurement, not a personality trait, so it applies whether or not
                # `apply_to_autonomy` is on — and only to a mode this table actually offers, which
                # is why the multiplication sits here rather than appending a mode (PL3).
                w *= social
            weights[m] = w

        # `modes` are mode names and the registry's items are `<mode>_behavior`; `pick_mode` is the
        # one place that translation happens. At L4's predecessor the raw list went to
        # `pick_weighted`, which found no item and returned None, so the fallback below always won and
        # autonomy never left `idle` (#82).
        choice = (
            self.registry.pick_mode(list(modes), weights) if self.registry else None
        )
        mode = choice or "idle"
        self._last_autonomy_ts = now
        # A fallback is not a draw: `weights.get(mode)` is the weight `idle` would have been drawn
        # with, not the weight that put it there, so a fallback carries no weight at all.
        return self._publish_autonomy(context, mode, weights.get(mode) if choice else None)

    def _clear_explore_envelope_on_stop(self, context) -> None:
        """An explicit `stop` is the way out of a latched explore envelope (AU4).

        The gateway publishes an issued `stop` as `motion_command` on the tick it accepts it, and
        this module ticks after the gateway, so the clear lands on the same tick. A runtime-mode
        change deliberately does not clear it: a bound a client flip resets is not a bound.
        """
        command = context.get("motion_command")
        if not isinstance(command, dict):
            return
        action = command.get("canonical_action") or command.get("action")
        if action != "stop":
            return
        context.set(
            "explore_envelope",
            {
                "travelled_cm": 0.0,
                "elapsed_s": 0.0,
                "max_distance_cm": 0.0,
                "max_time_s": 0.0,
                "latched": False,
                "bound": None,
            },
        )
        self._explore_last_ts = None
        self._explore_last_travelled_cm = None

    @staticmethod
    def _explore_envelope_latched(context) -> bool:
        envelope = context.get("explore_envelope")
        return isinstance(envelope, dict) and bool(envelope.get("latched"))

    def _explore_envelope_reached(self, settings, context, now: float) -> bool:
        """Advance the explore envelope and say whether it stops this mode (AU4).

        The envelope lives in the context key `explore_envelope` so `/state` can answer "how
        far did it get". Distance is the delta in `odometry.travelled_cm` between consecutive
        explore ticks - a missing reading is a missing baseline, never zero - and elapsed time
        counts only consecutive ticks whose previous state was `explore`, so a rest-heavy run does
        not burn its budget standing still. A reached bound latches and names itself; 0 disables
        that bound.
        """
        raw = context.get("explore_envelope")
        source = raw if isinstance(raw, dict) else {}
        travelled_cm = _number(source.get("travelled_cm")) or 0.0
        elapsed_s = _number(source.get("elapsed_s")) or 0.0
        latched = bool(source.get("latched", False))
        bound = source.get("bound") if source.get("bound") in ("distance", "time") else None
        max_distance_cm = _explore_limit(settings, "max_distance_cm")
        max_time_s = _explore_limit(settings, "max_time_s")
        if latched:
            context.set(
                "explore_envelope",
                {
                    "travelled_cm": travelled_cm,
                    "elapsed_s": elapsed_s,
                    "max_distance_cm": max_distance_cm,
                    "max_time_s": max_time_s,
                    "latched": True,
                    "bound": bound,
                },
            )
            return True

        odometry = context.get("odometry")
        travelled = _number(odometry.get("travelled_cm")) if isinstance(odometry, dict) else None
        if self.state == BehaviorState.EXPLORE:
            if self._explore_last_ts is not None:
                elapsed_s += max(0.0, now - self._explore_last_ts)
            if (
                travelled is not None
                and self._explore_last_travelled_cm is not None
                and travelled > self._explore_last_travelled_cm
            ):
                travelled_cm += travelled - self._explore_last_travelled_cm
        self._explore_last_travelled_cm = travelled
        self._explore_last_ts = now

        reached = None
        if max_distance_cm > 0 and travelled_cm >= max_distance_cm:
            reached = "distance"
        elif max_time_s > 0 and elapsed_s >= max_time_s:
            reached = "time"
        if reached is not None:
            latched = True
            bound = reached
            logger.info(
                "Explore bound reached (%s): travelled %.1f cm in %.1f s "
                "(max_distance_cm=%g, max_time_s=%g)",
                reached,
                travelled_cm,
                elapsed_s,
                max_distance_cm,
                max_time_s,
            )
        context.set(
            "explore_envelope",
            {
                "travelled_cm": travelled_cm,
                "elapsed_s": elapsed_s,
                "max_distance_cm": max_distance_cm,
                "max_time_s": max_time_s,
                "latched": latched,
                "bound": bound,
            },
        )
        return reached is not None

    def _publish_autonomy(self, context, mode: str, weight: float | None) -> str:
        """Name the autonomy choice where the decision record can carry it (#270).

        `act/gateway.py` ticks *before* this module, so it reads the pair one tick behind — the lag
        `behavior_state` already has, and the reason this is a context key rather than a return
        value. Only a fresh choice is written: a tick that reuses the cached mode leaves the last
        pair standing, and publishing `None` would make "autonomy chose `rest` ten ticks ago" read
        the same as "autonomy has chosen nothing".
        """
        self._autonomy_mode = mode
        context.set("autonomy_choice", {"mode": mode, "weight": weight})
        return mode


def _number(value) -> float | None:
    """A real number reading, or None. A bool is not a measurement and NaN is not a distance."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return None if number != number else number


def _explore_limit(settings: dict, key: str) -> float:
    """A positive explore bound in seconds or cm, or 0.0 (unbounded) for anything else."""
    section = settings.get("explore")
    if not isinstance(section, dict):
        return 0.0
    value = _number(section.get(key))
    return value if value is not None and value > 0 else 0.0
