"""Cue timing, reward contingency and marker pairing from the animal-learning evidence.

Four rules from `reports/2026-12-21-researcher-houndmind-3.md`, all hardware-free:

- **Cues and outcomes stay close.** Conditioning weakens as the cue-outcome gap grows, and trace
  gaps around 500-1000 ms change the regime. ``cue_outcome_max_gap_s`` ships at 0.5 s; one tick at
  the 10 Hz profile is ~100 ms, so a cue on this tick and its outcome on the next are inside it.
- **Reward is response-contingent and prompt.** A reward with no response, or later than
  ``reward_max_latency_s`` after one, is refused rather than paid.
- **A marker is used only after pairing.** The clicker/verbal marker is a conditioned reinforcer
  only once paired with the primary reward; a marker before pairing is refused.
- **Habituation is per cue.** Cues compete (blocking, overshadowing, latent inhibition), so one
  cue's repetitions are counted and recovered on their own, never pooled into a modality-wide
  "sound" counter.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

__all__ = [
    "DEFAULT_CUE_OUTCOME_MAX_GAP_S",
    "DEFAULT_REWARD_MAX_LATENCY_S",
    "CueHabituation",
    "CueKind",
    "TrainingProtocol",
]

DEFAULT_CUE_OUTCOME_MAX_GAP_S = 0.5
DEFAULT_REWARD_MAX_LATENCY_S = 0.5


class CueKind(StrEnum):
    TEACHING = "teaching"
    MARKER = "marker"


def _non_negative(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number or number < 0.0:
        return default
    return number


@dataclass
class TrainingProtocol:
    """The timing state of one dog's training session.

    ``cue()`` opens a cue window, ``outcome()`` closes it against ``cue_outcome_max_gap_s``;
    ``response()`` starts a response window and ``reward()`` pays it only inside
    ``reward_max_latency_s``. Every refusal names itself in ``last_refusal``.
    """

    cue_outcome_max_gap_s: float = DEFAULT_CUE_OUTCOME_MAX_GAP_S
    reward_max_latency_s: float = DEFAULT_REWARD_MAX_LATENCY_S
    teaching_mode: bool = False
    marker_requires_pairing: bool = True
    paired_markers: set[str] = field(default_factory=set)
    pending_cue: tuple[str, str, float] | None = None
    pending_response_ts: float | None = None
    last_cue: str | None = None
    last_outcome: str | None = None
    last_cue_outcome_gap_s: float | None = None
    last_response_reward_gap_s: float | None = None
    last_refusal: str | None = None

    @classmethod
    def from_settings(cls, behavior_settings: Mapping[str, Any] | None) -> TrainingProtocol:
        protocol = cls()
        protocol.configure(behavior_settings)
        return protocol

    def configure(self, behavior_settings: Mapping[str, Any] | None) -> None:
        section = (
            behavior_settings.get("training")
            if isinstance(behavior_settings, Mapping)
            else None
        )
        if not isinstance(section, Mapping):
            return
        self.cue_outcome_max_gap_s = _non_negative(
            section.get("cue_outcome_max_gap_s"), DEFAULT_CUE_OUTCOME_MAX_GAP_S
        )
        self.reward_max_latency_s = _non_negative(
            section.get("reward_max_latency_s"), DEFAULT_REWARD_MAX_LATENCY_S
        )
        self.teaching_mode = bool(section.get("teaching_mode", False))
        self.marker_requires_pairing = bool(section.get("marker_requires_pairing", True))
        paired = section.get("paired_markers")
        if isinstance(paired, (list, tuple)):
            self.paired_markers.update(str(name) for name in paired if str(name))

    def pair_marker(self, name: str) -> None:
        if name:
            self.paired_markers.add(str(name))

    def cue(
        self,
        name: str,
        now: float,
        *,
        kind: CueKind | str = CueKind.TEACHING,
        has_outcome: bool = True,
    ) -> bool:
        kind_name = str(kind)
        cue_name = str(name or "").strip()
        if not cue_name:
            self.last_refusal = "cue has no name"
            return False
        if kind_name == CueKind.TEACHING and self.teaching_mode and not has_outcome:
            self.last_refusal = f"teaching cue {cue_name!r} has no outcome"
            return False
        if (
            kind_name == CueKind.MARKER
            and self.marker_requires_pairing
            and cue_name not in self.paired_markers
        ):
            self.last_refusal = f"marker {cue_name!r} is not paired with a primary reward"
            return False
        self.pending_cue = (cue_name, kind_name, float(now))
        self.last_cue = cue_name
        self.last_refusal = None
        return True

    def outcome(self, outcome: str, now: float) -> bool:
        if self.pending_cue is None:
            self.last_refusal = "outcome without a cue"
            return False
        name, _kind, started_at = self.pending_cue
        gap = float(now) - started_at
        self.pending_cue = None
        if gap < 0.0 or gap > self.cue_outcome_max_gap_s:
            self.last_refusal = (
                f"cue {name!r} -> outcome gap {gap:.3f} s is outside "
                f"{self.cue_outcome_max_gap_s:.3f} s"
            )
            return False
        self.last_outcome = str(outcome)
        self.last_cue_outcome_gap_s = gap
        self.last_refusal = None
        return True

    def response(self, now: float) -> None:
        self.pending_response_ts = float(now)

    def reward(self, now: float) -> bool:
        if self.pending_response_ts is None:
            self.last_refusal = "reward without a response"
            return False
        started_at = self.pending_response_ts
        self.pending_response_ts = None
        gap = float(now) - started_at
        if gap < 0.0 or gap > self.reward_max_latency_s:
            self.last_refusal = (
                f"response -> reward gap {gap:.3f} s is outside "
                f"{self.reward_max_latency_s:.3f} s"
            )
            return False
        self.last_response_reward_gap_s = gap
        self.last_refusal = None
        return True

    def reset_pending(self) -> None:
        self.pending_cue = None
        self.pending_response_ts = None

    def state(self) -> dict[str, Any]:
        return {
            "cue_outcome_max_gap_s": self.cue_outcome_max_gap_s,
            "reward_max_latency_s": self.reward_max_latency_s,
            "teaching_mode": self.teaching_mode,
            "marker_requires_pairing": self.marker_requires_pairing,
            "pending_cue": self.pending_cue[0] if self.pending_cue else None,
            "pending_response": self.pending_response_ts is not None,
            "last_cue": self.last_cue,
            "last_outcome": self.last_outcome,
            "last_cue_outcome_gap_s": self.last_cue_outcome_gap_s,
            "last_response_reward_gap_s": self.last_response_reward_gap_s,
            "last_refusal": self.last_refusal,
        }


@dataclass
class CueHabituation:
    """Per-cue repetition counts and recovery, never pooled into one modality bucket."""

    threshold: int = 3
    recovery_s: float = 30.0
    _counts: dict[str, int] = field(default_factory=dict)
    _last_ts: dict[str, float] = field(default_factory=dict)

    def configure(self, *, threshold: int = 3, recovery_s: float = 30.0) -> None:
        self.threshold = max(1, int(threshold))
        self.recovery_s = _non_negative(recovery_s, 30.0)

    def observe(self, cue: str, now: float) -> bool:
        last = self._last_ts.get(cue)
        if last is not None and (now - last) >= self.recovery_s:
            self._counts[cue] = 0
        count = self._counts.get(cue, 0) + 1
        self._counts[cue] = count
        self._last_ts[cue] = now
        return count >= self.threshold

    def count(self, cue: str) -> int:
        return self._counts.get(cue, 0)

    def reset(self, cue: str | None = None) -> None:
        if cue is None:
            self._counts.clear()
            self._last_ts.clear()
            return
        self._counts.pop(cue, None)
        self._last_ts.pop(cue, None)
