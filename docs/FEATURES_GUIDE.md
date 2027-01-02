# HoundMind Features Guide

Status: **reference** — what each module does, its default, and how to turn it off. Not a tutorial.
Pairs with: `config/settings.jsonc` (every default quoted here), `docs/CONTROL_API.md` (the wire
contract), `docs/ARCHITECTURE.md` (why the modules are shaped this way)

Every feature is configured in `config/settings.jsonc`. Simulation mode is not supported: all features
require real PiDog hardware, and `lite` on a workstation imports cleanly but moves nothing.

> **Rule of thumb:** if a feature is misbehaving, set its module `enabled` to `false` and restart.
> [§29](#29-how-to-disable-any-feature) is the procedure; [§30](#30-troubleshooting) is the list of
> things that usually caused it.

Section numbers are stable references — other files cite them. Append, do not renumber.

---

## Contents

**Always on** — these run on a fresh install.

- [§1 Core Runtime](#1-core-runtime) · [§2 HAL: sensors and motors](#2-hal--sensors--motors) ·
  [§3 Perception](#3-perception) · [§4 Scanning](#4-scanning) ·
  [§5 Navigation and obstacle avoidance](#5-navigation--obstacle-avoidance) · [§6 Mapping](#6-mapping)
- [§7 Behavior](#7-behavior) — the biggest section: buckets, entry beats, cues, routines, personality
- [§8 Attention](#8-attention) · [§14 Event logging](#14-event-logging) ·
  [§15 LED manager](#15-led-manager) · [§26 Control plane](#26-control-plane--rest-websocket-camera-web-app) ·
  [§27 Path planning (A*)](#27-path-planning-a-helper) · [§28 Profiles](#28-profiles)

**Off by default, opt-in** — nothing here is running until you enable it.

- [§9 Safety](#9-safety) · [§10 Watchdog](#10-watchdog) · [§11 Sensor health](#11-sensor-health) ·
  [§12 Health monitor](#12-health-monitor) · [§13 Balance](#13-balance) · [§16 Calibration](#16-calibration)
- [§17 Vision (legacy vilib)](#17-vision-legacy-vilib) · [§18 Voice (legacy input)](#18-voice-legacy-input) ·
  [§19 Voice Assistant (Pi4)](#19-voice-assistant-pi4) ·
  [§20 Face recognition (Pi4)](#20-face-recognition-pi4) ·
  [§21 Pi4 vision feed](#21-pi4-vision-feed-pi4) ·
  [§21a Inference scheduler](#21a-vision-inference-scheduler-pi4) ·
  [§21b Preprocessing](#21b-vision-preprocessing-pi4) ·
  [§22 Semantic labeler](#22-semantic-labeler-pi4) · [§23 SLAM](#23-slam-pi4)

**Removed, and how to migrate** — an old config that still names these fails to load.

- [§24 Telemetry dashboard](#24-telemetry-dashboard--removed) ·
  [§25 WiFi localization](#25-wifi-localization--removed)

**Help**

- [§29 How to disable any feature](#29-how-to-disable-any-feature) ·
  [§30 Troubleshooting](#30-troubleshooting) · [`docs/README.md`](README.md) (the doc index)

---

## 1) Core Runtime
**What it does:** Runs the main loop and coordinates all modules.

**How to use:** Start HoundMind from the install venv. For example, activate the venv and run:

```
source .venv/bin/activate
python -m houndmind_ai
```

Or run directly with the venv Python: `.venv/bin/python -m houndmind_ai`.

**How to disable:** Not applicable (core runtime is always required).

---

## 2) HAL — Sensors & Motors
### HAL (`modules.hal`)
**What it does:** Opens the dog and publishes it as the runtime context key `hal`. It is the only
place that imports `pidog`; every other module asks for `hal` and disables itself with a reason
if it is absent. On a workstation or in CI a `FakeDogHAL` is injected instead, so the sensor,
scan, LED, head and posture paths run without hardware.

**Audio and LED primitives:** the HAL owns `sound(name, volume)` (one of the dog's built-in sound
effects), `speak(text, volume)` (the vendor's speech path, so a routine can talk without the optional
`voice` module being enabled) and `rgb(style, color, brightness, bps)`. Audio is dispatched on its own
worker, so a gait never waits for a sound, and `bps` is the LED effect's animation rate — it used to be
dropped, which is why every effect ran at the vendor's default speed. The vendor answers `False` for a
name it cannot find, and the HAL reports that once per name at `WARNING`: before
[#81](https://github.com/seven-lynx/HoundMind/issues/81) a typo'd effect and a working one were
indistinguishable from every surface, because `sound()` returns `None` either way.

**Disable:** `modules.hal.enabled = false` — with it off nothing can move and no sensor is read.

### Sensors (`modules.hal_sensors`)
**What it does:** Polls the HAL at `sensors.poll_hz` and publishes `sensor_reading`, `sensors`,
`sensor_history` and `sensor_health`. The multi-sample distance, debounce, EMA and IMU low-pass
live in the HAL, next to the reads they belong to.

It also publishes `battery_voltage`, which is the key the interlock's low-voltage veto and the
`battery` section of `behavior` both read. The pack is an ADC read on the bus the servos share, so
it is polled at `sensors.battery_poll_s` (ships `2.0`; `0` = every poll) and the last good value is
reported in between. A reading outside 3-60 V is treated as **no reading**, not as a flat pack: a
sense line that is not connected reads near 0 V, and a veto on that would freeze the dog for good.
Nothing measures the pack's state of charge, so `battery_percent` is never published.

**Disable:** `modules.hal_sensors.enabled = false`

### Motors (`modules.hal_motors`)
**What it does:** Executes the one `motion_command` per tick that `motion_gateway` produced after
the interlock, plus the action cooldown, quiet mode, retreat/turn followups and the closed-loop
turn that reads the heading between steps. It performs no vendor call of its own.

A retreat (`navigation_followup`, written by `obstacle_avoidance`) runs **once**, behind the step it
belongs to, on the module's worker rather than the decision loop. It is retracted as soon as it has
been handed over, and one older than `movement.followup_ttl_s` (ships `1.0`) is dropped instead of
executed late: a retreat describes the step that just happened, so a stale one is a wrong step.

Every command also passes the interlock's battery veto: nothing that moves runs below
`movement.min_battery_v`, which ships at `7.6` V and may be **raised** to protect a tired pack — a
value under the compiled floor of `6.4` V (about 3.2 V per cell on the stock 2S pack) is refused at
load, because widening this one is how a dog cooks a servo (#208). The shipped `7.6` V is not a guess:
the bench dog rebooted twice under the eight-leg gait with the pack idle at 7.78 V and 7.85 V and
`get_throttled` latched at `0x50000` (#292), so the default stops a doomed walk instead of leaving it
to whoever is watching.

The floor judges the reading in hand, and a pack can read fine at rest and still collapse the moment
the servos draw: the bench dog held 7.70 V idle and fell to 7.58 V under load (#389). So there is a
second, opt-in rule. `movement.sag_margin_v` ships at `0.0`, which leaves the veto exactly as it was;
raise it and motion is refused when the **lowest** reading of the last two seconds would cross
`min_battery_v` plus that margin, with the refusal naming both numbers (`veto: "sag"`). Two seconds
because the gateway asks the interlock once per tick while a gait runs, so that window holds the rail
under load rather than the idle value; a dip that is over stops vetoing, and an idle dog starts from
nothing. Like the floor it can only tighten the envelope, and the loader caps it at `1.0` V.

**Actuator recovery:** a servo write that raises stops the action queue, pulses the HAT's MCU reset
line (`robot_hat.device.reset_mcu()` on MCURST/GPIO 5) and logs `Motor action failed ... resetting the
servo HAT MCU`, then disables `hal_motors` for the session. A `stop` command and the hardware
emergency stop reset the MCU after halting motion. On an unhandled exception or a failed required
start the runtime still runs its reverse-order shutdown and closes the HAL, which lies the dog down.

**Disable:** `modules.hal_motors.enabled = false`

---

## 3) Perception
**What it does:** Lightweight sensor fusion and obstacle signals.

The fused snapshot is the `perception` context key: `obstacle`, `touch`, `sound`,
`sound_direction`, `distance`, and — since P4 PL3 — occupancy. Every key in it is a measurement, so
every key can fail, and the failed read has to stay distinguishable from a real one.
[`HOUNDMIND_PROGRAMMING_GUIDE.md` §4](HOUNDMIND_PROGRAMMING_GUIDE.md#4-context-keys) documents it
key by key, with the companion flag beside each value; this section covers the occupancy half only.

**Occupancy** answers one question: is somebody in front of the dog? It is read from the `faces`
payload a detector publishes (`modules.face_recognition`, `opencv`/Haar backend — presence, no
biometrics), and it is a *fact*, not a mood: behaviour turns it into a bias, not the other way round.

| Key | Default | Meaning |
|---|---|---|
| `settings.perception.occupancy.max_age_s` | `1.0` | A frame older than this says nothing about now. |
| `settings.perception.occupancy.min_frames` | `3` | Consecutive frames needed to claim somebody is there. |
| `settings.perception.occupancy.release_frames` | `5` | Consecutive empty frames needed to drop the claim. |

`perception` carries it as `occupancy` (`true`/`false`/`null`), `occupancy_valid` and
`occupancy_frames`. Three of those are unknowns on purpose: **no detector, no frame, and a stale
frame all read `occupancy: null` with `occupancy_valid: false`**. A dropped frame is never an empty
room, and an empty room from an unknown start is believed at once, because claiming nobody is there
is not a claim about a person.

**This ships dark.** `modules.face_recognition` is `enabled: false`, so with the shipped config
occupancy is always unknown and the bias below does nothing. Turning presence on is a config change
with its own install cost, not a consequence of the update.

**Social bias** (`settings.behavior`, [§7](#7-behavior)): while occupancy is valid and true, the `interact` weight in
the autonomy draw is multiplied by `social_bias_peak` beside `personality.sociability`, and it decays
over `social_decay_s` when the sight is lost. Only a mode the table already offers can be biased —
`autonomy_modes` has to list `interact`, which the shipped config does.

| Key | Default | Meaning |
|---|---|---|
| `settings.behavior.social_bias_enabled` | `true` | `false` leaves the weight table exactly as it was. |
| `settings.behavior.social_bias_peak` | `2.5` | Multiplier on `interact` at full presence. |
| `settings.behavior.social_decay_s` | `5.0` | How long the interest survives without a reading. |

**Disable:** `modules.perception.enabled = false`

---

## 4) Scanning
**What it does:** Moves head and performs scans for navigation. The scan runs on an owned
background worker (`kernel/scheduler.py`), so a sweep never blocks the decision loop; while one
is in flight `scan_in_flight` is true and a second request is dropped rather than queued.
`scan_continuous: true` scans on a timer; `false` scans only while a motion is being executed.
The measured sweep duration is published as `scan_duration_s`, which the watchdog uses to decide
what "stale" means for this board - and the navigator reads the resulting window from
`scan_stale_after_s`, so a direction is never chosen from a reading the watchdog would not move on
(#22).

**Disable:** `modules.scanning.enabled = false`

---

## 5) Navigation & Obstacle Avoidance
**What it does:** Makes decisions from scans and triggers safe actions.

### Localization tiers

The dog cannot always localize itself, so `navigation/localization.py` publishes the best pose it can
honestly offer and names the reason when that is not the best one available. One key, one ladder:

| Tier | Pose comes from | Falls through to the next when |
|---|---|---|
| `slam` | `slam_pose` — rtabmap, or a LAN/remote backend | the backend is absent or `stub`, the slam module has no heartbeat, the pose is older than `slam_max_age_s`, or its confidence is below `slam_min_confidence` |
| `place` | odometry, re-anchored at a place `place_recognition` recognised from the camera | the fix is older than `place_max_age_s`, or there is no odometry pose to place it on |
| `user` | odometry, re-anchored at the point a human dragged the dog to on the console map (`PUT /map/pose`) | the correction is older than `USER_FIX_MAX_AGE_S` (30 s), the dog has walked far enough from it for the drift confidence to fall past `confidence_floor`, or there is no odometry pose behind it |
| `dead_reckoning` | `navigation/odometry.py`: heading × counted steps | no heading for the steps taken, or the drift confidence decays past `confidence_floor` |
| `reactive` | nothing — sonar and head scan only | never; this is the floor |

`/api/v1/state` carries it as `localization`:

```json
{ "tier": "dead_reckoning", "frame": "odometry",
  "pose": { "x": 118.4, "y": -32.0, "yaw_deg": 92.5 },
  "confidence": 0.94, "age_s": 6.2, "reason": "no SLAM backend (stub)" }
```

- **`pose` is `null` at `reactive`**, and that is the point: a client must see "I do not know where I
  am", never a zero it can mistake for a position.
- **`frame` says which coordinates those are.** `odometry` is centimetres from where the pose was
  reset; `slam` is whatever the backend uses (rtabmap reports metres). The two are never mixed in
  one key without saying which it is.
- **`reason` is why the tier is not higher**, so "it drifted" and "it fell back" are distinguishable
  without reading logs. Every change of tier also publishes a `localization_event` once.
- **`backend: "stub"` is not the `slam` tier.** The stub integrates the gyro and publishes a pose
  that never leaves the origin; `docs/FEATURES_GUIDE.md` [§23](#23-slam-pi4) says not to build a
  navigation feature on it, so it is reported as nothing rather than promoted.
- **Dead reckoning expires by design.** No wheel encoders, and `step_cm` is a calibrated guess
  (`odometry.step_cm`, default 25 cm), so confidence falls with the metres walked and the seconds
  since an absolute fix. An absolute fix resets it. When it reaches `confidence_floor` the pose is
  withdrawn and the dog reports `reactive`.
- **`place` is an absolute fix from a camera, not from a map.** `navigation/place_recognition.py`
  scores the latest `vision_frame` against the views a person taught (`perception/place_views.py`:
  a 32×24 thumbnail, ORB keypoints and descriptors, one `views.json` per directory). Two consecutive
  frames naming the same place set `odometry_reset`, which re-anchors the origin at that place, and
  `localization` reports `place` with the place id as `reason` — so "you are in the kitchen" is a
  tier a client can render, and it outranks dead reckoning because the drift clock starts again.
  One frame alone changes nothing; a frame that matched weakly publishes `place_match` with
  `valid: false` and the score that lost, because "no idea, best 0.31" is a state worth showing.

### The room the dog is in

`navigation/room_context.py` turns the pose into the question a person actually asks of it: which room.
It reads the pose `localization` published that tick, swaps the runtime point `(forward_cm, left_cm)` into
the frame the rooms are drawn in — `mapping/home_map.py::runtime_point_to_document`, the one place that
swap is written (#347) — and publishes `current_room`, which `/state` carries as `room`:

```json
{ "id": "kitchen", "name": "Kitchen", "valid": true, "source": "odometry", "reason": null }
```

`source` is not decoration: "you are in the Kitchen" from a position a human confirmed, from a room a
camera recognised and from heading × counted steps are three different claims, and a consumer that will
act on the room has to know which one it was given.

| `source` | The pose it came from | Localization tier |
|---|---|---|
| `user_pose` | the point a human confirmed on the console map | `user` |
| `place` | a place `place_recognition` matched from the camera | `place` |
| `odometry` | heading × counted steps — a `slam` pose is folded in here, because it is a measurement too rather than a confirmed fix | `dead_reckoning`, `slam` |

`valid: false` always carries a `reason`, and they are four different answers rather than one shrug:

| `reason` | What it means |
|---|---|
| `no_pose` | `localization` is `reactive` or published no usable pose; a pose missing a coordinate is not a pose at the origin |
| `pose_frame:slam` | the pose is in SLAM's own coordinates (rtabmap reports metres), not centimetres from the odometry origin, so it cannot be tested against a drawing measured in centimetres. Named rather than converted: a unit guess is a confident wrong room |
| `no_rooms` | the home map names no room — an empty map is not "outside every room" |
| `outside_every_room` | a good pose that no drawn room contains |

- **Rooms may overlap, and the map is not a partition.** The first room in document order wins, the same
  rule the keep-out check follows, so a doorway alcove drawn inside a hall answers with the room drawn
  first rather than an error.
- **`keep_out` does not filter this.** A room the dog must stay out of is still the room it is standing
  in; `room` says where it is, and the keep-out refusal stays a separate rule about walking.
- **Nothing here moves the dog.** It reads the pose and the drawing, and publishes a name.

**Disable:** `modules.room_context.enabled = false` (then `/state.room` stays `null`).

### Measuring the stride

`step_cm` shipped as 25 cm for a dog about 25 cm long, and the vendor reference itself lists how far
one gait cycle travels as unknown (#285). One `forward` command is **one gait cycle**
(`hal/vendor.py:573`), so the constant is centimetres per cycle — measure it, do not guess it:

```bash
python -m tools.step_calibrate --confirm-clearance --surface hardwood
```

It walks toward a wall, samples the ultrasonic each cycle, fits distance against cycles and prints a
`surface_step_cm` block. Every step passes the runtime's own interlock (battery floor, tilt latch,
obstacle rule, speed clamp); a veto ends the run and is reported rather than retried. It stops at
`--stop-at` (45 cm by default), and a run whose heading drifted more than 5° is **rejected, not
averaged in**. Nothing writes `config/settings.jsonc` for you: paste the block it prints.

Two things the first device attempts taught (2026-11-18, #292): **measure the run-up to the sensor
face, not the tail** — the ultrasonic sits ~20 cm forward of the body, so a dog marked "100 cm" from
behind read 80.2 cm — and **charge the pack first**. The interlock's 6.4 V veto protects the servos,
not the Pi: two walks on a 7.78-7.85 V pack rebooted the board mid-gait. The tool therefore refuses to
walk below `--min-volts` (7.9 V) and abandons a run whose pack sags under it. `--measure head-zero`
prints the pack voltage and the distance before anything walks.

The result is per surface, because a carpet eats a stride that hardwood does not. `odometry.surface`
names the floor the dog is on and `odometry.surface_step_cm` holds the measured values; the published
pose carries `step_cm_source` — `"assumed"` or `"measured:<surface>"` — so a client can tell a
measured constant from a guess, and a place anchor taught under one is not silently re-scaled by the
other. The Map console's surface picker is one way that name is written: picking a surface sends
`PUT /api/v1/map/surface`, and the runtime persists it as `odometry.surface` (see
`docs/WEBAPP_GUIDE.md`); editing the key by hand does the same thing, with the same fallback to
`step_cm` when the surface has no measured value.

`--apply` is the clamped second step (#300). It takes the run's cycles, refuses fewer than five, refuses
cycles more than 10 % apart, and then never moves the constant by more than **20 %** in one go — so a
single bad run cannot rescale every place anchor in the file at once. It prints the value and the exact
`surface_step_cm` line; it still does not edit your config, because the config is comment-rich user
data and a tool that rewrites it takes the comments with it.

**The dog audits its own stride while it walks.** `navigation/odometry.py` compares every forward step
with the sonar when the reading is valid and within 250 cm: the distance the wall loses is the distance
the dog gained. The comparison is published as `odometry.audit` (`predicted_cm`, `actual_cm`, `ratio`,
`surface`) and lands in the event log as `odometry_audit`, so a walk in the front room produces evidence
about the constant without a calibration run. **Nothing is applied automatically** — the audit is a
record, and `--apply` is the only path from evidence to a constant. A step whose reading never moved,
never arrived, or arrived past 3 s is dropped rather than recorded as zero travel: a blocked gait is not
a measurement of a stride.

| Key | Default | Meaning |
|---|---|---|
| `settings.odometry.step_cm` | `25.0` | Centimetres per issued linear command — the assumed value, used when the surface has no measured entry |
| `settings.odometry.surface` | `""` | The floor the dog is on (`hardwood`, `carpet`, …). Empty means "no surface chosen" |
| `settings.odometry.surface_step_cm` | `{}` | Measured cm per cycle, per surface, from `tools.step_calibrate`; wins over `step_cm` |
| `settings.odometry.track_backward` | `true` | Count `backward` as a signed step |
| `settings.localization.slam_max_age_s` | `2.0` | A SLAM pose older than this is not believed |
| `settings.localization.slam_min_confidence` | `0.2` | ...nor one whose own confidence is below this |
| `settings.localization.dead_reckoning_scale_m` | `10.0` | Metres walked before dead reckoning reaches zero confidence |
| `settings.localization.dead_reckoning_horizon_s` | `120.0` | Seconds since the last fix before it reaches zero |
| `settings.localization.confidence_floor` | `0.15` | Below this the pose is withdrawn |
| `settings.localization.place_max_age_s` | `30.0` | How long a confirmed place match keeps the `place` tier |
| `settings.place_recognition.views_dir` | `~/.houndmind/places/views` | Where the taught views live (one `views.json` per directory) |
| `settings.place_recognition.min_score` | `0.45` | Below this share of matched descriptors the answer is "no idea", with the score attached |
| `settings.place_recognition.confirm_frames` | `2` | Consecutive frames that must name the same place before the pose is corrected |
| `settings.place_recognition.interval_s` | `1.0` | At most one frame is scored per this many seconds |

**Disable:** `modules.navigation.enabled = false` (the navigator),
`modules.localization.enabled = false` (the tier selection), `modules.odometry.enabled = false`
(the step counter), `modules.place_recognition.enabled = false` (the camera match — it ships off).

---

## 6) Mapping
**What it does:** Analyzes scan openings, keeps a hit-histogram occupancy grid, and saves a home map
that the next start loads back.

**Disable:** `modules.mapping.enabled = false`

### What is saved, and what is read back

The map is a versioned JSON document (`mapping/home_map.py`). Since v2 it carries the **grid**, the
last sweep and a window of samples — the grid is the map, the samples are the log around it. Since **v3**
the sections a person draws also include `objects` (furniture as a rectangle against a wall) and `joints`
(two rooms joined through a doorway they share, below); a document written before either key
reads both as an empty list rather than being refused.

| Key | Default | Meaning |
|---|---|---|
| `settings.mapping.home_map_enabled` | `false` | Write a snapshot every `home_map_save_interval_s`, and once at stop. |
| `settings.mapping.home_map_path` | `data/home_map.json` | Where it is written, relative to the repo root. |
| `settings.mapping.home_map_load_path` | `""` | What is loaded at start. Empty means load nothing: a map recorded in somebody else's room is worse than no map. |
| `settings.mapping.home_map_max_cells` | `20000` | Cap on cells written and read. `0` disables it; the strongest hits are kept and `meta.cells_truncated` says so. |
| `settings.mapping.home_map_max_samples` | `500` | How many per-tick samples ride along. `0` means no cap. |

A file written before v2 has no grid and still loads — samples only, with a note saying so. A file
from a **newer** version is refused by name rather than guessed at, and a corrupt one becomes "no map,
here is why", never an empty room. Writes are atomic (temp file, then replace), so a brownout costs
the last snapshot rather than the whole map.

The sections a **person** owns ride in the same document — `walls`, `openings`, `rooms`, `surfaces`,
`places`, `objects`, `joints` and `dog` (`mapping/home_map.py::USER_SECTIONS`). The console writes them
through `PUT /map`, and every scan save carries them forward, so a 30-second snapshot never erases a wall
someone drew or a pin someone taught. `places` is the pin layer (M7): `{id, name, x_cm, y_cm, heading_deg,
uncertainty_cm}` in the document frame, with `id` naming the catalogue entry the spot was taught as —
the place is what the dog can be sent to, the pin is where it is drawn, and the picture comes from
`GET /places` by that id.

An `objects` entry is furniture standing against a drawn wall (H3):
`{id, wall_id, start_cm, width_cm, depth_cm, kind, source}` — a rectangle rather than a freehand polygon,
so a planner can use it. `start_cm` is measured from the wall's `a` end, `width_cm` runs along the wall
and `depth_cm` out from it. `kind` is a closed vocabulary (`cabinet`, `counter`, `sofa`, `table`,
`shelf`, `other`), and the validator refuses a rectangle that runs past its wall or names a wall no
drawing answers, putting the number that did not fit in `problems[]`. Nothing on the device consumes an
object yet, deliberately.

A `joints` entry is two rooms joined through a doorway they share (H7):
`{id, a_room, a_opening, b_room, b_opening, transform}`. The two openings name drawn `openings` entries,
one cut into a wall of each room's drawing, and `transform` places `b_room` in `a_room`'s frame as
`{translate_cm: [x, y], rotation_deg}`, in the document frame — `rotation_deg` may be left out for a
translation-only join, and an unreadable one is refused rather than read as zero. The chain of joins
resolves every room it reaches to **one home frame**, and the root is the room no join places: its
drawing *is* the home frame, which is all a join can honestly assume when the two rooms were drawn apart
(`mapping/home_map.py::resolve_room_frames`; `tools.map_inspect` prints the chain room by room). A join
that names a doorway or a room no drawing answers, or joins a room to itself, is refused in `problems[]`
by that name. When the two drawings disagree about the length of the wall their doorway is cut into by
more than 5 %, the join is **reported** in `notes[]` with both lengths and neither drawing is rewritten —
the map is the user's, the same reason the scale audit reports rather than rescales. Nothing on the
device consumes a join yet. The console's **Join** mode proposes a joint from two drawn doorways
(`POST /map/join/propose`, `mapping/home_map.py::propose_joint`) and confirms it into `joints` on
**Save to device**; a proposal seats `b_room` across the shared doorway from `a_room`.

A room also carries the two numbers a person typed when they drew it, as `rooms[].size_cm`
(`{width_cm, depth_cm}`, document frame). The key is **absent** on a room nobody measured rather
than zero, and `meta.scale_source` states whether the document as a whole has a real dimension —
`"user"` when at least one room does, `"unmeasured"` otherwise. One measured room does not measure
the rest, so a per-room question reads the room. Nothing on the device consumes a size yet,
deliberately: a dimension the dog has not confirmed is a note on the drawing, not a scale the
planner may use. The console labels the unmeasured case instead of refusing the save —
`scale: not measured - run the room to measure it`. A room drawn as an odd polygon can supply the
same `size_cm` from two reference points and one typed distance: the typed/drawn ratio scales the
polygon's drawn extent (H8).

### The stride, measured inside a room (H4)

`settings.odometry.step_cm` is a **guess** — 25 cm for a body about 25 cm long (#285) — and every
place anchor and every centimetre of the map inherits it. `tools/step_calibrate.py` measures the real
number by walking into a wall; `mapping/room_scale.py` measures it by walking inside a room someone
drew, where the walls are already there, with no tape measure and no dimension the user has to
supply. It is a **library**, not a module: nothing ticks it, nothing is registered, and no runtime key
is published by it yet.

Two modes, and the room decides which one:

- **Confirm** — the room carries `size_cm`, so the drawing is in real centimetres and the distance
  from the pose to the wall it ranges is a *drawn* number. The mode compares that with the ranged
  distance, and the factor between the two is how short or long the assumed stride is.
- **Discover** — no dimension exists, so the drawing's numbers are not centimetres and nothing reads
  them as such. The dog differences its own ranges along one wall instead: the range it lost per
  dead-reckoned centimetre travelled *is* the ratio between the true stride and the assumed one. The
  drawing is still used — it says which wall was ranged and how much of the outline was covered — but
  never how long anything is.

The sufficiency table is the contract, and every row is published in `scale_progress` so a console
can show how far along a run is:

| Constant | Value | Meaning |
|---|---|---|
| `SCALE_MIN_RANGES` | `12` | Accepted ranges before a value is named. One echo is noise, and the planner already treats two hits in a cell as "a thing". |
| `SCALE_MIN_SPREAD_CM` | `150` | How far apart the ranged positions must be; closer than this cannot separate a 10 % error from echo noise. |
| `SCALE_MIN_EDGES_RANGED` | `2` | Walls that fitted a ratio. One wall gives a ratio, not a scale — any single range fits any stride. |
| `SCALE_MIN_PERIMETER_COVERAGE` | `0.8` | Share of the drawn perimeter observed. A wall nobody ranged is unproven. |
| `SCALE_AGREEMENT_PCT` | `5` | How closely the per-wall ratios must agree, in per cent of their median. |
| `SCALE_RUN_CAP_S` | `600` | The run extends itself until the thresholds are met, then stops. |
| `SCALE_RUN_CAP_CM` | `2000` | ...and it cannot walk the house looking for evidence. |

A run that hits a cap **refuses by naming the criterion it missed** — `north edge never ranged;
7/12 ranges; run cap reached: 600 s` — and `step_cm_source` stays `assumed`, because a guessed scale
is never applied. Applying a value is a separate step a person takes, and the gate is one gate:
`navigation/odometry.py::apply_step_value` asks for at least five samples, refuses a set that spreads
more than 10 %, and never moves the constant by more than 20 % in one apply — the policy
`tools/step_calibrate.py --apply` has always used, now shared rather than copied. Nothing writes
`config/settings.jsonc`: the clamped number is printed for a human to paste. The run on the dog, the
`scale_progress` on the wire and the console that draws it are the next segments.

### The room run, offline half (H6)

`mapping/room_run.py` is the join between that meter and the keep-in gate. `RoomRun` is the pure
controller: it refuses a run with no drawn region (`no_region`), asks `step_inside_region` for the
forward/left/right stride (`step_leaves_region`, and `region_edge` when no heading has a legal
forward), tags every sweep sample `in_region` while counting `samples_outside_region` **without**
feeding those samples to the meter, and reports `step_cm_source: measured:<surface>` only from a
measured verdict (otherwise `assumed` and the named refusal). `RoomRunModule` is the runtime join: it
accepts `room_run_request` from `POST /map/room/run`, needs a confirmed (`user`) pose, re-anchors
odometry at it (`pose_reset`), publishes forward/turn as `Source.ROOM_RUN` (18), holds an outside
pose with `stop` at `Source.SYSTEM` marked `paused_outside_region` until it is back inside, and
writes `room_run` on `/state` plus one `room_run` record in the event log on finish. It never writes
`config/settings.jsonc`. The owner's run on the dog is still H6's remaining half.

### Export, import, and a plan on the fridge

The Map panel takes the map out of the console and puts it back (M8). **Export JSON** saves the
document `GET /map` publishes — the same shape `PUT /map` accepts, so one file is both a backup and a
floor plan to hand to the next dog's device. **Export PNG** saves the canvas exactly as drawn, legend
and scale bar included, because it is the renderer's own picture rather than a second drawing.
**Import…** reads a JSON document back: its sections are copied in, `meta.rev` is rebased onto this
device's generation (a copy's `rev` would be a `409` that reads as "the map changed since this copy was
read"), and `dog` is not imported — a position that belongs to another dog would become the origin a
taught place is measured from. The imported document is **unsaved work** until **Save to device**
writes it through the same `PUT /map`, which is also why an import cannot grow a second validator. The
sample log is not part of either direction: the wire carries a count, and the device keeps the log it
wrote. `python -m tools.map_inspect <file>` reads an exported copy without a runtime.

When a map loads, `MappingModule.start` publishes `home_map` (the document) and `home_map_status`
(`{loaded, cells, reason, problems, notes}`). The first tick seeds `mapping_state["grid"]` from it; a
grid this process is already building wins, because merging would double every hit the two share.
`python -m tools.map_inspect <file>` prints what a file contains, without a runtime.

### Routing across the map

`mapping/planner.py::plan_route(cells, start_cm, goal_cm, settings, *, region=None, sealed_openings=None)`
turns the grid into a route: a list of `{x_cm, y_cm, clearance_cm}` waypoints, or a refusal that names
itself — `start_unknown` (the pose is off the map or inside an obstacle), `goal_blocked` (the goal is),
`no_path` (a free route does not exist), `goal_outside_region` (the goal is outside the room a walk is
held in) and `route_leaves_region` (the only way there leaves that room). It is a pure function: no
context, no HAL, no mapper instance, so a synthetic grid is the whole test.

Two things about it are worth knowing before trusting a route:

- **A cell below `occupied_hits` is "not known to be blocked", not "clear".** The grid counts hits
  and never records free space, so a route over unscanned ground is a hypothesis the reactive
  navigator still has to survive. That is why every waypoint carries `clearance_cm` — the distance to
  the nearest occupied cell, less half a cell, or `null` when the map holds nothing to measure
  against.
- **Cell keys are `"ix,iy"` with `ix` counting left and `iy` forward**, so `x_cm = iy * cell` and
  `y_cm = ix * cell` (`mapping/mapper.py::cell_centre_cm`). The transpose is inverted in exactly one
  place in the planner and pinned by a test, because a swapped route is a valid-looking walk into the
  wrong room.

| Key | Default | Meaning |
|---|---|---|
| `settings.mapping.occupied_hits` | `2` | Hits that make a cell an obstacle. One echo is noise. |
| `settings.mapping.clearance_cells` | `2` | The room a waypoint would like, in cells. |
| `settings.mapping.clearance_weight` | `2.0` | What A* pays for entering a tighter cell. A preference, never a ban: a doorway is narrow by definition. |

`POST /map/go` is what writes `route_request` (M5), and `POST /map/preview` (M6) plans the same walk
without taking it — which is where a route can be read, and its distance seen, before the dog commits.

**Keep-out is a runtime rule now (#353).** A room the console marked `keep_out` is geometry the runtime
reads (`mapping/rooms.py`): a goal inside one refuses as `goal_in_keep_out`, and a walk that crosses one
refuses as `route_in_keep_out`. The straight run between two waypoints is sampled at 5 cm, because a route
is corners and a corner-only check calls a walk through a room clear. A dog already standing inside a
keep-out room is **not** refused: the room is marked to keep it out, not to imprison it.

**Keep-in asks the same predicate the opposite question (H5).** `region` is a room polygon in the
planner's `(forward_cm, left_cm)` — a drawn room is converted through
`home_map.document_point_to_runtime`, because the frame swap lives in one place (#347) — and a route
planned with one never steps outside it. `sealed_openings` are `(a, b)` point pairs in that frame: **the
door stays open, the plan simply does not use it**, which is how a first run keeps to one doorway while
the next room is still being drawn. Both are *plan* constraints: nothing in `act/gateway.py`, the
interlock or the tilt latch knows a region exists, because a region is user data and a drawing that is
wrong must not become a safety device. The hold is directional too — a walk that **starts** outside the
region is planned unconstrained, so a dog outside can always plan its way back in.

What actually holds an autonomous run is `mapping/rooms.py::step_inside_region(pose, heading_deg,
step_cm, region, margin_cm)`: the pose after one stride, `REGION_MARGIN_CM` (15 cm) clear of the drawn
wall, in the document frame — `plan_route` confines *routes*, and a patrol never asks for one. A step that
moves toward the region is never refused, and a region that is not a polygon gates nothing: the run
refuses to start instead (H6).

### Walking a route

`navigation/route_follower.py` (ships **off**) is the consumer. It takes one `route_request` —
`{"goal_cm": {"x_cm": ..., "y_cm": ...}}` — plans it with `plan_route`, publishes the result as `route`
(waypoints, `index`, `total`, `state`), then walks it one waypoint at a time by publishing ordinary
`Source.ROUTE` intents at priority 19: above a place goal, below the navigator, because a plan must
never outvote an obstacle. The gateway, the interlock and the live sonar judge every step exactly as
they judge a hand.

- **No pose, no route.** Planning from the `reactive` tier is refused as `no_pose`: a route is drawn in
  map coordinates, and a dog that does not know where it is cannot say where along it it stands.
- **Arrival is the pose**, inside `tolerance_cm` of the waypoint — not a step count. The waypoint the
  dog is already standing on is dropped, so `index` means "the next thing to walk to".
- **One look per arrival.** At each arrival the follower reads `place_match` once and records the place
  id on the route. It never re-plans and never moves the dog on the strength of a view: the correction
  belongs to `place_recognition`, which owns the pose.
- **It ends.** `done` at the last waypoint, or `refused` with a reason — `no_pose`, `start_unknown`,
  `goal_blocked`, `no_path` (the planner's), `goal_in_keep_out`, `route_in_keep_out`, `bad_request`,
  `no_board`, `timeout`.

| Key | Default | Meaning |
|---|---|---|
| `settings.route_follower.tolerance_cm` | `12` | How close to a waypoint counts as arrival |
| `settings.route_follower.heading_tolerance_deg` | `20` | Turn first when the bearing is off by more than this |
| `settings.route_follower.timeout_s` | `300` | Abandon a route that has not finished. `0` means never |

### Returning home when the pose degrades

`navigation/home_return.py` (ships **off**) watches the localization tier (#270). Once the dog has
had an absolute fix (`slam`, `place` or `user`), a run of `settings.home_return.demotion_ticks`
consecutive `dead_reckoning` ticks is a sustained demotion, and the module publishes one
`route_request` for home for `navigation/route_follower.py` to plan over the stored map and walk at
`Source.ROUTE` (19): above autonomy's exploration, below a client command, and below the navigator
so a hazard still wins the tick. The request latches until an absolute tier returns, so one episode
asks once; `reactive` has no pose and publishes nothing, and a route already walking is not
replaced. A client command still pre-empts the return because `Source.CLIENT` (30) outranks
`Source.ROUTE` (19). The watch is visible in `/state.home_return` (section 4 of
`docs/CONTROL_API.md`). Enable it with `modules.home_return.enabled: true`; like the follower it
ships off because it can walk the dog.

| Key | Default | Meaning |
|---|---|---|
| `settings.home_return.demotion_ticks` | `10` | Consecutive `dead_reckoning` ticks after an absolute fix before a return-home request is published |
| `settings.home_return.home_x_cm` | `0` | Home, in the planner's `(forward_cm, left_cm)` frame; the map origin by default |
| `settings.home_return.home_y_cm` | `0` | Home's left axis, in the same frame |

### Distance queries

`mapping/mapper.py` exposes three pure helpers over the same robot-centric grid `tick` already
builds, so a range reading can be turned into a distance without a runtime:

- `nearest_wall(grid, point_cm, max_cm)` - how far the nearest recorded cell is, or `None`;
- `landmark_distance(point_cm, landmark_cm)` - straight line to one point;
- `wall_distance(point_cm, start_cm, end_cm)` - to a wall segment, measured to the nearer end when
  the point is past it.

A point is `(forward_cm, left_cm)`, the order the scan conversion uses. `None` from `nearest_wall`
means *no wall this map knows about* inside `max_cm` - "not known", never "clear". Nothing in the
runtime consumes the helpers yet; they exist so a sonar reading can become the absolute fix the
localization ladder needs before it decays.

### Places

A **place** is a named pose the dog can be asked to go to — the kitchen, your bed, the door. Places
are **taught, never inferred**: no scan creates one, because a place the dog invented is a place it
can be confidently wrong about.

| Key | Default | Meaning |
|---|---|---|
| `settings.places.path` | `~/.houndmind/places.json` | One JSON file holding every place. `~` is expanded at startup; a missing file is an empty list, not an error, and nothing creates it on a read. |
| `settings.places.anchor` | `sonar_baseline` | The anchor this run navigates in. A place taught against a different one is refused by name instead of being walked on a stale vector. |
| `settings.places.tolerance_cm` | `15` | Arriving inside this many cm of the stored distance counts as arrived. |
| `settings.places.turn_tolerance_deg` | `8` | How far off the heading the dog may be and still count as facing the place. |
| `settings.places.step_cm` | `25` | Dead reckoning: how far one accepted `forward` is believed to carry the dog. Nothing measures travel, so this is a guess until it is measured on the device. |
| `settings.places.timeout_s` | `120` | Give up after this long. `0` means never. |
| `settings.places.confidence_step` | `0.1` | How much one arrival raises a place's confidence, and one failed approach lowers it. |

Each place is a pose **polar from an anchor** — `heading_deg` and `distance_cm` from a named
`anchor` — with a `confidence` (`null` when nobody has confirmed it yet), `created_ts` and `visits`.
That is what this dog can actually measure: it has a heading and a sonar, and no map coordinates to
spare. Reaching a place is a local sequence (turn to the heading, walk, re-scan, correct), not a
global path plan, which is why the stored pose is a bearing and a range.

- **One bad entry never costs the others.** A heading outside −180..180 or an unreadable number is
  refused by index (`places[2].distance_cm`) and the rest of the file still loads. A file that is not
  JSON at all is one refusal, and its bytes are left untouched for the user to fix.
- **A write cannot destroy a typo.** Before writing over a file that had refused entries, the
  previous contents are copied to `<path>.bak`, and the write itself is a temporary file plus a
  rename, so a power cut leaves the old file or the new one and never half of either.
- **Ids are stable.** A place's id is a slug of its name at creation (`The Kitchen` → `the_kitchen`)
  and never changes, so renaming the display name does not break a client that stored the id. Two
  names that differ only in case or spacing are the same place to a person, and the second is
  refused.
- **Going there is one intent at a time.** `navigation/place_navigator.py` turns a request into
  ordinary motion: it orients to `heading_deg`, walks `distance_cm` one accepted `forward` at a
  time, and stops on arrival. Every step passes the gateway, the interlock and the obstacle stop
  exactly as a command from a hand does, and the intent's priority is **17** — under `navigation`
  (20), so an obstacle always wins the tick, and over `routine` (15), so a goal beats a script.
- **The anchor is a precondition.** A stored distance was measured from the pose the dog stood at
  when the place was taught, and nothing at this tier can verify that pose, so the request has to
  say the dog is there (`at_anchor: true`). Without it, or when the place was taught against another
  anchor, the navigator refuses and names the reason instead of walking a vector it cannot confirm.
- **Arrival is dead reckoning, and it is written down as such.** Each accepted `forward` counts
  `step_cm`; arriving inside `tolerance_cm` of the distance counts as a visit, which is the one write
  a trip makes (`visits + 1`, confidence up by `confidence_step`). A goal that cannot get there — a
  wall, a veto, a timer — ends as `abandoned` with its reason and, if a confidence was ever measured,
  a decay instead of a rise.
- **The HTTP surface is `/api/v1/places`** (`docs/CONTROL_API.md` [§8](CONTROL_API.md#8-places)): `GET` lists the catalogue and
  the walk in progress, `POST` creates one (a refused body comes back as `400` with `problems[]`),
  `DELETE /{id}` forgets one by id or name, and `POST /{id}/go` asks for a walk. The last one writes
  `place_request` for the next tick — the route asks, the navigator decides — so a client that gets
  `202` should read `goal` from `GET /places` for the navigator's answer, which is also where
  `anchor_mismatch` and the other refusals appear. All four answer `503` when
  `modules.place_navigator.enabled` is off, because nothing then owns the file.
- **One store, one lock.** The navigator builds the store and publishes it as the `place_store`
  context key; the routes write through that instance. Two writers touch `places.json` — an arrival on
  the tick thread, a create or delete on the event loop — so `add`, `remove` and `record_visit` hold a
  lock across their read-modify-write pair (`kernel/place_store.py`). A second store over the same
  path would be a second writer holding a second lock.

### A place can carry a picture, and be taught from the map

M7 closes the loop between a place and the camera's idea of it. `POST /places/teach` creates the place
through the same store — so the same `problems[]` refuse a duplicate name — and saves the **view** of
the spot beside it: `perception/place_views.py`'s 32x24 thumbnail, ORB keypoints and descriptors, the
artefact `navigation/place_recognition.py` matches later. That is one act because a place is recognised
*by what it looks like*; a place with a name and no view is one only the map can point at.

The body names the place and may carry `x_cm`/`y_cm`, the pin's point in the document frame. Leaving
them out means *here*: the stored pose is the bearing and range **from the dog to that point**, so a pin
on the dog is a place at `distance_cm: 0`. That is a real place, not a degenerate one —
`place_navigator` checks arrival before it ever considers a heading, so the local sequence is already a
no-op and the view is what makes the spot recognisable next time.

| Key | Default | Meaning |
|---|---|---|
| `settings.place_recognition.views_dir` | `~/.houndmind/places/views` | Where a taught view lands, one `views.json` per directory. The teach route and `place_recognition` read the same key, so a place taught from the console is one the dog can recognise. |

`has_view` in the places file is the catalogue's record that a view was written; `GET /places` also
publishes `thumb` (the raw 768-byte greyscale thumbnail, base64) read from the views file. Where the two
disagree both are published as they are — a disagreement a client can see is fixable, one resolved
silently is not. Forgetting a place drops its view in the same act, and a view whose place the catalogue
does not hold is ignored when `place_recognition` starts.

Nothing here moves the dog: the teach route needs `config` (it writes user data), reads a frame that a
vision module is already publishing, and answers `503` with the reason when there is no frame or no
OpenCV.

---

## 7) Behavior
**What it does:** Picks actions based on state and rules.

### The action repertoire and its classes

Every action belongs to a **class**, and the class — not the name — decides which safety limits apply
to it. The classes are data in `config/actions.jsonc` (`actions`), so a user who adds an action
classifies it in the same file they added it to:

| Class | Tilt latch | Obstacle stop | Battery floor | Deadman | Examples |
|---|---|---|---|---|---|
| `locomotion` | yes | forward family | yes | yes | `forward`, `backward`, `turn_left`, `trot` |
| `posture` | yes | no | yes | yes | `sit`, `lie`, `stretch`, `high five` |
| `expression` | yes | no | yes | yes | `wag_tail`, `bark`, `shake_head`, `pant` |
| `non_motion` | no | no | no | yes | `rgb`, `sound`, `speak`, `head`, `rpy` |

- Every action a catalog bucket lists must be classified, or the runtime refuses to start and names
  the action it could not place. That is deliberate: an action the behavior module can pick and the
  interlock has to refuse is a bug, not a configuration style.
- `forward`, `backward`, `turn_left` and `turn_right` are `locomotion` in every repertoire; the file
  cannot weaken one, so the obstacle stop cannot be switched off by editing the catalog.
- `non_motion` is never refused for a tilt, a flat battery or something 8 cm ahead. It still expires
  like everything else, so a stale LED request does not run late.
- **Adding your own action:** add it to a bucket **and** to the `actions` table with a class, then
  restart. It becomes commandable over `POST /api/v1/command`, and `GET /api/v1/repertoire` lists
  what this device can actually run, with each action's class and parameters.

### Entry beats

Each FSM state may name **one expression** to play when the dog enters it — a head tilt on `alert`, a
tail wag on `play` — in `settings.behavior.state_expressions`:

```jsonc
"state_expressions": {
  "alert": { "action": "head_up_down" },
  "play":  { "action": "wag tail" }
}
```

- It fires **once, on the transition**, never every tick, and it wins the entry tick; the state's own
  action resumes on the next one. `behavior.action_cooldown_s` decides how long the beat is held (it
  ships `0.0`, so the beat is one tick and the vendor plays the action once).
- Refused, each with a warning in the log, never silently:
  - an action nothing classifies — a beat is not published on the strength of a spelling;
  - a `locomotion` action — a beat is an expression, not a second way to walk the dog.
- A beat is also **skipped** when the state's action for that tick is itself `locomotion`: the dog
  keeps moving and the beat waits for the next transition. That is why the locomotion states
  (`avoiding`, `patrol`, `explore`) ship with no beat.
- A state left out has no beat. A misspelled state name or entry key is a **load-time error** with a
  suggestion, so a table that could never fire cannot load.
- The beat is an ordinary expression through the gateway: the interlock judges it by its class (tilt
  latch and battery floor), and it is the lowest-ranked intent on the board
  (`Source.BEHAVIOUR = 10`), so a navigator, a routine, a client, the watchdog or the system all
  outrank it.

### Entry cues (the transition sound)

The same table carries a sound: `<state>.sound` names one of the dog's effects, played on the tick the
dog enters the state.

```jsonc
"state_expressions": {
  "alert": { "action": "head_up_down", "sound": "single_bark_1" }
}
```

- It is a **cue on the command**, not an action of its own. The gateway resolves exactly one winner per
  tick, so a cue published as its own intent would take that tick from the beat — and from the step,
  on entry to `patrol` or `explore`. Attached to the entry command, it costs neither: `hal_motors`
  plays it and strips it before anything reaches the vendor.
- A state with **no** beat still gets its cue, and a cue never turns a repeated step into a second
  step — it is excluded from the action fingerprint that decides what counts as a new command.
- `behavior.cue_volume` (0–100, ships `60`) sets the volume, and `quiet_mode` suppresses the cue
  outright; the beat still plays.
- `behavior.cue_sounds` lists the twelve effects a stock PiDog ships
  (`docs/pidog/PIDOG-EXPRESSION.md`). It documents a stock build; nothing validates a cue against it,
  so a custom build's own effects play without a complaint. The question worth asking is whether the
  file exists, and the HAL answers it — once per name, at `WARNING`: `Sound '…' not found in the
  vendor's sounds directory` ([#81](https://github.com/seven-lynx/HoundMind/issues/81)).
- Audio never blocks the loop: `hal.sound` queues onto the HAL's audio thread.

### Cue timing, reward and markers (`settings.behavior.training`)

The animal-learning evidence puts a bound on how far a cue and its outcome, or a response and its
reward, may be separated: conditioning weakens as the gap grows, and trace gaps of 500-1000 ms
change the regime. Each entry cue is therefore recorded with its same-tick outcome in
`training_state`, and the protocol refuses an outcome or reward outside the bound.

| Key | Ships | Meaning |
|---|---|---|
| `settings.behavior.training.cue_outcome_max_gap_s` | `0.5` | Maximum seconds between a cue and its outcome; one 10 Hz tick is ~100 ms. |
| `settings.behavior.training.reward_max_latency_s` | `0.5` | Maximum seconds between a response and its reward; a reward with no response is refused. |
| `settings.behavior.training.teaching_mode` | `false` | When on, an entry cue whose state has no `action` outcome expression is refused with one warning instead of being played. |
| `settings.behavior.training.marker_requires_pairing` | `true` | A marker (clicker/verbal bridge) is refused until it has been paired with the primary reward. |
| `settings.behavior.training.paired_markers` | `[]` | Marker names already paired; runtime pairing via `TrainingProtocol.pair_marker()` also works. |

- **Reward is response-contingent.** A reward with no response, or later than the configured
  latency, is refused and names the refusal in `training_state`/`TrainingProtocol.last_refusal`.
- **Cues compete.** Each cue name has its own habituation count and recovery
  (`habituation:cue:<name>:habituated`); `woohoo` repeating does not habituate `single_bark_1`.
  The top-level `settings.habituation` module remains the per-stimulus `sound`/`touch` counter.
- **No teaching cue without an outcome.** In teaching mode a bare `"sound"` with no `"action"` in
  `state_expressions` is refused (latent inhibition teaches the dog the cue predicts nothing);
  the `sound` still rides a state entry only when an outcome expression is configured.

### Choosing an action

Every behaviour bucket (`idle`, `alert`, `avoid`, `play`, `rest`, `patrol`, `explore`, `interact`) is
filled by one **recency-weighted draw** — not by `random.choice`, and no longer by a fixed first entry.

- **Recency.** An action used within `behavior.action_reuse_cooldown_s` (ships `20`) is out of the
  pool; past the window it fades back in from a 5 % weight over one more window. If everything is
  inside its cooldown the least recently used action is returned, so a one-action bucket answers
  instead of hanging, and an empty bucket falls back to the FSM's own default (`stand`, `lie`,
  `forward`, …) instead of raising inside the tick.
- **Pace.** `behavior.idle_variety_interval_s` (ships `8`) is how often `idle` may change its action,
  and `behavior.random_idle_chance` (ships `0.6`, checked once per interval, `0` = never) decides
  whether it does. Both are separate from `action_cooldown_s`, which holds *every* behaviour change
  including a reaction to a touch — raising that one to slow idle down would slow the dog's reflexes
  with it.
- **Autonomy.** **Off by default.** `behavior.autonomy_enabled` ships `false`, so a fresh install
  picks no mode on its own — which is why it changed: `explore` draws `explore_action` (`forward`), a
  gait-class action, and the shipped config used to walk the dog on start
  ([#390](https://github.com/seven-lynx/HoundMind/issues/390)). Opt in by setting
  `behavior.autonomy_enabled: true`; a config written before the key existed is treated the same way,
  because the FSM's fallback for an absent key is `false` too. Once enabled,
  `behavior.autonomy_modes` and `autonomy_weights` pick the *mode* every `autonomy_interval_s`, and
  `personality` multiplies those weights (`curiosity` → `explore`, `sociability` → `interact`,
  `activity` → `patrol`/`play`). Modes are registered as `<mode>_behavior`; the translation happens in
  one place, `BehaviorRegistry.pick_mode`.
- **Explore envelope.** `behavior.explore.max_distance_cm` and `behavior.explore.max_time_s`
  (both ship `0` = unbounded) bound how far and how long the autonomy `explore` mode may run.
  Distance is the delta in `odometry.travelled_cm` between consecutive explore ticks, and the
  clock counts walking ticks only - an absent odometry reading is a missing baseline, never zero.
  Reaching either bound flips the mode to `rest`, latches the envelope (`state.explore.latched`
  with `bound` naming `distance` or `time`) and logs why. The latch survives a runtime-mode
  change; an explicit `stop` clears it. `0` on both reproduces the old unbounded explore. This is
  the envelope, not `behavior.action_sets.explore`, which is the set of actions the mode draws
  from.
- **Energy.** When an `energy_level` reading exists (from `settings.energy`, which ships off), a
  reading below `behavior.energy_bias_start` (ships `0.5`)
  lets the `rest` actions join the `idle` pool and outrank it, saturating at
  `autonomy_rest_energy_max` (0.35): a tired dog starts to doze off while idle instead of only once
  autonomy moves it to `rest`. With no reading, `energy_bias_start: 0`, or a reading above the band,
  the draw is exactly the one described above. There is deliberately no high-energy mirror: `idle` and
  `play` share no action, so boosting play actions inside `idle` would be config that does nothing,
  and a refreshed dog reaches the `play` state through autonomy anyway.
- `behavior.behavior_selection_mode: "sequential"` still applies to the idle *behaviour items*
  (`idle_choices`), which is how a test gets a deterministic order.

### Routines and their directory

A routine is a user-authored list of steps, one JSON file per routine. The files sit outside the
tracked tree, so editing one is not a dirty worktree, and a broken file is skipped by name rather
than stopping the runtime.

| Key | Default | What it does |
|---|---|---|
| `settings.routines.dir` | `~/.houndmind/routines` | Directory the routine runner reads and `POST /routines` writes into. `~` is expanded at startup; a missing directory is an empty list, not an error, and it is created only when a routine is written. |

Three routes expose them: `GET /api/v1/routines` lists what the runner loaded and which files it
refused, `POST /api/v1/routines` writes one file judged by that same loader validation
(`?replace=true` to overwrite an existing id), and `POST /api/v1/routines/{id}/run` starts one,
optionally as a rehearsal (`{"dry_run": true}`). All the shapes and status codes are in
`docs/CONTROL_API.md` [§3](CONTROL_API.md#3-commands). A written routine is **playable immediately**:
the route asks the runner to re-read the directory on its next tick, so the new file appears in
`GET /routines` and can be run without a restart. If a run is already in flight the reload waits for
it to finish, so the walk in progress keeps the steps it started with.

The run in progress is also in every state snapshot (`state.routines`, the same object the route calls
`current`) and is pushed as a `routine` event whenever it moves — a new step, a new state, a veto — so
a client that started one follows it without polling, and a client that only watches the socket still
sees it finish.

**The runner (`modules.routine_runner`).** On by default. Each tick it publishes the next step to the
intent board as `Source.ROUTINE`, so the mode gate, the interlock and the obstacle stop decide each
step exactly like a command from a hand — a routine cannot bypass a limit that applies to one. The
first refusal ends the run (`stopped` after `POST /stop`, `refused` on a veto) rather than skipping the
step. Disable the runner and `/api/v1/routines` answers `503`, `/meta` drops `routines` from
`capabilities`, and `state.routines` stays `null`; the rest of the runtime is unaffected. The file
format is `docs/ROUTINES.md`.

**Micro-idle behaviors (lifelike idle):** When enabled, the robot occasionally performs small idle actions (e.g., `"shake head"`, `"wag tail"`, `"stretch"`) to feel more lifelike. These are safe, optional actions that do not affect navigation or safety logic.

**Settings:**
- `settings.behavior.micro_idle_enabled` (default: true)
- `settings.behavior.micro_idle_actions` (list of action names from your action catalog)
- `settings.behavior.micro_idle_interval_s` (minimum seconds between micro-idle actions)
- `settings.behavior.micro_idle_chance` (probability per eligible interval)

**Habituation (suppress repeated stimuli):**
When enabled, habituation reduces repeated reactions to identical stimuli (touch or sound). The `HabituationModule` tracks recent stimulus counts and sets a runtime flag `habituation:<stimulus>:habituated` when the count exceeds the configured threshold. Other modules (for example `AttentionModule`) consult that flag and may suppress reactions while habituated. Habituation automatically recovers after a quiet period.

**Settings (top-level `settings.habituation`):**
- `settings.habituation.enabled` (default: true) — enable/disable habituation module
- `settings.habituation.stimuli` (default: `["sound","touch"]`) — list of stimulus keys to monitor
- `settings.habituation.window_s` (default: 1.0) — window (seconds) used to count repeated events
- `settings.habituation.threshold` (default: 3) — number of events within `window_s` to trigger habituation
- `settings.habituation.recovery_s` (default: 6.0) — quiet period (seconds) to reset habituation

**Output:**
- The flag is the whole output. `habituation:<stimulus>:habituated` is what other modules read
  (`behavior/attention.py` consults it), and it is deliberately the only channel: a habituation is a
  fact about a stimulus, not an expression, so it does not take the LED strip.
- Earlier builds also published an LED request under `led_request:habituation:<stimulus>` and a
  snapshot under `telemetry:habituation:<stimulus>`, and neither had a reader — the LED selector
  walks `settings.led.priority` and can never address a namespaced key family. Both were removed
  ([#78](https://github.com/seven-lynx/HoundMind/issues/78),
  [#163](https://github.com/seven-lynx/HoundMind/issues/163)).

**Disable:** `settings.habituation.enabled = false`. Habituation is the one module with no
`modules.habituation` entry in the shipped config — the runtime constructs it enabled and the
`settings` flag is the switch.

**Energy (internal state)**
The runtime can maintain a lightweight `energy_level` that persists in the runtime context, decays over
time, and increases briefly in response to stimuli (touch, sound, an obstacle). This is an optional
internal state used by autonomy selection (play/rest bias) and by the idle energy band.

**One producer.** `behavior/fsm.py` owns the reading and `settings.energy.enabled` is its switch.
`modules.energy_emotion` is a *consumer*: it derives `energy_speed_hint`, `emotion_state` and an LED
request from the reading, and with `settings.energy.enabled: false` there is nothing to read, so it
publishes nothing and warns once. Two modules used to decay the same number, which made the rate depend
on module order rather than on either config section
([#85](https://github.com/seven-lynx/HoundMind/issues/85)).

**Settings:**
- `settings.energy.enabled` (default: false) — the switch; nothing else produces `energy_level`
- `settings.energy.initial` — starting energy on the first tick
- `settings.energy.decay_per_tick` — amount to reduce energy each tick
- `settings.energy.boost_touch` / `boost_sound` / `boost_obstacle` — per-stimulus boosts
- `settings.energy.speed_slow_threshold` / `speed_fast_threshold` — where `energy_speed_hint` turns

Enable with:

```jsonc
"settings": {
    "energy": { "enabled": true }
}
```

When disabled, `energy_level` is not updated at all, and every consumer behaves as it does with no
reading.

---

### Personality & Behavior Tuning

The runtime provides lightweight personality tuning to bias autonomous behavior selection. This is purely a behavior-level tuning — disabling it will not affect navigation, safety, or core runtime modules.

Where to configure:
- Edit `config/settings.jsonc` and add or modify the `personality` section.

Keys:
- `personality.curiosity` (float): Multiplier applied to exploratory/autonomy selection (default: 0.5).
- `personality.sociability` (float): Multiplier applied to interaction/autonomy selection (default: 0.5).
- `personality.activity` (float): Multiplier applied to patrol/play/autonomy selection (default: 0.5).
- `personality.apply_to_autonomy` (bool): When `true` the personality multipliers bias autonomy mode selection; when `false` personality settings are ignored (default: true).

How to disable personality effects:
- To fully disable personality influence on autonomy selection, set:

```jsonc
"personality": { "apply_to_autonomy": false }
```

Notes:
- The personality feature is implemented in `src/houndmind_ai/behavior/fsm.py` and covered by `tests/test_personality_bias.py`.
- Disabling `personality.apply_to_autonomy` is safe and will not break other functionality; other behavior features (habituation, micro-idle, energy) remain independently configurable.


## 8) Attention
**What it does:** Turns head toward sound direction.

**Disable:** `modules.attention.enabled = false`

---

## 9) Safety
**What it does:** Emergency stop and tilt protection.

**Default:** Disabled (opt-in for testing).

**Disable:** `modules.safety.enabled = false`

---

## 10) Watchdog
**What it does:** Holds motion when the sensor or scan data it depends on goes stale, and asks
the runtime to restart modules whose heartbeat stopped. Recovery is always **stop and report**:
a stale reading publishes a `stop` command through the same interlock as everything else, it
never poses the dog, and only modules that are enabled *and* started are candidates. Restarts
back off exponentially (`restart_cooldown_s` × `restart_backoff_factor`, capped by
`restart_max_delay_s`) and stop after `max_restarts`; a module that stays up for `healthy_after_s`
earns a fresh budget. The first `startup_grace_s` (60 s) is a startup window and not supervision:
boot spends the loop starting the HAL and loading modules, so nothing is restarted, counted or
given up on — a module that has not ticked yet is warming up. The give-up is logged once when the
verdict is made, and once more when the module is seen ticking again, instead of every tick.

The scan staleness window is the larger of `scan_timeout_s` and 1.5× the measured scan duration,
because a sweep takes seconds and a fixed sub-second window called a healthy scan stale. It is one
rule, in `navigation/scanning.py::scan_freshness_window_s`, and the watchdog publishes the number it
used as `scan_stale_after_s`: the navigator picks a direction from the same reading, so it reads
that key instead of deriving a second window, and applies it to the `scan_service.latest()` fallback
too. `navigation.scan_stale_s` was retired with it — a second knob for one question is how the two
came to disagree about the same timestamp (#22).

**The control plane supervises itself, and the watchdog leaves it alone.** `ignore_modules` ships as
`["api"]`: restarting the control plane re-binds the port and drops every connected client, and a
restart triggered by a heartbeat lag looks to a phone exactly like the dog going offline. The cost of
that choice was a blind spot, because the API is the only way anyone sees the dog — and worse, the
runtime stamps `last_tick_ts` for every module it ticks, so a plane whose thread had died read as
healthy. The module now checks its own thread on each tick
(`services/module.py::ControlPlaneModule.tick`), publishes `api_alive`, and asks the runtime for a
restart through `restart_modules` — the same key the watchdog writes — with a 5 s cooldown, disabling
itself with the count after three deaths rather than looping. A first death is recovered; a plane that
keeps dying is named. A hang keeps its thread, so the thread proves nothing there (#338): the plane's
own loop stamps a monotonic clock every 250 ms (`_stamp_forever`), and a stamp older than 10 s is a
hang. A hang is not restarted (#384): the wedged thread still holds the listening socket, so `stop()`
would spend its join timeout and `start()` would fail to bind — the module disables itself on the
first hang with the reason and the one remedy that works, `/modules` says `failed` with
`… restart the service (systemctl restart houndmind)`, and `systemctl status` is still green. `/state`
still reports the exemption in `supervisor.exempt` with its reason, so "exempt" never reads as
"healthy".

**Default:** Enabled (it does nothing unless the dog is asked to move on stale data).

**Disable:** `modules.watchdog.enabled = false`

---

## 11) Sensor Health
**What it does:** Paints a per-sensor staleness and plausibility badge through `led_request:health`,
using the validity flags the HAL already publishes plus a distance plausibility check. It is a
display, not a gate: the raw `distance_valid`, `touch_valid`, `sound_valid`, `imu_valid` and
`battery_valid` flags are published whether this module runs or not, and the interlock reads those,
never this. The interlock itself refuses the forward family when the front distance is invalid or
missing (`veto: "obstacle"`), while `backward` and the turns stay available.

A fresh timestamp only proves the read completed (`hal/vendor.py::read()` stamps `ts=now` on every
completed read), so the badge also flags a distance outside 2–400 cm (`out_of_range`), a jump faster
than 500 cm/s between fresh samples (`rate_of_change`), and the same distance or IMU tuple repeated
across five fresh samples (`stuck`). These are warnings (yellow), not a veto.

**Default:** Disabled (`modules.sensor_health.enabled = false`), like the other safety-adjacent
modules. `SensorHealthModule` also starts life outside `main.build_registry`, so enabling it in config
is necessary but not yet sufficient — it must be registered before it ticks.

**Settings** (`settings.sensor_health`): the staleness windows per sensor family and the LED colour
used for the badge.

**Disable:** `modules.sensor_health.enabled = false`

---

## 12) Health Monitor
**What it does:** Monitors CPU/memory/temp and throttles scans if needed.

**Default:** Disabled; throttling actions are opt-in.

**Disable:** `modules.health.enabled = false`

---

## 13) Balance
**What it does:** IMU-based posture compensation.

**Default:** Disabled.

**Disable:** `modules.balance.enabled = false`

---

## 14) Event Logging
**What it does:** Writes event logs and summaries.

**Disable:** `modules.event_log.enabled = false`

### Decision feed (`decision_log`)
**What it does:** Keeps the last decision records in memory for `GET /api/v1/decisions` and the
`decision` socket event, and can mirror them to JSONL. One record per tick — including the ticks
where the dog did nothing, because "did nothing" is also a decision.

Each record names the winning intent (`intent`, `source`), its **outcome** (`status` — `accepted`,
`refused`, `undecided` when intents were on the board and none won, or `silent` when nothing asked),
**which autonomy input shaped it** (`driver` — the winning source when autonomy won, otherwise the
highest-ranked autonomy source that was refused, displaced or withdrawn, so "the human overrode
navigation" stays readable), **what autonomy was doing when it did** (`autonomy_mode` and
`autonomy_weight` — the mode the FSM chose and the weight it drew with; both `null` on a tick
autonomy did not shape), and `vetoes`, every intent that did not win with its reason. A mode change
that withdraws an autonomy intent appears there as `mode_change` with the source and both modes. The
record is `schema_version: 3` (`status` and the autonomy pair are new in it); the reader still
accepts a `1` or `2` line, which carries none of them. A run of `undecided` ticks longer than 50 in a
row is logged once as a warning, so a place goal waiting on an answer does not look like a parked
dog. The wire shape is documented in `docs/CONTROL_API.md` [§4](CONTROL_API.md#4-state-snapshot).

**Defaults:** the ring holds `logging.decision_log_max_entries` records (200). The JSONL is
**off** (`logging.decision_log_file_enabled: false`): at 10 Hz it would write about 9 MB an hour,
so turn it on for a post-mortem or a replay run. When on, it rotates to `.1` at
`logging.decision_log_max_mb` — one generation, the same rule as the event log.

**Independent of the event log:** `modules.event_log.enabled: false` does not stop the ring. The
two are separate keys because `/decisions` is a live surface, not a diagnostic.

**Disable:** `modules.decision_log.enabled = false`

**Replay:** `python -m tools.replay_decisions logs/houndmind_decisions.jsonl --check` validates a
recorded file and prints what is in it; the same command without `--check` serves it through the
control plane. See `docs/HOUNDMIND_PROGRAMMING_GUIDE.md` [§16](HOUNDMIND_PROGRAMMING_GUIDE.md#16-developer-commands) — a replay has no touch or sound
reading and cannot accept commands.

---

## 15) LED Manager
**What it does:** Centralized LED priority handling. It picks the highest-priority live request from
`led_request:<source>` and applies it through the HAL's `rgb`, so a colour and its animation rate come
from one place instead of from whichever module wrote last. The order is `settings.led.priority`
(default `["safety", "health", "navigation", "attention", "emotion"]`), and **the order is the
precedence**: the list is walked front to back and the first source with a live request owns the
strip, so `safety` first is a guarantee rather than an accident of the default. Reordering that list
is the one way to override it — put `emotion` ahead of `safety` and an expression does take the
strip. There is deliberately no
second lever: a request is `{mode, color?, bps?, until_ts?}`, and a numeric priority stamped on the
request would be config that loads and decides nothing
([#87](https://github.com/seven-lynx/HoundMind/issues/87)).

**Sources.** One module per slot, and each key is exactly `led_request:<source>`:
`safety/supervisor.py` (`safety`), `safety/sensor_health.py` (`health`, which ships disabled),
`navigation/obstacle_avoidance.py` (`navigation`), `behavior/attention.py` (`attention`) and
`optional/energy_emotion.py` (`emotion`). A producer whose key is not in the list — or that names a
key family rather than one source — is publishing something nothing can select, which is what #78
found and removed.

**Requests can expire.** A request is `{mode, color?, bps?, until_ts?}`. `until_ts` is a deadline on
the runtime's monotonic clock; once it passes, the request stops winning and its key is cleared, so the
next source in the priority list takes the strip. A request with no `until_ts` stands until it is
replaced — that is what every producer in this tree writes, and their behaviour is unchanged. When the
request that owned the strip expires and nothing else is live, the strip returns to
`settings.led.default_color` with `settings.led.idle_mode` (default `breath`), once.

**Rate.** `bps` is the effect's animation rate. A request may carry its own; otherwise
`settings.led.bps` maps a source name to a rate (`{"safety": 4}`). Absent from both, the key is not
sent and the HAL's own default applies — the rate every effect ran at before this existed.

**Cost.** An LED update is cheap on the loop, and a `tick` that changes nothing costs nothing. The
adapter runs `rgb` outside the HAL's servo lock (`hal/vendor.py`): the vendor's `set_mode` only
stores what its own strip thread renders, so the lock protected nothing there — it made the write
wait for whatever else held it. `SensorService` polls `read()` on its own thread and that sequence
owns the bus for ~0.1–0.3 s, which is exactly what a Pi 4 measured as `led_manager` tick time, 41
overruns in four minutes at idle
([#393](https://github.com/seven-lynx/HoundMind/issues/393)). The manager also skips a write whose
resolved `{style, color, brightness, bps}` is already what it last sent: the strip is stateful, so a
request that never changes costs one write, not one per tick. `settings.led.cooldown_s` still
dedupes within its own window, and a restart forgets what was sent so the colour is re-asserted.

**Disable:** `modules.led_manager.enabled = false`

---

## 16) Calibration
**What it does:** Reports the servo trim the hardware already has (`servo_zero`) and runs the
range/localisation requests (`wall_follow`, `corner_seek`, `landmark_align`). The trim is read
through the HAL (`DogHAL.read_offsets`) and written through `DogHAL.apply_offsets`, clamped to ±20°
and merged over the values already on the dog — nothing here invents an offset, and saving one does
not move the dog. Keys are the joint names in `hal/iface.py::SERVO_GROUPS`.

The read half runs from a config request or from `POST /api/v1/calibration/run`
([`CONTROL_API.md` §10](CONTROL_API.md#10-calibration)), which can only dispatch the four read-only
requests. The write half is the device CLI: `python -m tools.calibrate_servos` prints the trim,
`--set joint=deg` prints what it would write, and only `--apply` saves it.

**Disable:** `modules.calibration.enabled = false`

---

## 17) Vision (legacy vilib)
**What it does:** Uses Vilib for camera output and preview, and republishes the frame Vilib already
holds as `vision_frame` + `vision_frame_ts` — the same two keys [§21](#21-pi4-vision-feed-pi4) publishes,
so a detector does not care which camera path is running. One publish per new frame, not per tick: a
frozen camera has to look frozen to occupancy.

**What it publishes:** `vision_status = {"status": "ready", "backend": "vilib", "frames": true}`. On a
build whose Vilib exposes no frame the same key answers `frames: false` with a `reason`, once, and the
module stays a viewfinder rather than claiming to feed detectors.

**Disable:** `modules.vision.enabled = false`

---

## 18) Voice (legacy input)
**What it does:** Wires the voice subsystem into the runtime. It is the *input* side only — speech
recognition fills `voice_text` / `voice_command`, which `§19` then maps to actions.

**Default:** Disabled. Enable it only after the microphone works at the OS level.

**Enable:**
- `modules.voice.enabled = true`

**Audio dependencies first.** `pyaudio` needs the PortAudio headers and `sounddevice` needs ALSA, so
install the system audio stack before the wheel, then the vendor helper that configures the PiDog's
I2S microphone:

```bash
sudo apt update && sudo apt install -y portaudio19-dev libasound2-dev
sudo bash .cache/houndmind_deps/pidog/i2samp.sh
```

The guided installer can run that helper for you: `bash scripts/install_houndmind.sh --run-i2samp`,
or `RUN_I2SAMP=1 bash scripts/install_houndmind.sh` for a non-interactive run.

**Test it:** start the runtime and check that the module reports ready in the log rather than
`disabled`. A module that could not open the microphone disables itself with a reason — it does not
crash the runtime.

**Troubleshooting:**
- If the mic is missing, the module disables itself and logs why. Fix the device, not the config.
- Confirm the microphone is visible to the OS (`python -m tools.list_audio_devices`) before enabling.
- Voice never reaches the dog over HTTP: there is no port-8091 endpoint. A client drives motion with
  `POST /api/v1/command` (`§26`), through the interlock and the audit log.

**Disable:** `modules.voice.enabled = false`

---

## 19) Voice Assistant (Pi4)
**What it does:** Maps voice text/commands into PiDog actions via `behavior_override`.

**How it works:**
- Provide `voice_text` or `voice_command` in runtime context.
- The module maps phrases to actions using `settings.voice_assistant.command_map`.
- `stop` must stay pointed at the `stop` action: the gateway and the interlock accept it before any
  check, so a dog that has fallen over or whose pack is flat can still be told to stop, while the
  posture `lie` spends the tilt latch, the battery floor and the deadman. `halt` is an alias of the
  same phrase. Leaving the escape-hatch word on a vetoable action is the defect #386 fixed, so the
  shipped map is pinned by `tests/test_voice_command_map.py` rather than trusted.

**Speech output.** The TTS table is honoured, not decorative: `settings.voice_assistant.tts.enabled`
(ships `false`) is the switch - while it is off the module maps commands and answers questions
silently. `settings.voice_assistant.tts.backend` picks the voice. The vendor engines speak through the
Robot HAT speaker and switch its amplifier on themselves: `piper` (offline neural - the right choice
for a dog with no network), `edge` (Microsoft's cloud voice, needs network), `espeak` and `pico2wave`.
`auto` walks those in that order and then falls back to `pyttsx3`, the local engine, which needs
`espeak-ng`. Piper needs a model before it can speak: set `settings.voice_assistant.tts.piper_model`
(for example `en_US-amy-low`, downloaded into `~/.piper_models/` on first use). While that key is empty
Piper is skipped rather than raising on every utterance (#249). `pidog` is kept as the compatibility
name for the vendor path: `Pidog.speak()` resolves a preset sound *file* by name and cannot speak a
sentence, so it is not a TTS engine (#245). A named backend never borrows another one, so a missing
speaker is a dropped answer rather than an unexpected voice. A config with no `tts` table keeps the
`auto` order.

**What the vendor engines need.** `robot_hat.tts`, `llm` and `stt` are thin wrappers over
`sunfounder-voice-assistant`, the SunFounder git package the installer now installs; `sox` primes the
amplifier, `espeak`/`espeak-ng` is what the eSpeak engine and `pyttsx3` shell out to, and
`libsox-fmt-mp3` is what `edge` needs to convert the MP3 it fetches. The HAT speaker enable step is
**not** in this repository — it ships with `sunfounder-voice-assistant` — and without it (the
`dtoverlay=hifiberry-dac` line, an `/etc/asound.conf` whose `pcm.!default` is `robothat`, and the
PulseAudio sink on the HAT) every engine constructs, says nothing, and logs the failure once. Prove
the routing before blaming the engine: `python -m tools.audio_check --verify` (#246, #249, #254, #289).

**The flags that shipped, and what they answer.** `tools.audio_check` runs **one action per call**, so
the order is the diagnosis: `--list` prints what ALSA exposes for capture and playback (`arecord -l`
then `aplay -l`, exit `1` if neither tool exists); `--verify` plays a tone, records it and prints the
room level, the level during playback, the delta and a verdict; `--tone HZ`, `--play FILE` and
`--say TEXT` play a single thing (`--say` renders through `espeak`/`espeak-ng`); `--analyse FILE`
reports a wav's loudest bands. Route it with `--device NAME` — `default` follows `asound.conf` to the
HAT, or name the card directly, e.g. `plughw:4,0` — and capture with `--mic NAME`, default
`plughw:3,0`, the USB microphone (the V4 HAT has no onboard one). `--seconds` sets the clip length and
`--min-delta` moves the `EMITTED` threshold from its 10 dB default.

Two details decide whether a run means anything. **The amplifier pin.** Any run that plays switches the
speaker-enable pin on first — on the GPIO `--pin` names, **default 20, so a Robot HAT V5 needs
`--pin 12`** — and `--no-amp` is what leaves it alone; `--amp on|off` drives that pin by itself and
reports which tool (`pinctrl` or `raspi-gpio`) did it. And **the microphone gain**: an unopened capture
control reads as silence on a speaker that works, so run `amixer -c 3 sset 'Mic' 16` (+23.8 dB) before
believing a low reading. `--json` reduces `--verify` to `{"verdict": "EMITTED"}` or
`{"verdict": "SILENT"}`; `UNCLEAR` exits `1` and prints `SILENT` there, so the exit code alone cannot
separate "a little" from "nothing".

**No audio path on a dog has produced `EMITTED`.** #254 records the chain verified layer by layer and
still silent on `default`, `plughw:4,0` and `robothat`, with `--analyse` finding mains hum and no tone
during a full-scale playback; #240 is the missing microphone verdict, and it folds into #254. So this
page documents the protocol and **claims no working speaker** — a `SILENT` result on a fresh install is
that open defect, not a new one, and `docs/TROUBLESHOOTING.md` [§6](TROUBLESHOOTING.md#6-camera-audio-vision)
is the order to check the amplifier and speaker in.

**The assistant: a language model, cloud or LAN (off by default).** `modules.assistant` plus
`settings.assistant` put a model behind the `voice_question_handler` seam that `voice` already
documents: an utterance the phrase map does not own is passed to the model, and the reply is spoken by
the TTS engine above. It is **text in, text out** - the module writes neither `behavior_override` nor
`motion_command` nor an intent, so a model can never move the dog, and the phrase map still runs first
("sit" never reaches it).

`settings.assistant.backend` is `openai_compatible`: any endpoint that speaks the OpenAI
chat-completions API. `base_url: "https://api.openai.com/v1"` for a cloud provider, or
`"http://<your-pc>:11434/v1"` for a model on the LAN - Ollama, llama.cpp's `llama-server` and LM Studio
all expose it, so the local case is a config change rather than a second implementation.
`backend: "none"` keeps the block inert.

**Where inference runs.** The three tiers and the measured Pi 4 limits are in
[INFERENCE.md](INFERENCE.md): speech (Vosk small, openWakeWord, Piper) and light vision run on the
Pi; the assistant LLM, Whisper-class transcription and large vision run on a LAN host or cloud. The
loader refuses an `openai_compatible` `base_url` that points at the Pi itself (loopback or its own
hostname), and refuses a Whisper-class `stt.backend` or Whisper/`ggml-` model path, with the
measured reason.

The key is never in `config/settings.jsonc`: set the environment variable named by `api_key_env`
(default `LLM_API_KEY`), or write the key into the 0600 file named by `api_key_path`
(default `~/.houndmind/llm_key`); the environment wins when both exist. Requests run on a worker thread,
carry `timeout_s`, and are spaced by `requests_per_minute`. Failures are classified rather than merely
counted: a provider that is busy (429, or any 5xx) is retried up to `max_transient_retries` times,
honouring `Retry-After`, and **never counts** toward `max_failures` - a free tier throttles the dog
rather than breaking it; a rejected key (401/403) disables the module at once, because retrying it only
burns the allowance; a timeout or a dead link is counted, and `max_failures` consecutive ones disable
the module instead of the loop. **Prompts leave the device** when a cloud `base_url` is configured; see
[SECURITY.md](SECURITY.md).

**Speech input (STT).** `settings.voice_assistant.stt.enabled` (ships `false`) starts the
microphone listener when the `voice` module is enabled. `settings.voice_assistant.stt.backend`
picks the recognizer: `speech_recognition` (the shipped value) uses the `SpeechRecognition`
package's default online recognizer and needs network; `vosk` listens offline and requires
`settings.voice_assistant.stt.vosk_model_path` to name the model directory (empty logs `VOSK
backend requested but no model path provided` and the loop exits); `auto` tries
`speech_recognition` first and falls back to `vosk`. A missing package or model ends the listener
with one log line, not the runtime. Recognised text is queued to the module and handled like
`voice_text`: it runs through the same `command_map` and `aliases`; an unmatched question goes to
`voice_question_handler` when one is installed, and is echoed through TTS otherwise.
`settings.voice_assistant.cooldown_s` (default `1.0`) spaces accepted commands. No microphone has
been identified on a dog yet (#254), so this path is documented, not verified.

**Enable:**
- `modules.voice.enabled = true`
- `settings.voice_assistant.enabled = true`

**Driving it:** there is no `/say` or `/command` HTTP endpoint. The legacy port-8091 server was an
unauthenticated path to `behavior_override`, so it is gone; a client sends
`POST /api/v1/command` ([§26](#26-control-plane--rest-websocket-camera-web-app)), which goes through the interlock and is audited. Speech
recognition (`settings.voice_assistant.stt.enabled`, above) is the input that replaces it. The
`python -m tools.voice_cli` helper was deleted with the port.

**Disable:**
- `modules.voice.enabled = false` or `settings.voice_assistant.enabled = false`

---

## 20) Face Recognition (Pi4)
**What it does:** Detects faces and optionally recognizes identities. Supports lite (OpenCV) and heavy (face_recognition) backends.

**Enable:**
- `modules.face_recognition.enabled = true`
- `settings.face_recognition.backend = "opencv"` or `"face_recognition"`

**Enrolling a face:** `POST /api/v1/people` with `{"name": "Alice"}` (`admin`, see
[§26](#26-control-plane--rest-websocket-camera-web-app)) answers `202` with the handle to poll; the
outcome is `last_enroll` on `GET /api/v1/people`, which is also where a refusal is reported — the frame
held no face, two faces, or the backend cannot enrol. Underneath, the route publishes the same runtime
command, so a routine step or a tool can do it with no client:

```python
context.set("face_recognition_command", {"action": "enroll", "name": "Alice"})
```

The next tick enrolls against the newest `vision_frame` (it requires exactly one face in frame).
The legacy port-8088 server is gone: `/status` is now `GET /api/v1/modules`, the roster of enrolled
people is `GET /api/v1/people`, and `python -m tools.face_recognition_cli` was deleted with the port.

**It needs a frame, and two modules publish one.** `vision_frame` comes from
[§21](#21-pi4-vision-feed-pi4) on a Pi 4/5 or from [§17](#17-vision-legacy-vilib) on a Pi 3, and both
stamp `vision_frame_ts`, so the detector has something to look at on either board. With neither
running it publishes nothing at all — not "nobody there".

**What it publishes.** `faces` = `{timestamp, backend, detected}`. `timestamp` is the **frame's own
capture time** (`vision_frame_ts` from [§21](#21-pi4-vision-feed-pi4)), falling back to the tick only when a producer does not
stamp its frames. That distinction is load-bearing for [§3](#3-perception)'s occupancy: a frozen frame has to age,
or a dead camera reads as a person standing there for ever.

**A missing wheel is a disabled module with a reason.** The `face_recognition` (dlib) backend needs
a wheel that is not on PyPI; when it is absent the module logs
`missing dependency: face_recognition` into `disabled_reason` instead of failing at enrolment or
reporting an empty room. Nothing is imported at module scope, which
`tests/test_imports.py::test_no_vendor_wheel_is_imported_at_module_scope` enforces.

**Who it knows** — `GET /api/v1/people`, `admin` scope, ids and names only:
`{"identity": {"enabled", "backend", "reason"}, "path", "people": [{"id", "name"}]}`. `id` is the
slug of the name (`"Alex Kim"` → `alex_kim`), the rule places already follow, and two enrollments
under one name are one person with two reference faces. Both backends report their own roster —
`face_recognition` from its embeddings, OpenCV from its LBPH label map; the two keep their identities
in different files, and `path` says which one is in use. No embedding, dataset image or face box is
ever in a response: `path` is there so a user can find the file and delete it.

Identity ships `enabled: false`, so the answer while it is off is a **reason**, not an empty roster:
`"reason": "identity is disabled; enable modules.face_recognition"`, or the module's own
`disabled_reason` when it has one (`missing dependency: face_recognition (dlib)`). `people: []` next
to `identity.enabled: false` is never "nobody is enrolled".

**Where it is stored.** Enrolment writes under `~/.houndmind/face/`, beside the API token, places and
routines: `face_embeddings.json` for the dlib backend, and `dataset/<name>/*.png` (the reference
images), `face_model.yml` and `face_labels.json` for LBPH. That directory is the biometric data — copy
none of it off the device, and delete it if the dog is passed on. Older builds wrote `data/face_*`
inside the install tree; that directory is left untouched and is not read any more (#104).

**Forgetting someone** — `DELETE /api/v1/people/{id}`, `admin` scope ([§9](CONTROL_API.md#9-people) of `docs/CONTROL_API.md`).
The id is the slug of the name, and the call removes the embeddings, the reference images and the
trained model rather than just the name: a model trained on images you deleted still recognises the
person. The last person to go leaves LBPH untrained — faces are still detected, nobody is named.
`DELETE /api/v1/people` (`admin` scope) forgets everyone in one call and answers `404` when the
roster is already empty (#431).

**Disable:** `modules.face_recognition.enabled = false`

---

## 21) Pi4 Vision Feed (Pi4)
**What it does:** Captures frames and publishes `vision_frame` (the raw array, read by face
recognition, the semantic labeler and SLAM) and `vision_frame_jpeg` (encoded bytes, served by the
control plane's camera routes) for other modules.

**Ships off**, and stays off until the binding is importable: `picamera2` is a Debian package
(`python3-picamera2`), not a wheel, so a venv that cannot see it logs `Picamera2 unavailable` on
every start while claiming to be enabled (#215). Prove it first, inside the venv:

```bash
python -c "import picamera2"    # must succeed before the next step
```

**Enable:**
- `modules.vision_pi4.enabled = true` (in the `pi4` profile, or your own settings file)
- `settings.vision_pi4.backend = "picamera2"` (or `"opencv"` fallback)

**One switch:** the module switch is the switch. `settings.vision_pi4` is tuning; the section's own
`enabled` key is not a second gate, and a config that sets it to `false` reports the module `disabled`
with `settings.vision_pi4.enabled is false` as the reason in `/api/v1/modules` — it does not report
`ok` while publishing nothing (#396).

**Camera stream:** there is no dedicated stream port. With this module enabled, the control plane
serves the frames it publishes:

- `GET /api/v1/camera/stream` — MJPEG, requires the API token
- `GET /api/v1/camera/snapshot` — single JPEG

See [§26](#26-control-plane--rest-websocket-camera-web-app) for the auth story. The old `settings.vision_pi4.http` block and its port 8090 server were
removed; a config that still contains it fails to load with a suggestion to delete it.

**Camera check tool:**
```bash
python -m tools.camera_check --list-devices --max-index 5
python -m tools.camera_check --index 0 --save frame.jpg
```

**Disable:** `modules.vision_pi4.enabled = false`


## 21a) Vision Inference Scheduler (Pi4)
**What it does:** Runs vision model inference in a background thread for Pi4/5 hardware. Accepts preprocessed frames, schedules inference, and returns results asynchronously for downstream modules.

**Enable:**
- Requires `modules.vision_pi4.enabled = true`. The scheduler itself ships **off**
  (`settings.vision_pi4.inference_scheduler_enabled`, default `false`); turning it on with no model
  wired reports `vision_inference_status: unconfigured` instead of starting a placeholder.

**Configuration:**
- `settings.vision_pi4.inference_scheduler_enabled`: run the worker on each frame (default: `false`)
- `settings.vision_pi4.preprocessing`: frame preparation, applied only while the scheduler runs

**Disable:** Set `settings.vision_pi4.inference_scheduler_enabled = false`

**Notes:**
- Results are published to `vision_inference_result`, and the worker's state to
  `vision_inference_status` — one of `disabled`, `unconfigured`, `pending`, `ready`, `failed`.
- There is no placeholder model. A real one is passed in as `inference_fn` when the module is
  constructed; with nothing wired the scheduler stays off and says `unconfigured`.

## 21b) Vision Preprocessing (Pi4)
**What it does:** Preprocesses camera frames before inference (resize, normalize, ROI selection). Hardware-friendly and configurable for Pi4/5 vision tasks.

**Enable:**
- Runs inside the vision feed whenever `modules.vision_pi4.enabled = true`, and only while the
  inference scheduler is on — at the scheduler's default (`false`) nothing is preprocessed.

**Configuration:**
- `settings.vision_pi4.preprocessing.resize`: Target size, e.g. `[224, 224]` (default `[224, 224]`)
- `settings.vision_pi4.preprocessing.normalize`: Enable normalization (default: `false`)
- `settings.vision_pi4.preprocessing.roi`: Region of interest, e.g. `[x, y, w, h]` (default: `null`)
- `settings.vision_pi4.preprocessing.mean`: Mean for normalization (default: `[0.0, 0.0, 0.0]`)
- `settings.vision_pi4.preprocessing.std`: Std for normalization (default: `[1.0, 1.0, 1.0]`)

Set `mean`/`std` to your model's values when you turn `normalize` on; the shipped `[0.0, …]` /
`[1.0, …]` pair is the identity, not an ImageNet preset.

**Disable:** Nothing to do — it is inert until the scheduler runs.

## 22) Semantic Labeler (Pi4)
**What it does:** Adds object labels from camera frames (lite stub or OpenCV DNN).

**Enable:**
- `modules.semantic_labeler.enabled = true`
- `settings.semantic_labeler.backend = "opencv_dnn"` (or `"stub"`)

**Basic model (recommended first):**
Run the downloader once to fetch a lightweight MobileNet-SSD model and labels:

```bash
python -m tools.download_opencv_models
```

This populates `models/` with:
- `ssd_mobilenet_v1_coco.pb`
- `ssd_mobilenet_v1_coco.pbtxt`
- `coco_labels.txt`

The three paths `settings.semantic_labeler` ships with already point at those names, so on a fresh
install only `backend` (and `modules.semantic_labeler.enabled`) has to change.

**Disable:** `modules.semantic_labeler.enabled = false`

---

## 23) SLAM (Pi4)
**What it does:** Provides pose and mapping outputs for navigation.

**Not available in this release.** The RTAB-Map backend needs the `rtabmap` Python bindings, and those
cannot be installed: `rtabmap-py` is not on PyPI and upstream `introlab/rtabmap` no longer ships the
`python/` source directory, so `pip` has nothing to build. `full` therefore does not list it and this
module ships off. With `backend: "rtabmap"` and no bindings the module logs a warning and falls
back to the gyro stub - it does **not** disable itself, and `/state` reports
`slam_status.backend: "stub"` (#247).

**What *does* work:** `settings.slam_pi4.backend = "stub"` integrates the gyro into `slam_pose`. That
is dead reckoning — it is not visual SLAM and it does not build a map, so do not plan a navigation
feature on it.

**The clip pair, and the flags that shipped.** A camera clip is the one dataset a SLAM claim can be
measured on, so it is recorded once and replayed everywhere. `python -m tools.camera_record --seconds 60
--out data/clips/<name>` writes `clip.jsonl` plus `manifest.json` (resolution, cadence, IMU magnitude and
gyro bias, host, commit) with every motion-capable module switched off — it needs the camera, never the
legs; `--frames N` stops on a count instead of a clock, `--tick-hz` overrides the sampling cadence, and
`--json` prints the manifest alone. Then `python -m tools.slam_replay <clip> --verify` checks the clip on
its own — no camera, no SLAM library, no OpenCV, dimensions read from each frame's JPEG header — and
`python -m tools.slam_replay <clip> --host pi|pi5|pc` publishes it into the **real** loop with
`slam_pi4` on, writing one JSON report beside the clip with sustained fps, CPU per core, temperature
before and after, the module's tick percentiles and its buffered/skipped/processed/dropped/failed frame
counts. The two halves are exclusive (neither or both exits `2`); `--backend` overrides the config's
backend for one run, `--tolerance-pct` (default `25`) is the cadence check `--verify` applies, and
`--speed`, `--max-frames`, `--drain-s`, `--tick-hz`, `--out` and `--json` shape the replay and its
report.

**No on-dog verdict exists.** `slam_pi4` and `tools.validate_rtabmap_adapter` have never run on the
board — that is #327 — so the commands above are documented from the shipped parsers and this page
claims no number for any of them.

**Enable (stub only):**
- `modules.slam_pi4.enabled = true`
- `settings.slam_pi4.backend = "stub"`

The backend decision — vendor the bindings, or implement SLAM on another engine (`cv2.slam` from
opencv-contrib, or ORB-SLAM3) — is #181. Manual RTAB-Map build notes, including the known failure,
are in `scripts/install_rtabmap_pi4.md`.

**Configuration:**
- `settings.slam_pi4.rtabmap`: RTAB-Map options (database path, frame size, RGB-D, parameters)
- `settings.slam_pi4.interval_s`: SLAM update interval

**Navigation integration (optional):**
- `settings.slam_pi4.nav_hint_enabled = true`
- `settings.slam_pi4.nav_target_heading_deg = 0`
- `settings.navigation.slam_nav_enabled = true`

**Disable:** `modules.slam_pi4.enabled = false`

**Notes:**
- RTAB-Map requires camera and IMU data; see the install guide for dependencies and troubleshooting.
- If RTAB-Map is not installed or fails, the module falls back to stub mode for safe operation.

## 24) Telemetry Dashboard — removed
`modules.telemetry_dashboard` and `optional/telemetry_dashboard.py` are gone, together with the
port-8092 `ThreadingHTTPServer` they wrapped. It was a second, unauthenticated dashboard that
re-served data the control plane already publishes over one authenticated port.

What replaces each part of it:

| Dashboard endpoint | Now |
|---|---|
| `GET /` (HTML dashboard) | The web app at `GET /` on port 8420 ([§26](#26-control-plane--rest-websocket-camera-web-app)) |
| `GET /snapshot` | `GET /api/v1/state`, or the WebSocket at `GET /api/v1/events` |
| `/camera`, `camera_path` | `GET /api/v1/camera/stream`, `/camera/snapshot` |
| `/download_support_bundle` | `GET /api/v1/support-bundle` (`admin` scope) |
| `/download_slam_map`, `/download_slam_trajectory` | **Not exposed in v1.** `slam_map_data` and `slam_trajectory` are still published on the runtime context by `slam_pi4`; a route that serves them is planned with the SLAM work. |
| `trace_id` filter on `/snapshot` | `trace_id` is a field of `GET /api/v1/state`, and the support bundle carries the same snapshots |

A config that still contains `modules.telemetry_dashboard` or `settings.telemetry_dashboard` now
fails to load: the module key is refused with `api` named as its replacement (#392), and the
settings section is refused as unknown. Delete the block, and the web app replaces both.

## 25) WiFi Localization — removed
`modules.wifi_localization` and `optional/wifi_localization.py` are gone. The module scanned for
access points by shelling out to `netsh wlan show networks`, a Windows command: on Raspberry Pi
OS every scan returned `{"error": ...}`, so the feature it documented could never have worked on
the only hardware it targeted. It also had no test and was never registered in the module list.
A config that still carries `modules.wifi_localization` fails to load: the name is refused with
"module was retired; nothing replaces it" (#392).

Indoor positioning, when it comes back, belongs in `mapping/` as a source feeding the pose
estimate — not as a module that only ever worked on a developer's laptop.

## 26) Control Plane — REST, WebSocket, camera, web app

This section is the **reference**: what the surface is, what each route takes, and what the defaults
are. For the operator walkthrough — connecting, the panels, shortcuts and the troubleshooting table —
read [`WEBAPP_GUIDE.md`](WEBAPP_GUIDE.md).

**What it does:** Serves the dog to a browser or a phone. One process, one port (8420), one API,
as specified in `docs/CONTROL_API.md`:

| Surface | Path | Scope |
|---|---|---|
| Liveness | `GET /api/v1/health` | none |
| Identity | `GET /api/v1/meta` | none |
| Caller identity | `GET /api/v1/whoami` | any valid token — the caller's `device`, `scopes` and `kind`, the same shape as the socket's `welcome` frame |
| State snapshot | `GET /api/v1/state` | `state:read` |
| Head sweep | `GET /api/v1/scan` | `state:read` — the last sweep's bearings; `state.scan` carries the summary so a client fetches only when it changed |
| Map | `GET /api/v1/map` | `state:read` — occupancy cells in the mapper's own grid coordinates, capped with a `truncated` flag |
| Module list | `GET /api/v1/modules` | `state:read` |
| Decisions | `GET /api/v1/decisions` | `state:read` |
| Telemetry stream | `GET /api/v1/events` (WebSocket) | token in the `hello` frame; `hello.logs` adds droppable live log lines (`admin`) |
| Camera | `GET /api/v1/camera/stream`, `/camera/snapshot` | `state:read` (`?ticket=`) |
| Places | `GET`/`POST`/`DELETE`/`PATCH /api/v1/places[/{id}]`, `POST /places/{id}/go` | `state:read` / `config` / `move` |
| People | `GET`/`DELETE /api/v1/people`, `DELETE /api/v1/people/{id}` | `admin` — ids and names only, never an embedding |
| Motion | `POST /api/v1/command`, `/stop`, `/mode` | `move` |
| Config | `GET`/`PATCH /api/v1/config` (live keys persist into `settings.jsonc`), `GET /api/v1/calibration`, `POST /calibration/run` | `config` |
| History | `GET /api/v1/history` | `state:read` |
| Diagnostics | `GET /api/v1/logs` (`?level=` / `?contains=` filtered server-side), `/support-bundle` | `admin` |
| Web app | `GET /` and `/static/*` | same origin, token in the browser |

**The web app covers every route above.** `GET /` serves fourteen panels: Overview (subject posture,
sonar/battery/temperature/loop instruments, the "why" line behind the last decision, the head-sweep
radar), Drive (hold to
walk with the deadman drawn as a renewing ring, mode, one supervised step at a chosen speed), Tricks
(the repertoire grouped by action class, locomotion behind an arm switch), Routines (run, dry-run,
refused files, the writer), Places (teach, forget, walk, `at_anchor`), People (admin), Camera (ticket stream and
still), Decisions, History (audit, attached clients, pairing window), Map (the occupancy grid, drawn
from `GET /map`), Modules (per-module `tick_ms`
and the reason it is not running), Config (live keys only), Calibration (read-only probes) and Logs
(tail, filter, support bundle). A route with no panel is a feature only an SSH session can use, so
`tests/test_webapp_coverage.py` fails when a route in `ROUTES` is called by no panel and named in no
reasoned exclusion. A panel whose route needs a scope the token lacks says so instead of failing
blank: `people`, `logs` and `support-bundle` need `admin`, and pairing grants `state:read`, `move`
and `config`.

**Light or dark.** The console is dark-first and follows the OS when nobody has said otherwise; the
header's theme button switches to a light palette and remembers the choice in `localStorage`
(`houndmind.theme`), because a deliberate switch must survive a change of ambient light. Both palettes
are colour tokens in `style.css` and nothing else: a component rule that used a literal hex would
ignore the theme, so `tests/test_webapp_assets.py` fails if one appears or if the light block stops
restating a dark token.

**Installable, in a secure context.** `services/web/manifest.webmanifest`, `icon.svg`, the PNG icons
`icon-192.png` and `icon-512.png`, the multi-size `favicon.ico` and `sw.js` let a phone install the
console to its home screen and reload it while the device is briefly away. The manifest lists the SVG
and both PNG sizes; `index.html` links the ICO and the 192 px touch icon. The manifest and the worker
only take effect in a secure context: on plain http the manifest is ignored and no worker is
registered, which is every default install — the TLS section of `docs/INSTALL.md` is the way to change
that, and the default stays off. The worker is network-first and never caches `/api/`, so the current
`app.js` is always what a browser gets while the device answers.

**Safety notifications are opt-in, and never the only signal.** With a secure context the header shows
a `notify` button; the permission prompt happens on that click and never on load, and the button says
`notify blocked` if the browser refuses. When granted, `command_vetoed`, `command_expired` and
`safety_action` raise a desktop notification — the same three the ticker tints as vetoes. The ticker
records every event regardless, and the dog's own stop path is on the device: a notification is an
extra signal, not the safety mechanism.

**Several dogs, one console at a time.** The header's picker lists the device this page was served by
plus the ones you have added, and choosing one navigates the tab to that dog's console — `add a
device…` asks for its URL once. Each device is a different origin, so each keeps its own token in its
own `sessionStorage`: switching back asks for that token again in a new tab, and that is the same
per-tab rule as before rather than a new one. Nothing about the list leaves the browser, and no panel
builds an origin of its own — `tests/test_webapp_assets.py` fails if one starts to.

**The token.** Generated on first start by `services/auth.py::TokenStore` and written to
`~/.houndmind/api_token` with mode 0600. It is never in `config/settings.jsonc`, never in a log
line and never in this repository. There is no token-generator script to run: the runtime creates
the file if it is missing, on the first start of `python -m houndmind_ai`, with the directory `0700`
and the file `0600`. The installer does not create it, so a fresh install has no token file until
the runtime has run once. To read it on the device — the console's token field takes exactly this
string:

```bash
# prints the token, so run it on the device rather than a shared shell
grep -m1 . ~/.houndmind/api_token

# and confirm it is still private: expect "600" and the path
stat -c '%a %n' ~/.houndmind/api_token
```

Never paste that output into an issue, a chat or a screenshot. To pair a phone or a second browser,
open a pairing window and enter the 6-digit code it prints — the code is single-use and expires after
five minutes.


**It is not encrypted by default.** The control plane speaks plain HTTP on port 8420: the token, every
command and every camera frame travel in the clear. The token is the whole security boundary, so
anyone watching the network reads `move` and `config` out of it — and `admin` if they catch the device
token itself. Keep the dog on a network you trust, or close the door: `"host": "127.0.0.1"` plus an
SSH tunnel, a firewall rule admitting only your devices, or a TLS-terminating proxy in front. Never
port-forward 8420 to the internet.

**The camera does not take the token in a URL.** An `<img>` tag cannot set a header, so the stream used
to carry `?token=` — the operator credential, in browser history and every access log. It now carries
`?ticket=`: `POST /api/v1/camera/ticket` mints a value good for 60 seconds, one use, granting
`state:read` on a single frame. The web app mints its own.

**Turning TLS on** is one key — `"tls_enabled": true` — and the certificate is generated on first
start, self-signed, for this device. Each client trusts it once;
`docs/INSTALL.md` [§TLS](INSTALL.md#tls-for-the-control-plane-optional) has the
browser, phone and `curl` steps, including the part that bites: an Android HTTP client rejects a
self-signed certificate by default unless the app carries its own trust configuration.

```bash
# Show a pairing code (valid 5 minutes, single use)
# With TLS on, use https:// and add --cacert ~/.houndmind/tls/cert.pem
curl -H "Authorization: Bearer $(cat ~/.houndmind/api_token)" \
     -X POST http://127.0.0.1:8420/api/v1/pair/open
```

Every motion command is judged by the interlock exactly as an internal producer is. A refusal
answers `409` with `veto` and `detail`, and the client is expected to display the reason. `rest`
mode refuses client motion with a reason; `POST /api/v1/stop` is never vetoed, and it parks the
runtime in `rest` as well as stopping the motion in flight (#333).

**Config** (`settings.api`, and `modules.api` for the on/off switch):

| Key | Default | Meaning |
|---|---|---|
| `host` | `0.0.0.0` | Bind address. The token is the security boundary, not the bind — and the traffic is cleartext. |
| `port` | `8420` | One port for REST, WebSocket, MJPEG and the web app. |
| `token_path` | `~/.houndmind/api_token` | Where the device token is written on first start (`0600`). |
| `tls_enabled` | `false` | Serve HTTPS instead of HTTP. Off means cleartext — see the warning above. |
| `tls_cert` | `~/.houndmind/tls/cert.pem` | Certificate. Generated self-signed on first start when missing while TLS is on. |
| `tls_key` | `~/.houndmind/tls/key.pem` | Private key for that certificate, `0600`. |
| `state_hz` | `10.0` | Telemetry push rate. |
| `pairing_enabled` | `true` | Allow pairing codes. |
| `pairing_attempts_per_minute` | `5` | Rate limit per peer. |
| `command_queue` | `64` | Bounded inbox; a full queue is `429`, never added latency. |
| `command_ack_timeout_s` | `0.5` | How long a `POST /command` waits for the interlock before `503`. |
| `link_loss_s` | `6.0` | A client that stops pinging loses its command and the runtime parks in `rest`. |
| `max_clients` | `8` | Sessions kept; the least recently seen idle one is evicted. |
| `log_tail` | `200` | Default and maximum `?tail=` for `/logs`. |
| `discovery_enabled` | `true` | Advertise the control plane over mDNS so a client finds it by name (#38). Off means address-only. |
| `discovery_name` | `houndmind` | The mDNS instance name, so two dogs on one LAN stay distinguishable. |

**Disable:** `modules.api.enabled = false` removes the network surface entirely — the dog still
runs, and nothing listens. That is the right setting for a dog that should never be reachable.

**Not in v1:** remote access beyond the LAN and accounts. `POST /api/v1/calibration/run` is
implemented and is **read-only**: it dispatches the four calibration requests that read, never one
that writes an offset, so it needs no physical confirmation. A calibration that moves the dog stays
a device action (`python -m tools.calibrate_servos --apply`,
[`CONTROL_API.md` §10](CONTROL_API.md#10-calibration)).

---

## 27) Path Planning (A* helper)

**What it is:** `houndmind_ai.mapping.path_planner.astar`, a dependency-free A* over a grid of `0`
(free) / `1` (obstacle), plus the example below. It is a library function with **no caller in the
runtime**: `path_planning_enabled` and the `path_planning` context key went with the hook that
produced them ([#121](https://github.com/seven-lynx/HoundMind/issues/121)), because a grid route needs
a position estimate this stack does not have.

**Use instead:** `place_navigator` walks to a taught place (`docs/CONTROL_API.md` [§8](CONTROL_API.md#8-places)), and
`obstacle_avoidance` handles everything inside one scan sweep.
 
Note: setting `mapping.path_planning_enabled` or `mapping.goal` is now an unknown-key error at load.
`goal` never was a key, so the old text here stopped the runtime at startup.

**Example:**
```python
from houndmind_ai.mapping.path_planner import astar

grid = [
    [0, 0, 0, 1, 0],
    [1, 1, 0, 1, 0],
    [0, 0, 0, 0, 0],
    [0, 1, 1, 1, 0],
    [0, 0, 0, 0, 0],
]
start = (0, 0)
goal = (4, 4)
path = astar(grid, start, goal)
print("Path:", path)
# Output: [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2), (3, 2), (4, 2), (4, 3), (4, 4)]
```

**Not a runtime feature:** there is nothing to enable or disable. The two keys the old text told you
to set (`path_planning_enabled`, `goal`) are gone from the schema, and setting them is a load error.

---

## 28) Profiles

`profile` in `config/settings.jsonc` ships as `auto`, which asks `board/detect.py` which Raspberry Pi
this is; `HOUNDMIND_PROFILE` overrides it at launch.

| Profile | What it sets |
|---|---|
| `auto` | Default. Use the detected board's profile: `pi4` or `pi5`. On a host with no device tree (CI, a workstation, a container) it uses `pi4` and logs the fallback at info. |
| `pi4` | `loop.tick_hz: 10`, faster scan cadence, and Pi4/5-only modules **permitted** — still individually `enabled: false`. |
| `pi5` | Same cadence and enablement as `pi4`, plus thermal warning thresholds that suit a board which idles near 65 °C and throttles at 80 °C. |
| `pet` | The end-user set for a dog that is left running: `loop.tick_hz: 10` and the read-only `health` sampler on, so the console shows CPU and temperature. Everything else is inherited — `safety`, `sensor_health` and `balance` stay off until the 30-minute soak in #26 is recorded, because a profile must never flip a safety module on its own. Select it with `"profile": "pet"` or `HOUNDMIND_PROFILE=pet`. |

An unsupported board (Pi 3 and older) is a load-time error, not a silent fallback: the message names
the model and the last release that supported it. `v2026.01.18` is that release.

A profile enables capability, never a feature. Pi4/5 modules (vision feed, face recognition, semantic
labeling, SLAM, voice assistant) stay off until you turn that module on and validate it on the bench.

---

## 29) How to Disable Any Feature

1. Open `config/settings.jsonc`.
2. Find the module under `modules`.
3. Set `"enabled": false`.
4. Restart HoundMind.

Disabling is always safe: a module that is off publishes nothing, and every consumer reads the
validity flags instead of assuming a value. To remove the network surface entirely, disable
`modules.api` — the dog keeps running with nothing listening.

---

## 30) Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ModuleNotFoundError: pidog` | Install the SunFounder PiDog software first, then HoundMind in the **same** venv. It is not on PyPI. |
| A module shows `failed` in `GET /api/v1/modules` | Read its `detail`. A `failed` module is a bug; a `disabled` one is configured. |
| Config refuses to load | An unknown or misspelled key is a load-time error with a did-you-mean. Delete or fix the key — the runtime will not start on a bad config. |
| Camera frames never arrive | `settings.vision_pi4.backend` to `"opencv"` if `picamera2` fails. Check `python -m tools.camera_check --list-devices`. |
| `409 vetoed` on every forward | `veto` says why: `obstacle` (something is 12 cm away), `tilt` (right the dog), `low_voltage`, `mode` (`rest` refuses clients), or `expired` (the deadman ran out). |
| No logs on disk | `settings.logging.log_dir` and `logging.enable_file`. See `docs/LOGGING.md`. |
| Servos jitter | Lower `speed`, reduce `step_count`, and check the servo offsets were not overwritten.
