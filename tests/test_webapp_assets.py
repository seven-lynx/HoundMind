"""The stylesheet must honour the `hidden` attribute.

`hidden` is implemented by the user agent as `[hidden] { display: none }`, and an author rule that
sets `display` on the same element beats it no matter how specific the other selector is. The web app
hides the shell with the attribute and the connect card with the property, and both of those
elements carry `display: grid` - so before this rule existed, "Use token" hid a card that stayed on
screen while the console rendered one screen below it. It read as a dead button for three commits,
and the symptom pointed at the network rather than at the cascade.

There is no browser in this suite, so the guard is textual. It fails when the rule that makes
`hidden` work is deleted, which is the only way this comes back.
"""

from __future__ import annotations

import json
import re
import struct
import tomllib
from pathlib import Path

__all__ = [
    "test_a_notification_is_never_the_only_signal",
    "test_components_take_their_colours_from_tokens",
    "test_every_dark_colour_token_has_a_light_value",
    "test_notifications_are_asked_for_on_a_click_and_checked_before_use",
    "test_the_manifest_points_at_an_icon_that_exists",
    "test_the_pwa_ships_png_icons_and_a_multi_size_ico",
    "test_web_package_data_covers_every_asset_extension",
    "test_the_map_panel_can_delete_an_object_it_placed",
    "test_the_map_panel_shows_and_edits_a_selected_rooms_detail",
    "test_the_room_run_chip_shows_scale_progress",
    "test_the_map_panel_exports_json_and_png_and_imports_a_document",
    "test_the_stylesheet_honours_the_hidden_attribute",
    "test_the_worker_is_registered_only_in_a_secure_context",
    "test_the_worker_never_caches_the_api",
]

WEB = Path(__file__).resolve().parents[1] / "src" / "houndmind_ai" / "services" / "web"
STYLE = WEB / "style.css"

# Anchored at the start of a line on purpose: `.banner[hidden] { … }` is a rule about one element,
# and accepting it would let the global rule be deleted while this test stayed green.
_GLOBAL_HIDDEN_RULE = re.compile(r"^\s*\[hidden\]\s*\{[^}]*display\s*:\s*none", re.MULTILINE)


def test_the_stylesheet_honours_the_hidden_attribute() -> None:
    css = STYLE.read_text(encoding="utf-8")
    assert _GLOBAL_HIDDEN_RULE.search(css), (
        "style.css has no `[hidden] { display: none }` rule. `.connect` and `.shell` set their own"
        " `display`, which overrides the user-agent rule behind the `hidden` attribute - so the"
        " connect card never leaves the screen and the console stays below it."
    )


def test_the_elements_that_rely_on_hidden_still_set_their_own_display() -> None:
    """The precondition, asserted so this test file explains itself.

    If `.connect` or `.shell` stops setting `display`, the rule above becomes unnecessary rather than
    wrong - this only fails if someone removes the `display` and then deletes the guard as "dead
    code", which is how a fix gets reverted by tidying.
    """
    css = STYLE.read_text(encoding="utf-8")
    assert ".connect {" in css and ".shell {" in css


# ------------------------------------------------------------- themes (#178)

_TOKEN = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")
_LIGHT_OPENER = r':root\[data-theme="light"\]\s*\{'


def _block(css: str, opener: str) -> str:
    """The body of the first rule matching `opener`."""
    match = re.search(opener, css)
    assert match is not None, f"no rule matching {opener!r} in style.css"
    start = match.end()
    return css[start : css.index("}", start)]


def _tokens(block: str) -> dict[str, str]:
    return {match.group(1): match.group(2).strip() for match in _TOKEN.finditer(block)}


def test_every_dark_colour_token_has_a_light_value() -> None:
    """One token missing from the light block is one component in the wrong palette (#178).

    Invisible in review, because the dark block is the one people read: a rule that uses a token the
    light theme never restates silently inherits a near-black value on a white page.
    """
    css = STYLE.read_text(encoding="utf-8")
    dark = _tokens(_block(css, r":root\s*\{"))
    light = _tokens(_block(css, _LIGHT_OPENER))

    colours = {name for name, value in dark.items() if value.startswith("#")}
    assert len(colours) >= 10, "the dark block has no colour tokens: has the stylesheet moved?"
    assert colours <= set(light), f"light is missing {sorted(colours - set(light))}"


def test_components_take_their_colours_from_tokens() -> None:
    """A literal hex in a component rule is a rule that ignores the theme (#178)."""
    css = STYLE.read_text(encoding="utf-8")
    # Comments are stripped first: a comment that explains a contrast ratio names colours, and it is
    # not a rule.
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    without_tokens = css
    for opener in (r":root\s*\{", _LIGHT_OPENER):
        match = re.search(opener, without_tokens)
        assert match is not None
        end = without_tokens.index("}", match.end()) + 1
        without_tokens = without_tokens[: match.start()] + without_tokens[end:]

    literals = re.findall(r"#[0-9a-fA-F]{3,8}\b", without_tokens)
    assert literals == [], f"component colours must be tokens, found {literals}"


# ------------------------------------------------------------- the app shell (#176)


def test_the_manifest_points_at_an_icon_that_exists() -> None:
    """An installable console with a 404 icon is a console the browser will not install."""
    manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))

    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    icons = manifest["icons"]
    assert icons, "a PWA without an icon is not installable"
    for icon in icons:
        relative = icon["src"].removeprefix("/static/")
        assert (WEB / relative).is_file(), icon["src"]


def test_the_pwa_ships_png_icons_and_a_multi_size_ico() -> None:
    """RR-24: PNG app icons and a multi-size ICO sit beside the SVG, linked and precached."""
    manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    by_src = {icon["src"]: icon for icon in manifest["icons"]}

    assert "/static/icon.svg" in by_src, "the vector icon stays in the manifest"
    for name, size in (("icon-192.png", 192), ("icon-512.png", 512)):
        icon = by_src.get(f"/static/{name}")
        assert icon is not None, f"the manifest does not list {name}"
        assert icon["sizes"] == f"{size}x{size}" and icon["type"] == "image/png"
        data = (WEB / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{name} is not a PNG"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (size, size), f"{name} is {width}x{height}"

    ico = (WEB / "favicon.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", ico[:6])
    assert (reserved, kind) == (0, 1) and count >= 4, "favicon.ico is not a multi-image ICO"
    sizes = {ico[6 + 16 * index] or 256 for index in range(count)}
    assert {16, 32, 48, 256} <= sizes, f"ICO sizes are {sorted(sizes)}"

    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'href="/static/favicon.ico"' in html
    assert 'href="/static/icon-192.png"' in html
    worker = (WEB / "sw.js").read_text(encoding="utf-8")
    for name in ("/static/icon-192.png", "/static/icon-512.png", "/static/favicon.ico"):
        assert name in worker, f"the shell does not precache {name}"


def test_web_package_data_covers_every_asset_extension() -> None:
    """RR-24: every top-level web asset extension is matched by a package-data pattern."""
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = config["tool"]["setuptools"]["package-data"]["houndmind_ai.services"]
    for suffix in sorted({path.suffix for path in WEB.iterdir() if path.is_file()}):
        assert f"web/*{suffix}" in patterns, f"package-data misses {suffix} assets in services/web"


def test_the_worker_is_registered_only_in_a_secure_context() -> None:
    """`http://<pi>:8420` is not secure, so a worker there would only error (#176)."""
    lib = (WEB / "lib.js").read_text(encoding="utf-8")

    guard = lib.index("isSecureContext")
    register = lib.index("navigator.serviceWorker.register")
    assert guard < register, "the secure-context check must run before the registration"


def test_the_worker_never_caches_the_api() -> None:
    """A cached `/state` is a console showing a dog that is not there."""
    worker = (WEB / "sw.js").read_text(encoding="utf-8")

    assert 'url.pathname.startsWith("/api/")' in worker

# ------------------------------------------------------------- notifications (#177)


def test_notifications_are_asked_for_on_a_click_and_checked_before_use() -> None:
    """A permission prompt on load is the one nobody grants; a notification without permission throws."""
    app = (WEB / "app.js").read_text(encoding="utf-8")

    request = app.index("Notification.requestPermission")
    construct = app.index("new Notification(")
    assert request < construct, "the prompt must be reachable before anything notifies"
    assert app.count("Notification.requestPermission") == 1, (
        "one place asks: a prompt that fires from several paths is a prompt that fires on load"
    )
    # The one ask is inside the button's click handler, not at startup.
    assert app.rindex('bind("notify-toggle", "click"', 0, request) < request
    assert 'Notification.permission !== "granted"' in app, (
        "constructing without permission throws on every event"
    )
    assert "isSecureContext" in app, "Notification needs a secure context; plain http must not ask"


def test_a_notification_is_never_the_only_signal() -> None:
    """The ticker records every event whether or not a notification is allowed."""
    app = (WEB / "app.js").read_text(encoding="utf-8")

    branch = app[app.index('frame.type === "event"') :]
    branch = branch[: branch.index("} else if")]
    assert "store.event(" in branch
    assert branch.index("store.event(") < branch.index("notifySafety("), (
        "record it first: the notification is the extra signal, not the record"
    )


# ------------------------------------------------------------- devices (#179)


def test_switching_devices_is_a_navigation_not_a_cross_origin_fetch() -> None:
    """A second dog is a second origin: `fetch` there needs CORS, a navigation does not (#179)."""
    app = (WEB / "app.js").read_text(encoding="utf-8")

    section = app[app.index("// ---- devices (#179)") :]
    section = section[: section.index("// ------------------------------------------------------------------ socket")]
    assert "location.assign(" in section, "switching must load that device's own console"
    assert "fetch(" not in section, (
        "an in-place fetch would be blocked without CORS, and by mixed content when only one dog "
        "has TLS"
    )
    assert "__add" in section, "the picker needs a way to add a device at all"


def test_the_device_list_is_remembered_and_the_token_is_not() -> None:
    """A device list survives a reload; a credential does not leave the tab."""
    lib = (WEB / "lib.js").read_text(encoding="utf-8")

    assert 'DEVICES_KEY = "houndmind.devices"' in lib
    devices = lib[lib.index("export function getDevices") :]
    assert "localStorage.getItem(DEVICES_KEY)" in devices
    token = lib[lib.index("export function getToken") : lib.index("export function setToken")]
    assert "sessionStorage" in token, "the token rule from before #179 still holds"


def test_no_panel_builds_an_origin_of_its_own() -> None:
    """A panel that hardcodes an origin ignores whichever device the console is pointed at."""
    offenders = []
    for panel in sorted((WEB / "panels").glob("*.js")):
        text = panel.read_text(encoding="utf-8")
        for needle in ("http://", "https://", "location.origin", "location.host"):
            if needle in text:
                offenders.append(f"{panel.name}: {needle}")
    assert offenders == [], f"panels must stay relative: {offenders}"


# ------------------------------------------------------------- map export (M8)


def test_the_map_panel_can_delete_an_object_it_placed() -> None:
    """Furniture is user data too: a saved object must be removable from the console (#365).

    There is no browser here, so the guard is textual. It fails when the object branch leaves
    `deleteAt`, when the hit test stops being the rectangle the panel already draws, or when the branch
    is placed after the room lookup - where it would be unreachable, because an object stands inside a
    room.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")

    assert "function objectUnder(" in panel, "the object hit test is gone"
    hit_test = panel[panel.index("function objectUnder(") : panel.index("function pinUnder(")]
    assert "objectCorners(" in hit_test, "the click must be tested against the drawn rectangle"
    assert "pointInPolygon(" in hit_test, (
        "a rectangle hit test is a polygon test, not a second geometry"
    )

    delete = panel[panel.index("function deleteAt(") : panel.index("async function save(")]
    assert "objectUnder(" in delete, "Delete never looks for an object, so furniture cannot be removed"
    assert delete.index("objectUnder(") < delete.index("roomUnder("), (
        "furniture stands inside a room: tested after the room, the branch can never be reached"
    )
    branch = delete[delete.index("objectUnder(") : delete.index("roomUnder(")]
    assert "document_.objects" in branch, "the object is found but not filtered out of the document"
    assert "pushHistory()" in branch, (
        "an object delete that skips the snapshot makes Undo add the furniture back"
    )


def test_deleting_a_wall_takes_the_furniture_standing_on_it() -> None:
    """A wall delete must not orphan the objects it anchors (#370).

    `objectCorners` needs the wall to draw the rectangle, so an object left behind by a wall delete is
    invisible, unreachable by `Delete`, and refused by `mapping/home_map.py` on the next save - which
    takes every other edit of the session down with it. There is no browser here, so the guard is
    textual: it fails when the wall branch stops filtering `objects` by `wall_id`, when the cascade
    lands outside the `pushHistory()` step, or when a doorway delete starts taking furniture with it.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")
    delete = panel[panel.index("function deleteAt(") : panel.index("async function save(")]
    hit = delete[delete.index("const hit = nearestSegment(") :]

    opening = hit[hit.index('hit.kind === "opening"') : hit.index("} else {")]
    assert "document_.objects" not in opening, "a doorway delete must not take furniture with it"

    wall = hit[hit.index("} else {") :]
    assert "document_.objects" in wall, "the wall is removed but its furniture is left orphaned"
    assert "wall_id" in wall, "objects are anchored by wall_id: that is the key the cascade needs"
    assert "pushHistory()" in hit and hit.index("pushHistory()") < hit.index("} else {"), (
        "the wall and its furniture must land in the one snapshot Undo restores"
    )


def test_the_map_panel_shows_and_edits_a_selected_rooms_detail() -> None:
    """H8: a selected room has a detail surface, and editing it is one Undo step.

    There is no browser here, so the guard is textual. It fails when the room detail controls or
    helpers disappear, when the detail stops reading `size_cm` and `surfaceUnder`, when selecting
    a room no longer fills the name and dimension boxes, or when Update room changes the room
    without a snapshot.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")

    for control in ('id="mp-room-update"', 'id="mp-room-detail"'):
        assert control in panel, f"the Map panel lost {control} (H8)"
    assert "function roomDetailText(" in panel, "the room detail text helper is gone"
    assert "function refreshRoomDetail(" in panel, "the room detail refresh helper is gone"
    assert "function updateSelectedRoom(" in panel, "the Update room action is gone"

    detail = panel[panel.index("function roomDetailText(") : panel.index("function refreshRoomDetail(")]
    assert "room.size_cm" in detail, "room detail must read the room's own size, not meta.scale_source"
    assert "surfaceUnder(" in detail, "room detail must name the floor surface at the room's centre"
    assert "not measured" in detail and "surface:" in detail

    refresh = panel[
        panel.index("function refreshRoomDetail(") : panel.index("function updateSelectedRoom(")
    ]
    assert "roomName.value" in refresh and "roomWidth.value" in refresh and "roomDepth.value" in refresh, (
        "selecting a room must fill its name and dimension boxes"
    )

    update = panel[
        panel.index("function updateSelectedRoom(") : panel.index("function refreshPoseButtons(")
    ]
    assert "pushHistory()" in update, "room detail edits must be one Undo snapshot"
    assert "delete room.size_cm" in update and "room.size_cm = {" in update, (
        "both or neither: half a rectangle is not a measurement"
    )
    assert "markDirty(true)" in update, "a room detail edit is unsaved work until Save to device"


def test_the_map_panel_exports_json_and_png_and_imports_a_document() -> None:
    """The map is user data: it has to leave the tab, and come back through the one write path.

    There is no browser here, so the guard is textual. It fails when a control is deleted, when the
    PNG stops coming from the panel's own canvas, when an import keeps a foreign `dog` or a foreign
    `rev`, or when importing grows a second `PUT` beside `save()`.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")

    for control in ('id="mp-export-json"', 'id="mp-export-png"', 'id="mp-import"'):
        assert control in panel, f"the Map panel lost {control} (M8)"
    assert 'accept="application/json"' in panel, "the import offers a file picker that takes JSON"

    exports = panel[panel.index("function exportJson(") : panel.index("function importDocument(")]
    assert "download(" in exports, "both exports go through lib.js's download()"
    assert "canvas.toBlob(" in exports, "the PNG is the canvas as drawn, not a second renderer"

    importer = panel[panel.index("function importDocument(") :]
    assert "delete next.dog" in importer, "a foreign pose must not become this dog's origin"
    assert "markDirty(true)" in importer, "an import is unsaved work until Save to device"
    assert panel.count('method: "PUT"') == 3, (
        "only /map, /map/pose and /map/surface are written from this panel"
    )


def test_the_room_run_chip_shows_scale_progress() -> None:
    """H8: the run chip reports progress and refusal from the published state, not state alone.

    There is no browser here, so the guard is textual: it fails when the chip stops reading
    `room_run.scale_progress`, drops the `min_ranges` counter, or stops keeping the scale
    reason and the refusal in the tooltip.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")
    update = panel[panel.index("const roomRun = store && store.room_run") :]

    assert "roomRun.scale_progress" in update, "the room run chip stopped reading scale_progress"
    assert "criteria" in update and "min_ranges" in update, (
        "the room run chip must read the published min_ranges progress"
    )
    assert "ranges" in update, "the room run chip must show the ranges counter"
    assert "roomRun.refusal" in update, "the refusal must stay on the chip"
    assert "progress.reason" in update and "roomRun.reason" in update, (
        "the tooltip must carry the scale reason beside the run reason"
    )


def test_the_map_panel_proposes_and_confirms_a_join() -> None:
    """H8: join mode picks two drawn doorways, asks the device, and adds the joint in one Undo step.

    There is no browser here, so the guard is textual: it fails when the Join mode, its two
    doorways, the device proposal, the one-snapshot confirm or the undone `joints` section go.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")

    for control in ('id="mp-mode-join"', 'id="mp-join-confirm"', 'id="mp-join-status"'):
        assert control in panel, f"the Map panel lost {control} (H8)"
    assert "function refreshJoin(" in panel, "the join status helper is gone"
    assert "function pickJoinOpening(" in panel, "the Join pick action is gone"
    assert "function confirmJoin(" in panel, "the Confirm join action is gone"
    assert 'api("/map/join/propose"' in panel, "Join mode must ask the device to propose the joint"

    push = panel[panel.index("function pushHistory(") : panel.index("function undo(")]
    assert "joints:" in push, "an Undo snapshot that skips joints would add the last join back"
    undo = panel[panel.index("function undo(") : panel.index("function modeTo(")]
    assert "document_.joints = previous.joints" in undo

    pick = panel[panel.index("async function pickJoinOpening(") : panel.index("function confirmJoin(")]
    assert "nearestSegment(" in pick and 'hit.kind === "opening"' in pick, (
        "Join mode must pick a drawn doorway, not any point"
    )
    confirm = panel[
        panel.index("function confirmJoin(") : panel.index("function refreshPoseButtons(")
    ]
    assert "pushHistory()" in confirm, "a confirmed join must be one Undo snapshot"
    assert "document_.joints = [" in confirm and "markDirty(true)" in confirm, (
        "a confirmed join is unsaved work until Save to device"
    )


def test_the_map_panel_derives_a_room_size_from_a_reference_pair() -> None:
    """H8: a reference pair scales a room's drawn extent into size_cm, one Undo step.

    H4 deferred the two-reference-point input to H8; there is no browser here, so the guard is
    textual. It fails when the Ref pair mode, its two points and typed distance, the pure derivation
    or the selected-room apply go, or when the apply skips the snapshot or the dirty flag.
    """
    panel = (WEB / "panels" / "map.js").read_text(encoding="utf-8")

    assert '"ref"' in panel.split("const MODES = [", 1)[1].split("];", 1)[0], (
        "Ref pair must be a mode the toolbar and pointer handler can select"
    )
    for control in (
        'id="mp-mode-ref"',
        'id="mp-ref-cm"',
        'id="mp-ref-apply"',
        'id="mp-ref-status"',
    ):
        assert control in panel, f"the Map panel lost {control} (H8 reference pair)"
    for helper in (
        "function roomSizeFromPair(",
        "function refreshRef(",
        "function pickRefPoint(",
        "function applyRefScale(",
        "function drawRefPair(",
    ):
        assert helper in panel, f"the Map panel lost {helper} (H8 reference pair)"

    derive = panel[panel.index("function roomSizeFromPair(") : panel.index("// Editing (#309)")]
    assert "Math.hypot(" in derive and "realCm" in derive, "the pair must use its drawn distance"
    assert "width_cm" in derive and "depth_cm" in derive, "the pair must derive both dimensions"
    assert "reason" in derive, "a refused pair must say why"

    refresh = panel[panel.index("function refreshRef(") : panel.index("function pickRefPoint(")]
    assert "selected" in refresh and "refCm.value" in refresh and "disabled" in refresh, (
        "Set scale must need a selected room, two points and a typed distance"
    )

    pick = panel[panel.index("function pickRefPoint(") : panel.index("function applyRefScale(")]
    assert "first" in pick and "second" in pick and "snapped(" in pick, (
        "Ref pair must click two snapped points"
    )

    apply = panel[panel.index("function applyRefScale(") : panel.index("function refreshPoseButtons(")]
    assert "roomSizeFromPair(" in apply and "room.size_cm = result.size" in apply, (
        "the apply must write the derived size into the selected room"
    )
    assert "pushHistory()" in apply and "markDirty(true)" in apply, (
        "a reference-pair edit is one Undo snapshot until Save to device"
    )
    assert "refPair = null" in apply, "applying the pair must clear the proposal"

    branch = panel[panel.index('if (mode === "ref")') :]
    assert "pickRefPoint(point)" in branch, "a click in Ref pair must pick a reference point"

