"""The room run's code half: gate the step, count outside samples, name the verdict (H6).

H6's owner run is still owed on the dog; these prove the offline half the plan's H6 `Verify:` names
with a fake room and recorded evidence - no hardware, no motion.
"""

from __future__ import annotations

import math

import pytest

from houndmind_ai.mapping.room_run import RoomRun, find_room, surface_for

ROOM_CM = 400.0
ROOM = [[0, 0], [ROOM_CM, 0], [ROOM_CM, ROOM_CM], [0, ROOM_CM]]
SURFACE = {"id": "surf-1", "name": "hardwood", "step_scale": "hardwood", "polygon": ROOM}
KITCHEN = {"id": "kitchen", "name": "Kitchen", "polygon": ROOM}


def _document(*, room: dict | None = None, surfaces: list[dict] | None = None) -> dict:
    document: dict = {"rooms": [dict(KITCHEN if room is None else room)]}
    document["surfaces"] = list(surfaces or [])
    return document


def _measured_room() -> dict:
    return {
        "id": "kitchen",
        "name": "Kitchen",
        "polygon": ROOM,
        "size_cm": {"width_cm": ROOM_CM, "depth_cm": ROOM_CM},
    }


def _distance_to_wall(at: tuple[float, float], dx: float, dy: float) -> float:
    distances = []
    if dx > 0:
        distances.append((ROOM_CM - at[0]) / dx)
    if dx < 0:
        distances.append(at[0] / -dx)
    if dy > 0:
        distances.append((ROOM_CM - at[1]) / dy)
    if dy < 0:
        distances.append(at[1] / -dy)
    return min(distances) if distances else 0.0


class _WalkingDog:
    """A dog that steps `assumed_cm` per command while really walking `true_cm` (H4's fixture)."""

    def __init__(self, *, assumed_cm: float, true_cm: float, at: tuple[float, float]) -> None:
        self.assumed_cm = assumed_cm
        self.true_cm = true_cm
        self.real = (float(at[0]), float(at[1]))
        self.pose = (float(at[0]), float(at[1]))
        self.heading_deg = 0.0

    def face(self, heading_deg: float) -> None:
        self.heading_deg = heading_deg

    def at(self) -> tuple[float, float]:
        """The runtime pose `(forward_cm, left_cm)`; the drawing is `[left, forward]`."""
        return (self.pose[1], self.pose[0])

    def scan(self) -> tuple[float, dict[str, float], dict[str, bool]]:
        radians = math.radians(self.heading_deg)
        dx, dy = math.sin(radians), math.cos(radians)
        distance = _distance_to_wall(self.real, dx, dy)
        return self.heading_deg, {"0": distance}, {"0": True}

    def step(self, count: int) -> None:
        radians = math.radians(self.heading_deg)
        dx, dy = math.sin(radians), math.cos(radians)
        self.real = (self.real[0] + dx * self.true_cm, self.real[1] + dy * self.true_cm)
        self.pose = (
            self.pose[0] + dx * self.assumed_cm,
            self.pose[1] + dy * self.assumed_cm,
        )


def test_a_run_without_a_region_refuses_to_start() -> None:
    """No drawn polygon is not a room a run can patrol: `no_region` names it."""
    document = _document(room={"id": "kitchen", "name": "Kitchen"})
    run = RoomRun(document, "kitchen", step_cm=10.0)

    report = run.report()

    assert report["state"] == "refused"
    assert report["verdict"] == "refused"
    assert report["refusal"] == "no_region"
    assert "no drawn region" in report["reason"]
    assert report["scale_progress"] is None


def test_a_missing_room_is_no_region_too() -> None:
    run = RoomRun(_document(), "garage", step_cm=10.0)
    assert run.report()["refusal"] == "no_region"


def test_find_room_and_surface_resolve_from_the_document() -> None:
    document = _document(surfaces=[SURFACE])
    room = find_room(document, "kitchen")
    assert room is not None and room["id"] == "kitchen"
    assert find_room(document, "Kitchen") is not None
    assert surface_for(document, room) == "hardwood"


def test_a_forward_step_that_leaves_the_room_is_refused() -> None:
    """The H5 gate says no before the intent board ever hears about it."""
    run = RoomRun(_document(), "kitchen", step_cm=10.0)
    near_north_wall = (380.0, 200.0)  # runtime (forward, left): 20 cm from the north edge

    action, refusal = run.gate(near_north_wall, 0.0)

    assert action is None
    assert refusal == "step_leaves_region"
    assert run.step_leaves_region(near_north_wall, 0.0) is True
    assert run.step_leaves_region(near_north_wall, 180.0) is False


def test_the_patrol_turns_until_a_forward_is_legal() -> None:
    """Pinned against the north wall, the next action is a turn, never the refused step."""
    run = RoomRun(_document(), "kitchen", step_cm=10.0)
    near_north_wall = (380.0, 200.0)

    action, refusal = run.next_action(near_north_wall, 0.0)

    assert refusal is None
    assert action in ("turn_left", "turn_right", "forward")
    # The heading a turn produces is legal; a straight forward from the same pose is not.
    assert action == "turn_left" or action == "turn_right"
    new_heading = 90.0 if action == "turn_left" else -90.0
    assert run.gate(near_north_wall, new_heading) == ("forward", None)


def test_a_pose_with_no_legal_heading_refuses_region_edge() -> None:
    """A stride longer than half the room leaves no heading: `region_edge`, named."""
    run = RoomRun(_document(), "kitchen", step_cm=500.0)
    action, refusal = run.next_action((200.0, 200.0), 0.0)
    assert action is None
    assert refusal == "region_edge"


def test_an_outside_sample_is_counted_and_never_fed_to_the_stride() -> None:
    run = RoomRun(_document(room=_measured_room()), "kitchen", step_cm=10.0)
    outside_pose = (500.0, 500.0)  # runtime (forward, left): past the corner, outside the room

    accepted = run.ingest_scan(outside_pose, 0.0, {"0": 40.0}, {"0": True})

    report = run.report()
    assert accepted == 0
    assert report["samples_outside_region"] == 1
    assert report["scale_progress"]["counters"]["samples"] == 0
    assert report["scale_progress"]["counters"]["accepted"] == 0


def test_a_clean_fake_room_run_measures_and_names_its_surface() -> None:
    """Fake room, recorded evidence: 10 cm assumed, 9 cm true, every wall ranged."""
    dog = _WalkingDog(assumed_cm=10.0, true_cm=9.0, at=(200.0, 40.0))
    run = RoomRun(
        _document(room=_measured_room(), surfaces=[SURFACE]),
        "kitchen",
        step_cm=dog.assumed_cm,
    )
    assert run.report()["surface"] == "hardwood"

    for heading in (0.0, 90.0, 180.0, 270.0):
        dog.face(heading)
        for _ in range(5):
            _, angles, valid = dog.scan()
            run.ingest_scan(dog.at(), dog.heading_deg, angles, valid)
            dog.step(1)

    report = run.finish()

    assert report["verdict"] == "measured", report["reason"]
    assert report["state"] == "measured"
    assert report["refusal"] is None
    assert report["step_cm_source"] == "measured:hardwood"
    assert report["scale_cm"] == pytest.approx(9.0, rel=0.05)
    assert report["samples_outside_region"] == 0


def test_an_early_stop_refuses_with_the_missing_criterion_named() -> None:
    dog = _WalkingDog(assumed_cm=10.0, true_cm=9.0, at=(200.0, 40.0))
    run = RoomRun(_document(room=_measured_room()), "kitchen", step_cm=dog.assumed_cm)
    _, angles, valid = dog.scan()
    run.ingest_scan(dog.at(), dog.heading_deg, angles, valid)

    report = run.finish("operator stopped")

    assert report["verdict"] == "refused"
    assert report["state"] == "refused"
    assert report["refusal"] == "scale_refused"
    assert report["stopped_by"] == "operator stopped"
    assert report["scale_cm"] is None
    assert report["step_cm_source"] == "assumed"
    assert "ranges" in report["reason"]


def test_a_hit_beyond_a_drawn_wall_is_an_object_candidate() -> None:
    run = RoomRun(_document(room=_measured_room()), "kitchen", step_cm=10.0)
    inside = (200.0, 200.0)
    run.ingest_scan(inside, 0.0, {"0": 380.0}, {"0": True})

    candidates = run.report()["object_candidates"]

    assert len(candidates) == 1
    assert candidates[0]["range_cm"] == 380.0
    # Same hit twice (next sweep) is one candidate, not two.
    run.ingest_scan(inside, 0.0, {"0": 380.0}, {"0": True})
    assert len(run.report()["object_candidates"]) == 1


def test_the_outer_sample_is_paused_outside_and_resumed() -> None:
    run = RoomRun(_document(room=_measured_room()), "kitchen", step_cm=10.0)
    run.pause_outside()
    assert run.report()["state"] == "paused_outside_region"
    run.resume()
    assert run.report()["state"] == "collecting"
