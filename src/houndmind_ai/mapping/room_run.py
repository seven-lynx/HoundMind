"""One room run: patrol inside the room a user drew and measure the stride (H6, code half).

`mapping/room_scale.py` is the meter (H4) and `mapping/rooms.py::step_inside_region` is the keep-in
gate (H5); this module is what walks the dog through both. It exists because H6's device half is
gated on the dog while its code half is not: the controller, the step gate, the outside-sample
accounting and the report are all offline-verifiable with a fake room and recorded evidence.

Four rules shape it, and each one is a contract H6's `Done means:` names:

1. **No region, no run.** A room with no usable polygon (three corners) cannot hold a run, so the
   run starts refused `no_region` rather than patrolling against a line.
2. **A step that leaves the room is never published.** `gate` asks `step_inside_region` for the
   stride in the current heading; a forward that would cross the wall is `step_leaves_region`, and
   a pose with no legal heading is `region_edge`. The patrol turns until a forward is legal; it
   never takes a step the gate refused, so a refused step cannot reach the motion log.
3. **An outside sample costs a report line, not the scale.** Every sample is tagged `in_region` as
   it is ingested; a sample taken outside the region is counted as `samples_outside_region` and is
   **never** handed to `RoomScale`, so a stray step cannot decide `step_cm_source`.
4. **Nothing is applied.** The report names `step_cm_source: measured:<surface>` only when the run
   measured a value; it never writes `config/settings.jsonc` - that is still an owner `--apply`.

The class here is a library, not a `Module`: it never ticks, never talks to a context and never
moves anything. The runtime's join to the board and the sensors lives beside it.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from houndmind_ai.core.module import Module
from houndmind_ai.kernel.commands import Source
from houndmind_ai.mapping.home_map import runtime_point_to_document
from houndmind_ai.mapping.room_scale import RoomScale, ScaleSample
from houndmind_ai.mapping.rooms import (
    REGION_MARGIN_CM,
    point_in_polygon,
    polygon_points,
    room_label,
    step_inside_region,
)

__all__ = [
    "DEFAULT_STEP_CM",
    "MAX_OBJECT_CANDIDATES",
    "ROOM_RUN_ACTIONS",
    "RoomRun",
    "RoomRunModule",
    "find_room",
    "surface_for",
]

#: The assumed stride a run measures against when the odometry module has published none yet.
#: `navigation/odometry.py::DEFAULT_STEP_CM`; repeated here only as the fallback for a bare library
#: caller (the module reads the live value from `odometry`).
DEFAULT_STEP_CM = 25.0

#: The patrol's whole vocabulary. A turn is always legal while the pose is inside the region; the
#: controller only publishes one when the heading it produces makes the next forward legal.
ROOM_RUN_ACTIONS = ("forward", "turn_left", "turn_right")

_TURN_DEG = {
    "turn_left": 90.0,
    "turn_right": -90.0,
}

#: How many distinct object candidates a report keeps. A sweep every tick can produce the same
#: cabinet fifty times; a cap keeps the report a report, not a scan dump.
MAX_OBJECT_CANDIDATES = 64


def find_room(document: Any, room_id: Any) -> dict[str, Any] | None:
    """The room `room_id` names in `document`, by `id` first and `name` second, or `None`."""
    if not isinstance(document, Mapping):
        return None
    rooms = document.get("rooms")
    if not isinstance(rooms, Sequence) or isinstance(rooms, (str, bytes)):
        return None
    wanted = str(room_id) if room_id is not None else ""
    if not wanted:
        return None
    for room in rooms:
        if isinstance(room, Mapping) and str(room.get("id")) == wanted:
            return dict(room)
    for room in rooms:
        if isinstance(room, Mapping) and str(room.get("name")) == wanted:
            return dict(room)
    return None


def _centroid(polygon: Sequence[tuple[float, float]]) -> tuple[float, float]:
    xs = [point[0] for point in polygon]
    ys = [point[1] for point in polygon]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def surface_for(document: Any, room: Any) -> str | None:
    """The `step_scale` of the first surface that covers the room's centre, or `None`.

    A surface is a document section with its own polygon (`surfaces`), and its `step_scale` is the
    name odometry's measured table uses (`hardwood`, `carpet`, ...). The room's centre is the
    question a person would ask: which floor is this room on. First match wins, the same rule the
    map panel's `surfaceUnder` follows.
    """
    if not isinstance(document, Mapping) or not isinstance(room, Mapping):
        return None
    polygon = polygon_points(room.get("polygon"))
    if not polygon:
        return None
    centre = _centroid(polygon)
    surfaces = document.get("surfaces")
    if not isinstance(surfaces, Sequence) or isinstance(surfaces, (str, bytes)):
        return None
    for surface in surfaces:
        if not isinstance(surface, Mapping):
            continue
        if not point_in_polygon(centre, surface.get("polygon")):
            continue
        name = surface.get("step_scale") or surface.get("name")
        text = str(name).strip() if name is not None else ""
        return text or None
    return None


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


class RoomRun:
    """One run in one drawn room: its meter, its gate, and the report it publishes.

    Construct it with the home-map document and the room id, start handing it the scans the runtime
    already takes (`ingest_scan`), ask `gate` what the dog may do next, and read `report()`.
    """

    def __init__(
        self,
        document: Any,
        room_id: Any,
        *,
        mode: str = "confirm",
        step_cm: Any = DEFAULT_STEP_CM,
        surface: str | None = None,
        margin_cm: Any = REGION_MARGIN_CM,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._document = document if isinstance(document, Mapping) else {}
        self._room_id = room_id
        self._room = find_room(self._document, room_id)
        self._polygon = polygon_points(
            self._room.get("polygon") if isinstance(self._room, Mapping) else None
        )
        self._clock = clock or time.monotonic
        self._started = self._clock()
        self._refusal: str | None = None
        self._reason: str | None = None
        self._stopped_by: str | None = None
        self._finished = False
        self._paused = False
        self._outside_samples = 0
        self._candidates: list[dict[str, Any]] = []
        self._candidate_keys: set[tuple[int, int]] = set()
        self._margin = _finite(margin_cm)
        self._margin = REGION_MARGIN_CM if self._margin is None else max(0.0, self._margin)
        step = _finite(step_cm)
        self._step_cm = step if step is not None and step > 0.0 else DEFAULT_STEP_CM
        if not self._polygon:
            self._refusal = "no_region"
            self._reason = "the room has no drawn region (a polygon needs three corners)"
            self._scale: RoomScale | None = None
            self._surface: str | None = None
            return
        self._surface = (
            surface.strip()
            if isinstance(surface, str) and surface.strip()
            else surface_for(self._document, self._room)
        )
        self._scale = RoomScale(
            self._room,
            step_cm=self._step_cm,
            surface=self._surface or "",
            mode=mode,
            clock=self._clock,
        )

    # ---- geography ---------------------------------------------------------

    @property
    def room(self) -> dict[str, Any] | None:
        return self._room

    @property
    def region(self) -> list[tuple[float, float]]:
        return list(self._polygon)

    @property
    def paused(self) -> bool:
        return self._paused

    def contains(self, pose_cm: tuple[float, float]) -> bool:
        """Is the runtime pose `(forward_cm, left_cm)` inside the drawn room?"""
        if not self._polygon:
            return False
        return point_in_polygon(runtime_point_to_document(pose_cm), self._polygon)

    # ---- the gate ----------------------------------------------------------

    def step_leaves_region(
        self, pose_cm: tuple[float, float], heading_deg: Any, step_cm: Any = None
    ) -> bool:
        """Would a forward stride from `pose_cm` at `heading_deg` leave the room? H5's gate."""
        if not self._polygon:
            return True
        step = _finite(step_cm)
        stride = self._step_cm if step is None or step <= 0.0 else step
        document_pose = runtime_point_to_document(pose_cm)
        return not step_inside_region(
            document_pose, heading_deg, stride, self._polygon, self._margin
        )

    def gate(
        self,
        pose_cm: tuple[float, float],
        heading_deg: Any,
        action: str = "forward",
        step_cm: Any = None,
    ) -> tuple[str | None, str | None]:
        """`(action, refusal)` for one requested action: the turn it needs, or why not.

        A turn is always allowed while the pose is inside the room (it changes no position). A
        `forward` refused by H5 is `step_leaves_region`.
        """
        if self._refusal is not None:
            return None, self._refusal
        if not self.contains(pose_cm):
            return None, "paused_outside_region"
        if action in _TURN_DEG:
            return action, None
        if self.step_leaves_region(pose_cm, heading_deg, step_cm):
            return None, "step_leaves_region"
        return "forward", None

    def next_action(
        self,
        pose_cm: tuple[float, float],
        heading_deg: Any,
        step_cm: Any = None,
    ) -> tuple[str | None, str | None]:
        """The patrol's next legal action: forward if legal, else the turn that makes it legal.

        `region_edge` is the named refusal when not one of forward/left/right has a legal forward
        from here - the room is too tight for a stride with the body margin.
        """
        if self._refusal is not None:
            return None, self._refusal
        if not self.contains(pose_cm):
            return None, "paused_outside_region"
        yaw = _finite(heading_deg)
        if yaw is None:
            yaw = 0.0
        if not self.step_leaves_region(pose_cm, yaw, step_cm):
            return "forward", None
        for action, turn in (("turn_left", _TURN_DEG["turn_left"]), ("turn_right", _TURN_DEG["turn_right"])):
            if not self.step_leaves_region(pose_cm, yaw + turn, step_cm):
                return action, None
        return None, "region_edge"

    # ---- the samples -------------------------------------------------------

    def ingest_scan(
        self,
        pose_cm: tuple[float, float],
        yaw_deg: Any,
        angles: Any,
        valid: Any = None,
        *,
        step_cm: Any = None,
    ) -> int:
        """Ingest one sweep as `RoomScale` samples; return how many were accepted.

        Each `angles` entry is `angle -> range_cm` in the head's own frame (0 forward, positive
        left), so a sample's heading is `yaw_deg + angle`. `valid` is the sweep's per-bearing truth
        (`ScanReading.to_dict`), and a bearing it marks invalid is passed through with
        `distance_valid=False` so the meter counts it as an invalid range instead of fitting it.

        A sample taken while the pose is outside the drawn room is counted in
        `samples_outside_region` and never handed to the meter. A valid hit that lands outside the
        polygon is also kept as an `object_candidate`: the mapper saw something the drawing does not
        explain.
        """
        if self._scale is None or self._finished:
            return 0
        if not isinstance(angles, Mapping) or not angles:
            return 0
        document_pose = runtime_point_to_document(pose_cm)
        inside = point_in_polygon(document_pose, self._polygon)
        yaw = _finite(yaw_deg)
        yaw = yaw if yaw is not None else 0.0
        valid_map = valid if isinstance(valid, Mapping) else {}
        accepted = 0
        for key, raw_range in angles.items():
            angle = _finite(key)
            if angle is None:
                continue
            if not inside:
                self._outside_samples += 1
                continue
            distance = _finite(raw_range)
            distance_valid = True
            if valid_map:
                flag = valid_map.get(str(key), valid_map.get(key, True))
                distance_valid = bool(flag)
            sample = ScaleSample(
                pose_cm=(float(pose_cm[0]), float(pose_cm[1])),
                heading_deg=yaw + angle,
                range_cm=distance if distance is not None else float("nan"),
                distance_valid=distance_valid and distance is not None,
            )
            if self._scale.add(sample):
                accepted += 1
            if distance_valid and distance is not None and distance > 0.0:
                self._note_candidate(document_pose, yaw + angle, distance)
        return accepted

    def _note_candidate(
        self, document_pose: tuple[float, float], heading_deg: float, range_cm: float
    ) -> None:
        radians = math.radians(heading_deg)
        hit = (
            document_pose[0] + range_cm * math.sin(radians),
            document_pose[1] + range_cm * math.cos(radians),
        )
        if point_in_polygon(hit, self._polygon):
            return
        key = (int(round(hit[0])), int(round(hit[1])))
        if key in self._candidate_keys:
            return
        if len(self._candidates) >= MAX_OBJECT_CANDIDATES:
            return
        self._candidate_keys.add(key)
        self._candidates.append(
            {
                "angle_deg": round(heading_deg, 1),
                "range_cm": round(range_cm, 1),
                "x_cm": round(hit[0], 1),
                "y_cm": round(hit[1], 1),
            }
        )

    # ---- the hold ----------------------------------------------------------

    def pause_outside(self) -> None:
        """An outside pose holds the run until the dog is put back inside (M5's drag)."""
        if self._scale is not None and not self._finished:
            self._paused = True

    def resume(self) -> None:
        self._paused = False

    # ---- the report --------------------------------------------------------

    def finish(self, reason: str = "") -> dict[str, Any]:
        """Close the run and return its report; an early stop still reports its counters."""
        if self._finished:
            return self.report()
        self._finished = True
        self._paused = False
        text = reason.strip() if isinstance(reason, str) else ""
        if text:
            self._stopped_by = text
        if self._scale is not None:
            self._scale.finish(text)
        elif self._refusal is None:
            self._refusal = text or "refused"
        return self.report()

    def report(self) -> dict[str, Any]:
        """The run's published record: verdict, named refusal, `scale_progress` and counters."""
        progress = self._scale.report() if self._scale is not None else None
        if self._refusal is not None:
            verdict = "refused"
            refusal: str | None = self._refusal
            reason = self._reason
        else:
            assert progress is not None  # noqa: S101 - only reachable with a region
            verdict = str(progress.get("verdict") or "collecting")
            refusal = None
            reason = progress.get("reason")
            if verdict == "refused":
                if self._stopped_by in ("region_edge", "no_pose", "no_confirmed_pose"):
                    refusal = self._stopped_by
                else:
                    refusal = "scale_refused"
        if self._paused:
            state = "paused_outside_region"
        elif self._refusal is not None:
            state = "refused"
        else:
            state = verdict
        measured = verdict == "measured"
        return {
            "state": state,
            "verdict": verdict,
            "room": room_label(self._room) if isinstance(self._room, Mapping) else None,
            "room_id": None if self._room is None else self._room.get("id"),
            "mode": None if progress is None else progress.get("mode"),
            "refusal": refusal,
            "reason": reason,
            "verdict_reason": None if progress is None else progress.get("reason"),
            "scale_cm": None if progress is None else progress.get("scale_cm"),
            "surface": self._surface,
            "step_cm_source": (
                f"measured:{self._surface or 'unknown'}" if measured else "assumed"
            ),
            "scale_progress": progress,
            "samples_outside_region": self._outside_samples,
            "object_candidates": [dict(entry) for entry in self._candidates],
            "stopped_by": self._stopped_by,
            "elapsed_s": round(max(0.0, self._clock() - self._started), 1),
        }


def _pose(context: Any) -> dict[str, float] | None:
    """The runtime pose this tick, in odometry's own frame, or `None` when unusable.

    A `reactive` tier is not a pose, and a pose that is not in the `odometry` frame cannot be tested
    against a room drawn in centimetres - the same two rules `navigation/room_context.py` applies.
    """
    localization = context.get("localization")
    if not isinstance(localization, Mapping):
        return None
    if localization.get("tier") == "reactive":
        return None
    if localization.get("frame") != "odometry":
        return None
    pose = localization.get("pose")
    if not isinstance(pose, Mapping):
        return None
    forward = _finite(pose.get("x"))
    left = _finite(pose.get("y"))
    if forward is None or left is None:
        return None
    yaw = _finite(pose.get("yaw_deg"))
    return {"x": forward, "y": left, "yaw_deg": yaw if yaw is not None else 0.0}


def _step_cm(context: Any) -> float:
    """The stride the odometry module is using now, or the assumed default."""
    odometry = context.get("odometry")
    if isinstance(odometry, Mapping):
        value = _finite(odometry.get("step_cm"))
        if value is not None and value > 0.0:
            return value
    settings = context.get("settings")
    section = settings.get("odometry") if isinstance(settings, Mapping) else None
    value = _finite(section.get("step_cm")) if isinstance(section, Mapping) else None
    return value if value is not None and value > 0.0 else DEFAULT_STEP_CM


class RoomRunModule(Module):
    """Run one room at a time: gate every step, hold a dog outside, record the finish (H6).

    A request arrives as `room_run_request` (`{"room_id", "mode"}` or `{"stop": true}`); the run
    needs a **confirmed** (`user`) pose, because `no_confirmed_pose` is the difference between a
    drawing the dog is standing in and a dead-reckoned guess. On start the run re-anchors odometry
    at that pose (`pose_reset`, M5), ingests the sweeps the runtime already publishes, publishes
    each legal step under `Source.ROOM_RUN`, and holds an outside pose with `stop` at
    `Source.SYSTEM` (`paused_outside_region`) until it is back inside. It never writes settings.
    """

    def __init__(
        self,
        name: str,
        enabled: bool = True,
        required: bool = False,
        **kwargs: object,
    ) -> None:
        super().__init__(name, enabled=enabled, required=required)
        margin = _finite(kwargs.get("margin_cm"))
        self._margin = REGION_MARGIN_CM if margin is None else max(0.0, margin)
        self._clock = time.monotonic
        self._run: RoomRun | None = None
        self._count = 0

    def tick(self, context: Any) -> None:
        if not self.status.enabled:
            return
        self._accept(context)
        run = self._run
        if run is None:
            return
        pose = _pose(context)
        if pose is None:
            self._finish(context, run, "no_pose")
            return
        pose_cm = (pose["x"], pose["y"])
        yaw = pose["yaw_deg"]
        if not run.contains(pose_cm):
            if not run.paused:
                run.pause_outside()
                self._hold(context)
                self._publish(context, run)
            return
        if run.paused:
            run.resume()
        scan = context.get("scan_latest")
        if isinstance(scan, Mapping):
            run.ingest_scan(pose_cm, yaw, scan.get("angles"), scan.get("valid"))
        report = run.report()
        if report["state"] == "measured":
            self._finish(context, run, "thresholds met")
            return
        if report["verdict"] == "refused":
            self._finish(context, run, str(report.get("stopped_by") or "refused"))
            return
        action, refusal = run.next_action(pose_cm, yaw)
        if action is None:
            self._finish(context, run, refusal or "region_edge")
            return
        board = context.get("intent_board")
        if board is not None:
            board.publish(action, Source.ROOM_RUN)
        self._publish(context, run)

    def _accept(self, context: Any) -> None:
        request = context.get("room_run_request")
        if not isinstance(request, Mapping):
            return
        context.set("room_run_request", None)
        if request.get("stop"):
            if self._run is not None:
                self._finish(context, self._run, "operator stopped")
            return
        if self._run is not None:
            # One run at a time: a second request does not disturb the one in flight.
            return
        pose = _pose(context)
        if pose is None:
            self._record_refusal(context, "no_pose")
            return
        localization = context.get("localization")
        tier = str(localization.get("tier") or "") if isinstance(localization, Mapping) else ""
        if tier != "user":
            self._record_refusal(context, "no_confirmed_pose")
            return
        mode = str(request.get("mode") or "confirm")
        if mode not in ("confirm", "discover"):
            self._record_refusal(context, "bad_mode")
            return
        run = RoomRun(
            context.get("home_map"),
            request.get("room_id"),
            mode=mode,
            step_cm=_step_cm(context),
            margin_cm=self._margin,
            clock=self._clock,
        )
        if run.report()["refusal"] == "no_region":
            self._record_refusal(context, "no_region")
            return
        self._run = run
        # The run's origin is the confirmed pose (M5): re-anchor odometry at it before it walks.
        context.set(
            "pose_reset",
            {
                "x_cm": pose["x"],
                "y_cm": pose["y"],
                "source": "room_run",
                "frame_ts": context.get("frame_ts") or time.time(),
            },
        )
        self._publish(context, run)

    def _hold(self, context: Any) -> None:
        """A dog outside its room is stopped by the system source and paused until put back."""
        board = context.get("intent_board")
        if board is None:
            return
        board.retract(Source.ROOM_RUN)
        board.publish("stop", Source.SYSTEM)

    def _finish(self, context: Any, run: RoomRun, reason: str) -> None:
        report = run.finish(reason)
        board = context.get("intent_board")
        if board is not None:
            board.retract(Source.ROOM_RUN)
        context.set("room_run", report)
        self._count += 1
        record = {
            "type": "room_run",
            "id": f"room_run-{self._count}",
            "finished_at": time.time(),
            "room": report["room"],
            "room_id": report["room_id"],
            "mode": report["mode"],
            "verdict": report["verdict"],
            "refusal": report["refusal"],
            "reason": report["reason"],
            "scale_cm": report["scale_cm"],
            "step_cm_source": report["step_cm_source"],
            "samples_outside_region": report["samples_outside_region"],
            "object_candidates": report["object_candidates"],
            "scale_progress": report["scale_progress"],
            "stopped_by": report["stopped_by"],
        }
        context.set("room_run_record", record)
        self._run = None

    def _publish(self, context: Any, run: RoomRun) -> None:
        context.set("room_run", run.report())

    def _record_refusal(self, context: Any, refusal: str) -> None:
        context.set(
            "room_run",
            {
                "state": "refused",
                "verdict": "refused",
                "refusal": refusal,
                "reason": refusal,
                "scale_progress": None,
                "samples_outside_region": 0,
                "object_candidates": [],
            },
        )
