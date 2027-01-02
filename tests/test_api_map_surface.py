"""The surface picker reaches the runtime: `PUT /map/surface` writes `odometry.surface` (#308).

Why these exist: the Map panel drew a surface, offered a picker next to it, and the pick never left
the browser. The measured stride per surface lives in `odometry.surface_step_cm` and the pick is
`odometry.surface`, so a pick the runtime never received means dead reckoning keeps using the assumed
`step_cm` while the console says otherwise - a false observation, which is the one thing this map
refuses to publish.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from houndmind_ai.kernel.commands import CommandBus
from houndmind_ai.services.api import API_PREFIX, ControlPlane, create_app
from houndmind_ai.services.config_writer import ConfigWriteError
from houndmind_ai.services.settings import ApiSettings


class DummyContext:
    """The smallest context the route reads: settings, plus whatever a test publishes."""

    def __init__(self, settings: dict | None = None) -> None:
        self.data: dict = {
            "settings": settings or {},
            "module_statuses": {},
            "trace_id": "trace-surface",
        }

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value) -> None:
        self.data[key] = value


def make_plane(
    tmp_path: Path, odometry: dict | None = None, *, refuse: bool = False, config: Path | None = None
) -> tuple[ControlPlane, dict[str, str], list[dict[str, object]]]:
    """A plane with the shipped odometry table, the picker's headers, and the writes it made.

    `config` is the settings file the plane says it read. A plane with none is a runtime built by
    hand, and the route then answers `persisted: false` rather than claiming a write it did not do.
    """
    settings = {
        "mapping": {"home_map_path": str(tmp_path / "home_map.json"), "cell_size_cm": 10.0},
        "odometry": {
            "step_cm": 25.0,
            "surface": "",
            "surface_step_cm": {"hardwood": 18.4},
            **(odometry or {}),
        },
    }
    plane = ControlPlane(
        DummyContext(settings),
        ApiSettings(host="127.0.0.1", port=0, token_path=str(tmp_path / "api_token")),
        CommandBus(),
    )
    plane._config_path = config  # type: ignore[attr-defined]
    written: list[dict[str, object]] = []

    def persist(updates: dict[str, object]) -> None:
        if refuse:
            raise ConfigWriteError("settings.jsonc changed since the runtime read it", status=409)
        written.append(dict(updates))

    plane.persist_config = persist  # type: ignore[method-assign]
    return plane, {"Authorization": f"Bearer {plane.tokens.ensure()}"}, written


def test_picking_a_surface_writes_it_and_the_map_reports_it(tmp_path) -> None:
    """The pick lands in the live table, is persisted, and `GET /map` publishes it back."""

    async def scenario() -> tuple[int, dict, dict]:
        plane, headers, written = make_plane(tmp_path, config=tmp_path / "settings.jsonc")
        plane.context.set("mapping_state", {"grid": {"cells": {"1,2": 3}}})
        async with TestClient(TestServer(create_app(plane))) as client:
            response = await client.put(
                f"{API_PREFIX}/map/surface", headers=headers, json={"surface": "hardwood"}
            )
            body = await response.json()
            again = await (await client.get(f"{API_PREFIX}/map", headers=headers)).json()
        assert written == [{"odometry.surface": "hardwood"}]
        return response.status, body, again

    status, body, published = asyncio.run(scenario())

    assert status == 200
    assert body["surface"] == "hardwood"
    # Persisted, so the answer is not "applied in memory only".
    assert body["persisted"] is True
    assert published["surface"] == "hardwood"
    assert published["surface_step_cm"] == {"hardwood": 18.4}


def test_a_surface_outside_the_vocabulary_writes_nothing(tmp_path) -> None:
    """A name the dog cannot act on is a `400`, and the config file is left byte-identical."""

    async def scenario() -> tuple[int, dict, list[dict[str, object]]]:
        plane, headers, written = make_plane(tmp_path)
        async with TestClient(TestServer(create_app(plane))) as client:
            response = await client.put(
                f"{API_PREFIX}/map/surface", headers=headers, json={"surface": "lava"}
            )
            return response.status, await response.json(), written

    status, body, written = asyncio.run(scenario())

    assert status == 400
    assert body["error"] == "bad_request"
    assert "lava" in json.dumps(body)
    assert written == []


def test_an_empty_pick_clears_the_surface_back_to_the_assumed_step(tmp_path) -> None:
    """The empty string is the shipped "no surface chosen", so clearing is a pick, not a refusal."""

    async def scenario() -> tuple[int, dict, list[dict[str, object]]]:
        plane, headers, written = make_plane(
            tmp_path, {"surface": "hardwood"}, config=tmp_path / "settings.jsonc"
        )
        async with TestClient(TestServer(create_app(plane))) as client:
            response = await client.put(
                f"{API_PREFIX}/map/surface", headers=headers, json={"surface": ""}
            )
            return response.status, await response.json(), written

    status, body, written = asyncio.run(scenario())

    assert status == 200
    assert body["surface"] == ""
    assert written == [{"odometry.surface": ""}]


def test_writing_the_surface_needs_the_config_scope(tmp_path) -> None:
    """`move` is not enough: the pick changes what dead reckoning computes with."""

    async def scenario() -> tuple[int, int]:
        plane, _device_headers, written = make_plane(tmp_path)
        token, _principal = plane.authorizer.issue_client_token("Phone", scopes=["move"])
        headers = {"Authorization": f"Bearer {token}"}
        async with TestClient(TestServer(create_app(plane))) as client:
            write = await client.put(
                f"{API_PREFIX}/map/surface", headers=headers, json={"surface": "hardwood"}
            )
            read = await client.get(f"{API_PREFIX}/map", headers=headers)
        assert written == []
        return read.status, write.status

    assert asyncio.run(scenario()) == (403, 403)


def test_a_settings_file_that_moved_is_a_409_not_a_silent_landing(tmp_path) -> None:
    """The writer's own conflict rule, surfaced: the pick is refused rather than overwriting an edit."""

    async def scenario() -> tuple[int, dict]:
        plane, headers, _written = make_plane(
            tmp_path, refuse=True, config=tmp_path / "settings.jsonc"
        )
        async with TestClient(TestServer(create_app(plane))) as client:
            response = await client.put(
                f"{API_PREFIX}/map/surface", headers=headers, json={"surface": "hardwood"}
            )
            return response.status, await response.json()

    status, body = asyncio.run(scenario())

    assert status == 409
    assert body["persisted"] is False
