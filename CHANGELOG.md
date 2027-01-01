# Changelog

All notable changes to this project will be documented in this file.

The format is inspired by Keep a Changelog and adheres to semantic-ish sections.

Current Release: v2026.11.16

## [Unreleased]

### Added

- **The Map console's surface picker reaches the dog (#308)** - picking a floor surface now sends
  `PUT /api/v1/map/surface` (`config`) instead of painting a chip and nothing else:
  `services/api_map.py::_map_surface` writes `odometry.surface` through the live config writer, so
  dead reckoning uses that surface's measured `surface_step_cm` stride rather than the assumed
  `step_cm`. `GET /map` publishes the picked name beside the measured table, so a reload opens the
  picker on the surface the runtime is using; a name outside the vocabulary (`hardwood`, `carpet`,
  `tile`, `rug`, `unknown`, plus every surface in `surface_step_cm`) is a `400` and writes nothing,
  and a settings file that moved under the runtime is a `409` the panel springs back from.
- **The Map console's Ref pair mode derives a room's `size_cm` from two reference points (H8)** -
  select a room, click two points whose real distance is known and type it in `reference cm`:
  `roomSizeFromPair` scales the drawn width x depth by the typed/drawn ratio and **Set scale**
  writes `room.size_cm` in one Undo step, unsaved until **Save to device**. An equal pair, an
  unreadable polygon or a non-positive distance is refused by name in the error line. Nothing on
  the device consumes a size yet.
- **The Map console's Join mode proposes and saves a joint between two drawn doorways (H8)** -
  `POST /map/join/propose` (`state:read`) returns a `joints` entry from two drawn openings:
  `mapping/home_map.py::propose_joint` finds the room each doorway belongs to and seats `b_room`
  across the shared doorway from `a_room`, refusing an unknown doorway, two doorways in one room,
  the same doorway twice or a pair already joined by name. The Map panel's `Join` mode picks two
  doorways, shows the proposal, and **Confirm join** adds it to `document.joints` in one Undo step
  (`Save to device` still writes it); a saved joint draws as a dashed link between its doorways.
  Nothing on the device consumes a join yet.
- **The suite scans for leaked credentials, in the tree and across history (RR-15)** -
`tests/test_secrets_guard.py` scans every file `git ls-files` returns for provider token shapes
(AWS, GitHub, Slack, OpenAI, Google and a private-key header) and for quoted credential assignments
whose value carries a digit, and it walks every reachable commit and commit message with
`git log -G` for the token shapes. Placeholders, code expressions, paths and letters-only values
are skipped by the ship guard's rules; a finding names the file, line and rule and never the
matched value. It runs in CI through `pytest`.
- **The SE5 device soak report has a reader** - `python -m tools.soak_report <summary.md>` reads
the report the supervised 30-minute soak writes and requires the four safety-stack phases in order
(`sensor_health`, `safety`, `balance`, `health`), each with a non-zero sample count, tick Hz, tick
ms, CPU max, temperature max, the veto count/reasons and no findings. It prints the numbers the
session log records, or one JSON object with `--json`; a missing, repeated or out-of-order phase,
an empty phase, a finding, a missing number or an unnamed commit exits 1 with the problem named,
and an unreadable or non-report file exits 2. It reads only the report file and never runs the
soak or touches the dog.
- **The Map console shows a selected room's detail and the room run's scale progress (H8 slice)** -
  selecting a room in `View` fills the name and width/depth boxes and shows a `room:` chip with its
  scale (`<w> x <d> cm`, or `not measured`) and the floor surface at its centre; **Update room**
  writes the name and both dimensions in one Undo snapshot, and clearing both returns the room to
  unmeasured. The room-run header chip now adds `<have>/<needed> ranges` from
  `scale_progress.criteria.min_ranges` and keeps the refusal and scale reason in its tooltip; join
  mode remains on H8.
- **The room run, offline half (H6)** - `mapping/room_run.py` adds the pure `RoomRun` controller and
  `RoomRunModule`: `POST /map/room/run` (`move`) starts a patrol inside a drawn room with a confirmed
  pose, gates every forward through `step_inside_region` (`step_leaves_region`/`region_edge`), counts
  `samples_outside_region` without feeding them to `RoomScale`, holds an outside pose with `stop` at
  `Source.SYSTEM` (`paused_outside_region`), and reports `step_cm_source: measured:<surface>` only from
  a measured verdict. The run publishes `room_run` on `/state`, leaves one `room_run` record in the
  event log, has its button in the map panel, and never writes `config/settings.jsonc`. The owner's
  run on the dog is still H6's remaining half.
- **The console's panels, release goals and announcement plan are documented** - the console had no
  committed screenshots, no page stating what a release must prove, and no announcement or support
  owner for release day (RR-26, RR-01, RR-33). `docs/screenshots/` now carries a 1280x800 capture of
  all fourteen console panel screenshots plus `desktop.png` and `mobile.png` at the
  desktop/mobile baseline sizes, linked from `docs/WEBAPP_GUIDE.md`; `docs/RELEASE_GOALS.md` lists
  the ten proofs a tag must carry, and `docs/ANNOUNCEMENT_PLAN.md` names the announcement sequence and
  the first-14-day support owner, both indexed in `docs/README.md`.
- **The console ships raster PWA icons beside the SVG** - the manifest named only `/static/icon.svg`,
  which iOS and several install prompts ignore, so an installed console fell back to a letter tile
  (RR-24). `services/web/` now ships `icon-192.png`, `icon-512.png` and a multi-size `favicon.ico`,
  `index.html` links the favicon and apple-touch-icon, the manifest lists both PNG sizes, and the
  service worker precaches them. `pyproject.toml` includes `web/*.png` and `web/*.ico` in package
  data so an installed wheel carries the icons, and `tests/test_webapp_assets.py` pins the set.
- **The brand baseline ships the mark, logo, favicon and social card** - `docs/branding/` holds the
  brand baseline source the fleet art check asks for (RR-25, RR-27): `README.md` names the palette
  and wordmark stack, with `mark.svg`, `mark-mono.svg`, `logo.svg`, `favicon.svg`, `icon-512.png`
  and `social-card.png` beside it, and `docs/README.md` links the set.
- **Inference tiers documented, and a host-tier model configured on the Pi refused** - a Pi 4 has
  no NPU, runs a 7B Llama-class model at ~1 token/s on 8 GB (~10 s/token on 4 GB), and whisper.cpp
  tiny/base takes 7.9/16.3 s to encode a 30 s chunk (slower than real time), while Vosk small
  (40 MB / ~300 MB RAM), openWakeWord and Piper fit on the Pi and YOLOv8n NCNN is 414.73 ms/image
  at 640 (~2.4 fps). New `docs/INFERENCE.md` names the three tiers (Pi, LAN/cloud host, USB/PCIe
  accelerator) with those measurements, the machine-memory budget and the config rules.
  `inference_tier_problems` in `kernel/config_schema.py` refuses a loopback/own-hostname
  `assistant.base_url` and a Whisper-class `stt.backend` or `vosk_model_path` at load and on a
  live settings write; `tests/test_config.py` pins the refusals and the LAN/cloud/Vosk passes.
- **Cue timing, reward contingency, marker pairing and per-cue habituation** - the animal-learning
  evidence puts short bounds on cue -> outcome and response -> reward gaps and treats cues as
  competing rather than pooled. `behavior/training.py` adds `TrainingProtocol` and
  `CueHabituation`; `behavior/fsm.py` records each entry cue with its same-tick outcome in
  `training_state` and counts habituation per cue name
  (`habituation:cue:<name>:habituated`). `behavior.training` carries
  `cue_outcome_max_gap_s` / `reward_max_latency_s` (both `0.5`), `teaching_mode` (refuses a cue
  whose state has no outcome action), `marker_requires_pairing` and `paired_markers`. A reward
  without a response, an outcome past the bound, or an unpaired marker is refused; tests are in
  `tests/test_cue_timing.py` and `tests/test_behavior_lifelike.py`.
- **Thermal and power soak logging** - a Pi 4 throttles Arm cores from 80 C to 85 C and hard-limits
  at 85 C, while the 5 V rail needs a real 3 A supply (idle ~0.6 A, stress 1.2-1.25 A, camera
  ~250 mA, fan ~60 mA; undervoltage below 4.63 V) shared with twelve servos (stall up to 1.2 A
  each). `python -m tools.soak_thermal` samples `vcgencmd measure_temp` at 1 Hz and
  `vcgencmd get_throttled` into a CSV, failing at 80 C, any undervoltage flag, throttling on five
  consecutive samples, or a missing reading. `docs/HARDWARE_TEST.md` gains the supply/fan
  requirements and section 12's soak procedure; `docs/INSTALL.md` carries the same limits.
- **Return home when the pose degrades** - after an absolute localization fix (`slam`/`place`/`user`) the
  dog can fall back to `dead_reckoning`; `navigation/home_return.py` watches that tier and, after
  `settings.home_return.demotion_ticks` (ships `10`) consecutive demoted ticks, publishes one
  `route_request` to home (`settings.home_return.home_x_cm`/`home_y_cm`, default the map origin,
  `(0, 0)`). `route_follower` plans it over the stored map and walks it at `Source.ROUTE` (19) -
  above autonomy's exploration and below a client command, under the navigator - and a client command
  still pre-empts it. A recovery re-arms the watch; `reactive` publishes nothing; an in-flight route
  is not replaced. `modules.home_return` ships `enabled: false` like the follower (#270).
- **Autonomy's explore mode stops at a distance or time bound** - an install with
  `behavior.autonomy_enabled: true` could have the dog walk off exploring forever: `explore` drew
  `explore_action` (`forward`) with no limit, though `odometry.travelled_cm` and the loop clock
  both existed (#270). `behavior.explore.max_distance_cm` and `behavior.explore.max_time_s` bound
  the mode, both shipping `0` so an existing config explores as before. Distance is the delta in
  `odometry.travelled_cm` between explore ticks - an absent reading is never zero - and elapsed
  time counts walking ticks only. Reaching a bound flips the mode to `rest`, latches the envelope
  with `explore_envelope.bound` naming `distance` or `time`, logs why, and `/state` carries the
  counters as `explore` so a client can read how far it got. The latch survives a mode change; an
  explicit `stop` clears it.
- **Forget the whole face roster in one admin call** — `DELETE /api/v1/people` clears every enrolled
  person in one locked pass through the identity store rather than a loop of single deletes that could
  fail halfway, answers `{removed: [...], path}` with the people it cleared, and is `404` when the
  roster is already empty (#431). A `move` token is refused; the route is `admin` like the read.
- **A battery veto that reads the rail under load, not the idle voltage at rest** — a pack can hold
  7.70 V standing still and fall to 7.58 V the moment the servos draw, which is above the 6.4 V floor
  and above the shipped 7.6 V, so a reading-in-hand veto never fires and the dog walks on a rail that
  is already collapsing (#389). `movement.sag_margin_v` ships at `0.0`, which leaves the veto exactly
  as it was; raise it and `act/interlock.py` also keeps the last two seconds of readings — the gateway
  asks the interlock once per tick while a gait runs, so that window is the loaded rail rather than the
  idle value — and refuses motion when the lowest of them would cross `min_battery_v` plus the margin,
  as `veto: "sag"` with both numbers in the detail. Two seconds, not more: a dip that is over stops
  vetoing, and an idle dog starts from nothing. Like the floor it can only tighten the envelope, and
  the loader caps it at `1.0` V.
- **A settings file can be checked against the runtime's schema without the dog** — a config the loader
  refuses is a runtime that does not start, and the two ways to find out were to boot the dog or to
  PATCH a live one, with `python -m houndmind_ai --dry-run` answering it only by importing the whole
  runtime. `python -m tools.validate_config` runs `kernel/config_schema.py::validate_config_tree`, the
  first step `load_config` takes, over a file and prints every refused key with its `config.…` path and
  suggestion — a retired module, a typo one letter from a real name, a value out of range — then the
  cross-field warnings `validate_config` adds. Exit `0` the file would load (warnings are printed and
  still exit `0`), `1` it was refused, `2` it is missing, unreadable or will not parse, because a stray
  brace names no key. `--json` emits one object on every path, exit `2` included, and the profile
  applied is the host's own, so the answer is the one that host's runtime would give.
- **The saved servo trim can be checked without booting the dog** — `calibration/workflow.py` writes
  `data/calibration.json` and `hal/motors.py` applies it at boot inside an `except Exception` that logs at
  debug, so a payload of the wrong shape and an uncalibrated dog looked exactly alike: the dog stood
  crooked and nothing said why. `python -m tools.validate_calibration` reads the key that
  reader reads, `last_result.servo_zero_offsets`, and compares it with the twelve channels in
  `hal/iface.py` — an offset beyond the vendor's ±20° (the clamp the HAL applies itself), a channel name
  the HAL does not know and a value that is not a number are errors, while a missing file, a short map
  and a file holding another calibration request are notes that leave the exit code alone, because an
  uncalibrated dog is legal and an unreadable joint is *absent* rather than `0.0`. `--file`, `--config`
  and `--json`; the file is read and never written.
- **The safety stack can be soaked without the dog** — `tests/` proves units in isolation and
  `tools.bench_tick` ranks cost, but neither answers "tick this thing two thousand times with nothing
  wrong and tell me whether anything restarted, overran, or issued motion it should not have", which
  is the question #26's Phase-3 gate asks before `sensor_health`, `safety`, `balance` and `health`
  can be switched on. `python -m tools.soak_run` builds the runtime's own registry
  (`main.build_registry`, 37 modules on the shipped config) on a `FakeDogHAL` — so nothing can move,
  and `api` is switched off first so nothing binds a port either — ticks it, and prints one report:
  tick p50/p95/max against the loop budget, per-module cost ranked by p95 with its overrun count, the
  roster, and the restarts. `--ticks`, `--warmup`, `--config`, `--json`; exit `0` a report, `1`
  nothing was started, `2` a refused flag or script (#434).
- **The soak can be scripted, and four safety invariants are counted while it runs** — one fixed
  timeline is one kind of dog, and the stack has to survive a wall, a pat, a noise, a sagging pack and
  a mode change. `--script` takes a JSON timeline (`{"events": [{"tick": 30, "sound": 90}]}`), applied
  through `FakeDogHAL`'s own setters plus `mode` for `runtime_mode`, each field checked so a typo is a
  refused script rather than a quiet dog. After every measured tick four counters are read: a motion
  command with no verdict past its deadman, an accepted motion verdict while the tilt latch was
  already set, an intent still on the board past its hold window, and a restart the timeline never
  asked for. All four read zero on a clean run, and a nonzero reading is the finding (#435).
- **Three pages that were missing: calibration, testing, and the module map** — calibration lived in
  a section of `docs/TOOLS.md` and a step of `docs/HARDWARE_TEST.md` and had no page of its own;
  nothing stated what CI cannot prove; and the context-key contract was discoverable only by
  grepping (#409, #410, #411). `docs/CALIBRATION.md` now holds the four measurements (servo trim, a
  joint nudge, IMU offsets, stride), what each writes, and the rule that none of them is ever
  automated — the two originals point at it. `docs/TESTING.md` is how to run the suite, what a test
  may touch, and a table of the four claims CI cannot make (hardware, motionlessness, wall-clock,
  device services) with where each is proved instead. `docs/MODULES.md` maps all 37 registered
  modules to their stream, shipped state, file, and the context keys they read and write;
  `tests/test_module_map.py` fails if a registered module has no row, so the page cannot drift.
- **A routines directory can be validated without the dog** — a broken routine was found by watching
  the dog do the wrong thing: the loader quarantines the file and the runtime boots anyway, which is
  right at boot and a poor way to find a typo (#408). `python -m tools.validate_routines` runs
  `kernel/routine_store.py::RoutineStore` — the loader itself, with the repertoire the config implies
  — over a directory and prints one line per file. Exit `0` every file loaded, `1` at least one
  refused (file, problem path and reason on the line), `2` a missing directory or an unloadable
  config. `tests/test_validate_routines.py` pins all four, and the programming guide's tools list
  names it.
- **The voice phrase map can be checked without saying anything** — a phrase whose target nothing can
  execute was silent by construction: `optional/voice.py` sets `behavior_override`, the interlock
  refuses the name as unclassified, and the only way to find it was to say the word and watch the dog
  not move (#321). `python -m tools.validate_phrases` reads the config the runtime reads, builds
  the same repertoire, and judges each value by the runtime's own rule — one alias hop, raw
  pass-through, `turn left` canonicalised to `turn_left` — reporting a dead target, a dead alias and an
  alias cycle as errors and a shadowed key as a warning that leaves the exit code alone. `--json` lists
  them; the shipped config exits `0`.
- **A config change can be checked before it is applied, and the previous file is kept** — `PATCH
  /api/v1/config` validated correctly and then wrote, so "would this value be accepted?" could only
  be answered by trying it, and the rewrite left no copy of what was there (#406). `POST
  /api/v1/config/validate` takes the same body, runs the same loop and stops before
  `persist_config`, answering `{ok, would_apply, invalid, rejected, persisted: false}` — one helper
  now feeds both routes, so the two answers cannot drift. A successful write keeps the file it
  replaced as `settings.jsonc.bak` beside it (same mode, atomic rename, one generation), written
  only after the new file lands.
- **Who is connected is a route, not a support bundle** — `GET /api/v1/sessions` answers the
  registry that was already in memory: one entry per token fingerprint with name, scopes, seconds
  connected and command count, plus `limit`; `DELETE /api/v1/sessions/{key}` detaches a client by
  closing its socket, which the hub does for real so the registry follows through its own cleanup
  rather than a second write path (#404). `docs/CONTROL_API.md` §2 carries all four rows.
- **`--dry-run`, so a start can be proved motionless** — there was no way to show that a start
  touches nothing: the only two states were "the dog runs" and "the process fails", and the
  programming guide said so in as many words (#405). `python -m houndmind_ai --dry-run` loads and
  validates the config, builds the module registry, logs each module's verdict (`enabled`, or
  `disabled by config`) and exits 0 without starting a module, running a tick or opening a bus. On
  the shipped config it reports 37 modules built and then nothing at all; `tests/test_dry_run.py`
  drives the same path against `FakeDogHAL` and asserts the fake recorded no call, and a config the
  validator refuses still exits 2 with the key named.
- **A walk is held inside its room, and a gate that lets it back in (H5)** — the planner only knew what
  was blocked, so a route could leave the room it was drawn for and a doorway the user had not finished
  with was as walkable as any other. `mapping/planner.py::plan_route` now takes an optional `region` (a
  room polygon in its own `(forward_cm, left_cm)`) and `sealed_openings` (`(a, b)` pairs in the same
  frame): **the door stays open, the plan simply does not use it**. Two refusals name themselves,
  `goal_outside_region` and `route_leaves_region`, and they ask the same predicate keep-out does
  (`mapping/rooms.py::point_in_polygon`) — keep-out and keep-in are one question asked twice. Neither
  is an interlock: `act/gateway.py`, the interlock and the tilt latch never learn that geometry exists,
  because a region is user data and a drawing that is wrong must not become a safety device. The hold is
  directional — a walk that *starts* outside the region is planned unconstrained, so a dog outside can
  always plan its way back in. What holds an autonomous run is
  `mapping/rooms.py::step_inside_region(pose, heading_deg, step_cm, region, margin_cm)`: the pose after
  one stride, `REGION_MARGIN_CM` (15 cm) clear of the drawn wall, in the document frame, and a step toward
  the region is never refused. Both are library functions — no route, config key, module or panel changed,
  and the run itself is H6.
- **The stride is measured inside a room the dog was shown (H4)** — `step_cm` shipped as 25 cm for a
  body about 25 cm long (#285), and every place anchor and every centimetre of the map inherits it.
  `mapping/room_scale.py` measures the real number inside a drawn room, where the walls are already
  the reference: the dog ranges a wall, walks, ranges it again, and the distance the echo lost is the
  distance it gained — `tools/step_calibrate.py`'s method minus the walk-into-a-wall. Two modes, and
  the room decides which: **confirm**, when `size_cm` makes the drawing real centimetres, fits range
  against the *drawn* distance; **discover**, when no dimension exists, differences the dog's own
  ranges along a wall, because a drawing without a dimension is not centimetres and nothing may read
  it as one. Seven constants are the contract (`SCALE_MIN_RANGES` 12, `SCALE_MIN_SPREAD_CM` 150,
  `SCALE_MIN_EDGES_RANGED` 2, `SCALE_MIN_PERIMETER_COVERAGE` 0.8, `SCALE_AGREEMENT_PCT` 5,
  `SCALE_RUN_CAP_S` 600, `SCALE_RUN_CAP_CM` 2000), each published in `scale_progress` with how far
  the run has got, and a run that falls short **refuses by naming the criterion it missed** —
  `north edge never ranged; 7/12 ranges` — with no value to apply. It is a library, not a module:
  nothing ticks it, nothing is registered, and no runtime key is published yet (the run is H6, the
  console H8). `step_cm_source` stays `assumed` until a person runs `--apply`. The clamp that
  `--apply` enforces moved out of `tools/step_calibrate.py` into
  `navigation/odometry.py::apply_step_value`, so the gait tool and a room run share one policy
  instead of two copies of it; the tool's output and messages are unchanged.
- **Furniture against a wall, and a map version that says so (H3)** — a home modelled room by room had
  walls, openings, rooms and surfaces but nowhere to put the kitchen counter, so the map could not say
  what stood where. `objects` is a new user section: `{id, wall_id, start_cm, width_cm, depth_cm, kind,
  source}`, a rectangle anchored to a drawn wall rather than a freehand polygon — drawable with a thumb,
  and the shape a planner needs. `start_cm` is measured from the wall's `a` end, `width_cm` runs along the
  wall and `depth_cm` out from it; `kind` is a closed vocabulary (`cabinet`, `counter`, `sofa`, `table`,
  `shelf`, `other`) because nothing downstream may parse prose. `mapping/home_map.py::validate_document`
  refuses a rectangle that starts before its wall or runs past the wall's length, and one whose `wall_id`
  no drawn wall answers, as a `problems[]` entry naming the number that did not fit — never a silent
  clamp. `USER_SECTIONS` gains `objects` and `joints`, so a scan save cannot erase either, and
  `CURRENT_VERSION` moves to 3: a document written before them has no such key and reads both as an empty
  list, while `PUT /map` stamps the version it writes rather than the one it read, because an older
  reader refuses a newer file by name instead of dropping a section it does not know. `tools.map_inspect`
  prints the count and the walls they sit on, and the Map panel gains an `Object` mode with a kind picker
  and two sizes, drawing the rectangle on the side a room is drawn on and snapshotting it in `Undo`.
  Nothing on the device consumes an object yet, deliberately.
- **A room remembers its real size, and a room without one still saves (H2)** — the Map panel asked
  for a name and a polygon, so a drawn room had no dimension and nothing could say how big the kitchen
  was. A room now carries `size_cm: {width_cm, depth_cm}` when the person drawing it typed the two
  numbers, and the key is **absent** rather than zeroed when they did not: an unmeasured room saves
  normally, and the drawing labels it `scale: not measured - run the room to measure it` under its
  name instead of the console refusing the edit. `PUT /map` derives `meta.scale_source` — `"user"`
  when at least one accepted room carries a positive width and depth, `"unmeasured"` otherwise — in
  the same block that stamps `meta.source`, and `build_document` carries that claim forward so a
  30-second scan snapshot cannot rebuild it away with the rest of `meta`.
  `mapping/home_map.py::scale_source_for` is the one place the shape is read, and `validate_document`
  keeps room entries verbatim as it already did, so a file written before this change loads with both
  fields absent. Nothing on the device consumes a size yet, deliberately: a dimension the dog has not
  confirmed is a note on the drawing, not a scale the planner or an odometry step may use.

- **The dog can name the room it is in (H1)** — `rooms` were drawn in the console and read only by the
  keep-out refusal, so nothing could answer "which room am I in" even with a good pose. `mapping/rooms.py`
  gains `room_at` (any room, not only keep-out; first match wins, document frame, the same ray cast) and
  `edge_distances` (nearest and farthest wall in cm, for the scale work), with one segment-distance
  helper behind both the boundary test and the measurement rather than a second geometry path.
  `navigation/room_context.py` publishes `current_room` — `{id, name, valid, source, reason}` — from the
  pose `localization` published that tick, swapped into the document frame once (#347), and `/state`
  carries it as `room`. `source` says how the claim was earned: `user_pose` (a human confirmed the
  position), `place` (a camera matched a taught view) or `odometry` (heading × counted steps, with a
  SLAM pose folded in — it is a measurement too, and its frame makes it unusable against a drawing in
  centimetres). The four refusals are distinct and named: `no_pose`, `pose_frame:slam`, `no_rooms` and
  `outside_every_room`, so an empty map never answers confidently. `CONTROL_API.md` [§4](docs/CONTROL_API.md#4-state-snapshot)
  documents the block and `modules.room_context` ships enabled: it moves nothing.

- **A clip replayed inside the real loop, with the numbers a SLAM verdict needs (SLAM ladder S2)** —
  `tools.slam_replay --host pi|pi5|pc` publishes a recorded clip into the runtime with `slam_pi4`
  switched on and every motion-capable module off, so the measurement includes the loop instead of a
  bare benchmark. A frame goes on the context when its own recorded timestamp comes round and the
  loop keeps ticking in between; `--speed` compresses a 60 s clip without speeding the loop, at most
  one frame is published per tick (a frame replaced inside its own tick was never visible to the
  consumer), and `hal_sensors` stays off because the IMU has to come from the clip rather than from
  the dog it was recorded on. OpenCV is used when it is present to hand the backend an array; a host
  without it delivers the JPEG bytes and the report says so, because a backend that cannot read them
  processes nothing. Each run writes one JSON report beside the clip — sustained fps, CPU per core,
  temperature before and after, the loop and `slam_pi4` tick percentiles, the ticks that overran the
  budget, the frames buffered/processed/dropped/failed, the platform that actually ran under the
  host label, and a verdict sentence — and `slam_pi4` now publishes `slam_stats` (new context key)
  so processed-versus-lost is a counter rather than a guess. The Pi 4 number itself is still owed:
  this lands the instrument, not the measurement.

- **A camera clip every host can replay, and a check that says whether it is one (SLAM ladder S1)** —
  the SLAM verdict this repo owes (#304) has to compare a Pi 4 with a PC on the *same* footage, and
  nothing could record footage. `tools/camera_record.py` starts the runtime with every motion-capable
  module switched off, **borrows** the frame `services/camera.py` already holds (the camera routes now
  demand a ticket, so a client would need the device token and a ticket to read bytes the process
  already has in memory) and writes `clip.jsonl` + `manifest.json` through
  `optional/slam_clip.py`: one line per new frame — timestamp, wall clock, the JPEG exactly as
  published, the IMU with its own validity flag, and pitch/roll when something published them — plus
  the resolution, cadence, `|acc|`, gyro bias, host and commit under test, so a number cannot be
  quoted against the wrong tree. `tools/slam_replay.py --verify` reads that clip with no camera, no
  SLAM library and no OpenCV — the dimensions come from each frame's own JPEG header — and names
  what is wrong: a count the manifest does not agree with, a line that is not JPEG, frames that
  disagree on resolution, timestamps that go backwards or repeat, jitter past `--tolerance-pct`
  (25% by default), or a cadence that does not match the manifest. Nothing moves, nothing listens,
  and publishing a clip into the real runtime is a later segment.

- **The decision record says which autonomy input shaped the tick (#270)** — `intent`/`source` name
  the intent that won, so when a hand overrode the navigator the record kept the winner and lost what
  it beat. `DecisionRecord` now carries `driver`: the winning source when autonomy won, otherwise the
  highest-ranked autonomy source the tick refused, displaced or withdrew, and `null` when no autonomy
  source was on the board at all — which is the difference between "autonomy was silent" and "autonomy
  was overruled". That moves the record's `SCHEMA_VERSION` to `2`; `from_dict` still reads `1` so a
  replay of an older log works, `to_dict` writes `2`, `CONTROL_API.md` §4 documents the field and §11
  says the shipped streams are v2, and the three corpus fixtures carry `schema_version: 2`.

- **The map leaves the console and comes back — export JSON, export PNG, import (M8)** — the home map
  is user data (rooms drawn by hand, walls traced, surfaces painted, places taught with a picture) and
  it lived in exactly one file on one device, so a reflash, a corrupt file or a replacement unit lost
  all of it. The Map panel now has **Export JSON**, which downloads the document `GET /map` publishes —
  the same shape `PUT /map` accepts, so the file is both a backup and a floor plan to hand to another
  console — **Export PNG**, which saves the canvas as drawn, and **Import…**, which reads a JSON
  document back through the existing `PUT /map`: the file's sections are copied in, `meta.rev` is
  rebased onto this device's generation, `dog` is left alone (a foreign pose would become the origin a
  taught place is measured from), and the result is unsaved work until **Save to device**. No new route
  and no second validator, and the device's sample log survives the save because the wire carries a
  count. The `ARCHITECTURE` web listing now names `lib.js`, `sw.js`, the manifest, the icon and
  `panels/` (#359).

- **Photo pins and teach-a-place (M7), and a place at zero distance (#313)** — a place could not carry a
  picture and could not be taught from the map. `POST /places/teach` is one act: it creates the place
  through the same store (so a duplicate name is the same `problems[]` a `POST /places` body gets) and
  saves the camera's view of the spot — the 32x24 thumbnail, ORB keypoints and descriptors that
  `place_recognition` matches later. `save_views` had no caller in `src/` until now. The body's
  `x_cm`/`y_cm` are the pin's point in the document frame; leaving them out means *here*, so "the dog is
  here, call it the kitchen" stores `distance_cm: 0` — which `kernel/place.py` refused until this
  release, even though `place_navigator` already decided arrival before it considered a heading. Every
  place now carries `has_view`, written **after** the picture lands, and `GET /places` publishes each
  place's `thumb` (raw 768-byte greyscale, base64) from the views file — additively, so no second route
  needs a UI caller. The Map panel grows a `places` layer, a `Pin` mode and a **Here** button: click a
  point, type a name, and the pin is drawn with its picture, unsaved until **Save to device** carries it
  in the document's `places[]` section. Failures name their half: `503` for no camera frame or no
  OpenCV, `400` for a blank wall, `409 no_pose` with nothing to measure from. Forgetting a place does not
  yet drop its view (#356).

- **The map earns its keep — route preview, breadcrumb, health badge (M6), and keep-out becomes a rule
  (#353)** — a room drawn `keep_out` refused nothing: the planner never read `rooms`, so the dog would walk
  through a red-dashed room the user had marked off-limits. `mapping/rooms.py` now answers that question at
  the runtime — a point in a room, and a *walk* through one, sampled every 5 cm because a route is corners
  and a corner-only check calls a walk through a room clear. `POST /map/preview` plans the walk without
  taking it (`state:read`, the same `plan_route` the follower walks) and answers the route with its
  `distance_cm`, or `goal_in_keep_out` / `route_in_keep_out` naming the room. The Map panel's `Go` mode is
  now two steps: click to preview, **Send route** to walk — the refusal draws a cross, not a line. A dog
  already standing inside a keep-out room is not refused: the room keeps it out, it does not trap it. `GET
  /map` also carries `trail` (the recent walk, one point per 5 cm, emptied by a position correction) and
  `health` (loaded + how long ago, the stride's source, and the loader's own conflicts and notes), both
  drawn in the panel as a breadcrumb and a header badge.
- **The dog can be put where it is, and sent where you clicked — position and go (M5)** — the console
  could edit the house and could not say where the dog was in it. `Pose` drags the dog to its real place
  and **Confirm position** sends it with `PUT /map/pose`: odometry re-anchors at that point, the
  position is written into the map file so a restart still knows it, and `localization` reports a new
  `user` tier with a `reason` while the correction is fresh. `Go` clicks a point and hands it to
  `route_follower` as a route request; a dog that cannot place itself on the map is refused with
  `no_pose` **and the reason**, instead of accepting a goal that would be silently refused later.
  `GET /map` now publishes the live pose already converted into the document's frame, which is the one
  place the frame swap lives (#347) — the panel still draws nose-up and cannot mirror the dog. Both
  routes need `move`, not `config`: the token that may re-anchor the pose is the token that may drive.
- **The home map is editable: walls and doorways, drawn in the console** — `PUT /map` shipped in M1
  with no editor, and the panel could only look (#309). The Map panel now has four modes: `View` pans,
  `Wall` drags a wall between two points, `Doorway` cuts an opening through a wall you click, and
  `Delete` removes either. A drawn wall snaps to 5 cm and magnets to an existing endpoint within 15 cm,
  because two walls meant to meet that miss by 2 cm leave a gap the planner will route through; `Shift`
  constrains to the axis the drag is longer on, and a wall under 20 cm is refused rather than stored as
  a dot. A doorway is centred on the click and refused with the wall's length when it would not fit
  inside its own wall. `Undo` restores a snapshot (50 deep), the chip reads `unsaved` until **Save to
  device** writes the document, and saving is optimistic: a `409` means somebody else moved the map and
  the panel says to `Reload` rather than overwrite it. The four-second poll is suppressed while an edit
  is unsaved — a poll that replaced the working copy would delete the wall being drawn.
- **Rooms, surfaces and keep-out are editable, and a paint carries the length it was measured at** —
  the document has carried `rooms` and `surfaces` since M1 and **nothing wrote either** (#308). `Room`
  and `Surface` are lasso modes: click the corners, click back on the first one to close, and the room
  takes the name in the box (or `Room N`) plus the next colour of a five-colour cycle. `keep-out` acts
  on the room selected by a non-panning click in `View`, which now outlines it in amber; a keep-out room
  draws with a dashed red edge. `Delete` removes a room or a surface before it looks for a wall, and
  `Undo` snapshots all four user sections, not just the one being edited.
- **`GET /map` publishes `surface_step_cm`** — the measured step length per named surface, copied from
  `odometry.surface_step_cm` with zeroes, negatives and strings dropped. The panel that names a surface
  cannot read the config, so without this the picker offered `hardwood` with no number behind it; now it
  reads `18.4 cm measured` or `not measured`, and never an assumed value dressed as an observation.
  Additive: `map`, `grid_enabled` and `document` are unchanged, and a `{}` table ships before anyone
  calibrates.

- **The map panel draws the home map, not just cells** — it drew the occupancy grid nose-up with the
  dog pinned at the canvas centre, a body-frame view rather than a home map, and it fetched the
  `document` M1 published and threw it away (#307). It now renders rooms as labelled polygons,
  surfaces as hatched fills with a legend, walls as lines, openings as breaks in them, and the cells as
  a toggleable evidence layer in which solid is floor and an outline is a cell seen once — a maybe, not
  a floor. Nose up in the document's own frame, a metre scale bar, zoom and drag-to-pan with the view
  remembered in `localStorage` under `houndmind.map.view`, and the dog as a heading triangle from
  `document.dog`. It deliberately does **not** plot the live `localization.pose`: the runtime's pose is
  `(forward, left)` while the document's is `(left, forward)`, so that would be a mirrored dog — the
  convention clash is filed as #347 and the panel says where its dog comes from.

- **A planned route can be walked, and it is a producer like any other** — the planner answered "which
  way" and nothing consumed it (#306). `navigation/route_follower.py` (ships **off**) takes one
  `route_request` (`{goal_cm: {x_cm, y_cm}}`), plans it with `plan_route`, publishes `route` — waypoints,
  `index`, `total`, `state` — and walks it a waypoint at a time by publishing ordinary intents at the
  new `Source.ROUTE` (19: above a place goal, below the navigator, because a plan must never outvote
  an obstacle). The gateway, the interlock and the live sonar judge every step as they judge a hand.
  Three rules are load-bearing: planning from the `reactive` tier is refused as `no_pose`, because a
  route is drawn in map coordinates; arrival is the *pose* inside `tolerance_cm`, not a step count,
  and the waypoint the dog already stands on is dropped so `index` means "the next thing to walk to";
  and each arrival takes exactly one look at `place_match`, recording the place id without ever
  re-planning or moving on the strength of a view. `/state` gains `route`, `CONTROL_API.md` §3 and §4
  follow, and `tests/test_contract_coverage.py` holds them together. Nothing in the API writes
  `route_request` yet: the route that makes a map point a goal is #310.

- **A map can be turned into a route** — the dog could build a grid and, since M1, a client could edit
  it, and nothing turned that into a walk (#305). `mapping/planner.py::plan_route` is an A* over the
  free cells with a clearance penalty, returning `{x_cm, y_cm, clearance_cm}` waypoints or a refusal
  that names itself (`start_unknown`, `goal_blocked`, `no_path`). It is a pure function over
  `(cells, start, goal, settings)` — no context, no HAL, no mapper — so a synthetic grid is the whole
  test. Three facts are load-bearing and documented: a cell below `occupied_hits` is *not known to be
  blocked* rather than clear, because the grid records hits and never free space; the cell keys are
  `"ix,iy"` with `ix` counting left and `iy` forward, so a transposed read produces a valid-looking
  route into the wrong room; and the clearance penalty is a preference, never a ban, because a doorway
  is narrow by definition. Not wired to motion yet: the consumer and hand-off are #306 and the walk on
  the dog is #304.

- **The stride audits itself, and `--apply` is the clamped way to accept the evidence** — `step_cm`
  is one number behind every place anchor and every map dot, and nothing compared it with what the
  sonar saw (#300). `navigation/odometry.py` now watches each forward step: when the reading is valid
  and within 250 cm, the distance the wall loses is the distance the dog gained, and the comparison is
  published as `odometry.audit` (`predicted_cm`, `actual_cm`, `ratio`, `surface`) and logged as
  `odometry_audit` in the event log. A step whose reading never moved, never arrived, or arrived more
  than 3 s later is dropped rather than recorded as zero travel. **Nothing is applied automatically.**
  `tools.step_calibrate --apply` is the separate step: it needs at least five cycles, refuses cycles
  more than 10 % apart, and never moves the constant by more than 20 % in one go, so one bad run
  cannot rescale every anchor in the file. It prints the `surface_step_cm` line instead of editing the
  commented config, which stays the tool's standing rule.

- **A place can be recognised from the camera, and that is now a localization tier** — the dog knew
  where it had been told to go and had no way to notice it had arrived (#296-#301). A *view* is a
  32x24 thumbnail plus ORB keypoints and descriptors (`perception/place_views.py`), stored one
  `views.json` per directory so a place taught on the dog can be scored off it. The matcher ranks
  every view and refuses to guess: below `min_score` the answer is `place_id: null` **with** the score
  that lost, and a frame with too little texture is `featureless` rather than 0.00 against every
  place. `navigation/place_recognition.py` (ships **off**) scores at most one frame per second,
  publishes `place_match` for every processed frame, and only when two consecutive frames name the
  same place does it set `odometry_reset` and publish `place_fix`. `LocalizationTier.PLACE` sits
  between `slam` and `dead_reckoning` and reports the place id as its `reason`, because a confirmed
  view match is an absolute fix and restarts the drift clock. `tools.place_match <views-dir>
  <frames-dir>` runs the whole question off the dog with `match` / `no-match` / `featureless` and an
  exit code. `cv2` is imported inside `extract`, so `lite` still imports.

- **The map can be read off the wire and written back** — `GET /map` served a picture a console
  could not correct: the versioned document existed on disk (`mapping/home_map.py`) and reached no
  client, and nothing could save one (M1). `GET /map` now carries `document` beside the capped
  `cells` list it always served, and `PUT /map` (`config`) replaces it under `meta.rev` — a stale
  generation is a `409` carrying the current one, a refused body a `400` with `problems[]`, and the
  write is atomic. One validator, `validate_document`, judges a file and a body, and it reads both
  spellings of the grid (`cells` flat on the wire, `grid.cells` in the file) — a save that wrote the
  wire shape would otherwise load back as an empty map. The user's sections (`walls`, `openings`,
  `rooms`, `surfaces`, `places`, `dog`) and the sample log survive a scan snapshot, so a map that
  saves itself every 30 s never erases an edit or invalidates the `rev` behind it. `PUT` also joined
  the CORS allow-list, which listed every method the route table used except this one.

- **`step_calibrate` refuses to walk a dying pack** — the interlock's 6.4 V veto protects the servos,
  not the board: two walking attempts on the bench dog at 7.78 V and 7.85 V idle **rebooted the Pi
  mid-gait** (`vcgencmd get_throttled` = `0x50000`, boots 20 s apart), while a head-only run on the
  same pack completed twice (#292). The tool now takes a `--min-volts` walk floor (default 7.9 V),
  refuses before the first step when the pack is under it, and ends a run whose pack sags below it
  mid-walk (`veto: "pack_sag"`) instead of finishing a measurement the pack cannot carry. The report
  header prints the floor it used, so the refusal is never a mystery. Three tests, including the
  on-purpose override and a sagging pack.

- **`step_cm` can now be measured instead of assumed** — it shipped as 25 cm per gait cycle for a dog
  about 25 cm long, and `hal/vendor.py:573` shows one `forward` *is* one cycle, so the constant drives
  every place anchor and map dot (#285). `tools.step_calibrate` walks the dog toward a wall, samples
  the ultrasonic each cycle, and fits distance against cycles: `cm/cycle`, the RMS residual, the
  echoes it dropped and the drift it saw. Every step is evaluated by the runtime's own `Interlock` —
  battery floor, tilt latch, obstacle rule, speed clamp — and a veto **ends the run and reports the
  veto** instead of retrying it. `--confirm-clearance` is mandatory, `--stop-at` defaults to 45 cm,
  the caller-level gate is enforced in `run_calibration` too, and `--fake` runs the whole path against
  a simulated wall with no hardware. A run needs at least three cycles, no veto and under 5° of
  gyro-integrated drift to count; it prints a `surface_step_cm` block for `config/settings.jsonc` and
  never rewrites that comment-rich file itself.
- **Odometry says which stride it used** — `odometry.surface` names the floor, `odometry.surface_step_cm`
  holds the measured values per surface, and `resolve_step_cm` prefers the measured entry over the
  assumed `step_cm`, falling back loudly (`step_cm_source: "assumed"`) for an unlisted, zero or junk
  entry. The published `odometry` payload now carries `step_cm`, `step_cm_source` and `surface`, so a
  client can tell a measured constant from a guess.

- **The dog can read back the map it writes** — `save_home_map` persisted a sample log every 30 s and
  nothing ever loaded it, and the file held no map at all: `mapping_state["grid"]` was never written,
  so the occupancy cells and the sweep behind them died with the process (#286). `mapping/home_map.py`
  now owns the format in both directions — `build_document` writes `version: 2` with `grid.cells`, the
  last sweep and the sample window; `load_home_map` validates a file and reports problems by name
  instead of raising. Writes are atomic (temp file, then `Path.replace`), a pre-v2 file still loads as
  samples-only with a note, and a file from a newer version is refused rather than guessed at.
  `mapping.start` publishes `home_map` and `home_map_status` and the first tick seeds
  `mapping_state["grid"]`, so `nearest_wall` answers from a map recorded in the previous session — a
  live grid still wins, because merging would double every hit the two share. Two config keys
  (`home_map_load_path`, empty by default so nothing loads in somebody else's room;
  `home_map_max_cells`, 20000, keeping the strongest hits) and `tools.map_inspect`, which prints the
  cells, the nearest wall and a coarse nose-up picture without a runtime. 12 tests in
  `tests/test_home_map.py` and 4 in `tests/test_map_inspect.py`.

- **A client conformance corpus, and the harness that runs it** — three clients read the same contract
  and nothing tested that they parse the same decisions, so `docs/fixtures/clients/` now holds three
  recorded streams (`obstacle-veto`, `command-accepted`, `stale-reading`) plus the outcome each one
  must produce, and `python -m tools.replay_decisions --corpus docs/fixtures/clients` runs every case
  through the same `ReplaySession` the control plane serves from. The format is contract, so it lives
  in `docs/CONTROL_API.md` §11 with its six assertion keys, and the corpus refuses anything that would
  make a case pass without checking: an unknown expectation key, a manifest version this build cannot
  read, a stream path that leaves the corpus directory, and a log file passed alongside `--corpus`.
  No dog, no socket, no playback timing — and `stale-reading` exists precisely so a fixture cannot
  turn an invalid distance into a plausible one. Eight tests, including a round-trip of every fixture
  line through `DecisionRecord` so a schema change breaks the corpus instead of quietly invalidating
  it.

- **`tools.bench_tick` measures where the tick goes** — the runtime already stamped
  `module_tick_durations` and warned on overruns, but nothing ran a hot path for N ticks and compared
  it with a written number, so a stutter had no attribution and a regression had no baseline. The
  tool drives the real registry (`main.build_registry`) on a `FakeDogHAL` and reports p50/p95/max per
  module plus overruns against `1 / loop.tick_hz`, with `--disable` to isolate one path and `--json`
  for two runs to diff. `api` is switched off so a bench run can never bind port 8420, and there is
  no way to hand it a real HAL: these are module code costs, which the tool's docstring and
  `ARCHITECTURE.md` section 3.2 both say out loud, with the Pi row left empty rather than guessed.
  Five tests hold the report to the modules that really started, with no wall-clock assertion.

- **A `pet` profile for the dog that is left running** — `profiles` gains `pet`: `loop.tick_hz: 10`
  and the read-only `health` sampler on, everything else inherited. It is a name the guides can
  point at instead of "edit the shipped file and hope", and it deliberately leaves `safety`,
  `sensor_health` and `balance` off — those stay off until the 30-minute soak (#26) is recorded,
  because a profile must never flip a safety module on its own. Three tests load the shipped file
  through `HOUNDMIND_PROFILE=pet` and hold that line, and the shipped-profile test now names `pet`
  as the one profile that is not a board edition.

- **The map answers distance questions** — `mapping/mapper.py` gains `nearest_wall`,
  `landmark_distance` and `wall_distance` over the robot-centric grid it already builds, so a
  sonar reading can be compared with a stored wall instead of only with the current sweep. Points
  are `(forward_cm, left_cm)` and every helper is pure, which is what lets a test hand it a grid
  with no runtime attached. `nearest_wall` returns `None` when the map holds no hit inside the cap:
  an empty or stale grid is "not known", not "clear", and a caller cannot turn it into a corridor.
  Six of the thirteen tests are the shapes that would otherwise lie: an empty map, a zero hit, an
  unreadable key, a wall past the cap, a degenerate segment and a point beyond an endpoint.
  Nothing consumes them yet; they are the measurement API the localization ladder needs before a
  range fix can be wired into it.

- **`tools.schema_export` writes the settings schema as JSON Schema** — the config tree was described
  only by the code that rejects it, so an editor could not check `config/settings.jsonc` and a typo
  waited for start-up on the dog. `kernel/config_schema.py` gains `json_schema()`, generated from the
  same `Spec` tree `validate_config_tree` enforces, so an unknown key, a wrong type and an
  out-of-range number are declared once and reported by both. The tool prints the document or writes
  it with `--out`, and reads no hardware.

- **A language model behind the voice** (`modules.assistant` + `settings.assistant`, off by default).
  An utterance the phrase map does not own is handed to a model and the reply is spoken by the TTS
  engine; the module writes text only - no `behavior_override`, no `motion_command`, no intent - so a
  model can never move the dog. `backend: "openai_compatible"` covers a cloud provider and a box on the
  LAN (Ollama, `llama-server`, LM Studio) on the same code, which is what makes the local case a config
  change rather than a second implementation. The key comes from `api_key_env` or a 0600
  `api_key_path`, never from the tracked config; requests run on a worker thread with a timeout, a rate
  limit and a failure budget that disables the module rather than the loop. `docs/SECURITY.md` §8
  records that prompts leave the device when a cloud `base_url` is configured.

- **`tools.audio_check` measures whether the speaker made a sound** instead of trusting `aplay`'s exit
  code, which is 0 for a muted amplifier, a dead speaker coil and a stuck I2S clock alike. It plays a
  tone, records it with the microphone and reports the level difference between the room and the
  playback, with `--analyse` naming the loudest frequencies in any recording. The measurement records
  its own trap: the USB microphone ships at 0 of 16 capture gain, which reads as silence on a speaker
  that works.

- **`tools.imu_calibrate` measures and saves the IMU calibration** — `DogHAL` gains
  `read_imu_calibration`, `set_imu_calibration` and `reset_imu_calibration`, with the `FakeDogHAL`
  twins in the same change. The bench dog had no calibration at all (`|acc|` read 1.50 g at rest
  where gravity is 1.00 g) and the vendor's own calibration example is not installed (#259). Six
  orientations by hand, `bias = (max+min)/2` and `scale = (max-min)/2` per axis, refused unless every
  axis saw 0.8 g of gravity, and saved through the vendor's setters so `pidog.conf` is written by the
  library that reads it. The gyro gets a **bias only**: a rate scale needs a known rotation, and
  inventing one would repeat exactly the mistake #258 fixed.

- **`tools.servo_level` finds the leg trim that makes the dog sit level** — for each of the eight leg
  joints it nudges 2 degrees, reads how far the body tipped on the IMU, nudges back, and solves the
  resulting 2x8 system by minimum norm, so the correction is spread across the four shoulders and four
  knees instead of dumped on one servo. `--apply` gates every move, and there is deliberately no
  measure-only mode: the measurement *is* a small sequence of moves. A solve that wants more than 20
  degrees at a joint is refused as mechanical, and it will not run against an uncalibrated IMU or a
  joint with no baseline. `DogHAL` gains `nudge_joint` for it - one joint, relative, capped at 3
  degrees and speed 30.

- **A localization ladder that degrades instead of pretending** (`navigation/odometry.py`,
  `navigation/localization.py`). One key, `localization`, carries the best pose the dog can honestly
  offer: `slam` when a real backend is alive and fresh, `dead_reckoning` from heading × counted
  steps, and `reactive` with **no pose at all** when neither is trustworthy. Each rung expires on
  numbers — `slam_max_age_s`, `slam_min_confidence`, and a drift confidence that decays with metres
  walked and seconds since the last absolute fix — `reason` names why the tier is not higher, and
  every change publishes `localization_event` once. `backend: "stub"` is deliberately *not* the
  `slam` tier, because its pose never leaves the origin. The gateway now stamps each command it
  really issues with `seq`, so a step is one issued move rather than one tick, and
  `GET /api/v1/state` carries `localization` for clients.

### Changed

- **Dependabot stops proposing the numpy and opencv majors the Pi camera stack forbids (#501)** -
  the weekly `pip` group raised `numpy<2` -> `numpy<3` and `opencv-contrib-python<4.12` ->
  `opencv-contrib-python<5.2` on 2026-12-25 (PR #500), and neither can merge: Bookworm's
  `python3-picamera2` is built against system numpy 1.24 and opencv 4.12+ declares `numpy>=2`
  (#242). `.github/dependabot.yml` now ignores `version-update:semver-major` for those two names
  and nothing else, so patch and minor bumps still arrive unblocked, and
  `tests/test_dependency_mirrors.py` pins the rules to that update type. `docs/TESTING.md` records
  the reason beside the watch.
- **The dev extra pins ruff at 0.17.8, and the mirror moves with it** - `pyproject.toml` and
  `requirements-dev.txt` carried `ruff==0.17.4`, the patch line Dependabot proposed on 2026-12-25.
  Both now pin `ruff==0.17.8` together with the literal at `tests/test_dependency_mirrors.py:56`,
  so the guard still proves the two files agree; `ruff check src` is clean on the new version. No
  other dependency or constraint changes.
- **Dependabot watches the Python manifests beside the GitHub Actions pins** - `.github/dependabot.yml`
  watched only `github-actions`, leaving `pyproject.toml` and the requirements mirrors without an
  update or advisory watch. It now adds a weekly `pip` update at `/`, grouped as one reviewable pull
  request, and `tests/test_dependency_mirrors.py` pins both watch blocks. `docs/TESTING.md` records
  the watch and that a proposed update passes CI before merge; no dependency pin or constraint
  changes.
- **The docs index states its count from the tree, and a contract test pins it** - the intro said
  `Twenty-four documents` while the tables linked twenty-seven. It now states the docs index count
  (`Twenty-seven documents`) and `tests/test_docs_contract.py` compares the number with the linked
  pages, failing when a page or the intro drifts.
- **Release metadata declares the GPL-3.0 license, and security reports have a private route** -
  `pyproject.toml` carried no license field or classifier, so metadata tools read the project as
  unlicensed (RR-12); it now carries a `GNU General Public License v3 (GPLv3)` license classifier
  matching `LICENSE`. The root `SECURITY.md` asked for a direct report to the maintainer instead of naming a
  channel (RR-14); it now points at the repository's private GitHub security advisory
  (`https://github.com/seven-lynx/HoundMind/security/advisories/new`).
- **A decision record now says what autonomy was doing and whether the tick decided at all** — the
  record named the winning intent and, since #270, the autonomy source that shaped the tick, but not
  the mode autonomy was in, the weight it drew with, or whether a run of ticks where nobody won was a
  decision or a hang (#270). `DecisionRecord` gains `status` (`accepted`, `refused`, `undecided` —
  intents were on the board and none won — or `silent`), `autonomy_mode` and `autonomy_weight`;
  `behavior` publishes `autonomy_choice` and the gateway attaches it only when `driver` says autonomy
  shaped the tick, so a hand-driven tick inherits no mode. `SCHEMA_VERSION` is `3` and the reader still
  reads `1` and `2` lines, where the new fields are `null` rather than guessed. A run of `undecided`
  ticks past 50 in a row logs one warning, so a place goal waiting on an answer no longer looks like a
  parked dog. `tests/test_autonomy_record.py` pins all of it.
- **CI prints its own summary, and coverage is measured without gating the build** — every run was
  doubly quiet: `pyproject.toml` set `addopts = "-q"` and the documented command was `pytest -q`, so
  the pass/fail line a CI log exists to show never appeared (#399). The `addopts` default is gone, so
  `pytest -q` is one quiet run with its summary. `pytest-cov` was declared in the `dev` extra and
  never invoked, so the suite's coverage was unknown: the test step now runs
  `--cov=houndmind_ai --cov-report=term` and reports **82 %** (13,885 statements, 2,516 missed,
  Python 3.14.5 on the workstation; CI runs 3.11). There is deliberately **no** `--cov-fail-under`: a
  gate waits for a threshold somebody chose (#397), and pinning one here would tighten a required
  check on a number measured on the wrong interpreter.
- **Two rooms join into one home frame, and a disagreement between them is a report (H7)** — `joints`
  had a place in the document since H3 and nothing read it. `mapping/home_map.py::resolve_room_frames`
  walks the chain: a joint's `transform` places `b_room` in `a_room`'s frame, the room no join places is
  the root, and every room the joins reach resolves to one home frame — `RoomFrames.to_runtime` is the
  single place an axis is swapped (#347), because the transform itself is document arithmetic. Two
  drawings that disagree about the wall their doorway is cut into by more than
  `JOINT_DISAGREEMENT_TOLERANCE` (5 %) are a `notes` entry carrying both lengths, and neither drawing is
  rewritten; a join naming a doorway or a room no drawing answers is a `problems[]` entry that names it,
  and two joins placing the same room keep the first and say so. `tools/map_inspect.py` prints the join
  count and the chain room by room, and `docs/FEATURES_GUIDE.md` §6 gives the entry shape. No module,
  route, config key or motion path changed, and nothing on the device consumes a join yet.
- **The shipped battery floor is now 7.6 V, because a gait took the bench dog's rail down at 7.85 V** —
  the interlock's compiled floor is 6.4 V, and `config/settings.jsonc` shipped exactly that, so the
  veto sat more than a volt below a pack that could not carry eight servos: two walking attempts at
  7.78 V and 7.85 V idle both ended in a reboot (`uptime` back to 0 min, `get_throttled` latched at
  `0x50000`), while a head-only run completed twice on the same pack (#292). A shipped default is a
  promise about the hardware it names, and this one was a promise about an empty pack.
  `movement.min_battery_v` now ships `7.6`, the measured collapse carried in the comment beside it, and
  `act/interlock.py::MIN_BATTERY_FLOOR_V` stays 6.4 as the widest envelope a config may ever set —
  the two numbers are deliberately different now, and both comments say so. A measurement of the real
  stride per floor surface is still owed and stays open on the pack (#285); the sag test that would
  catch a pack which reads 8.1 V resting and 7.4 V under load is filed rather than guessed at.
- **The stop word now reaches `stop`, so the escape hatch cannot be vetoed** — `config/settings.jsonc`
  mapped `"stop": "lie"`, and `lie` is a `posture`: it spends the tilt latch, the battery floor and the
  deadman, and the interlock refuses it at 5.0 V or after an 89° tilt. `stop` is the one action the
  gateway and the interlock accept before any check, which is what makes it the word an operator
  shouts at a dog that has fallen over — the exact dog that could not be told to stop (#386). The
  phrase now maps to `stop`, `halt` follows it, and `down`/`sleep` keep `lie`. Re-pointing it would
  fail `tests/test_voice_command_map.py`, which requires a shipped phrase to resolve to `stop` and
  proves that phrase is still accepted with a flat pack and with the tilt latch set.
- **`docs/ARCHITECTURE.md` lists the tree it describes, and a test keeps it that way** — the `src/tools/`
  block named ten of eighteen CLIs, so an onboarding reader concluded the map, calibration and bench
  tooling did not exist; the web row had the same drift until M8 (#359). Both are complete now, and
  `tests/test_docs_contract.py` fails a page that leaves a shipped tool or web file out, because the
  block had already fallen behind twice (#68 was the first).
- **The Android client is named, and it has a home that is not this repository** — `CONTROL_API.md`
  said the "Android app" codes against the file while `ARCHITECTURE.md` said no Android project existed,
  so a reader could not tell whether the app was missing, external or planned (#274). The ruling is
  recorded: the client is **HoundMind Remote**, developed in its own repository against this file and
  the conformance corpus from #282. `CONTROL_API.md` §11 now says both clients read the corpus, and
  `docs/ARCHITECTURE.md` says which client ships in this tree.
- `settings.voice_assistant.tts.piper_model` selects Piper's model; while it is empty Piper is skipped
  instead of raising `Model not set` on every utterance, and the model download stays out of a tick
  nobody asked for (#249).
- `docs/CONTROL_API.md` and `docs/FEATURES_GUIDE.md` now show the command that reads the web console's
  token (`grep -m1 . ~/.houndmind/api_token`) and the one that checks its mode, instead of naming the
  file and stopping there. `docs/INSTALL.md` lists the three voice switches and what the vendor voice
  stack needs.

### Fixed

- **One numeric coercion helper instead of 38 local copies** - `hal/iface.as_float`/`as_int` is
  now the only `_safe_float`/`_safe_int` implementation in `src/`: the 38 definitions across 24
  `houndmind_ai` modules and two `src/tools/` CLIs are gone, so every config, vendor and JSON
  read treats `None`, `""`, booleans and non-finite values as missing (#402). The shared helper
  rejects `True`/`False` and +/-inf as well as NaN, matching the stricter copies it replaces,
  and `as_int` catches `OverflowError`. `tests/test_hal_contract.py` pins those cases and fails
  if a module defines another local copy.
- **The service now has an OS watchdog and a progress-gated heartbeat** - the systemd unit was
  `Type=simple` with no `WatchdogSec`, so a wedged Python loop or dead host was not covered by an
  independent reset, and Bookworm leaves the Pi watchdog off by default. The unit is now
  `Type=notify` with `WatchdogSec=30`; `core/service_notify.py` sends `READY=1`, `STOPPING=1`, and
  `WATCHDOG=1` only while the loop, the watchdog module and a started control plane (`api_alive`)
  have all advanced within 5 s, throttled to one datagram per second. `docs/INSTALL.md` names the
  `RuntimeWatchdogSec` / `kernel_watchdog_timeout` host-watchdog setting.
  `tests/test_service_notifier.py` and `tests/test_systemd_unit.py` pin the heartbeat and unit.
- **A failed servo write or stop now resets the wedged HAT MCU, and shutdown still lies the dog
  down** - the SunFounder HAT keeps generating PWM from its registers, so an interrupted transfer
  can wedge the controller until `robot_hat.device.reset_mcu()` pulses MCURST (GPIO 5); no code in
  `src/` called it. `DogHAL` now carries `reset_mcu()`; `PidogHAL` pulses the vendor line and logs
  it, and `FakeDogHAL` records the call. `MotorModule` stops the queue and resets on a failed write
  (tick or worker), after a `stop` command, and on the hardware emergency stop. The runtime starts
  the loop inside its `finally`, stops modules in reverse start order, and closes the HAL even on a
  failed required start or an unhandled exception, so the vendor close path (which lies the dog
  down) still runs. `tests/test_actuator_recovery.py` pins the recovery and shutdown paths.
- **An answering-but-invalid front sensor no longer authorises a blind walk** - `act/interlock.py`
  applied the obstacle veto only when `distance_valid` was true, so an invalid or missing front
  distance skipped the rule and allowed `forward`/`trot`; `hal/vendor.py::read()` stamps a fresh
  timestamp even on an invalid read, so the watchdog's staleness check did not catch it either. The
  forward family now requires a valid front distance (a non-positive value also refuses) with
  `veto: "obstacle"` and an invalid-distance detail, while `backward` and the turns stay available.
  `safety/sensor_health.py` flags a distance outside 2–400 cm, a jump over 500 cm/s between fresh
  samples, and a distance or IMU tuple repeated across five fresh samples (stuck-at), as warnings on
  the health badge. `tests/test_interlock.py` and `tests/test_sensor_health.py` pin the new rule.
- **The navigator makes a single decision pass per tick, not two** - `navigation/obstacle_avoidance.py::tick`
  held two complete decision blocks, so every tick published two intents, the second shadowed the
  first, `_apply_grid_bias` never reached the emitted turn, and stuck and clear-path events counted
  twice (#469). The two blocks are one flow now: one publish per tick, the grid bias reaches
  `navigation_turn` and `navigation_decision`, and `gentle_recovery_stuck_count` of 3 fires after
  three stuck ticks. `tests/test_navigation_tick.py` pins the single pass and
  `tests/test_gentle_recovery.py` the single count.
- **An unanswered sensor is no longer read as a clear path or a stimulus** - the fused `perception`
  snapshot has carried `obstacle_valid`, `distance_valid`, `touch_valid` and `sound_valid` beside its
  values, but the consumers still read the value with a default, so a silent sonar was
  `obstacle: False` and looked like an open floor (#270). `navigation/obstacle_avoidance.py` now holds
  `safe_action` when `obstacle_valid` is false and retreats only on a valid distance;
  `behavior/fsm.py` gates its obstacle, touch and sound reactions and the energy boosts,
  `behavior/attention.py` requires `sound_valid`, `behavior/habituation.py` counts only valid
  stimuli, and `optional/energy_emotion.py` raises `alert` only from a valid obstacle or sound.
  `tests/test_perception_consumers.py` pins the consumer side. The same work found and filed the
  duplicated decision pass in the navigator (#469).
- **The install guides and architecture page agree on what a restart restores** - `docs/SSH_INSTALL_AND_BRINGUP.md` said autonomy comes back and a dog could start moving on its own, while `docs/INSTALL.md` said a walk does not come back (#456). Under the shipped config the install guide is right: the runtime starts in `mode idle`, but `behavior.autonomy_enabled` ships `false`, so behaviour publishes only its idle posture. If the key is set `true`, behaviour draws on its first tick after boot and a `patrol` or `explore` draw publishes a gait intent the gateway resolves on the next tick; navigation and scanning still resume in `idle`. All three pages now say the same thing and name `mode rest` as the way to keep the dog still.
- **The PiDog guide lists every heading as plain text** - `docs/PIDOG_PROGRAMMING_GUIDE.md` repeated
  its opening blockquote and carried emoji in nine headings, which left the Contents anchors on the
  emoji slugs and gave the same heading different spellings for a grep and a screen reader (#457).
  The duplicate is gone, all nine headings are plain text, the three affected Contents links point
  at the new slugs, and `tests/test_docs_contract.py` now refuses an emoji codepoint in any docs
  heading.
- **`validate_config` prints a cross-field warning once instead of twice** - `load_config` logged every cross-field warning at WARNING and the tool printed the same list, so a config with `distance_min_cm > distance_max_cm` emitted a bare `Config warning:` line on stderr and a `warning` finding on stdout, and PowerShell 5.1 rendered the stderr copy as an error block (#442). A `NullHandler` on the loader's logger in `tools/validate_config.py` keeps the loader's copy out of `logging.lastResort`; the tool's own report is the single printer and `--json` is unchanged. `tests/test_validate_config.py` pins empty stderr and one stdout line.
- **A boardless host logs its `pi4` profile fallback at info, so offline tools open cleanly** - `core/config.py` logged the `auto` fallback at WARNING and no CLI configured the logger, so `logging.lastResort` printed a bare line to stderr and PowerShell 5.1 rendered it as a `NativeCommandError` block above a clean `0 error(s)` report (#442). The fallback is an INFO record now; the runtime still names the detected board and applied profile in its startup line. `tests/test_profile_resolution.py` pins the level and `tests/test_validate_config.py` pins empty stderr.
- **A calibration trim saved with a UTF-8 BOM is applied, not silently ignored** — `hal/motors.py`
  read `data/calibration.json` as strict `utf-8`, so a file PowerShell 5.1 or a Windows editor saved
  with a BOM raised `JSONDecodeError` inside the debug-only `except`, and the dog booted with no trim
  and no warning (#438). The boot reader now decodes with `utf-8-sig`, as does
  `tools.validate_calibration`, so the validator no longer calls a file the runtime accepts
  `malformed_json`; `tests/test_calibration_workflow.py` boots the fake dog from a BOM-prefixed trim
  and asserts `apply_offsets` ran.
- **`health_monitor` reads its settings through the shared coercion, and no module test went unwatched**
  — `safety/health_monitor.py` was the one module no test named (#401), and it called `float()` bare
  on twelve config values, so a non-numeric setting raised inside `tick` and the runtime logged a
  module error every tick (#402). It now uses `hal/iface.as_float`, and `tests/test_health_monitor.py`
  drives it through `start`/`tick`/`stop` with the four system readers patched: the cadence, the
  degraded reasons, the high-water marks and both interval throttles. `safety/watchdog.py`'s local
  `_safe_float` is gone for the same reason — it let a NaN through to `int()` in `start()`, which
  took the module down; the audit of the remaining copies is on #402 and no hoist was made.
- **The camera tools and `vision_pi4` report what is true** — two switches gated one module:
  `modules.vision_pi4.enabled` started it and `settings.vision_pi4.enabled` returned silently from
  every tick, so a module the operator had enabled read `ok` in `/api/v1/modules` while publishing
  no frames, and the camera route answered 503 about a module that was enabled (#396). The section
  flag now disables the module with `settings.vision_pi4.enabled is false` as the reason — at start,
  and again if it is turned off under a running module. `tools.camera_check` used to try only
  OpenCV, which on Bookworm cannot open the V4L2 node libcamera serves, so a healthy Pi 4 reported
  a broken camera (#395); it now tries `picamera2` first — the backend the runtime uses — falls back
  to OpenCV, and names both when neither produces a frame.
- **A scan says which bearings it actually measured** — a failed distance read reached
  `/api/v1/state` and `/api/v1/scan` as `0 cm` with nothing to distinguish it from a wall at zero
  (#400). `navigation/scanning.py::ScanReading` now carries `valid` beside `data` — one flag per
  bearing, `false` for "no echo" while the value stays `0.0` so the v1 payload is unchanged — and
  `services/state.py::_scan` adds `valid_samples` (how many of them were measured, `null` when the
  reading carries no map). The bearing-level map is on `GET /api/v1/scan`, for the same reason the
  samples are: a sweep can hold 181 of them and the snapshot is sent at `api.state_hz`.
  `docs/CONTROL_API.md` §2 and §4 name both fields.
- **A head action that failed is no longer reported as a success** — `hal/motors.py`'s head-follow
  and head-centre turned any exception into `return`, and the scan's re-centre ended in
  `except Exception: pass`, so a head that was dead for a whole run left `status.last_error` empty,
  `/api/v1/modules` reporting `ok`, and nothing in the log (#398). Both motors paths now log one
  warning per transition and set `status.last_error`; the scan path logs the same way and publishes
  `head_centered: false` on the reading, which the scanning module also copies onto its status. The
  recovery is logged too, so a support bundle says when the head stopped answering and when it came
  back.
- **A reboot no longer restarts nineteen healthy modules, or calls them dead** — the first 90 s
  after a `systemd` start restarted every module three times and then logged one ERROR per module,
  `Watchdog gave up on hal: stale heartbeat; gave up after 3 restart(s)` (#394). Both halves were
  false: the loop was starting the HAL and loading modules, and `/api/v1/modules` reported
  `failed: 0` half a minute later. `kernel/supervisor.py` now keeps a startup window
  (`watchdog.startup_grace_s`, 60 s) in which no module is restarted, no restart budget is spent
  and nothing is given up on — a module that has not ticked yet is warming up, not hung. The
  give-up line also became an event instead of a state: `safety/watchdog.py` logs it once when the
  verdict is made and one INFO when the module is seen ticking again, where before every tick
  re-logged it while `watchdog_status` already carried the state.
- **An LED write is no longer a tick spent waiting for the servo bus** — `led_manager` overran its
  0.100 s budget on a Pi 4 at idle, nine times in 80 s and 41 times in four minutes, at 0.10–0.35 s
  per tick with behaviour and scanning off (#393). The strip write itself was never the cost: the
  vendor's `set_mode` only stores what its own thread renders. It was queued behind the HAL's servo
  lock, which `SensorService` holds for a whole sensor sequence on its polling thread
  (`hal/sensors.py:151` → `hal/vendor.py:247`). `hal/vendor.py::PidogHAL.action` now dispatches
  `rgb` outside that lock, exactly as it already did for audio, so the module's tick returns in
  microseconds. `logging/led_manager.py` also stops re-sending an instruction the strip is already
  showing — the cooldown only deduped inside its window, and a 10 Hz loop crosses it constantly —
  so an unchanged request is one write rather than one per tick. Colours for the same input are
  unchanged, and a restart re-asserts the strip instead of assuming it.

- **The shipped log level was `DEBUG`, so the 10 MB log rotated in three minutes** — on the device
  that is about 14 KB/s, and it buried the lines a support bundle exists to keep (#391).
  `settings.logging.log_level` now ships `INFO`; `core/logging_setup.py:126` already fell back to
  `INFO` when the key was absent, so the file was the only place that disagreed. Raise it to `DEBUG`
  for a bench session.
- **A retired or misspelled module key is refused at load** — `modules.<name>` accepted any name, so
  `modules.telemetry_dashboard` loaded and was ignored while `docs/FEATURES_GUIDE.md` and
  `docs/ARCHITECTURE.md` promised a load-time error, and `modules.watchdg` would have disabled a
  guard without a word (#392). `kernel/config_schema.py::KNOWN_MODULES` pins the names
  `main.build_registry` registers: a typo is refused with the near name, a retired one with what
  replaced it (`telemetry_dashboard` → `api`, `wifi_localization` → nothing), and the check covers
  `profiles.<name>.modules` too. The generated JSON Schema carries the same list
  (`propertyNames.enum`), so an editor refuses what the loader refuses.
- **The shipped config walked the dog on start** — `behavior.autonomy_enabled` shipped `true`, and
  `autonomy_modes` offers `explore`, whose action is `explore_action` (`forward`). An install that
  ended with `systemctl enable --now` therefore recorded 237 granted `forward`, `trot`, `turn_left`
  and `turn_right` in seven minutes — every one a behaviour intent the gateway preferred over
  navigation's `stand` — and the owner's report was a dog that moved by itself (#390). Autonomy is now
  opt-in at both of its gates: the shipped value is `false`, and `behavior/fsm.py`'s fallback for an
  **absent** key is `false` as well, so a config written before the key existed cannot re-enable it by
  omission. A start still sits, lies and stretches; it does not walk until someone writes
  `"autonomy_enabled": true`.
- **A control plane that hangs is now restarted, not just one that exits** — `ControlPlaneModule.tick`
  only read `thread.is_alive()`, so an aiohttp loop that stopped making progress kept every signal
  green: the thread was alive, the runtime still stamped `last_tick_ts` for `api`, the watchdog is
  configured out of it (`ignore_modules: ["api"]`), and `systemctl status` said running — the
  operator's symptom was a console that stopped answering with nothing to see (#338). The plane's own
  loop now stamps a monotonic clock from a task of its own (`_stamp_forever`, every 250 ms), and
  `tick` treats a stamp older than 10 s as a lost plane: `api_alive` goes false and the reason lands in
  `module_statuses` (`/modules` reports `failed` with that `detail` instead of `ok`). The window is 40
  stamps wide, so a slow client or a GC pause is not a restart. What happens *next* is #384's
  question, and the answer is not always a restart.
- **A hung control plane is disabled with the remedy instead of restarted into a bind error** — the
  restart #338's detection asked for could not work for the one case it was written for. A Python
  thread wedged inside its own loop never runs the `stop_event.set()` callback, so `stop()` spent its
  whole 5 s join timeout with the listener socket still bound, and `start()` re-bound a port the old
  thread held: the restart ended in `cannot bind … [Errno 10048]`, disabled the module, and named a
  cause that was not the cause (#384). `ControlPlaneModule.tick` now keeps the restart path for a
  thread that *died* — a dead thread holds no socket, so a re-bind is exactly right — and disables
  the module on the first hang with the reason and the one remedy an operator has: `the control plane
  loop has not stamped for N s; restart the service (systemctl restart houndmind)`. A hang spends no
  restart budget, and a wedged plane no longer costs the decision loop 5 s inside `stop()`.
- **A dropped browser parks the dog instead of only dropping its command** — link loss
  (`services/api.py::_on_link_loss`) submitted one `stop` command, and under `idle` the behaviour
  publishes a fresh intent about 100 ms later, so the deadman for clients was undone on the next
  tick: the same hole #333 closed for `POST /stop` (#337). The path now takes `_stop`'s shape —
  `stop_now`, the routine-stop flag when a runner is loaded, then `rest` and one `mode_changed`
  when the mode was not already there. The client's own notice is unchanged (`command_expired`,
  `reason: "link_loss"`), and a pad release is still a `stop` *command* through `/command`, which
  stops the motion in flight and leaves the mode alone.
- **Deleting a wall orphaned the furniture standing on it, and the map could never be saved again** —
  `Delete` (`web/panels/map.js::deleteAt`) filtered the clicked wall out of `document_.walls` and never
  looked at `document_.objects`, whose entries carry the `wall_id` they are anchored to (#370). With the
  wall gone `objectCorners` could not draw the rectangle, so the object was not on the canvas and
  `Delete` could not reach it, while `mapping/home_map.py` reported `stands against <wall_id>, which no
  drawn wall answers` on the next **Save to device** and `PUT /map` refused the whole document - every
  other edit of the session with it. The wall branch now drops the objects anchored to that wall inside
  the `pushHistory()` step it already opens, so `Undo` puts the wall and its furniture back together. A
  doorway cut through the deleted wall is left alone: it carries its own points and nothing on the
  device checks one against a wall.
- **A piece of furniture could not be taken off the map once it was saved** — `Object` mode could stand a
  rectangle against a wall, and `Delete` (`web/panels/map.js::deleteAt`) looked for a pin, a room, a
  surface, a wall and a doorway but never for an object, so a counter clicked onto the wrong wall was
  permanent after **Save to device** emptied the Undo history; the only way back was **Export JSON**, a
  text editor and **Import...** (#365). `objectUnder` tests the point against the rectangle
  `objectCorners` already draws, and `deleteAt` asks it before the room, because furniture stands inside
  one — a click on the counter would otherwise delete the kitchen. The delete goes through `pushHistory`
  like every other one, so the Undo snapshot that already carries `objects` takes it back.

- **Place recognition scored one frame and then went quiet for a producer that sets no stamp** —
  `navigation/place_recognition.py` read `vision_frame_ts` through `_safe_float(..., 0.0)` and returned
  early whenever the value matched the last one it scored, so a publisher that sets `vision_frame`
  alone got exactly one match for the life of the process: the first frame passed the guard, the
  module recorded `0.0`, and every later frame read `0.0` too and returned before the matcher ran.
  `place_match` kept being published, so a client showed a working module that had stopped looking,
  and the `place` tier — the one that corrects the pose from the camera — never re-anchored. The
  guard now keeps the raw stamp and falls back to object identity when there is none, the case
  `optional/slam_pi4.py` settled in #366, and the frames are never compared with `==` because
  `vision_frame` is a numpy array on the Pi. `place_match` and `place_fix` still carry a numeric
  identity for `localization` to age: the producer's own stamp, or the tick's monotonic read when the
  producer publishes none (#367).
- **A published frame was buffered again on every due tick, so the SLAM counters overcounted** —
  `optional/slam_pi4.py` read `vision_frame` on every tick it was due and appended whatever it found,
  so the loop re-reading one still image spent `max_process_per_tick` on copies of it and `frames_in`
  reported more frames than the clip held (#366). The guard was worse than it looked: `imu` is built
  as a dict every tick, so the append happened even with no camera publishing at all, and the age trim
  never caught a copy because its timestamp was fresh. The buffer now dedupes on `vision_frame_ts` —
  the key every publisher in the tree moves only when the array moves, with object identity as the
  fallback for a producer that sets none — and `slam_stats` gains `frames_skipped`, the due ticks that
  found the same frame again or found none. `frames_in` is therefore one entry per published frame,
  and the replay can say "3 frames in, 7 ticks with no new frame" instead of quoting an inflated
  share; `tools.slam_replay` prints the new counter and its verdict sentence names it.

- **A map file saved by a Windows editor was unreadable** — `load_home_map` read with `encoding="utf-8"`
  and handed the text to `json.loads`, which refuses a byte-order mark, so a backup re-saved with
  PowerShell's `Out-File -Encoding utf8` (or any editor that writes one) came back as
  `not JSON: Unexpected UTF-8 BOM` and the message blamed the JSON rather than the three bytes in front
  of it (#361). The file loads now (`utf-8-sig`, a superset for files without a mark) and the Map
  panel's import strips the mark before `JSON.parse`, which refuses it for the same reason.
- **Forgetting a place left its picture behind** — `DELETE /places/{id}` rewrote only the places file,
  so `place_recognition` kept matching the removed id and published it as a `place` localisation with a
  place the user had just deleted (#356). The delete drops the view in the same act, and a view whose
  place is not in the catalogue is ignored at start, so a hand-edited `views.json` cannot name a place
  nobody can walk to.

- **The document's `x/y` and the runtime's `x/y` are different axes, and nothing said so** — a document
  point is `[x = left, y = forward]` and a runtime point is `(forward_cm, left_cm)`, both correct, both
  called `x`/`y` (#347). Nothing was wrong while the two never met; the console is about to draw the
  document *and* the live pose on one canvas, so the swap now exists as
  `mapping/home_map.py::document_point_to_runtime` (and `runtime_point_to_document`), the only place it
  is written, and `tests/test_map_frames.py` pins both frames and the composition between them. The
  runtime frame stays as it is — `mapping/mapper.py::cell_centre_cm` already returned it and only its
  neighbours' local names (`x_cm`, `y_cm`) disagreed; those now say `forward_cm`/`left_cm`, as does the
  planner's rule 2. `CONTROL_API.md` states both orders.
- **A mode change left every autonomy intent standing** — `MODE_ALLOWED_SOURCES` decides whether a
  *new* intent is admitted and says nothing about one already published, so a hand on the wheel could
  leave a behaviour or navigation slot live until it expired: exactly the stale intent a client command
  then had to outrank (#270). `POST /mode` now retracts `AUTONOMY_SOURCES`
  (`kernel/commands.py` — behaviour, routine, place, route, navigation) whenever the mode actually
  changes, and the forced-`rest` path in `stop_now` does the same, because a stop that leaves a live
  intent behind is a stop a later tick can be talked out of. The client's own request and the watchdog's
  hold are not autonomy and are untouched; `set_mode` with the mode it already had changes nothing.
  Two safety properties now have tests: that retraction, and that the interlock's tilt latch — and its
  `tilt` refusal — survive switching modes, which they must, because the latch is a property of the dog
  and not of a mode.
- **A tick the dog could not decide looked exactly like a tick nobody asked for** — `motion_verdict`
  was `None` in both cases, so a place goal waiting on an answer and an idle dog were the same value
  on the wire, and the device run had no way to check either (#270). It now always carries a `status`:
  `accepted`, `refused`, `undecided` (intents existed and none of them won, with `sources` naming them
  in rank order) or `silent` (nothing was published), and `actuators.verdict` offers the same word to
  `/state`. `vetoed` stays true for `refused` and `undecided` — something asked and was refused — and
  is false for `silent`. The gateway's half of the mode change is recorded rather than silent too: a
  withdrawn autonomy intent appears in `vetoes` as `mode_change`, naming the intent and both modes,
  where the tick used to read as if nothing had ever asked.
- **`CONTROL_API.md` claimed the dog does not advertise itself** — it has published one mDNS record
  (`houndmind._houndmind._tcp.local`, `api.discovery_enabled`, on by default) since #38, so the contract
  told every client author to hardcode an IP that changes with the DHCP lease. The base-URL paragraph
  now names `http://houndmind.local:8420` and keeps `hostname -I` as the fallback for a network where
  mDNS is blocked.
- **An importable `rtabmap` module is not a SLAM backend until it has an `Rtabmap` class** — the
  adapter reported `slam_status: ready / rtabmap` whenever the import succeeded, so a partial
  pybind11 build (upstream `corelib/src/python` ships `PyMatcher`/`PyDetector`/`PyDescriptor` with no
  `PYBIND11_MODULE`) would have published a pose that never moves and a status a consumer trusts
  (#265). `_RtabmapAdapter.init()` now returns False and names what is missing; `start()` treats that
  as "bindings not present", warns, and falls back to the stub, so the status line never claims a
  backend it cannot run. A frame the adapter cannot process is also warned once instead of being
  logged at DEBUG where no operator sees it. Three tests inject a fake `rtabmap` module: no class, a
  class that refuses to construct, and a working one.

- **An IMU calibration could look successful and be pure garbage** (found by running it on the dog).
  Three separate faults, each enough to spoil the result:
  - The vendor's `ActionFlow` plays `waiting`/`feet_left_right` on its own every 2-6 s
    (`action_flow.py:230-243`), so the head jittered through the six sampling windows. Tools now open
    the HAL with `start(animate=False)`; that also makes `hardware_checkup --skip-motion` true, which
    it was not while the flow animated the dog.
  - `Pidog` computes `imu_acc_offset` at boot by assuming the dog is level with X pointing down
    (`pidog.py:474-479`) and adds it to every sample. A PiDog boots lying down, so the measurement was
    taken through a constant lie: the saved "bias" was that offset, to the count
    (`-20448, 16183, -605` LSB). `set_imu_calibration`/`reset_imu_calibration` now zero and persist it,
    `read_imu_calibration` reports it, and `--apply` clears it before sampling.
  - The coverage check tested span only, so a run with X never up and Y never down passed it. It now
    requires every axis to see gravity on both sides, and names the axis and the missing direction.
- **The IMU handed out raw counts where its contract promised physical units** (#258). `PidogHAL`
  published `Pidog.accData`/`gyroData` verbatim — 16384 LSB/g and 16.4 LSB/deg/s — while
  `SensorSnapshot` documents g and deg/s and `FakeDogHAL` posts g and deg/s, so no test could see the
  difference. The visible symptom was heading: `orientation` integrates `gyro[2]` with
  `gyro_scale: 1.0`, so a real 90° turn accumulated roughly 1476°. `hal/vendor.py::to_physical` now
  converts at the boundary, using the sensor's own `acc_scale`/`gyro_scale`/`*_bias` when a
  calibration is stored and the nominal sensitivities otherwise, and falling back to nominal instead of
  dividing by zero. `tools.hardware_checkup` gained an `imu_gravity` line: `|acc|` is 1 g at rest, and
  the checkup warns when it is not — on the bench dog it reads **1.50 g**, meaning the accelerometer
  offsets were never saved, which biases pitch, roll and the tilt latch. `tests/test_imu_units.py`
  pins the conversion and a 90°/s rotation reading 90°.


- **Applying a stored servo trim drove all twelve servos to 0 degrees** (#263). `apply_offsets` is
  documented as a save, but the vendor has no silent-save path: `set_leg_offsets` with no `reset_list`
  calls `legs.reset()`, which writes `new_list(0)` to all eight leg servos, and the head and tail
  setters re-pose unconditionally. Since `motors.start()` applies a stored trim, a correctly trimmed
  dog would snap to zero on the next boot. A legs write now lands on the angles the dog already holds,
  an unreadable pose skips the write instead of resetting the legs, and `hal/iface.py` says what the
  vendor actually does. `apply_offsets(offsets, pose=...)` lets a calibration tool choose the pose
  instead, which is what the leveling tool needs.
- **A valid API key was rejected by Cloudflare-fronted providers** (#252). `urllib` identifies itself as
  `Python-urllib/3.x`, which Cloudflare answers with `403` and `error code: 1010` - a bot-signature
  rule, not an auth failure. The module read that as fatal and disabled itself, blaming the key.
  Requests now identify themselves honestly as `HoundMind/1.0`.
- **A rate-limited provider no longer switches the assistant off** (#250). `max_failures` counted every
  failed request, so three 429s from a free tier disabled the feature permanently and reported it as a
  failure. Failures are now classified: 429 and 5xx are retried up to `max_transient_retries` (new key,
  honouring `Retry-After`) and never counted toward `max_failures`; 401/403 disable at once, because a
  rejected key will not fix itself; only timeouts and dead links are counted as before.
- **The shipped voice could never speak** (#245). `optional/voice.py` held the `pidog` *module* rather
  than a `Pidog()` instance, and `Pidog.speak(name, volume=100)` resolves a preset sound *file* by name
  rather than speaking text, so `tts.backend: "pidog"` had no path to a sentence. TTS now drives the
  vendor engines - `robot_hat.tts.Piper`, `EdgeTTS`, `Espeak`, `Pico2Wave` - through `say(text)`, builds
  each engine once and caches it, and keeps the #8 rule that a named backend never borrows another one.
  `pidog` remains valid as the compatibility name for that vendor path; the shipped default is `auto`.
- **The vendor voice stack's own dependencies were never installed** (#246). `robot_hat.tts`,
  `robot_hat.llm` and `robot_hat.stt` are one-line re-exports of `sunfounder_voice_assistant`, a
  SunFounder git package, so on a stock install every vendor voice and every LLM client raised
  `ModuleNotFoundError`. The installer now clones and installs it - including when `pidog` is already
  present, because that branch skips the vendor block - and adds `sox`, `alsa-utils` and `espeak-ng`,
  without which `enable_speaker()` cannot prime the I2S amplifier and `pyttsx3` has no engine.
- **`auto` could not reach a vendor engine without raising first** (#249). Piper needs
  `set_model(...)` before `say()`, and `edge` needs `libsox-fmt-mp3` to convert the MP3 it fetches, so
  `auto` paid a traceback per engine per utterance before eSpeak spoke. The installer now adds
  `libsox-fmt-mp3` and the `espeak` compatibility package as well, and Piper is opted into through its
  model key.
- **`slam_pi4` was documented as disabling itself and did not** (#247). With `backend: "rtabmap"` and no
  bindings the module logged a single INFO line and kept running the gyro stub; `FEATURES_GUIDE.md` §23
  and `config/settings.jsonc` said it switched itself off. Both now describe the fallback, and the
  fallback is logged at WARNING.

- **`robot_hat doctor` reported the library as broken on a clean install** (#255). The vendor's own
  health check lists `serial` in its `PYTHON_MODULES`; that is the import name of `pyserial`, a
  package nothing installed, so the first command the vendor docs send you to exited non-zero for a
  missing dependency rather than a fault. The installer now installs it and translates import names
  to pip names (`serial` -> `pyserial`) instead of handing the probe result straight to pip: the
  PyPI project called `serial` is an unrelated stub, so the old shortcut would have satisfied the
  probe with the wrong package.
- **Barking was silent because the sound pack was never installed** (#256). `Pidog.speak(name)`
  resolves `~/pidog/sounds/<name>.mp3` (`.wav` as the fallback), while the files live at the root
  of the vendor clone and its `MANIFEST.in` does not list them - so `pip install <clone>` dropped
  them and the directory did not exist on the dog at all. The installer now copies the pack to
  where the vendor looks (idempotent, an existing file is never overwritten) and reports a dog that
  already has `pidog` but no pack.
- **An explicit `--build-rtabmap` compiled for an hour on a tree with no bindings** (#181). The
  check that upstream ships no installable `python/` bindings source ran *after* the C++ build; it
  now runs straight after the clone, so the same verdict arrives in about a minute. The bindings
  themselves are still not installable, and `slam_pi4` stays unavailable.
- **The IMU calibration path the docs pointed at is not in the installed package** (#259). The
  vendor's `examples/imu_calibration.py` is not part of the wheel, and nothing said so: the docs sent
  people to a file that is not on the device. The installer now reports the two vendor data
  directories that go missing (the sound pack and the examples) and names what replaces each, and
  `docs/pidog/PIDOG-SENSORS.md` section 4.5 states that its setters are the calibration path on a
  device.

### Notes

- **Release artifacts are unsigned.** The wheel, the sdist and the installer output carry no
  code-signing key or signature. Verify what you install against the commit named in this file.

## [v2026.11.16] - 2026-11-16

### Changed

- **`calibrate_servos --interactive`** replaces the vendor's curses script for the by-eye pass (#142).
  It walks the twelve joints one at a time at 0.44 degrees a press, with left/right arrows (or `+`/`-`)
  to step, Enter to accept, `s` to skip and `q` to quit and undo, and `--only`/`--step` to narrow it.
  Each keypress is written through `apply_offsets`, so the pose you see is the trim you are saving -
  which is why this is the one mode that moves the dog, and why it refuses to start while the control
  plane answers on 127.0.0.1:8420. The pass is a reimplementation against `DogHAL`, not a copy: the
  vendor example is GPL-2.0-only and this tree is GPL-3.0 (#259).
- `settings.voice_assistant.tts.piper_model` selects Piper's model; while it is empty Piper is skipped
  instead of raising `Model not set` on every utterance, and the model download stays out of a tick
  nobody asked for (#249).
- `docs/CONTROL_API.md` and `docs/FEATURES_GUIDE.md` now show the command that reads the web console's
  token (`grep -m1 . ~/.houndmind/api_token`) and the one that checks its mode, instead of naming the
  file and stopping there. `docs/INSTALL.md` lists the three voice switches and what the vendor voice
  stack needs.

### Notes

This release is the one that can be installed, supervised and stopped cleanly. It closes out ten
months of work with no release: the tree could not be installed from scratch on a Pi until its final
week (two installer defects each killed a fresh run before `pidog`), and there was no service unit, no
single-instance guard and no record of how a session ended. All of that is now in the tree and was
verified on a Pi 4B with a PiDog — motionless, except where a step needed the servo bus.

**Not tested, and said so rather than implied otherwise:**

- **Pi 5** (#33) — the `pi5` profile ships the same cadence and enablement as `pi4` because nothing has
  been measured on that board.
- **Vision** (`vision`, `vision_pi4`, `face_recognition`, `semantic_labeler`) — off by default, and
  never run against a camera from the application. `picamera2` now installs and imports (#215); the
  modules themselves have no device verdict.
- **Voice** (`voice`) — off by default, and no audio path has ever been identified on a dog: mic,
  speaker, I2S state and an STT model are all unverified (#240).
- **SLAM** (`slam_pi4`) — **not available**. The `rtabmap` backend needs bindings that cannot be
  installed, and the `stub` backend is gyro dead reckoning, not visual SLAM. The backend decision is
  #181.
- **The safety stack** (`safety`, `health`, `sensor_health`, `balance`) — off by default. The soak that
  would justify flipping it is #26, together with the 30-minute patrol.
- **Two numbers the footprint table does not have** (#19): concurrent WebSocket clients (the contract
  is one socket per token) and MJPEG viewers (which need a camera).

### Highlights
- **The verifier can read a pin**: `installer_verify` split a requirement line on `==` and `>=` only,
  so once the mirror started pinning `numpy<2` and `opencv-contrib-python<4.12` (#242) it imported
  `numpy<2` and reported an installed package as MISSING - `Installer check: FAILED` on a full install
  that was actually complete. It now strips any specifier operator, and
  `tests/test_installer_verify.py` asserts both the parsing and that every pin this repo ships parses
  to a real package.
- **`full` installs can use their own camera now**: `requirements.txt` and the `full` extra pin
  `numpy<2` with `opencv-contrib-python<4.12`. Bookworm's `python3-picamera2` is compiled against
  system numpy 1.24, the venv shadows it with whatever pip installed, and numpy 2 made
  `import picamera2` fail with `numpy.dtype size changed ... Expected 96 from C header, got 88` - so a
  full install reported `Installer check: FAILED` and could not enable `vision_pi4` at all. Recent
  OpenCV wheels declare `numpy>=2`, so the opencv pin is the other half: 4.11.0.86 with numpy 1.26.4 is
  the combination verified on the bench dog (#242).
- **The install guide leads with the path people actually take, and there is a new bring-up guide**:
  `INSTALL.md` gains a "Headless over SSH" section (eight steps, each linking down), a "What ships
  enabled" table (18 of 30 modules, and why the safety stack is not one of them), and the guided
  install now lists what the installer really does - OS gate, preflight, I2C/SPI, the venv with
  `--system-site-packages`, the service - with `--no-service` and `--allow-unsupported-os` in the flag
  list. New `docs/SSH_INSTALL_AND_BRINGUP.md` walks the same path with the traps that cost bench time
  (`origin/master`, `pyaudio` on lite, `/tmp` cleared at boot, a lagging SSH path, the servo-bus exit
  3), and `HARDWARE_TEST.md` §10 carries the three installer failures as runbook rows.
- **The installer says what the machine looks like before it downloads anything** (REL P1-S4): free
  space at the checkout (refuses below 2 GB, the one thing that genuinely stops a full install),
  `vcgencmd get_throttled` bits 16-18 (warns with what the boot recorded, because a browned-out pack
  is how an install becomes the last thing the card sees), and the absence of a camera node (warns
  once, since `vision_pi4` now ships off). Every check is silent where its tool does not exist, so a
  workstation or container sees nothing. `tests/test_installer_preflight.py` covers the parsing and
  the two outcomes without hardware.
- **`--preset full` no longer spends an hour building RTAB-Map for nothing**: the build used to be
  implied by `full` on a Pi 4/5, and its Python bindings cannot be installed any more (#181), so the
  compile delivered nothing and made a full install take an hour longer than the docs promised.
  `--build-rtabmap` is now the only way to trigger it, which is what `INSTALL.md` already said.
- **`full` no longer lists a package that cannot install, so `full` verifies clean**: `rtabmap-py` is
  not on PyPI and upstream `introlab/rtabmap` no longer ships the `python/` bindings source, so the
  extra could never produce it - it only made `pip install -e .[full]` fail and
  `installer_verify --preset full` report a permanent FAILED. It is gone from both `pyproject.toml`
  and `requirements.txt` (the mirror test requires them to agree), so the FAILED that line guaranteed
  is gone; a second cause of `--preset full` failing - numpy 2 against Debian's `picamera2` - is fixed
  in the same release, #242. `FEATURES_GUIDE` §23 states that SLAM is **not available** and that the
  `stub` backend is dead reckoning rather than visual SLAM, and `slam_pi4`'s config comment says the
  same. The backend decision is #181.
- **`--preset lite` can install the dog again**: the installer probed `robot_hat` before anything
  installed the four modules that probe depends on, and on the lite preset nothing did - `pyaudio`
  only arrived with `requirements.txt`, the full mirror. A lite install on a Pi therefore ended at
  "missing module(s): pyaudio", blamed the cloned branch, and returned 2 with no `pidog`, no `vilib`,
  no `pip install -e .` and no service unit. The four are installed before the probe now, and a
  `pyaudio` build failure names `portaudio19-dev` instead of the branch (#180).
- **The installer no longer assumes `master`**: `clone_or_update` reset every cached clone to
  `origin/master` when no branch was named, and SunFounder renamed `pidog`'s default to `main`, so a
  fresh install died with `fatal: ambiguous argument 'origin/master'` and exit 128 - after `vilib`,
  before `pidog`. It now asks the clone what `origin/HEAD` is, falling back to whichever of
  `origin/master` and `origin/main` exists, and says which one it could not find instead of printing
  git's own error.
- **The control plane's footprint is measured, not assumed**: on the Pi 4 it costs **~12.5 MB of RSS**
  (60.0 MB with `modules.api.enabled: false`, 72.5 MB with it on) and its CPU cost is inside the noise
  of a loop already using a third of a core for sensor polling, with `tick_hz_actual 9.99` and
  `tick_ms 3.93`. `ARCHITECTURE.md` section 3.1 records the table and the two numbers it does not have
  (concurrent WebSocket clients need one paired token each because of the one-socket-per-token rule;
  MJPEG viewers need a camera). Lazy import, a separate process and an opt-in server were all on the
  table and none is justified by these figures (#19).
- **The camera stack is installed, visible to the venv, and off until it works**: `python3-picamera2`
  joined the apt list, new venvs are created with `--system-site-packages` so a Debian-provided
  binding is importable at all (an existing venv without it gets a one-line warning with the recreate
  command), and `installer_verify` reports `picamera2` - failing only on a machine with a Pi boot
  config, because no workstation can have it. `vision_pi4` now ships **off** in both `pi4` and `pi5`,
  which is what `README.md` already claimed: enabling it without the binding only produced
  `Picamera2 unavailable` on every start (#215).
- **The installer answers "can I use Trixie?" in one line**: this release supports Raspberry Pi OS
  Bookworm 64-bit, and the installer now reads `VERSION_CODENAME` from `/etc/os-release` and refuses
  anything else before it touches the venv or apt - the interpreter check could not catch Trixie,
  because it ships Python 3.13 and the declared range allows that. `--allow-unsupported-os` exists for
  a maintainer; `INSTALL.md` says the same thing in the three places that used to suggest Trixie
  "might work with the lite preset". The `pidog>=0.1.0` resolution failure from the original report
  is already gone: `requirements.txt` stopped listing a package that is cloned from SunFounder (#2).
- **SPI is a documented prerequisite, because the sound sensor needs it**: `dog.ears` is an SPI device
  and opens the bus in its constructor, so with SPI off the vendor swallows the exception and the dog
  reports `sound_valid: false` forever - a dead-sensor symptom with a missing-prerequisite cause, and
  `hardware_checkup` exited 1 on a correctly assembled dog. `INSTALL.md` now requires **I2C and SPI**
  with the two `raspi-config nonint` commands, the installer runs them on a Linux host, and the
  checkup names the missing `/dev/spidev0.0` itself when it is absent (#204).
- **A second console can read this plane, if the operator names it**: `settings.api.cors_origins`
  (empty by default) is an allowlist. A listed origin gets `Access-Control-Allow-Origin` echoed with
  `Vary: Origin`, and its preflight is answered `204` without a token - a browser never sends
  `Authorization` on an `OPTIONS`, so a token-checked preflight could never pass. An unlisted origin
  gets no header, the response is still served, and the browser refuses to hand it to the page. `*`
  is ignored rather than honoured, because the token is the boundary and a wildcard would let any
  page on the LAN read whichever dog it holds a token for. Mixed content is still a wall: both
  planes need the same scheme (#202).
- **The battery veto is configurable, in one direction**: the hard motion veto on pack voltage was a
  compiled 6.4 V that no operator could move, and on the bench dog the rail collapsed around 7.5 V
  under servo load - the protection could not fire before the failure it exists to prevent. It is now
  `movement.min_battery_v`, and it may only be **raised**: the schema's minimum is the compiled
  `MIN_BATTERY_FLOOR_V`, so a config edit can narrow the envelope and can never widen it. The other
  four limits stay compiled in, and `main.build_registry` now actually loads the limits instead of
  constructing `InterlockLimits()` with bare defaults - the docstring said "loaded from the board
  profile" and nothing did (#208).
- **A routine written from the browser is playable straight away**: `POST /routines` sets
  `routine_reload` and the runner re-reads the directory on its next tick, so `GET /routines` and
  `POST /routines/{id}/run` see the new file without a restart - the half of routine authoring that
  still needed SSH. A run already in flight defers the swap until it ends, because `_advance` looks
  the routine up every tick and replacing the catalogue mid-walk would change the steps under it; the
  request stays set and applies the moment the run finishes. `reload_required` now answers `false`,
  kept only for clients written against the older shape (#196).
- **A service unit, so the dog comes back after a reboot**: `packaging/systemd/houndmind.service`
  ships in the tree with `@HOUNDMIND_USER@` / `@HOUNDMIND_ROOT@` / `@HOUNDMIND_PYTHON@` filled in by
  the installer, which now installs and enables it (`--no-service` opts out). SIGTERM is the stop
  signal (#212), `Restart=on-failure` covers a crash, and three failed starts in a minute stop the
  unit instead of looping it. The rule the policy encodes is written down in `INSTALL.md` and
  `ARCHITECTURE.md` section 8.1: **the service resumes, motion never does** - `motion_command` and
  the intent board are context-only and expire, so a gait cannot survive a restart, and a routine
  mid-run is lost rather than replayed (#211).
- **A reboot can now be explained**: `~/.houndmind/session.json` is written when a session starts and
  removed when it stops cleanly, so the next start can say how the last one ended - `Previous run
  (pid 1187, started ...) did not stop cleanly`, or, when the boot id changed, `Previous session ...
  ended with a reboot; get_throttled=0x50000`. The throttle bits are read only in that case, because
  16-18 are sticky for the life of the boot and are the under-voltage fingerprint. `/state` carries
  the same facts in a new `session` block: `previous_ending` is `null` when the last session closed
  itself, because a clean stop removes the marker rather than writing a fourth value. It reports and
  never resumes - motion still does not survive a restart (#214).
- **A second process no longer hangs on the servo bus**: the runtime entry point and the two tools
  that open the vendor HAL now take an exclusive lock on `~/.houndmind/run.lock`
  (`core/instance.py`), and a second owner exits 3 saying who has it -
  `the servo bus is owned by pid 1234 (runtime)` - instead of blocking inside `Pidog()` with no
  output at all, which is what a checkup run against a live runtime looked like for 150 s on the
  bench. The lock is an advisory file lock, so a killed process cannot leave a stale owner behind,
  and a tool handed a `FakeDogHAL` takes nothing, which keeps the tests off the home directory (#213).
- **SIGTERM stops the dog cleanly**: `HoundMindRuntime` installed no signal handler, and Python
  terminates on SIGTERM without unwinding, so `finally: self.stop()` never ran - the HAL stayed open
  and the servos stayed energised. SIGTERM and SIGHUP now set a stop flag that the loop reads at the
  top of each tick, so the tick in progress finishes and `stop()` runs; `request_stop()` is public,
  Ctrl+C keeps its own path, and the shutdown log says which one arrived (#212).
- **A journald recipe that survives a power cut**: `HARDWARE_TEST.md` section 2.1 now carries the
  drop-in (`Storage=persistent` under `journald.conf.d/`) with the commands that verify it, because
  this image ships `Storage=volatile` and `mkdir /var/log/journal` alone leaves the journal in a
  tmpfs while `journalctl` reports a plausible 8 MB of disk usage. Persistent is not instant either:
  `SyncIntervalSec` still loses the last minutes, so `get_throttled` and a fixed-rate sampler CSV
  stay the primary instruments and the journal is corroboration (#209).
- **What the USB-C charge port actually powers, and what it does not**: `docs/pidog/HARDWARE.md`
  section 4.1 now records the bench measurement - the charger carries the Pi at idle but not the
  servo bus, it does not cleanly bypass the pack, `sensors.battery_v` reads the input rail (8.29 V)
  when no pack is fitted, and the first `Pidog()` construction on the charger alone took the Pi
  down. `HARDWARE_TEST.md` section 2 points at it next to the `get_throttled` block, because
  "plug it into the charger and rerun" is the obvious thing an operator tries (#210).
- **The motionless smoke run is motionless on a Pi 4 as well**: `tools/smoke_test.py` disabled
  `vision` but not `vision_pi4`, the module `main.build_registry` actually registers for the Pi 4
  camera - so the camera opened and logged its `Picamera2 unavailable` line from inside a run that
  printed `vision` as off. The run now prints the names it really switched off and calls out any
  name the shipped config does not declare, so the next drift between this set and the registry is
  visible instead of silent (#205).
- **`/state` reports the IMU the HAL read, not the safety module's derived table**: `imu_valid` was
  taken from `tilt_warning`, a key only `safety/supervisor.py` writes, and `safety` ships disabled
  — so the flag read `false` on every default install while the accelerometer was answering (the
  bench dog printed real acc/gyro values from `hardware_checkup --skip-motion` on the same boot
  that `/state` called the IMU invalid). It now follows `SensorSnapshot.imu_valid`, and a
  published attitude still counts, so `HARDWARE_TEST.md` step 4 can be green without turning
  safety on (#206).
- **The hardware checkup no longer tests the supply instead of the servos**: its stand and turn steps
  asked for `speed: 180`, above anything the product itself does (the vendor's own presets are 65 and
  98 for the same moves). On the bench dog that drew enough inrush to brown the pack out — two
  `Undervoltage detected!` episodes, 4 s each, at 7.58 V — while eight minutes of 4-core CPU load at
  a *lower* pack voltage produced none, which is how the inrush was told apart from a tired pack.
  The steps now run at the vendor's own rates — `speed: 65` for the stand, `98` for the turns — after
  100 proved borderline on the bench (one 6 s episode in two runs, on the charger); `HARDWARE_TEST.md`
  section 9 states the rates, so a marginal supply cannot be read as a dead servo (#207).
- **Several dogs, one console at a time**: the header gained a device picker (#179). It lists the plane
  that served the page plus every device you have added, remembers that list in `localStorage`, and
  **navigates** to the chosen one — `add a device…` asks for its URL once. Navigation rather than
  in-place switching is the whole design: a second dog is a second origin, so an in-place `fetch`
  would need CORS on every route and would fail outright on mixed content the moment one dog has TLS
  on. The token rule is unchanged and now reads correctly per device: each origin has its own
  `sessionStorage`, so a token never travels between dogs and never leaves the tab. A panel that
  hardcoded an origin would silently ignore the picker, so `tests/test_webapp_assets.py` fails if one
  ever does.
- **Safety events can raise a desktop notification, when the user asks for one**: a `notify` button in
  the header, shown only in a secure context, prompts for permission **on the click and never on load**,
  and then lets `command_vetoed`, `command_expired` and `safety_action` raise a notification — the same
  three events the ticker tints as vetoes (#177). The ticker still records every event, and the dog's
  own stop path is on the device: the notification is an extra signal, never the mechanism. A browser
  that refuses permission leaves the button reading `notify blocked`; on plain http the button is
  hidden, because the prompt would be refused anyway.
- **The console can be installed, where the browser allows it**: `manifest.webmanifest`, an SVG icon and
  a service worker make the page installable to a home screen and reloadable while the device is briefly
  away (#176). All three are gated on a **secure context**: on the shipped plain-http LAN the manifest is
  ignored and `/sw.js` is never registered, because a worker there would only error — `docs/INSTALL.md`
  and `CONTROL_API.md` §1 now document `api.tls_enabled: true` as the path to it, and the default stays
  off. The worker is **network-first** for everything it handles and never touches `/api/`: online the
  browser always gets the current `app.js` (the document is `no-cache` for exactly that reason), and a
  cached `/state` would be a console showing a dog that is not there. `/sw.js` is served from the root
  with `Service-Worker-Allowed: /`, since a worker under `/static/` could not control `/`. The manifest
  and icon were added to `package-data`, because a wheel without them is a console that silently is not
  installable.
- **The console has a light theme**: dark-first and still the default when the OS says nothing, but
  `prefers-color-scheme: light` now selects a light palette and the header's theme button switches
  either way and remembers the choice (`houndmind.theme` in `localStorage`), because a deliberate
  switch must outlive a change of ambient light (#178). The palette is **tokens only**: twenty dark
  literals that had accumulated in component rules (`#2a2013` buttons, `#1b2530` inputs, the dog's
  fills, the log well) became semantic custom properties, so the light block restates values and not
  one component rule. Contrast was checked for the surfaces each token lands on — the accent is the
  case that matters: shipped `--amber` is 1.9:1 on white, so light uses `#9c600f` (5.1:1), with
  `--muted` at 5.6:1 and `--rose`/`--teal`/`--violet` between 5 and 6.5:1. The theme is applied when
  `lib.js` loads, before the first render, so no wrong-palette flash on a slow Pi.
- **The occupancy grid is visible**: `mapping` has kept a hit histogram per cell since P3 and no client
  could see it (#175). `GET /api/v1/map` returns `[ix, iy, hits]` cells plus `cell_size_cm`, `count`
  and `truncated`, in **the mapper's own indices** (`ix` to the dog's left, `iy` forward) so nothing
  re-derives a projection the producer could disagree with. The list is capped at 4000 cells and
  keeps the most-hit ones: `truncated: true` with `count` says the rest is on the device, because an
  empty corner of a truncated map is not unmapped space. `{"map": null}` means no cell has been
  filled, and `grid_enabled` says whether waiting will help. The web app gains a fourteenth panel —
  a canvas renderer with the nose up, the dog at its origin, and intensity by hit count.
- **The head sweep is visible**: `GET /api/v1/state` gained a `scan` summary — `mode`, `timestamp`
  and a bearing count — and `GET /api/v1/scan` returns the reading itself, `{"scan": null}` before the
  first one (#169). The samples are deliberately **not** in the snapshot: a sweep holds one reading
  per angle (up to 181 at `scan_step_deg: 1`) and the snapshot is sent at `api.state_hz` to every
  client, so the summary is what tells a client whether to fetch. The Overview panel draws the sweep
  as a polar plot with the nose up (rings at 50/100/150/200 cm), re-fetching only when the timestamp
  moves; a `three_way` scan has no angles, so its forward/right/left readings are shown as measured
  rather than placed at an angle the server never reported.
- **A routine can be written from the browser**: `POST /api/v1/routines` saves one routine file into
  `settings.routines.dir` — the same directory the runner reads, resolved by one function now
  (`kernel/routine_store.py::routines_dir`, which `behavior/routine_runner.py` also delegates to) —
  judged by the loader's own `check_routine`, so a save it accepts cannot be a file the loader
  refuses (#172). **Creating and replacing are different requests**: an id already on disk is `409`
  unless `?replace=true`, and an id another file declares is always refused, because a second file
  with one id is refused at load. The write is atomic (temp file, then rename) and the directory is
  created on first use. The answer carries `reload_required: true`: the runner reads the directory
  once at start, so a written routine is playable after the next start — making that immediate is
  #196. The Routines panel gains an editor with the loader's own refusals shown inline.
- **A live config change survives the process**: `PATCH /api/v1/config` answered `persisted: false`
  and the edit died with the runtime (#174, #128). It now writes the value into the `settings.jsonc`
  the runtime read — `core/config.py::Config.path`, set by `load_config` — and both happen or neither
  does: the file is written first, then the live table updated. The write is **surgical**: the
  value's bytes are replaced and every comment in the file survives, using a JSONC scanner that
  cannot be fooled by a lookalike key inside a string, inside a comment, or inside an array
  (`services/config_writer.py`). The conflict check is `(mtime, size, digest)` rather than
  `(mtime, size)`, because `0.7` → `0.6` is a same-length edit and an mtime under the filesystem's
  granularity would have let the runtime overwrite exactly the edit the owner's decision (G1) says
  must win: a changed file is `409 conflict` and nothing is applied. A live key that is not *written*
  in the file is refused rather than inserted with a guessed indentation, and the rewritten text is
  proved to load and to say the asked-for value before it replaces anything. `persisted: false` now
  means only one thing: this runtime had no settings file (`Config` built in code).
- **A place can be corrected instead of retyped**: `PATCH /api/v1/places/{id}` changes any of `name`,
  `heading_deg`, `distance_cm` or `anchor`; omitted fields keep their value (#173). Before this, a typo
  in a name or a heading measured wrong meant `DELETE` and `POST`, which threw away `visits` and
  `created_ts`. **The `id` never changes**, including on a rename: goals and the navigator address a
  place by id, so a correction must not move the handle out from under a walk that is already under
  way — `id` in the body is a `400` that says to delete and recreate rather than a field that is
  quietly ignored. Validation is the store's existing document check, so a rename onto an existing
  name comes back as the same `problems[]` a second `POST` returns, and an empty body is a `400`
  instead of a write that changes nothing. `PlaceStore.update` takes the same per-instance write lock
  as `add`/`remove`, and the Places panel gains a Rename button.
- **The log tail is live, and it cannot outvote the dog**: the Logs panel polled `GET /api/v1/logs`
  every few seconds, so a line written between polls appeared late and a burst could only be read by
  asking again (#170). The WebSocket gains a third frame class, `log`: `hello` may carry `"logs": true`
  and a token holding `admin` — the scope `GET /logs` already needs — receives batches of the lines
  written since it connected, read by `services/stream.py::LogTail` from the same file the route reads.
  A token without `admin` keeps its socket and is told `welcome.logs: false`; taking telemetry away
  from a paired phone to punish it for asking about logs would be the wrong trade. The class is
  **droppable**: the newest batch replaces an undelivered one, so a slow client loses lines and never
  its socket — the opposite rule to `event`, and the reason the two are separate classes. The pump
  reads the file only while some subscriber asked for it, `LogTail` publishes whole lines only (a
  half-written record waits for its newline) and restarts at the end of a rotated file, detected by
  the byte at the old offset rather than the inode — a filesystem may hand the replacement the same
  inode, which is how CI caught the tail publishing the fragment `"ted"` — and the panel shows `live`
  when no filter is set and falls back to the filtered poll when one is.
- **The log filter looks past the last page**: the Logs panel filtered the lines it had fetched, so a
  filter that matched nothing recent showed an empty table even when the older line was there (#171).
  `GET /api/v1/logs` now takes `level=` (one of `DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`, anything
  else is a `400` carrying the accepted set) and `contains=` (case-insensitive substring), and applies
  them while walking backwards through the file in 64 KiB chunks — stopping at the first `count`
  matches or at a 4 MiB budget. The response gains `filtered` and `truncated`: `lines: []` with
  `truncated: true` means "no match in the last 4 MiB", which is a different answer from "no match in
  the log" and is now distinguishable. The unfiltered path is still one 64 KiB read from the end, and
  `contains` also matches a traceback's continuation lines, while `level` keeps record lines only.
- **A client can ask what its token may do, before a request fails**: the web app inferred its scopes
  from `403` responses, so the Config, Logs and People panels could only explain a refusal after
  making the call that produced one (#168). `GET /api/v1/whoami` answers with the caller's `device`
  name, `scopes` and `kind` — the same keys as the WebSocket `welcome` frame, from one declaration in
  `ROUTES`, so a panel parses one shape whichever transport delivered it. It requires a token and **no
  particular scope** (a new `ANY_SCOPE` row shape): naming a scope would refuse exactly the caller who
  needs the answer, a token that cannot read state. The console calls it during boot, so the scoped
  controls are explained correctly while the socket is still connecting or down.
- **The HAL says why the sound sensor is unusable, once**: on the bench build, `Pidog` had no `ears`
  attribute, so `hal/vendor.py::_read_sound` raised into an `except` that logged at DEBUG on every
  tick and published `sound_valid: False` with no reason - the checkup printed `detected=None dir=None`
  and a bare `fail` from the vendor constructor (#183). `PidogHAL` now probes for `ears` at `start()`
  and latches the reason on the first read that fails structurally: one WARNING naming the missing
  attribute and the installed `pidog` revision, no per-tick traceback, and every later read returns
  invalid without retrying. A transient bus error still retries at DEBUG as before, because that is
  not the same fault. `hardware_checkup` adds a `[checkup] hint:` line when `sound=False` pointing at
  that warning instead of inventing a diagnosis from a boolean (`docs/TOOLS.md`, `HARDWARE_TEST.md`).
- **The motionless smoke run actually is motionless**: `tools/smoke_test.py` disabled seven modules
  and left `scanning` enabled, so step 3 of the bench ladder swept the head while `HARDWARE_TEST.md`
  promised "nothing can move" - `hal_motors` is a caller of the HAL, not the executor, and
  `navigation/scanning.py` drives the head itself (#184). `MOTIONLESS_MODULES` now includes
  `scanning`, the run prints the set it disabled, and `scan_latest`/`mapping_openings` report
  `SKIPPED` with the reason instead of `MISSING`: a scan needs the head and `mapping` publishes from a
  scan, so neither can exist in this mode, and a run that passed only by asking for impossible keys
  was never a pass. The exit code keys off `sensor_reading` (motionless) or all three
  (`--include-motion`). `main(argv, hal)` takes the HAL like `hardware_checkup` does, so
  `tests/test_smoke_test.py` can build the tool's own module list on `FakeDogHAL` and assert it
  reaches the HAL with no action at all - the claim is now a test rather than a sentence.
- **The web app is a client for the whole control plane, not a third of it**: the bundled app
  (`services/web/`) covered 8 of the 32 routes in `ROUTES`, so routines, places, people, decisions,
  history, modules, config, calibration, logs, pairing and the camera were reachable only by curl.
  It is now thirteen panels over all 32 - a rail, an instrument cluster around a posture avatar that
  reads `actuators`/`decision`, the deadman drawn as a renewing ring on the hold-to-walk pad, a
  supervised one-step control (`speed`/`steps`) for the motion bench, and an event ticker fed by the
  `event` frames. `services/web/app.js` is the entry point, `lib.js` the shared store/API/formatters,
  `panels/*.js` one module per panel; `index.html` and `style.css` are rewritten around dark-first
  tokens with no external asset (the device serves a LAN that may have no internet). The client keeps
  its own ring buffers, so sparklines cost no route. `tests/test_webapp_coverage.py` fails when a
  route is called by no panel and named in no reasoned exclusion, so the gap cannot reopen silently.
  Every panel renders `403` (scope), `503` (module off), `409` (in flight) and `429` from the
  server's own `detail`; `*_valid: false` still renders `—`; a redacted config leaf is never offered
  as an input; `PATCH /config` says `persisted: false` out loud. `ruff` clean, `pytest` 1022 passed /
  2 skipped, `mypy` 96 files (Python 3.14.5, tooling evidence only).
- **The navigator and the watchdog agree about what a stale scan is** (#22): a sweep at the shipped
  settings takes ~2.6 s while `navigation.scan_stale_s` shipped as 0.8 s, so `_scan_open_space`
  rejected every healthy reading and then fell back to `scan_service.latest()` with no timestamp
  check at all - the guard was dead code and the fallback chose the direction. There is now one
  rule, `navigation/scanning.py::scan_freshness_window_s` (`max(floor, 1.5 × the measured sweep)`),
  with `watchdog.scan_timeout_s` as its floor. The watchdog publishes the number it used as
  `scan_stale_after_s`; the navigator prefers that key, falls back to the same rule when the
  watchdog is disabled or has not ticked, and applies the window to the fallback as well - a
  rejected reading is no longer published into `scan_reading`. `navigation.scan_stale_s` is retired,
  so a config that still carries it fails at load with a suggestion rather than being ignored.
  `tests/test_scan_freshness.py` (6 cases), plus the window assertion in `tests/test_watchdog.py`.
- **`POST /api/v1/calibration/run` exists, and it cannot move the dog** (#17): the route was
  reserved rather than stubbed because a remote calibration that sweeps every servo is the most
  dangerous call in the product. Calibration in this tree only reads - servo trim, wall-follow
  distance error, the clearest scan angle, pose confidence - so the route is that read half: scope
  `config`, an allow-list of those four requests (`services/api.py::CALIBRATION_REQUESTS`), `400`
  for anything else and `503` when the runtime does not answer within a second. The safety is
  structural, not ceremonial: there is nothing for a physical confirmation to confirm, and a
  prompt that guards nothing teaches the operator to approve it reflexively. A calibration that
  *does* move servos needs its own route and its own arming step; it cannot dispatch through this
  one. `CalibrationModule` now dedupes on `(request, id)`, so the same reading can be asked for
  twice instead of being a silent no-op for the life of the process, and
  `tests/test_api_routes.py` proves a run leaves `FakeDogHAL.offsets_applied` empty. Writing a trim
  stays a device action (`python -m tools.calibrate_servos --apply`). `docs/CONTROL_API.md` §10,
  `docs/FEATURES_GUIDE.md` §16/§26 and the CHANGELOG follow.
- **No document promises a `houndmind doctor` command** (#23): it never existed, and two places
  still named it. The `pyproject.toml` packaging comment cited it as the B-08 example (it now cites
  `python -m tools.hardware_checkup`, which is the case that actually exercises the `tools*`
  include), and the support bundle's own `README.txt` told the user it "adds file logs (Phase 6)" -
  inside the zip a user is asked to attach to a bug report. That README now says what the bundle
  carries and where file logs actually are (`GET /api/v1/logs`, or
  `python -m tools.collect_support_bundle` on the device), and `tests/test_api_routes.py` asserts it
  stops naming the phantom. Fixed in the same sweep because it is the same class of claim and was
  contradicted by the very page it sat on: `FEATURES_GUIDE.md` §26 listed TLS under "not in v1"
  while §26 documents it and `services/tls.py` ships it.
- **Vilib no longer serves the camera on a port of its own** (#15): `optional/vision.py` called
  `Vilib.display(local=False, web=True)`, which asked the vendor library - not this repository - to
  run an HTTP stream on the Pi 3 path, outside the token gate, outside the audit trail and outside
  the interlock. A grep for `BaseHTTPRequestHandler` could never find it, because the listener lives
  in `vilib`. The argument is now `web=False`: the module republishes `Vilib.img` as `vision_frame`,
  which is what `services/camera.py` reads, so the stream had no consumer here. `local` stays
  `False` - a preview window needs a display a headless runtime does not have, and the capture
  thread `camera_start` owns does not depend on it. `tests/test_no_legacy_http.py` gains a
  source-level guard for the one surface an AST scan cannot reach. What `vilib` does with
  `web=False` is unobservable from the workstation; confirming it on the Pi belongs to the #26
  checklist.
- **The control plane says where it is** (#38): nothing advertised the device, so every client needed
  a hand-entered IP that DHCP could change on the next lease. `services/discovery.py` publishes one
  mDNS record - `houndmind._houndmind._tcp.local`, a `_houndmind._tcp` service with the host, the
  port and a TXT payload of `api_version`/`min_client`/`scheme` - announces it three times, answers
  a query that names it, and withdraws it with a zero TTL on a clean stop. Standard library only, so
  no dependency: `zeroconf` on every install, `lite` included, is not worth a few dozen lines of DNS
  wire format. The record is public information and is built from `plane.meta()`, which
  `tests/test_discovery.py` asserts; a blocked multicast group costs one log line and nothing else.
  `settings.api.discovery_enabled` (default `true`) and `discovery_name` follow, with
  `docs/INSTALL.md` §*Finding the device by name* and the address fallback.
- **A Pi 4 honours `--preset`** (#29): the installer forced `full` on a Pi 4 whatever the flag said,
  so `--preset lite` attempted dlib/opencv/rtabmap the user had just asked to skip. The choice moved
  into `resolve_preset()`: an explicit flag wins on every board, and `auto` keeps the documented
  defaults (`full` on a Pi 4, `lite` elsewhere). `tests/test_installer_preset.py` covers both halves.
- **The installer stops installing flask** (#30): it was a dependency of the four per-feature HTTP
  servers the control plane replaced, and no module imports it. Gone from `scripts/installer_core.py`,
  `requirements.txt` and the `full` extra - the extra because `tests/test_dependency_mirrors.py`
  holds the mirror and the extra to the same package set. The model downloader beside it stays.
- **One board rule, two callers** (#31): `scripts/installer_core.py` kept its own copy of the
  generation regexes, which is how a Pi 5 was installed as a Pi 4. The table now lives in
  `board/rules.py` - stdlib only - which `board/detect.py` imports and the installer loads by path,
  because it runs before the package exists. `tests/test_board_detect.py` keeps the agreement test
  and adds one that fails if a second table reappears in the installer.
- **`/meta` reports the raw device-tree model** (#32): `board: unknown` said only that detection
  failed. `board_model` carries the string verbatim, next to the `board` kind and the `profile`, and
  a support bundle picks it up for free. `docs/CONTROL_API.md` §2 and `tests/test_api_meta.py` follow.
- **The camera routes declare the scope they enforce** (#39): both rows were `None`, which everywhere
  else in `ROUTES` means "public on purpose", while the handlers demanded `state:read` through a
  single-use ticket. `HANDLER_SCOPE` names the second case, `None` keeps one meaning, and the test
  whitelist that used to excuse the camera is gone - replaced by one that proves removing the guard
  would be caught.
- **An exempt module is visible** (#25): `settings.watchdog.ignore_modules` ships as `["api"]`, so a
  wedged control plane was invisible - the one failure the API cannot report. `state.supervisor`
  now carries `exempt: {name: reason}` for the modules the watchdog deliberately will not restart,
  which keeps "exempt on purpose" distinguishable from "healthy" without restarting anything.

- **The architecture tree names every file** (#68): `docs/ARCHITECTURE.md` §2 had drifted from the
  package it documents. `kernel/actions.py` and `kernel/decisions.py` were missing - the half of the
  issue that matters most, since this file is the map a reader uses to decide where a rule belongs -
  and they were restored in `a5b7698` after the issue was filed. What was still absent is fixed
  here: `calibrate_servos.py`, added to `src/tools/` by #151, plus `main.py` and `__main__.py` at the
  package root. The tree now matches `src/houndmind_ai/` entry for entry, so a missing line is a
  real omission rather than a stale diagram.
- **How to stop and restart the runtime is documented** (#76): `docs/INSTALL.md` §Run showed two ways
  to start HoundMind and nothing about stopping it, while `docs/ROUTINES.md` told a user that a
  routine file edited since boot "appears after a restart" — and no document said how. With no
  service unit in the tree, `sudo systemctl restart houndmind` had nothing to restart. The section
  now carries a stop/restart table: `Ctrl-C`, start again, the health route to prove it is alive,
  where the device token lives and how to use it, the port, and one explicit line that no unit
  ships yet and why that is a decision rather than an omission. The routines doc links to it.
- **The LED strip has a `health` source, and the dead writes around it are gone** (#78, #163):
  `safety/sensor_health.py` published `led_request:health` into a source no configuration could
  name, and `behavior/habituation.py` published `led_request:habituation:<stimulus>` — a key family
  the selector's per-source walk can never address — plus a `telemetry:habituation:<stimulus>`
  snapshot nothing read. `health` is now a real source: in the schema's choices, in the shipped
  default order second after `safety`, with `settings.led.health_mode` choosing its effect. The
  module ships disabled, so the default only bites once a user turns it on — and when they do, the
  request carries a monotonic `until_ts` refreshed every tick while a sensor is unhappy and cleared
  when it recovers, so a reachable health colour cannot hold the strip after the problem is gone.
  Habituation keeps one output, `habituation:<stimulus>:habituated`, which `behavior/attention.py`
  reads. `docs/FEATURES_GUIDE.md` §7 and §15, `tests/test_led_manager.py`,
  `tests/test_sensor_health.py` (2 new cases) and `tests/test_habituation_multi.py` follow.
- **`wait` and `steps` reach the HAL on a posture or expression step** (#69): `config/actions.jsonc`
  declared no parameters for either class, and `hal/motors.py` forwarded a payload only for its
  `_PARAM_ACTIONS` set, so `{"action": "stand", "params": {"wait": true}}` was refused by the
  validator - and would have been dropped in silence had it got through. The canon's own worked
  example (section 8.1: `stand {wait: true}`, `stretch {wait: true}`, `wag_tail {steps: 6}`) could
  not be written down at all. Both halves now exist: the catalog declares `wait` for posture and
  expression (plus `steps` on `wag tail`), and the motor module forwards any step whose parameters
  are a subset of the three vendor knobs `speed`/`steps`/`wait`, which `hal/vendor.py::_direct`
  honours for every servo action - so the module keeps no second copy of the catalog to drift
  away from. A step that asks to wait now runs on the motor worker, because blocking on a pose is
  exactly what that worker is for. `tests/test_motor_params.py` (4 cases) plus
  `tests/test_routine.py`, the routine fixtures and `docs/ROUTINES.md` follow the change.
- **A refused routine start is the POST's own `409`** (#72): `POST /api/v1/routines/{id}/run`
  answered `202` before the runner ever saw the request, and the runner wrote its refusal into a
  `routine_rejection` context key nothing read - so a start it declined left the client holding an
  acceptance it could not cancel. The request now carries a `threading.Event` and a `refusal` slot;
  the runner answers on the request and the route waits for it in an executor (the same reason
  `submit()` waits that way), returning `409` with the runner's reason. `routine_rejection` is gone,
  and `services/api.py` covers the wait with a 0.5 s bound, which is two ticks of the shipped loop.
  `docs/CONTROL_API.md` §3 states both answers; `tests/test_api_routines.py` adds the refused start
  and the unanswered one, `tests/test_routine_runner.py` reads the answer off the request.
- **A routine run is stamped from the loop's clock** (#73): `RoutineRun.started_at` came from
  `time.time()` while everything a client compares it against is monotonic - the snapshot's `ts` is
  the loop clock - so `ts - started_at` produced a number in the region of 1.7 billion. The runner
  now stamps `time.monotonic()`, which makes the subtraction correct and removes the caveat
  `docs/CONTROL_API.md` §4 had to carry: `started_at` is a duration, not a wall-clock moment.
  `tests/test_routine_runner.py` asserts the stamp sits between two `time.monotonic()` readings and
  is decades away from the wall clock.
- **`nav.confidence` is a number the navigator measured** (#51): `services/state.py` read a
  `confidence` key the producer never wrote, so the field was `null` on every tick on every profile
  - indistinguishable from a build that does not report confidence at all, and it made the
  `confidence` field of the decision record (#44) permanently null too. `navigation/obstacle_avoidance.py`
  already computed the share of its confirm window that agreed on a direction and then dropped it;
  the value now travels with the decision, is `null` only on the paths that decided without a scan,
  and stays distinct from `score` (a ranking value, not a probability). `docs/CONTROL_API.md` §4
  documents the two fields; `tests/test_navigation_confidence.py` (6 cases) pins the measurement and
  both `null` cases.
- **The unused `publish_event_threadsafe` is gone** (#53): `services/stream.py` grew a second
  publish entry point for "another thread (the decision loop)" and never called it - a search of
  `src/`, `tests/` and `docs/` found the definition and nothing else. Left in place it documented
  an intent the code does not have, and read as the safe choice for a module `tick`, which runs on
  the decision thread and would have interleaved with the pump's own writes. The pump is now the
  one stated publish path (`docs/CONTROL_API.md` §5), the dead `_loop` attribute went with it, and
  the `decision` event of #44 already ships that way.
- **An injected `IntentBoard` is no longer replaced** (#58): `act/gateway.py` chose its board with
  `board or IntentBoard(...)`, and `IntentBoard` defines `__len__` - so a caller that passed a
  freshly built, still-empty board had it silently discarded and went on publishing into one
  nobody read. The gateway now tests `is None`. Producers read the board from the context, so no
  device was affected; the trap was a test or a replay tool that holds its own reference and looks
  green. `tests/test_gateway.py` asserts the identity instead of the ring, which is the check the
  old one could not make.
- **The `identity_guard` CI job is removed**: it failed any push or pull request whose commits were
  authored by an account other than the project's own, and it was one of the four required checks on
  `main`. The job and its required status context are both gone, so three job definitions and three
  required contexts remain (`Lint and Test (3.11)`, `Type checks (mypy) (3.11)`, `Packaging build`).
  The Dependabot exemption from #138 existed only so that job would not block a bump pull request,
  and left with it; `.github/dependabot.yml` and its test stay. The authorship rule itself is still
  checked locally - `check_rules.py` W6 warns over the unpushed range, `--audit-history` reports the
  published history, and `.githooks/pre-push` stops a foreign author before the push.
- **One producer for `energy_level`** (#85): the behaviour module and `optional/energy_emotion.py` each
  decayed the same number, applied the same boosts and clamped to the same bounds, under two different
  switches. With both on, the reading decayed twice per tick and the boosts stacked, so the rate
  depended on module order; with one on, the value was whichever ran last. The behaviour module is now
  the only writer - `settings.energy.enabled` is the switch, a stimulus an emotion model does not need
  cannot stall it, and the `boost_obstacle` term moved with it so nothing was lost. `energy_emotion`
  became the consumer it already half was: it derives `energy_speed_hint`, `emotion_state` and the LED
  request from the reading, and with no reading it publishes nothing and says once that
  `settings.energy.enabled` is what produces one. Four new cases in `tests/test_energy_state.py`,
  including "both switched on, one decay per tick"; `config/settings.jsonc` and
  `docs/FEATURES_GUIDE.md` now name the single owner.
- **`led_priority` is gone instead of honoured** (#87): four producers stamped `request["priority"]`
  from their own section's `led_priority` int, and the selector never read it - it walks
  `settings.led.priority` and takes the first live request, so the strip was decided by list order
  while four schema-validated knobs changed nothing. Honouring the ints would have let a mis-set
  `emotion.led_priority: 100` outrank safety, which is the one ordering the contract promises, so the
  four keys and the four reads are removed rather than wired up: the list stays the single lever, as
  the LED manager's own tests already pinned. `config/settings.jsonc`, the schema, and
  `docs/FEATURES_GUIDE.md` section 15 now say so; a config that still carries `led_priority` under
  `safety`, `navigation`, `attention` or `emotion` is reported as an unknown key at load, which is the
  point - it was only ever inert, and now the loader says so.
- **One owner for the cue warning** (#90): the FSM warned about every entry cue missing from the
  advisory `behavior.cue_sounds` list and played it anyway, which was the only signal available when
  it was written. Once the HAL learned to name a sound the vendor cannot find, that second opinion
  became the weaker of two: a custom build with its own effects got a `WARNING` on a healthy device,
  and a genuine typo was reported twice in two wordings. The FSM check is gone - it could only guess -
  and the HAL's report stands alone. `behavior.cue_sounds` stays as documentation of a stock build,
  `config/settings.jsonc` and the schema comment say so, and
  `tests/test_behavior_lifelike.py` now asserts the silence.
- **The Pi 3 vision path publishes frames** (#98): `optional/vision.py` started Vilib, published
  `{"status": "ready"}` and stopped there, so `vision_frame` stayed `None` and every detector behind
  it - `face_recognition`, `semantic_labeler`, and the occupancy `perception` derives from faces - was
  blind for the whole run while both modules reported healthy. The module now republishes the frame
  `Vilib.img` already holds as `vision_frame` + `vision_frame_ts`, once per new frame, which is the
  same contract `vision_pi4.py` publishes, so a consumer cannot tell the paths apart and occupancy can
  still age a frozen camera. `vision_status` becomes `{status, backend, frames}` for both paths; a
  build whose Vilib exposes no frame answers `frames: false` with a `reason` and keeps acting as a
  viewfinder instead of claiming to feed detectors. New `tests/test_optional_vision.py` (4 cases,
  `vilib` stood in through `sys.modules`), `docs/FEATURES_GUIDE.md` sections 17 and 20, and the
  context-key table in `docs/HOUNDMIND_PROGRAMMING_GUIDE.md`. `Vilib.img` is upstream behaviour read
  from SunFounder's own examples, not a device observation: the Pi 3 run is still the evidence this
  needs.
- **A face can be enrolled over the API** (#103): `GET /api/v1/people` reported a roster that nothing
  a client could reach could populate - enrolment existed only as a runtime-context command, so the
  one admin-scoped surface in the API could be read and never actioned. New `POST /api/v1/people`
  (`admin`) takes `{"name": ...}`, publishes the command the module already reads and answers `202`
  with the id the roster will show. Enrolment needs the next tick and exactly one face in frame, so
  the answer is the state a client polls: `GET /people` gains `last_enroll {name, ok, reason, ts}`,
  and every refusal that used to be a `WARNING` on the device - no frame, two faces, a backend that
  cannot enrol - now reaches the client in the module's own words. `400` for a name that slugs to
  nothing, `503` when identity is not running, and a paired phone still cannot enrol.
  `docs/CONTROL_API.md` section 9 documents the round trip, `docs/FEATURES_GUIDE.md` section 20 the
  route, and `tests/test_api_people.py` grows eight cases.
- **The web app's assets carry the version** (#102): `index.html` loaded `/static/app.js` with no
  version and `add_static` sent no `Cache-Control`, so a browser was free to apply heuristic
  freshness and keep an `app.js` from an older release. Once the camera minted its frames through
  `POST /camera/ticket`, that stale file asked with `?token=`, got a `401`, and the pane reported
  "enable a vision module" - a confident and wrong cause. `GET /` now stamps `?v=<package version>`
  into both asset URLs (`services/api.py::_asset_version`; empty in an uninstalled tree, which is
  simply the old bare path) and `/static/` answers `Cache-Control: no-cache` from one
  `on_response_prepare` hook, so a returning browser revalidates instead of trusting its copy.
  `docs/CONTROL_API.md` states the asset contract and `tests/test_api_routes.py` holds it.
- **Documentation sections are links** (#116): `§N` references were plain text, so a reader had to
  find a numbered section by eye and `docs/README.md`'s promise of one index meant less than it
  looked. 272 of them are anchors now - in-page `[§4](#4-context-keys)` and cross-page
  `[§6](pidog/HARDWARE.md#6-what-lives-on-disk)` - each resolved from its own sentence: a bare `§N`
  means the page it is on, a page named on the line (before or after the number) wins, and the
  heading must exist or the reference is left as text. New `tests/test_docs_anchors.py` holds every
  `#anchor` in `docs/` to a heading. It immediately found five links that were already broken and
  they are fixed here: `FEATURES_GUIDE.md` §27 (its heading had been renamed), the three
  `PIDOG_PROGRAMMING_GUIDE.md` contents links (emoji headings, so the hand-written slugs missed),
  and `QUICKSTART.md` §4. Left alone on purpose, and stated rather than guessed: references that
  name a section by title (`§TLS`, `§profiles`), the ones inside code spans or fences, and
  `CONTROL_API.md`'s "(design §6.4)", which points at a design document that is not in `docs/`.
- **Servo trim has a step of our own** (#142): the only way to *save* a trim was the vendor's
  interactive curses script - outside the HAL, outside the interlock, outside any test - while
  `POST /api/v1/calibration/run` stayed reserved. New `python -m tools.calibrate_servos` prints the
  twelve joints in `SERVO_GROUPS` order with the offset the dog has loaded, takes repeatable
  `--set joint=deg` (clamped to ±20) and writes only with `--apply`, through `DogHAL.apply_offsets`:
  merged over the loaded values, never with the vendor's `reset_list`, so saving a trim does not pose
  the dog. A joint the HAL could not read prints `unread` and is never written; a value that does not
  read back after the save exits 1. There is no interactive preview on purpose - that needs a raw
  per-group angle write, which stays out of the runtime's reach. New
  `tests/test_calibrate_servos.py` (8 cases, fake only, no motion), `docs/TOOLS.md` §12, guide §9/§16,
  and `docs/pidog/HARDWARE.md` §6.1 (the vendor key map, `OFFSET_STEP`, `reset_list`, and why
  `servo_zeroing.py` is not a trim).
- **Action pins are proposed instead of discovered** (#138): `.github/workflows/ci.yml` is the only
  workflow and its `uses:` pins were maintained by hand, so nothing proposed a bump until a GitHub
  runtime deprecation broke a run - the annotation on the broken run was the first signal. New
  `.github/dependabot.yml` asks for weekly, grouped `github-actions` updates, and `identity_guard`
  now passes for a `dependabot[bot]` pull request on `pull_request` events only: those commits cannot
  match a human account, so without the exemption no bump pull request could merge the required
  check. Every human commit stays gated, and `.github/CONTRIBUTING.md` states the exemption.
- **Section 4 of the programming guide now holds the keys modules actually use** (#115): 30 context
  keys were set in the tree and absent from the table every module author reads, among them
  `battery_voltage` (three consumers), `sensor_service`, `energy_level`/`energy_speed_hint`,
  `pose_hint`, `health_high_water`, `device_id`/`board_model` and the optional modules' own
  `*_status` dicts. A half-published contract is worse than an unpublished one: a reader concludes
  the key does not exist and writes a second producer. The keys a module keeps for itself are listed
  in a new "internal bookkeeping - not a contract" subsection instead of being silently missing.
- **The install path matches the range and the vendor set it documents** (#113, #114): both wrappers
  accepted only `python3.10`/`python3.11` and preferred the 3.10 that `pip` refuses, so the first
  command in the guide exited 2 on Trixie (3.13) and silently chose 3.10 on a machine that had both.
  They now probe `python3.13`, `python3.12`, `python3.11` in that order, validate a `PYTHON` override
  against the same range, and use it for the venv-mismatch check too. `--robot-hat-branch` defaults
  to `2.5.x` instead of `v2.0` - every page in `docs/pidog/` is verified against 2.5.x, and the v2.0
  tree has no `robot_hat.device` - and the installer probes `from robot_hat import Robot, Pin,
  Ultrasonic, utils, Music, I2C` after installing it, failing with the missing sub-dependency named
  instead of leaving a dog that cannot stand until the first action fails. `docs/INSTALL.md` clones
  `2.5.x` in both places, `docs/pidog/INDEX.md` and `ROBOTHAT.md` describe a pre-2.5 install instead
  of a guide that contradicts itself, and the `QUICKSTART.md`/`TROUBLESHOOTING.md` notes about the
  wrapper are gone.
- **A device tool's exit code can be trusted** (#109, #111): `tools.hardware_checkup` returned 0
  whether a sensor answered or not, so a scripted verify, a gate and the bench checklist all read a
  dead ultrasonic as a pass. It now exits 1 when any of the four sensors did not answer, prints
  `[checkup] sensors: all answered` or `[checkup] no reading from: <names>`, and keeps 0 for "all
  answered" and 2 for "no dog could be opened"; a failed motion step still only reports on stderr.
  `tools.installer_verify` checked for Python 3.10 and merely warned on 3.12+, certifying an
  interpreter `pyproject.toml` refuses and the next `pip install` rejects. Both use the declared range
  now (3.11-3.13); the verifier's copy is held to `scripts/installer_core.py::is_supported_python` and
  to `requires-python` by the new `tests/test_python_support.py`, and `scripts/installer_core.py` no
  longer looks for a verifier under the root `tools/` package that was removed. `docs/TOOLS.md`,
  `docs/HARDWARE_TEST.md`, `docs/QUICKSTART.md` and `docs/TROUBLESHOOTING.md` had recorded all of it
  as known defects and now describe the fixed behaviour.
- **The device token has one owner, and it is the runtime** (#16): `services/auth.py::TokenStore`
  has always written `~/.houndmind/api_token` on first start, but three pages said otherwise —
  `FEATURES_GUIDE.md` claimed the installer pre-created it "(Phase 6)", and that page plus
  `GLOSSARY.md` called it "install-issued". `scripts/installer_core.py` has never referenced the
  file, and it runs steps under `sudo`, so an installer-owned token would land in the wrong home
  or with the wrong owner. `FEATURES_GUIDE.md`, `GLOSSARY.md`, `ARCHITECTURE.md` and
  `HARDWARE_TEST.md` now describe first-start creation, and `tests/test_docs_contract.py` fails if
  the installer claim returns.
- **The checkup is behind the HAL** (#11): `tools/hardware_checkup.py` constructed its own `Pidog()`, so
  the documented device check bypassed the HAL's sensor conditioning, its bus lock and its ownership of
  the dog, could not run against `FakeDogHAL`, and was the last `import pidog` in `src/` outside `hal/`.
  It now opens `PidogHAL` (or an injected `DogHAL`), prints a value only when its validity flag is true
  plus a `[checkup] valid:` verdict line, and issues the motion sequence as `hal.action(...)` in the
  same stand / turn-left / turn-right / head-sweep order behind the same `--skip-motion` gate. New
  `--config` hands `settings.sensors` to the HAL so the readings are the conditioned ones the loop
  sees. `FakeDogHAL.set_sound()` can now express "the sensor answered and heard nothing", which is the
  normal quiet-room state. New `tests/test_hardware_checkup.py` (six cases, fake only, no motion) and
  an AST guard in `tests/test_imports.py` confining `import pidog` to `hal/vendor.py` and
  `optional/voice.py`; `docs/TOOLS.md`, `docs/HARDWARE_TEST.md` and `docs/TROUBLESHOOTING.md` updated.
  Exit codes are unchanged (#109), and the vendor's `-1`/`-2` distance placeholders no longer reach the
  output (#108).
- **Calibration is behind the HAL** (#10): `calibration/workflow.py` read `context["pidog"]`, a raw
  vendor handle `HalModule` published for it alone, so the one workflow that reports user-visible
  servo trim was the one path `FakeDogHAL` could not reach. `DogHAL` gains `read_offsets()` and a
  working `apply_offsets()` — the old helpers called `set_servo_zero` / `get_servo_zero`, which
  `Pidog` does not have, so both directions were silent no-ops on a real dog, `auto_apply_servo_offsets`
  included. Offsets are keyed by joint name in the vendor's list order (`lf_shoulder` … `tail`); a
  write merges over the values already loaded and clamps to ±20 rather than replacing a list with
  zeros, and never passes the vendor's `reset_list` (saving a trim must not pose the dog).
  `context["pidog"]` no longer exists, `calibration/servo_calibration.py` is deleted, and the name
  table lives in `hal/iface.py`. New `tests/test_hal_offsets.py` and
  `tests/test_calibration_workflow.py` cover it on the fake, with no motion. Also: a
  `persist_path` that cannot be created is now logged instead of raising out of the tick. The
  vendor's interactive script is still the only way to *measure* a trim (#142).

- **`docs/` audited end to end**, and seven documents added where a reader had nowhere to go:
  `QUICKSTART.md` (flashed card to running dog, no motion), `REPERTOIRE.md` (all 43 actions with
  class, parameters and buckets — 23 of the names appeared in no page before), `TOOLS.md` (the nine
  device CLIs, their flags, and which can move the dog), `TROUBLESHOOTING.md` (one symptom table
  instead of three competing ones), `GLOSSARY.md`, `SECURITY.md` (token, scopes, tickets, TLS,
  exposure checklist, and how to report a vulnerability) and `BOARD.md` (Pi/HAT support, profile
  resolution, and what each profile actually changes). `docs/README.md` gains a Look-ups table and
  `README.md` gains rows for the hardware test, routines and the new pages.
- **Corrected against the tree**: `settings.habituation.led_color` and `led_priority` were documented
  but exist in no schema and no module — copying them was a load-time error. The vision inference
  scheduler, `preprocessing.normalize` and `preprocessing.mean`/`std` were documented as on and
  ImageNet-normalised while the file ships them off and identity. `loop.tick_hz` is `5` in the base
  file and `10` only through the `pi4`/`pi5` profiles. The README feature table said Calibration was
  enabled (it is `false`) and omitted Habituation and Energy & Emotion; `LOGGING.md` cited
  `services/api.py:210` for `/support-bundle`; `ARCHITECTURE.md` §2 was missing six modules. The
  habituation section now also records that the LED priority list cannot address its namespaced
  request ([#78](https://github.com/seven-lynx/HoundMind/issues/78)).
- **Motion safety in the front door**: `README.md` recommended `python -m tools.hardware_checkup`
  first and mentioned `--skip-motion` second. Left off, that flag is a motion run — it stands the dog,
  turns it both ways and sweeps its head. The read-only form is now the one shown.
- **Rendering**: two reference pages had language-tagged fences inside open blocks
  (`pidog/API-REFERENCE.md` §3 and `pidog/PIDOG-EXPRESSION.md` §2), which rendered their headings as
  code; `INSTALL.md` had a prose line trapped inside a bash block; `LOGGING.md` had no headings at
  all. Fences close, headings exist, and `LOGGING.md` says plainly that the decision JSONL is off by
  default so nobody hunts for a file that is not written.
- **Navigation**: a `## Contents` block on the six longest pages, anchor links in them, and the 249
  `§` references are at least reachable through the page's own contents. `docs/pidog/PATTERNS.md` no
  longer cites three gitignored `.clinerules/` files.
- **`tests/test_docs_contract.py`** holds all of the above from here: a page must declare a `Status:`
  header and appear in an index, its relative links must resolve, its fences must close, it must not
  cite a local-only path, and every `settings.<section>.<field>` it names must exist in
  `config/settings.jsonc` or the schema.
- **Deleted `RELEASE.md`** (fixes #110). It listed the smoke test four times with three different paths
  (two of them wrong), used `v0.1.0` as the tag example against a `vYYYY.MM.DD` scheme, and omitted
  the three-file version bump and the changelog section. The release procedure lives in the phase plan
  and `CHANGELOG.md`; a second, wrong copy is worse than none.
- **Note:** `scripts/install_houndmind.sh` and `.ps1` still accept only `python3.10`/`3.11` and
  prefer 3.10, while `installer_core.py` and `docs/INSTALL.md` support 3.11–3.13 — so a Trixie image
  fails at the first command. Documented as a known defect in `docs/QUICKSTART.md` §4 and
  `docs/TROUBLESHOOTING.md`, not fixed here: it is an installer change, not a doc change.
- **`DELETE /api/v1/people/{id}`** (`admin`): forgets one person — the embeddings, the reference images
  and the trained model, not just the name, because an LBPH model built from images you deleted still
  recognises the person. A `404` on a second call, never a silent success; `503` when no identity module
  is running. `id` is matched by slug against every raw name, so two enrolments that slug alike are one
  delete. With the last person gone the model is removed and LBPH is left untrained: faces are still
  detected, nobody is named. This is the design's *"Deletable"* requirement — see `docs/CONTROL_API.md`
  §9, which also states plainly that thumbnails do not exist and are therefore not removed.
- **Face data moved to `~/.houndmind/face/`** (fixes #104): `settings.face_recognition`'s
  `embeddings_path` and the three `lbph` paths were inside the install tree, where the service user may
  not be able to write and a reinstall takes enrolled people with it. `_resolve_path` now expands `~`
  the way `PlaceStore` does. Notes: an existing `data/face_*` directory is **not** migrated and is no
  longer read — identity has never shipped enabled, so remove it by hand or re-enrol.
- **An identity mutation is safe across threads**: the control plane runs on its own thread
  (`services/module.py:73`), so `optional/face_recognition.py` takes one lock to keep
  `_known_names`/`_known_embeddings` a consistent pair for the detector and to make a forget atomic
  against a frame in flight. Reads snapshot under the lock and never hold it across dlib or cv2.
- **`GET /api/v1/people`** (`admin`): who the dog has been taught, as `[{id, name}]` where `id` is the
  slug of the name — the rule places already follow, so two enrollments under one name are one person.
  Nothing biometric is in the response: no embedding, no dataset image, no box, only the `path` of the
  file the identities live in. `admin` rather than `state:read` because an enrolled face is biometric
  data, and `/meta` deliberately does not advertise the roster since it is unauthenticated. Identity
  ships disabled, so the answer while it is off is `identity.reason` — the module's own
  `disabled_reason` when it has one — and not an empty roster to be misread as "nobody is enrolled".
  `optional/face_recognition.py` publishes it (`identity_roster`) from whichever backend holds the
  names: dlib from its embeddings, OpenCV from its LBPH label map. Enrolment is still a runtime
  command, not a route — filed as #103.
- **The camera takes a ticket, not the device token** (`#18`): `POST /api/v1/camera/ticket` mints a
  single-use, 60-second ticket that `/camera/stream` and `/camera/snapshot` accept as `?ticket=`, and
  `?token=` on those two routes is refused with a `401` that names the replacement. The ticket grants
  `state:read` on one frame and cannot be used as a bearer token anywhere else, so a URL that leaks
  from browser history or an access log no longer carries the credential for `move` and `config`. The
  bundled web app mints one when it starts the stream. **Breaking** for any client that built the old
  URL by hand; clients that set headers are unaffected.
- **TLS is optional, and off** (`#18`): `settings.api.tls_enabled` serves HTTPS on the same port with a
  self-signed certificate generated on first start (hostname plus every local address, 10 years, key
  `0600`, generated only while the feature is already on). `services/tls.py` builds the
  `SSLContext` and shells to `openssl` rather than taking a new dependency; a missing binary or an
  unreadable pair disables the control plane with a message naming the cause instead of failing the
  runtime, so the dog keeps walking without an API. Each client trusts the certificate once —
  `docs/INSTALL.md` §*TLS* has the browser, phone and `curl` steps, and says plainly that an Android
  client rejects a self-signed certificate until it carries its own trust configuration.
  `GET /api/v1/meta` now reports `scheme`.
- **The control plane's exposure is written down** (`#18`): it speaks plaintext HTTP on port 8420, so
  the device token, every command and every camera frame cross the LAN in the clear, and the MJPEG
  route accepts that token in a query string. `docs/CONTROL_API.md` §1, `docs/FEATURES_GUIDE.md` §26
  and the `settings.api.host` comment now say so, and name the three workarounds that exist today:
  `host: "127.0.0.1"` plus an SSH tunnel, a firewall rule, or a TLS-terminating reverse proxy.
- **The action repertoire is classified.** `config/actions.jsonc` gained an `actions` table: one class
  per action (`locomotion`, `posture`, `expression`, `non_motion`), and the class decides which part of
  the interlock's envelope applies. Every name a catalog bucket lists must have a class, or the runtime
  refuses to start and names the action it could not place.
- `GET /api/v1/repertoire`: every action the running device can execute, with its class and the
  parameters it reads — the classification unioned with the HAL's own action list. This is the menu a
  client should render instead of one baked into the app.
- **HAL audio**: `sound(name, volume)` plays one of the dog's built-in effects and
  `speak(text, volume)` uses the vendor's speech path, so a routine can talk without the optional
  `voice` module. Audio runs on its own worker, so a sound never holds up a gait; `FakeDogHAL` records
  both.
- **A missing sound is no longer silent.** The vendor returns `False` for a name that is not in its
  `sounds/` directory and the adapter discarded it, so a typo'd effect and a working one looked
  identical from every surface — `sound()` and `speak()` return `None` either way. The HAL now warns
  once per name (`#81`).
- **Places** (`kernel/place.py`, `kernel/place_store.py`): the named poses a dog can be asked to go
  to. A place is a heading and a distance from a named anchor, with a confidence, a timestamp and a
  visit count — polar, because that is the pose this stack can produce and use. They live in one JSON
  file at `settings.places.path` (`~/.houndmind/places.json`), and loading quarantines entry by entry:
  one bad place does not cost the others, and a write over a partly-refused file copies the previous
  contents to `<path>.bak` first.
- **A dog can now walk to a place.** `navigation/place_navigator.py` turns a `place_request` into
  ordinary motion — orient to the place's heading, then advance its distance one accepted `forward`
  at a time — and stops on arrival, which is the one moment a trip writes: `visits + 1` and a bounded
  confidence nudge (`Place.after_visit`, `PlaceStore.record_visit`). `Source.PLACE = 17` is a slot of
  its own, under `navigation` (20) so an obstacle always wins the tick and over `routine` (15) so a
  goal beats a script; two producers were never put in one slot. Distance is dead reckoning —
  `settings.places.step_cm` per accepted command — because nothing measures travel, and the request
  must confirm the dog is at the anchor (`at_anchor: true`) because nothing can verify that pose.
  No route yet: `POST /api/v1/places` and the rest are the next segment.
- **Occupancy** (`perception/fusion.py`, `behavior/fsm.py`): the fused snapshot now answers "is
  somebody in front of the dog?" with `occupancy`, `occupancy_valid` and `occupancy_frames`, read from
  the `faces` payload a detector publishes. No detector, no frame and a stale frame all read as
  *unknown* — never as an empty room — because the failure that matters is a dropped frame talking
  the dog into believing it is alone. Claiming presence needs `settings.perception.occupancy.min_frames`
  consecutive frames and dropping it needs `release_frames`, so a blink does not flap it. Behaviour
  turns a valid reading into a bias on the `interact` weight in the autonomy draw, decaying over
  `social_decay_s`. It ships dark: `modules.face_recognition` is still `enabled: false`, so with the
  shipped config occupancy is unknown and the bias is inert — enabling presence is a config change,
  not a consequence of updating.
- **A place has an HTTP surface** (`P4 PL5`): `GET /api/v1/places` lists the catalogue and the walk in
  progress, `POST` creates one, `DELETE /{id}` forgets one by id or name, and
  `POST /{id}/go` asks the dog to walk there — which closes a gap that had no entry point at all:
  until now the only writer of `place_request` in the tree was a test. Refusals keep the shapes the
  store already produced: a bad body is `400` with `problems[]`, an unknown handle is `404` with a
  `suggestion`, and a second walk while one is in flight is `409`. A JSON `true` is refused where a
  number is required, and a string is never coerced into one.
- **One store, one lock** (`kernel/place_store.py`): `places.json` now has two writers — an arrival on
  the tick thread, a create or delete on the event loop — so `add`, `remove` and `record_visit` hold a
  lock across their read-modify-write pair, and the navigator publishes its store as `place_store` so
  the routes use that instance rather than building a second one over the same file.
- **Identity stays off a Pi 4** (`tests/test_imports.py`): "a Pi 4 run imports no dlib" is now
  structural rather than inspection. An AST guard fails on any module-scope import of `pidog`,
  `robot_hat`, `vilib`, `dlib`, `cv2` and friends in `hal/` or `optional/` — including one hidden
  inside a `try/except`, which is the shape that loads dlib on a Pi and stays invisible on CI — and a
  `sys.modules` check proves that constructing the runtime loads none of them.
- **A missing wheel is a reason, not silence** (`optional/face_recognition.py`): enrolment and
  detection used to `return` on `ImportError` with nothing logged and nothing reported, so a saved face
  could be a file that was never written. Both now `disable("missing dependency: face_recognition …")`.
  The face payload also carries the **frame's own capture time** (`vision_frame_ts`) instead of the
  detector's tick, which is the value `settings.perception.occupancy` measures staleness against — a
  frozen frame ages out now instead of reading as presence for ever.
- The source of that occupancy is the design's missing half, tracked in `#96`: §5.4 promises a drive
  set (energy, curiosity, social) and only the energy *band* ever landed, so `social` here is a bias
  on an existing weight table rather than a drive.
- `rgb` keeps its `bps` argument, so an LED effect can specify its animation rate instead of silently
  running at the vendor's default.
- `state.actuators.source` and `state.actuators.displaced`: the producer that won the tick, and how
  many intents a higher-priority one overrode. A client that pressed forward can now tell "someone
  else is driving" from "the dog ignored me".
- `state.supervisor`: whether the watchdog is holding motion and why, which modules it asked the
  runtime to restart, and which it has given up on. `docs/CONTROL_API.md` §4 documents both.
- **Board detection** (`src/houndmind_ai/board/detect.py`): the device-tree model is read once at boot
  and classified as `pi4`, `pi5`, `unsupported` or `unknown`. `GET /api/v1/meta` now reports `board`,
  a field the contract has promised since the control plane shipped while nothing ever set it, and
  `profile`, which can differ from the board when `HOUNDMIND_PROFILE` is set.
- `settings.device.device_id` is a real key with a schema entry; it was read by `main.py` and shipped
  nowhere, so `device_id` in `/meta` and in every log record was always the hostname fallback.
- `profiles.pi5`: the same cadence and enablement as `pi4`, with thermal warning thresholds that suit a
  board which idles near 65 °C and throttles at 80 °C. **Unmeasured on hardware** — the values are the
  board's published figures, not a bench result.
- `Source.ROUTINE` (`15`): a routine ranks above idle behaviour and below navigation, so a routine
  yields to whatever is avoiding an obstacle. `MODE_ALLOWED_SOURCES` needed no edit — `idle` and
  `patrol` are `frozenset(Source)`, so the new member is admitted there and excluded from `manual`
  and `rest` by construction. Nothing produces one yet: the runner arrives with the routines phase.

- `GET /api/v1/routines` and `POST /api/v1/routines/{id}/run` (`docs/CONTROL_API.md` §2/§3): what the
  runner loaded — including each refused file with the validator's own reason — and a start that
  publishes one step per tick, optionally as a `dry_run` rehearsal that moves nothing. `409` covers
  both a run in progress and a request still queued for the next tick, `404` suggests the closest id,
  and `503` means no runner is loaded. `GET /meta`'s `capabilities` gains `routines` when one is.

- **Routines run.** `behavior/routine_runner.py` plays a routine from `settings.routines.dir` one
  step per tick through the normal intent path, so the interlock, the obstacle stop and the mode
  gate all apply to it; the first refusal ends the run instead of skipping the step, `dry_run`
  walks the steps without publishing anything, and a broken routine file is skipped by name rather
  than stopping the runtime. Two identical steps are two commands: the runner retires its intent
  between steps, which clears the dedupe memories that would otherwise merge them.
- `settings.routines.dir`: where the routine files live, `~/.houndmind/routines` by default. `~` is
  expanded at startup and a missing directory is an empty list, not an error.
- Routine steps keep the parameters the catalog declares: a `forward` with `speed`/`steps`/`wait`
  now reaches the HAL with them, and a parameterised locomotion step runs on the motor module's own
  worker instead of holding the tick.
- `POST /stop` stopped the motion but not a running routine: the runner published its next step on
  the following tick and the dog walked again. The route now sets `routine_stop`, which the runner
  consumes and ends the run as `stopped` — only when a runner is loaded, so the flag cannot outlive
  the stop and kill the next run.

- `state.routines` in the snapshot and a `routine` socket event: the run the runner is playing,
  step by step, as the same object `GET /api/v1/routines` calls `current`. The event fires only
  when the run moves — a new step, a new state or a veto — never on the tick that republishes
  it, which is the rule P1 set for `decision`. A client that was told `202` can now follow the
  run to its end and see the `veto` that stopped it.

- Twenty routine fixtures in `tests/fixtures/routines/` — one file per rule in `docs/ROUTINES.md` — and
  `tests/test_routine_fixtures.py` to hold them: every `invalid_` file is asserted against the problem it
  is *named* for, and `RoutineStore` loads the directory in place, because it is a legal routines
  directory. The quarantine rule is therefore proved over real files rather than invented ones, and
  `docs/ROUTINES.md` points at the set.
- `behavior.state_expressions`: one expression per state, played **once when the FSM enters it**
  rather than every tick — a head tilt on `alert`, a tail wag on `play`. The beat is applied after the
  cooldown and micro-idle blocks, which both rewrite the tick's action, so entering `idle` could
  otherwise be swallowed by micro-idle (it ships enabled). It is refused with one warning when the
  action is one the repertoire cannot classify, or when it is `locomotion` — the table is not a
  second way to walk the dog — and it is skipped when the state's own action for that tick is a step.
  A misspelled state or entry key is a load-time error, and a state left out has no beat.
- `behavior.state_expressions.<state>.sound`: a state entry can name a sound effect, played on the same
  tick as the beat. The cue **rides the entry command** rather than taking an intent slot of its own,
  so it costs neither the beat nor the step it rides — the gateway resolves one winner per tick, and a
  cue on its own source would have taken that tick. `hal_motors` plays it once per command, strips it
  before the vendor call, and excludes it from the action fingerprint, so a cue can never turn a
  repeat into a second step. `behavior.cue_volume` (ships `60`) sets the volume, `behavior.cue_sounds`
  lists the vendor's twelve effects — advisory, a name outside it is warned once and still played —
  and `quiet_mode` suppresses cues entirely while the beat keeps playing.
- The LED manager's requests gained a lifetime: `{mode, color?, bps?, until_ts?}`. `until_ts` is a
  deadline on the monotonic clock — once it passes, the request stops winning, its key is cleared and
  the next source in `settings.led.priority` takes the strip. A request without `until_ts` stands until
  it is replaced, so nothing that ships today changes behaviour. When the request that owned the strip
  expires and nothing else is live, the strip now returns to `led.default_color` with the new
  `led.idle_mode` (default `breath`) instead of keeping the last expression forever. A request's own
  `color` is honoured (it used to be dropped, `safety/sensor_health.py` was already sending one) and
  `bps` finally reaches the HAL, from the request or from the new `led.bps` map keyed by source.
- `modules.routine_runner` in the shipped config and `docs/ROUTINES.md`, the routine file format as a
  `contract`: keys, `allow_locomotion`, the refusal rules, and one example `check_routine` accepts —
  asserted by `tests/test_docs_routines.py`, so the doc cannot drift into printing a routine the device
  refuses. `docs/README.md` gains its row, and the programming guide the context keys the runner
  publishes (`routine_request`, `routine_report`, `routine_run`, `routine_stop`) and the `routines`
  config section it shipped with.

### Changed
- `PATCH /api/v1/config` says what it does: every response now carries `persisted: false`, and
  §2 of the contract states that the change is process-local and that a restart reloads
  `config/settings.jsonc`. An operator who edited `navigation.safe_distance_cm` from a phone and
  restarted the service used to find the old value back with nothing having warned them (#128).
- `/state` carries four blocks it had the data for and never published: `safety` (`active`,
  `emergency_stop`), `nav.heading_calibrated`, `health.high_water`, and `perf` — the loop's
  `tick_hz_actual`, `tick_ms`, `tick_overrun_ms` and `loop_delay_ms`, which `core/runtime.py` was
  computing every tick and dropping on the floor (#124, #125). The dashboard gains a Loop readout
  and `docs/CONTROL_API.md` §4 documents all four, including which are `null` before the first tick.
- Idle is no longer a constant: `behavior/library.py` draws from the whole bucket with a recency weight
  instead of returning `idle_actions[0]` nineteen times in twenty (#37). Three knobs set it —
  `behavior.action_reuse_cooldown_s` (ships `20`: how long an action stays out of its bucket before it
  fades back in), `behavior.idle_variety_interval_s` (ships `8`: how often `idle` may change at all) and
  `behavior.random_idle_chance` (now `0.6`, checked once per interval, `0` = never — it used to mean
  "draw from the bucket instead of returning the first entry", at `0.05`). `action_cooldown_s` is
  untouched: it holds every behaviour change including a reaction to touch, so it was never the right
  pacer for variety.
- The idle pool opens up when the dog is tired: with an `energy_level` reading below
  `behavior.energy_bias_start` (ships `0.5`), the `rest` actions join `idle` and outrank it, saturating
  at `autonomy_rest_energy_max` (0.35) — `doze off` and `nod lethargy` become reachable while idle,
  where before they needed autonomy to switch the state. Inert with no reading, with the band at `0`,
  and above the band. No high-energy mirror: `idle` and `play` share no action, so it would be config
  that does nothing.
- `POST /api/v1/command` accepts any action classified in `config/actions.jsonc`, not only the twelve
  names in `KNOWN_ACTIONS`. A name nothing classifies is still a `400` with a did-you-mean.
- The interlock judges every class, not only the gaits: `act/gateway.py` returned early for anything
  that was not a locomotion action. Two consequences — a posture or an expression now answers to the
  tilt latch and the battery floor, and every action (`rgb`, `sound` and `head` included) spends its
  deadman, so a stale non-motion command can no longer run late.
- `profile` in `config/settings.jsonc` ships as `auto`: the profile now comes from the board instead of
  being hard-coded. `HOUNDMIND_PROFILE` still wins over the file.
- An unknown profile name is a load-time error with a did-you-mean; it used to be a warning, so a typo
  ran the shipped cadence and looked exactly like success. A profile *resolved* from the board may have
  no overrides — a config with no `profiles` table is legal.
- The installer accepts Python 3.11–3.13, matching `requires-python`, instead of 3.10–3.11. It was
  wrong in both directions: 3.10 is outside the range `pip install` accepts, and 3.12/3.13 were refused
  even though the package declares support for them.

### Fixed
- `PATCH /api/v1/config` stored any value for a live key without running the schema, so
  `{"led.brightness": "high"}` answered `200` and then made `led_manager.tick` raise on every tick
  for the life of the process — the module reported `failed` and no restart cleared it, because the
  bad value stayed in the settings dict (#123). The write is validated against the same section spec
  a config file is loaded against (`validate_settings_section`), a refusal is a `400` carrying
  `invalid[].problems[]` and stores nothing, and `led_manager` reads its brightness through
  `_safe_float` so a hand-edited file cannot do it either.
- A navigation retreat ran once per command and outside the interlock: `obstacle_avoidance` wrote
  `navigation_followup` and nothing retracted it, so `hal_motors` re-ran the same backward-and-turn
  after **every** later command, inline on the 5 Hz loop (the closed-loop turn waits up to
  `orientation.turn_timeout_s`) and past the gateway, the command TTL and every interlock veto
  (#120). The key is retracted as soon as the followup has been handed over, a payload older than
  `movement.followup_ttl_s` (ships `1.0`) is dropped instead of run late, and the sequence travels
  with its step on the motor worker. Routing retreats through the intent board so the interlock
  judges each step is the remaining half, tracked on #26.
- The battery feed was empty end to end: `PidogHAL.read` never filled `SensorSnapshot.battery_v`,
  `SensorReading` had no field to carry it, and nothing published `battery_voltage`, so the
  interlock's low-voltage veto (6.4 V) and the `battery` section of `behavior` were both unreachable
  on hardware while `ARCHITECTURE`, `CONTROL_API` and `FEATURES_GUIDE` all promised them (#119).
  `hal/vendor.py` reads `Pidog.get_battery_voltage` on its own cadence (`sensors.battery_poll_s`,
  ships `2.0`; the read is an ADC transaction on the servo bus), the value survives to `/state` and
  to both consumers, and a reading outside 3-60 V is reported as **no reading** rather than a flat
  pack, so a disconnected sense line cannot veto every motion for the life of the process.
  `battery_percent` stays unpublished: nothing measures state of charge.
- `runtime_tick` was whitelisted into every JSON record (`core/logging_setup.py:15`) and published
  by nobody — the loop set `tick_ts` and never the tick index, so no production line could be matched
  to a tick while three log tests asserted the field by injecting it themselves (#126). The loop sets
  it beside `tick_ts` now, and `docs/LOGGING.md` lists the four fields every record carries.
- The `requirements*.txt` mirrors had drifted from the extras they mirror: `requirements.txt` was
  missing `pyttsx3` and `vosk`, so an install that followed it got a voice stack that could neither
  speak nor listen, and `requirements-dev.txt` carried a bare `ruff` against the exact pin
  `pyproject.toml` keeps on purpose (#127). `tests/test_dependency_mirrors.py` compares both mirrors
  with `pyproject.toml`, so the next drift fails CI instead of a device install.
- `behavior.autonomy_modes` never left `idle`: `_select_autonomy_mode` handed the mode names to a
  registry keyed by `<mode>_behavior`, so `pick_weighted` found no item, returned `None`, and the
  fallback won on every tick — `patrol`, `explore` and `interact` were unreachable through autonomy,
  and `autonomy_weights` plus the `personality` multipliers were dead config for them (#82).
  `BehaviorRegistry.pick_mode` owns that translation now, and `tests/test_personality_bias.py` — which
  registered the bare mode names, the same mistake in a fixture — uses the real ones.
- An empty behaviour bucket raised `IndexError` inside the tick. It falls back to the FSM's own default
  for that bucket (`stand`, `lie`, `forward`, …) now, and a bucket whose actions are all inside their
  reuse cooldown returns the least recently used one rather than nothing.
- The interlock's `unknown_action` veto was unreachable in the runtime: `act/gateway.py` skipped the
  interlock for every action outside `MOTION_ACTIONS`, so the catalog's gestures were not vetoed — they
  were unchecked. Every action is judged now, and a name nothing classifies is refused with a reason.
- The action catalog listed `nod lethargy` twice, as `nod_lethargy` and `nod lethargy`. Both
  canonicalise to the same vendor action, so it was two keys for one behaviour and two chances to
  classify it differently.
- The installer reported a Pi 5 as a Pi 4, and detected a Pi 3 it then tried to install on. It now
  refuses an unsupported board before touching anything and names `v2026.01.18` as the last release
  that ran on one. `tests/test_board_detect.py` holds the installer's copy of the rule and the
  runtime's to the same answers.
- The installer's OpenCV model downloader pointed at a repo-root `tools/` directory deleted with the
  legacy servers, so it had silently done nothing. It resolves `src/tools/` now.
- A classified non-motion command returned `202` and then did nothing: `hal/motors.py` passed an
  empty dict to the HAL, so a `sound` had no effect name and an `rgb` no colour. The actions whose
  parameters are the whole command now reach the HAL verbatim. Locomotion stayed out of that set
  here because `speed`/`steps` would make the HAL block the tick; it landed with the motor worker
  described above.
- `trot` skipped the obstacle stop: the forward family was `{"forward"}` even though `trot` is a
  forward gait. `trot` is a motion action now (so it also counts for the watchdog hold and the
  scan lock) and the sonar gate applies to it.
- The `head` action ignored its `pitch` parameter: `hal/vendor.py` built the target as
  `[yaw, pitch, 0]`, while the vendor unpacks `[yaw, roll, pitch]`, so a non-zero `pitch` rolled
  the head by that angle and the pitch channel stayed at zero. Every caller in the tree sends
  `pitch: 0`, which is why the shipped runtime looked correct — a client using the parameter
  `DogHAL.action` documents got the wrong joint with no error to notice.

- The motor cooldown swallowed commands: a repeat inside `min_action_interval_s` returned without a
  word and the command was never retried, and the dedupe compared action names only, so a step with
  new parameters was treated as the step already running. The key is now the action **and** its
  parameters, an absent command clears it, and a deferred command runs on the first tick after the
  interval — with a counter and one log line that prove it was not lost.
- A refused intent from an internal producer (navigation, behaviour, a routine) appeared in the
  decision record as the tick's intent with no veto: `act/gateway.py::_resolve` recorded refusals for
  clients and for the mode gate only. The record carries the reason now, which is what lets a
  routine stop at the first veto instead of guessing from `motion_verdict`.
- `manual` mode refused `Source.ROUTINE` (`kernel/commands.py`), so a user who started a routine from
  a client watched it die at step one. A routine is the same hand on the wheel, scripted: `manual`
  still excludes navigation and behaviour, and `rest` still excludes routines.
- `settings.voice_assistant.tts` was shipped, documented and schema-validated, and nothing read it:
  `optional/voice.py::_speak` picked an engine by itself, so `backend: "pyttsx3"` still used the
  robot voice and `enabled: false` still spoke (#8). `_speak` now reads the table - `enabled` gates
  every utterance, `auto` keeps the historical vendor-first order, and an explicit `backend`
  disables the other path. A config with no `tts` table keeps the old order rather than going
  silent. `tests/test_voice_tts.py` (6 cases) drives a `voice_text` through `tick`; FEATURES_GUIDE
  section 19 and the `settings.jsonc` comment state the semantics. Wiring was chosen over deleting
  the keys because both engine paths already existed, and `enabled: false` adding speech is the
  worse of the two failures.

### Docs
- `docs/CONTROL_API.md` §2/§3 document `GET /api/v1/repertoire` and the four action classes;
  `docs/FEATURES_GUIDE.md` §2/§7 cover the HAL audio primitives and how to classify a custom action;
  `docs/ARCHITECTURE.md` §4/§5 replace the motion-only interlock table with the class table.

- `docs/BASELINE.md` gains a second addendum: the re-measured counts (416 passed across 56 test files,
  84 source files under `mypy`), and the three items the Pi 5 edition closed — H-06, the installer's
  board mapping, and the installer's Python gate. Its "known gap" paragraph said the installer's
  3.10/3.11 restriction was out of scope; that restriction is what this change removes, so the
  paragraph would have described a tree that no longer exists.
- `docs/PI3_VALIDATION.md` deleted and its still-true rows moved into `docs/INSTALL.md` § "Bench
  checklist". A checklist for a board we no longer support is a second source of truth; the
  replacements are the rows that apply to a Pi 4/5 (scan, stop, watchdog, tilt, logging) plus the
  motion-flag warning on `tools.smoke_test`.
- `docs/INSTALL.md` rewritten around the hardware that actually exists: Pi 4/5 only, Python 3.11–3.13,
  and the Robot HAT **V5** requirement for a Pi 5 (a V4 supplies 5V/3A against the Pi 5's 5V/5A, so the
  board can shut down mid-run). The Python 3.10/pyenv instructions are gone, because 3.10 is outside
  `requires-python` and the docs were telling operators to build an environment `pip install` refuses.
- `docs/ARCHITECTURE.md` §2 and §6 corrected again: `board/` exists now, `pi3` is not the default and
  is not a profile at all, and the resolution rules are written down in the order they apply.
- `README.md`: the primary-features table now lists `Sensor Health`. The module is registered by
  the runtime and ships disabled, but the authoritative default table skipped it, so a reader
  could not tell it existed.
- `docs/README.md`: the documentation index — every file, its status, and who it binds. A file with
  no row in that table is unreachable, so the row is part of the change.
- One schema for all ten remaining docs: a `Status:` line (`contract`, `design`, `reference`,
  `guide`, `runbook`, `index`, `historical`), the existing `Version:` line, and a `Pairs with:` line
  naming the code it describes.
- `docs/ARCHITECTURE.md` corrected against the tree it claims to describe: the package layout
  (`board/`, `android/`, `nav/`, `act/calibration.py` did not exist), the adapter names
  (`PidogHAL`/`FakeDogHAL`, not per-board classes), board profiles as JSON5 `pi3`/`pi4` rather than
  TOML, `/health` versus `/modules`, the nonexistent `--unsafe` flag and `houndmind doctor`, and the
  false claim that safety cannot be disabled in configuration — the interlock cannot, the module
  ships off.
- `docs/CONTROL_API.md` corrected against `services/api.py`: no mDNS address, no
  `POST /calibration/run`, no `command_ack` frame, no `device` object in the snapshot, no
  `capabilities.actions` list, and the event names reduced to the five that are actually published.
  The endpoint table is still parsed by `tests/test_api_routes.py`, so it stays in lockstep with
  `ROUTES`.
- `docs/BASELINE.md` gains an addendum rather than an edit: `requires-python` moved to
  `>=3.11,<3.14`, ruff is pinned and configured, H-12 is fixed by `testpaths`, and the current
  numbers are recorded with the interpreter that produced them.
- `docs/FEATURES_GUIDE.md` renumbered to close the gap at §11 and remove the duplicate §22 and §25;
  voice setup folded into §17; profiles, path planning, disabling and troubleshooting ordered last.
  Every `§` cross-reference in `README.md` and `ROADMAP.md` was checked against the new numbers.
- `docs/HOUNDMIND_PROGRAMMING_GUIDE.md` rewritten around the code: `loop.tick_hz` (not `core.tick_hz`),
  `IntentBoard` instead of the removed `navigation_action`/`behavior_action`, request-driven
  calibration instead of a `--calibrate` flag that does not exist, the commands CI actually runs, and
  the stray closing chat block removed.
- `docs/PIDOG_PROGRAMMING_GUIDE.md` gains a vendor method reference and points at the HoundMind guide
  instead of the deleted `api_reference.md`.
- `docs/LOGGING.md` documents both support bundles — the CLI one carries logs, the HTTP one does not.
- `docs/INSTALL.md` states the installer's Python 3.10–3.11 gate and the `pyproject.toml` range it
  disagrees with, instead of leaving the contradiction silent.

### Removed
- `navigation/local_planner.py` and its three `navigation.*` keys. The module published `local_plan`
  and `mapping_recommendation` and nothing read either; what it computed — `mapping_openings.best_path`
  above a confidence floor, turned into a left/right hint — `obstacle_avoidance._apply_mapping_bias`
  already does on the same data, with a cooldown, a weight and a consumer (#122). It shipped enabled,
  had no test, and carried an unused `_safe_int`, so `/modules` reported a running component that
  produced nothing. Goal-directed walking is `place_navigator`; short-range steering is the avoidance
  module.
- The A* path-planning hook, and the two keys that were supposed to feed it.
  `default_path_planning_hook` read `mapping_state["grid_map"]`, `mapping_state["current_cell"]` and
  `settings["goal"]`; the mapper writes `grid` (a cell map, not a 2-D array), nothing in the tree
  estimates a position, and `goal` was never in the schema — so the hook returned
  `{"path": [], "success": false}` on every tick, its `path_planning` output had no consumer, and
  following `README`/`FEATURES_GUIDE` to set `goal` made the runtime exit at load (#121).
  `path_planning_enabled`, `path_planning_hook`, the `path_planning` context key and the hook are
  gone; `mapping/path_planner.py::astar` stays as a documented library helper with its own tests, and
  goal-directed walking remains `place_navigator`.
- `docs/api_reference.md`, `docs/QUICK_START_PROGRAMMING.md` and `docs/voice_setup_instructions.md`.
  Their content moved into `HOUNDMIND_PROGRAMMING_GUIDE.md` (§4–§6, §1, §14), `FEATURES_GUIDE.md`
  (§17) and `PIDOG_PROGRAMMING_GUIDE.md` (vendor method reference). Four documents described the same
  context keys; two of them were wrong.

### Added
- `services/`: the control plane — one process, one port (8420), one authenticated API (D7).
  REST, WebSocket telemetry, MJPEG and the web app are routes on the same aiohttp application,
  and it runs on its own thread so the decision loop never blocks on a socket. This is what
  B-05 was: there was no way to command the dog from anything but the dog.
- `services/auth.py`: the device token is generated on first start into `~/.houndmind/api_token`
  (0600, never logged, never in the repo), with `state:read` / `move` / `config` / `admin`
  scopes, a single-use 6-digit pairing code for phones, a pairing rate limit, and a bounded
  motion audit recording the reason for every veto (D8, M-13).
- `kernel/commands.py`: `CommandBus`, the bounded, acknowledged hand-off between the control
  plane and the actuator gateway. A full queue answers `429` instead of adding latency to the
  servo bus, and every submitted command gets exactly one verdict back.
- `services/state.py`: the `docs/CONTROL_API.md` §4 snapshot, including the validity flags a
  client must honour — an invalid reading stays `null`, it never becomes a plausible zero.
- `services/stream.py`: WebSocket fan-out at 10 Hz where `state` is a latest value (a slow
  client skips frames) and `event`/`command_ack` are never dropped (a client that cannot keep up
  is disconnected, because losing a veto reason is worse than losing a socket).
- `services/camera.py`: one MJPEG producer, many viewers, per-client frame cap (M-04).
- `services/sessions.py`: client sessions keyed by a token *fingerprint*, so "what did I ask and
  what happened" is answerable without storing a credential.
- `services/module.py`: `ControlPlaneModule` owns the thread, the socket and the shutdown. A
  port already in use disables the module with the reason instead of taking the runtime down.
- `main.build_registry` creates one `CommandBus`, hands it to the gateway and to the API module.
- `docs/CONTROL_API.md` gained `GET /api/v1/history`, and the route table is now asserted against
  the code by `tests/test_api_routes.py`.
- `settings.api`: typed section for host, port, token path, telemetry rate, pairing, queue size,
  ack timeout, link-loss window, client cap and log tail.
- `kernel/state.py`: a lock-protected state store behind `RuntimeContext`. Sensor and scan
  services publish from daemon threads while the loop reads, so the shared mapping now has a
  lock and snapshot reads instead of relying on `dict` operations being individually atomic.
- `kernel/registry.py`: modules are registered with a `Capability`, and asking for the sole
  provider of an exclusive capability (the servo bus) raises instead of guessing.
- `act/gateway.py`: one motion path. The gateway resolves `safety` > `watchdog` > `navigation` >
  `behavior` in a single declared place, sends the winner through the interlock, and publishes
  `motion_command` / `motion_verdict` / `tilt_latched`.
- `kernel/config_schema.py`: config validation is enforced, not advisory. Unknown keys are an
  error with a did-you-mean suggestion.
- `hal/vendor.py`: `PidogHAL`, the vendor-backed `DogHAL`, plus `hal/module.py`: `HalModule` owns
  the dog and publishes it as the context key `hal`. Before this, `hal/sensors.py`,
  `hal/motors.py` and `navigation/scanning.py` each opened their own `Pidog()` and raced over
  one servo bus; the last one to start also won the `pidog_owner` key that decided who closed it.
- `hal/sensors.py`: `SensorService` polls a `DogHAL` instead of a vendor object, and the sensor
  signal conditioning (multi-sample median, outlier rejection, debounce, EMA, IMU low-pass)
  lives in `PidogHAL` next to the reads it belongs to.
- `DogHAL` gained `sample_distance()` (a head scan needs the distance *after* the head moved) and
  `apply_offsets()` (calibration offsets are user data, applied by the owner of the servos).
  `SensorSnapshot` carries `acc`, `gyro` and `sound_detected`, which consumers already read.
- `main.build_registry(config, hal=...)` injects a `DogHAL`; `FakeDogHAL` is now enough to run
  the sensor, scan, LED, head and posture paths, and `tests/test_runtime_tick.py` no longer
  carries a `HARDWARE_MODULES` exclusion list.
- `kernel/config_schema.py`: `settings` is validated section by section. Every section the
  repo ships — `attention`, `balance`, `battery`, `behavior`, `calibration`, `emotion`,
  `energy`, `face_recognition`, `habituation`, `led`, `logging`, `mapping`, `motors`,
  `movement`, `navigation`, `orientation`, `perception`, `performance`, `personality`,
  `quiet_mode`, `safety`, `semantic_labeler`, `sensor_health`, `sensors`, `service_watchdog`,
  `slam_pi4`, `vision_pi4`, `voice_assistant`, `watchdog` — rejects an
  unknown key (with a suggestion) and a value of the wrong type, and profile overrides are
  validated the same way. An unknown *section* is an error too, so `settings.voice` instead of
  `settings.voice_assistant` no longer loads a table nothing reads. Enum-valued keys carry the
  choices the code branches on, and nullable keys say so.
- `settings.performance.runtime_ema_alpha` is a documented key (default `0.2`): the runtime
  read it with a hard-coded fallback but the shipped file never mentioned it.
- `settings.logging.console_level` is an accepted key, so the console can be quieter than the
  file without editing code.

### Changed (continued)
- **One owner for the servo bus.** `PidogHAL` now serialises `read`, `sample_distance`, `action`
  and `stop` on one re-entrant lock. The loop's motors, the scan worker and the attention module
  were three callers of an I2C bus and a vendor action queue that is not thread-safe; two of them
  interleaved is a servo command arriving mid-step. The cost is latency and it is deliberate:
  every caller is a worker, never the decision loop.
- **Head moves no longer block the tick.** Head-following (`hal/motors.py`) and attention
  (`behavior/attention.py`) queue the move (`wait=False`) instead of waiting for the servos to
  finish, and a scan in flight owns the head: nothing else moves it until the sweep is published.
- **A scan no longer blocks the decision loop.** `ScanningModule` submits the sweep to an owned
  worker (`kernel/scheduler.py`) and returns immediately, instead of running nine head moves and
  27 distance samples inside `tick` (~2.6 s against a 200 ms budget, H-01/#13). The service's
  private daemon thread is gone with it: a thread nobody owns cannot be stopped, and `daemon=True`
  with no supervisor entry is the pattern the architecture forbids. `scan_in_flight` is published
  while a sweep is running, and a request that arrives during one is dropped rather than queued —
  its result would be superseded before it started.
- `scan_continuous: false` now means "scan while a motion is being executed". The old flag
  disabled scanning in exactly that case: the continuous thread only started when the flag was
  true, and the tick path only ran when the dog was *not* moving.
- **Internal producers publish typed intents; the four action keys are gone.** `safety_action`,
  `watchdog_action`, `navigation_action` and `behavior_action` are no longer written or read.
  `kernel/intents.py` keeps one slot per `Source`, and an entry expires unless it is refreshed
  within the board's hold window. A producer that wedges or blocks stops the dog instead of
  leaving it walking: the deadman used to protect clients only, because the gateway re-stamped
  whatever it found in those keys on every tick. `motion_cancel` reports every intent a
  higher-priority one displaced, so "the dog ignored me" has an answer in the event stream.
- **A mode now gates every source, not just clients.** `rest` used to veto client motion while
  the behaviour FSM and the navigator kept driving; `GET /state` reported a resting dog that was
  walking. `manual` is now a hand on the wheel (client in, autonomy out) and `rest` allows only
  the watchdog and the system. `stop` passes the mode gate and the interlock: an escape hatch a
  mode can refuse is not an escape hatch.
- Command dedupe compares action, source **and** parameters, so a producer that keeps asking for
  `forward` at a new speed is heard instead of being dropped as the same intent.
- `canonical_action` / `legacy_action` moved to `kernel/commands.py` next to the action
  vocabulary they translate; `act/gateway.py` re-exports them.
- **One watchdog, and recovery is "stop and report".** `safety/service_watchdog.py` is merged into
  `safety/watchdog.py`, which now delegates the restart decision to `kernel/supervisor.py`.
  Recovery no longer poses the dog: `recovery_mode`, `recovery_behavior` and `recovery_action` are
  gone, and a stale reading publishes a `stop` intent through the same gateway and interlock as
  any other command. Candidates are modules that are enabled *and* started — the old list was
  `module_names`, which includes every disabled module, so the stale set was never empty on the
  shipped config and the dog was told to lie down every five seconds (H-03).
- **Restarts back off and eventually give up.** `restart_cooldown_s` is the base delay,
  `restart_backoff_factor` the multiplier, `restart_max_delay_s` the cap, and after `max_restarts`
  the module is reported failed instead of being retried forever. A module that stays up for
  `healthy_after_s` earns a fresh budget.
- **A slow scan is no longer "stale".** The scan staleness window is `max(scan_timeout_s, 1.5 ×
  measured scan duration)`; the shipped sweep takes ~2.6 s and the old fixed window was 0.8 s, so
  a healthy scan was stale by definition (P3-4).
- **`stop` bypasses the motor rate limiter and outranks every source.** A watchdog hold used to be
  able to sit behind a gait for the 200 ms action interval, and a supervisor's stop could lose a
  tick to a higher-priority retreat. `hal/motors.py` skips `min_action_interval_s` for `stop`, and
  `act/gateway.py` ranks a `stop` above any other intent whatever its source.
- **A module that gives up during a restart is no longer marked started.** `core/runtime.py`
  checks `status.enabled` after `start()` and reports the reason instead of putting a module that
  just failed back into the tick list.
- `optional/vision_pi4.py` publishes `vision_frame_jpeg` next to `vision_frame`, and
  `services/camera.py` reads the encoded key. The raw array is still what face recognition, the
  semantic labeler and SLAM consume; encoding once per frame replaces the old encode loop that ran
  once per client. OpenCV is now imported before the backend branch, because the picamera2 path
  needed it to encode and previously skipped every frame when it was absent.
- The gateway accepts `Command` objects from the bus in addition to the legacy context keys. A
  client command can be vetoed by the interlock like any other producer, and each client is told
  the fate of its own command even when a higher-priority producer wins the tick.
- `aiohttp` is a base dependency. It is the only new dependency in this phase; its resident cost
  on a Pi 4 has not been measured yet, which is a Phase 3 device task.
- `mode` is a typed value (`idle`, `patrol`, `manual`, `rest`) published as `runtime_mode`.
  `rest` and `manual` gate every source, not just clients, and `POST /stop` is never refused.
- `hal_motors` executes `motion_command` only; it no longer merges four context keys by `or` and
  deduplicates on the action string, which had made a `forward` from navigation and one from
  behaviour indistinguishable.
- `attention`, `led_manager`, `balance` and `scanning` reach the hardware through `hal.action()`
  instead of grabbing `context["pidog"]` and calling vendor methods themselves. `import pidog` in
  `src/` is now confined to `hal/vendor.py` (plus the optional voice module and the device CLI).
- `calibration/workflow.py` is the one remaining consumer of the raw vendor handle;
  `HalModule` still publishes it as `pidog` so a calibration run behaves as before until the
  wizard is rebuilt.
- `SensorHealthModule` is wired into the runtime (disabled by default, as before).
- Logging reads the keys `config/settings.jsonc` actually ships (`log_level`, `log_file_name`,
  `log_file_backups`, `log_file_max_mb`, `enable_console`, `enable_file`). Previously the
  configured DEBUG level was ignored and rotation was hardcoded to 10 MB.
- Log records carry four whitelisted context fields instead of every key in the runtime context,
  so a log line no longer serialises the whole config, the sensor history and the vendor
  hardware handle.
- The event log JSONL rotates at `logging.event_log_max_mb` (one generation) instead of growing
  until the SD card filled.
- `requires-python` is `>=3.11,<3.14`; Pi 3 support is dropped. `json5` is now a real dependency.
- Ruff is pinned (`0.17.4`) with an explicit rule set.
- `core/config.py` parses JSON5 with `json5` and nothing else. The 60-line comment stripper
  that duplicated it is deleted: it was only there because `json5` used to be optional, and a
  syntax error now names the file it came from instead of a hand-rolled message.
- `core/config.validate_config` is down to the cross-field rules a per-value schema cannot
  express (distance ordering, an interval inside its own bounds, turn speed above walk speed,
  `override_priority` keeping `safety`). The type and range checks it duplicated are gone with
  the schema that enforces them.
- CI runs on every branch and every pull request (`.github/workflows/ci.yml`), not just on
  `main`. Work now lands on one branch per phase and merges into `refactor/resurrection`, so a
  `main`-only trigger meant phase PRs were reviewed with no `ruff`/`pytest`/`mypy` result at
  all. Jobs, order and interpreter are unchanged: this widens the trigger, it does not relax the
  gate.

### Fixed (continued)
- A client command that sat in a tunnel can no longer execute on arrival: the deadman starts
  when the device receives it, and an expired command is refused by the interlock.
- **The placeholder vision inference thread is gone.** `vision_pi4` started a background thread on
  any install that enabled the camera; its whole job was `sleep(0.05)` and `{"result": "ok"}`, and
  it was on by default (M-03, #9). `inference_scheduler_enabled` now ships `false`, starts nothing
  without an `inference_fn`, and reports `vision_inference_status: unconfigured` when it is turned
  on with no model rather than pretending to infer. The scheduler and the preprocessor are kept and
  are what a real model plugs into; the scheduler starts only after a camera opens, so a failed
  camera cannot leave an orphan thread behind.
- Removed the `__main__` demo in `optional/vision_inference_scheduler.py` — the only `print()` in
  `src/houndmind_ai/` (L-03). The remaining prints are `src/tools/` device CLIs, where stdout is
  the interface.

### Removed (continued)
- `safety/service_watchdog.py`, `modules.service_watchdog` and `settings.service_watchdog`. The
  restart policy lives in `kernel/supervisor.py`, driven by `settings.watchdog`.
- `settings.watchdog.recovery_mode`, `recovery_behavior`, `recovery_action`, `restart_modules` and
  `restart_module_cooldown_s`: the watchdog no longer poses the dog, and one backoff replaces two
  cooldowns. An existing file that still sets them now fails to load with a did-you-mean, which is
  the honest outcome — they described behaviour that no longer exists.
- **The four per-feature HTTP servers.** Face recognition on 8088, the vision feed on 8090, voice
  control on 8091 and the telemetry dashboard on 8092 are gone, with their `http` config blocks.
  Three of them bound `0.0.0.0` and answered without any token; `GET /command?action=` on 8091 set
  `behavior_override` and moved the dog without passing the interlock, the deadman or the audit
  log (B-06). The control plane on 8420 replaces all four, behind one token.
- `optional/telemetry_dashboard.py` and `modules.telemetry_dashboard`. Every endpoint it served is
  a control-plane route: `/snapshot` is `/api/v1/state`, the HTML page is the web app, the support
  bundle is `/api/v1/support-bundle`, the camera is `/api/v1/camera/*`. Two things have no v1
  route yet and are documented gaps, not silent losses: the SLAM map/trajectory downloads
  (`slam_map_data` and `slam_trajectory` are still published by `slam_pi4`) and face enrollment by
  URL. Enrollment itself still works — `face_recognition_command` on the runtime context is the
  path the old `/enroll` handler used internally too.
- `tools/generate_auth_token.py` and the root `tools/` directory. The script printed a
  `{telemetry: {auth_token}}` snippet for a section that no longer exists; the token is written by
  `services/auth.py::TokenStore` on first start. Removing it also removes the root `tools/`, which
  shadowed `src/tools` on `sys.path` and broke `python -m tools.*` after a real install (H-05).
- `tools/voice_cli.py`, `tools/face_recognition_cli.py` and `tools/run_telemetry.py`: each existed
  only to talk to one of the deleted ports.
- `optional/wifi_localization.py` and `modules.wifi_localization`. It shelled out to `netsh wlan
  show networks`, which does not exist on Raspberry Pi OS, had no test, and was never registered.
- Eighteen `settings` keys that nothing in `src/`, `tests/` or `src/tools/` read:
  `navigation.enable_dynamic_scan`, `navigation.dynamic_scan_yaw_max_deg`,
  `navigation.scan_debounce_s`, `navigation.scan_smoothing_alpha`,
  `navigation.planner_influence_weight`, `mapping.safe_path_min_length_cells`, and the whole
  `movement` step/speed table except `turn_degrees_per_step`, `speed_normal` and
  `speed_turn_slow|normal|fast` (`gentle_recovery_speed`, `turn_steps_*`, `walk_steps_*`,
  `backup_steps`, `speed_slow`, `speed_fast`, `speed_emergency`, `step_pause_s`). They were
  documented as tuning knobs and changed nothing; the gentle-recovery threshold that does work
  (`navigation.gentle_recovery_stuck_count`, `navigation.gentle_recovery_cooldown_s`) was read
  by the module but missing from the file, and is now shipped.

### Fixed (continued 2)
- `python -m houndmind_ai` no longer dies with `ModuleNotFoundError: cv2` on an install without
  OpenCV, which included the installer's own lite fallback.
- `loop.max_cycles` defaults to `null`; a fresh install used to run for two seconds and exit.
- `src/tools/smoke_test.py` is no longer collected as a test, so the suite can collect at all.
- `src/houndmind_ai/core` has an `__init__.py`; it was an accidental namespace package that
  package discovery could not see by name.
- The built wheel contains `tools/` and `houndmind_ai/core/`, so the documented
  `python -m tools.*` commands work after a real install.
- **Decision records**: one record per tick explaining why the dog did that — the intent that won,
  every intent that lost with its reason (`mode`, `precedence`, or the interlock's own veto), the
  readings the decision used with their validity flags, and a `confidence` that stays `null` rather
  than inventing `0.0`. Published four ways over one object: `GET /api/v1/decisions?limit=50` (the
  last 200 in a bounded ring), `state.decision` in every snapshot, the `decision` WebSocket event
  (sent when the *choice* changes, not on every tick, because that channel is never dropped), and an
  optional JSONL (`logging.decision_log_file_enabled`, off by default — ~9 MB/hour at 10 Hz).
- `state.behavior_state` publishes the FSM's current state, so a decision record can name the state
  the dog was in when it decided.
- `python -m tools.replay_decisions` replays a recorded `logs/houndmind_decisions.jsonl` through the
  real control plane, so the decision feed can be built and reviewed without the dog on the desk.
  `--check` validates a file and serves nothing; `--speed 0` plays it instantly. `DecisionRecord`
  gained `from_dict` — the reader `SCHEMA_VERSION` always implied: an unknown shape is refused by
  name, and a veto without a reason is an error rather than a guess. Replay is read-only and moves
  nothing.

### Notes
- **Upgrading a config.** If `config/settings.jsonc` still has a `settings.<module>.http` block or
  a `telemetry_dashboard` section, the runtime now refuses to start and names the offending path.
  Delete those blocks; nothing in them has an effect any more. `tests/test_no_legacy_http.py`
  keeps the servers deleted rather than relying on review to notice a fifth one.

## [v2026.01.18] - 2026-01-18

### Changed
- Simulation mode (shim/sim) is no longer supported; all features require real PiDog hardware.
- PackMind and CanineCore have been unified into a single system; all features and docs reflect this change.
- Release: bumped version and updated documentation headers to v2026.01.18.
- No functional changes since `v2026.01.16`; this release consolidates docs, metadata, and release notes.
 - Moved developer CLI/tools into a proper package: `src/tools` (removed top-level `tools/` copies). This fixes importability during CI and editable installs.
 - Docs: added troubleshooting and support bundle collection instructions to `docs/INSTALL.md`.
 - Fix: use timezone-aware UTC datetimes in logging and support-bundle metadata to avoid deprecation warnings.

### Notes
- Files updated: `pyproject.toml`, top-level docs and guides (version header updates).
- If you rely on runtime behavior, there were no code changes since the previous release (see v2026.01.16 notes).

## [v2026.01.16] - 2026-01-16

### Added
- Pi4 optional modules: vision feed, face recognition, semantic labeling, SLAM stub, voice assistant enhancements, telemetry dashboard.
- Telemetry performance metrics (FPS, tick latency, CPU/GPU/RAM) and dashboard snapshot integration.
- Pi4 profile overrides with higher tick rates and feature flags.
- Background service watchdog with restart policies (enabled by default, low-impact).
- Install automation and validation helpers plus camera/voice/face CLI tools.

### Changed
- Runtime package renamed from `pidog_ai` to `houndmind_ai` and imports updated.
- Installer flow extended with Pi3/Pi4 presets and dependency verification.
- Docs consolidated and updated across README, install guides, and API reference.
- Default configuration: basic watchdog enabled; safety/throttling features disabled by default for bug testing.

### Notes
- Safety, balance, and health throttling are opt-in via `config/settings.jsonc`.

---

## [v2025.11.04] - 2025-11-04

### Improved
- Guided installer (`scripts/install_houndmind.sh`):
  - I2S audio setup now installs `alsa-utils`, guides reboot after `i2samp.sh`, and adds a dedicated audio test option (lists devices, sets volume, plays a test sound).
  - Header shows Python version and prints clear notes when on 32‑bit OS or Python 3.13 (heavy ML wheels like mediapipe/tflite may be unavailable and are optional).
  - Verify step prints `robot_hat` load path and whether it exports `Robot` to catch mismatched installs early.
  - New “Repair vendor modules” option to remove conflicting pip installs and reinstall Robot HAT (2.5.x), Vilib, and PiDog from vendor sources.

### Docs
- `docs/INSTALL.md`: Added a “Guided installer quick start (Raspberry Pi)” section at the top with exact commands and the recommended menu flow; clarified that mediapipe/tflite warnings on Pi 3B (32‑bit) or Python 3.13 are expected and safe to ignore when using the lite path.
- `README.md`: Added a concise guided installer quick‑start with the recommended menu flow under Install and run.

### Notes
- No behavior or runtime changes; improvements focus on installation reliability and first‑time setup clarity on the Pi.

## [v2025.11.03] - 2025-11-03 - Guided installer launcher, vendor-aligned install docs, and telemetry version sync

### Added
- Guided installer enhancements (`scripts/install_houndmind.sh`):
  - New launcher options to start CanineCore (main/control) and PackMind (with optional `PACKMIND_CONFIG` preset) directly from the menu.
  - One-stop menu: install vendor modules (Robot HAT 2.5.x, Vilib, PiDog), set up I2S audio, run vendor demo, verify imports/I2C, install HoundMind deps for Pi 4/5 (full) or Pi 3B (lite), and launch systems.
- Install guide overhaul (`docs/INSTALL.md`):
  - Linear Raspberry Pi flow with anchors: A0 (OS) → A1 (vendor modules) → A2 (checks/calibration) → A3 (deps per model) → A4 (run systems).
  - Clear separation of CanineCore vs PackMind; added a note that the guided installer can launch either system.
  - Pi 3B OS guidance (32-bit recommended; 64-bit supported with caveats) and vendor steps aligned with SunFounder docs (Robot HAT 2.5.x install.py, Vilib install.py, PiDog setup.py, I2S i2samp.sh).
- Tools: camera/audio helpers referenced from the guide to list devices and probe camera.

### Changed
- Telemetry server (`packmind/runtime/telemetry_server.py`) now reads version from `packmind.__version__` to avoid drift.
- `packmind.__version__` bumped to `2025.11.03` for release consistency.
- README and subsystem docs updated to reflect guided installer launch capability and current doc version.

### Notes
- Remaining file headers that still show 2025.11.01/02 are unchanged modules and will be updated on their next functional change.

## [v2025.11.02] - 2025-11-02 - Pi import robustness, explicit simulator alias, and docs

### Added
- `pidog_sim` package: explicit simulator alias that forces sim mode and re-exports the `pidog` shim. Use `from pidog_sim import Pidog` for examples/tests that must not touch hardware.
 - Telemetry server runner: `src/tools/run_telemetry.py` now starts the FastAPI dashboard using config defaults with `--host/--port` overrides and `--force` to run when disabled.
- Telemetry quickstart: `docs/telemetry_quickstart.md` with install instructions and usage.

### Changed
- `pidog` shim hardened to avoid self-import and to support multiple vendor class name variants (`Pidog`, `PiDog`, `PIDog`, `PIDOG`). On the Pi with the official package installed, the shim now reliably delegates to the real hardware library; otherwise it falls back to the simulator.
- `packmind/orchestrator.py` can be run directly (`python3 packmind/orchestrator.py`) without `PYTHONPATH` tweaks; a small bootstrap adds the repo root to `sys.path` when needed.
- `packmind/__main__.py` added so `python3 -m packmind` starts the orchestrator.
 - `src/tools/caninecore_checkup.py` now prepends the repo root to `sys.path` when run from `src/tools/`, fixing `ModuleNotFoundError: canine_core` on the Pi.
- README updated with a new "Hardware vs Simulator imports: pidog vs pidog_sim" section for clarity.
- Telemetry config flags (`TELEMETRY_ENABLED`, `TELEMETRY_HOST`, `TELEMETRY_PORT`, `TELEMETRY_BASIC_AUTH`) consolidated in `packmind/packmind_config.py`; duplicate `TELEMETRY_ENABLED` key removed from the logging section.

### Notes
- You can still force simulation anywhere with `HOUNDMIND_SIM=1`.
- On the robot, prefer `from pidog import Pidog` (uses real hardware automatically). For explicit sim in docs/tests, use `from pidog_sim import Pidog`.
- Docs: corrected voice setup to use the canonical PyPI name `SpeechRecognition` (import as `speech_recognition`) and added Pi-friendly PyAudio guidance (PortAudio headers + python3-dev, with apt fallback).

## [v2025.11.01] - 2025-11-01 - Desktop Simulation Mode, Lite Face Backend, and Setup Docs

### Added
- `pidog` shim: uses the real hardware package by default on the Pi; provides a safe simulated `Pidog`/`PiDog` when `HOUNDMIND_SIM=1`.
- No-op motion with plausible sensor values for development on desktops.
- Optional noise via `HOUNDMIND_SIM_RANDOM=1`.
- OpenCV Haar-based detection with low-res grayscale frames; optional LBPH identity when `opencv-contrib-python` is installed.
- Configurable via `FACE_BACKEND = "lite"`; uses `FACE_LITE_DATA_DIR` for simple training assets.
- Pi 3B preset now defaults to the lite backend when face recognition is enabled.
- `scripts/train_faces_lite.py` — trains LBPH from `data/faces_lite/<name>/*.jpg`.
 - `src/tools/lite_face_smoke_test.py` — runs the lite backend and logs detections for N seconds.

### Changed
- Added desktop simulation mode instructions and PowerShell/Bash examples.
- Added optional Face Recognition install block with cmake/build-tools note and a pointer to the setup guide; referenced `requirements-lite.txt` for Pi 3B.
- Added quick-start section for the lite face backend (config switch, training CLI, smoke test).
- Documented default vs lite face backends; added usage, training, and smoke test links.
- Added performance notes for Face Recognition on Pi 3B with link to the setup guide.
- Added `FACE_BACKEND` and `FACE_LITE_DATA_DIR` configuration keys.

### Maintenance
- Analyzer hardening and sim-safety:
  - Introduced a `PidogLike` Protocol and extended the pidog shim to align with runtime usage (read_distance, wait_head_done, rgb_strip.set_mode, stop_and_lie, close), reducing false-positive attribute warnings while keeping non-Pi runs safe.
  - Stabilized obstacle avoidance history slicing and recent-movement computations to avoid static analyzer mis-parses.
  - Enhanced audio service: robust float conversion for sound direction data, avoiding brittle casts.
  - Checkup tools and sensors now guard hardware calls with `getattr(...)/callable(...)` to prevent attribute errors on desktops.

### Notes
- See the full pre‑migration history in the original repository for entries prior to 2025‑10‑29.
