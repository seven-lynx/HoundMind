# HoundMind User Guide

Status: **guide** - one end-to-end tour of HoundMind for the owner and the module author.

One guide for one repository: `https://github.com/seven-lynx/HoundMind` (local checkout
`<repo-root>`). Researched 2026-12-21.

## Table of contents

1. [What this tool is](#1-what-this-tool-is)
2. [Install and requirements](#2-install-and-requirements)
3. [Quick start](#3-quick-start)
4. [Concepts and data model](#4-concepts-and-data-model)
5. [Command reference](#5-command-reference)
6. [Configuration and environment](#6-configuration-and-environment)
7. [Input and output formats](#7-input-and-output-formats)
8. [Typical workflows and recipes](#8-typical-workflows-and-recipes)
9. [Errors and troubleshooting](#9-errors-and-troubleshooting)
10. [Limits, guarantees and caveats](#10-limits-guarantees-and-caveats)
11. [For skill authors](#11-for-skill-authors)
12. [Proof appendix](#12-proof-appendix)

---

## 1. What this tool is

HoundMind is a unified AI control framework for the SunFounder PiDog robot dog. One Python runtime
reads the sensors, fuses them, decides one motion command per tick, and exposes a token-gated
control plane (REST plus WebSocket plus a web app) on a single port, 8420. It replaces the vendor's
demo scripts with one supervised runtime for movement, sensors, navigation, mapping, safety, and
logging (`README.md:7`, `README.md:5-7`).

- **Who it is for**: an owner operating a real PiDog on a Raspberry Pi 4 or 5, and a developer
  writing modules against the runtime context contract.
- **What it is not**: a simulator. Simulation/shim mode was removed; every feature requires real
  PiDog hardware (`README.md:7`, `README.md` "Notes"). It is not a general robotics framework and
  not a cloud service. The language-model assistant is optional and off by default.
- **License**: GNU GPL v3 (`LICENSE:1-2`).
- **Repository URL**: `https://github.com/seven-lynx/HoundMind` (`git remote -v`).
- **Current version**: `2026.11.16` (`pyproject.toml:7`, `README.md:5`). The checked-out tree is
  ahead of that tag (`git describe --tags` gives the current count; at research time it was 89
  commits, `v2026.11.16-89-g186f483`).

## 2. Install and requirements

- **OS and board**: Raspberry Pi 4 or 5, preferred Raspberry Pi OS Bookworm (64-bit). Pi 3 and
  older are refused at install and at load (`README.md` "Current scope", `docs/QUICKSTART.md:23-24`).
- **Runtime**: Python 3.11 to 3.13; 3.10 is end-of-life and refused (`pyproject.toml:15`).
- **Runtime dependencies**: `json5`, `aiohttp>=3.9,<4` (`pyproject.toml:22`). Verified importable in
  the repo venv: `json5 0.17.3`, `aiohttp 3.14.5`.
- **Optional presets**: `lite` (empty), `full` (numpy, scipy, opencv-contrib-python,
  face_recognition, SpeechRecognition, pyaudio, sounddevice, pyttsx3, vosk); `dev` adds
  ruff/pytest/mypy (`pyproject.toml:24-37`). `rtabmap-py` is deliberately absent from `full`
  (not on PyPI, #181).
- **Install (recommended, on the Pi)**: `bash scripts/install_houndmind.sh`. It reads the board from
  the device tree, refuses a Pi 3, installs vendor libraries (robot-hat, vilib, pidog) and HoundMind
  into one venv (`README.md` "Installer Quickstart").
  - Installer flags (`docs/INSTALL.md:185-198`): `--preset auto|lite|full` (default `auto`; Pi 4
    -> full, Pi 5 -> lite), `--run-i2samp` (run PiDog audio setup), `--auto-system-deps` (apt
    install build deps), `--build-rtabmap` (clone/build RTAB-Map, slow).
  - Env: `RUN_I2SAMP=1` enables audio setup non-interactively (`docs/INSTALL.md:202`).
- **Developer install**: `pip install -e .[lite]` or `.[full]`; or run from a checkout with
  `PYTHONPATH=src` (`README.md` "Developer installation").
- **Check the install works**:

  ```
  python -m tools.installer_verify
  ```

  prints `Installer check: OK` and exits 0 (`docs/TOOLS.md` section 3).

## 3. Quick start

The smallest end-to-end sequence, read-only (nothing moves the dog), from `docs/QUICKSTART.md`:

```bash
bash scripts/install_houndmind.sh          # 1. install (vendor libs too)
source .venv/bin/activate
python -m tools.installer_verify           # 2. "Installer check: OK", exit 0
python -m tools.hardware_checkup --skip-motion  # 3. read sensors only
python -m tools.smoke_test                 # 4. loop + sensors, "[smoke] PASS"
python -m houndmind_ai                     # 5. start runtime (Ctrl+C to stop)
TOKEN=$(cat ~/.houndmind/api_token)
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8420/api/v1/state | head -c 400
```

Then open `http://<pi-address>:8420/` in a browser and paste the token.

A pass on step 5 prints `Board pi4 (...), profile pi4`, then one log line per module. Verified on
this checkout with no board present, read-only:

```
python -m houndmind_ai --dry-run
```

printed `Dry run: 39 modules built, nothing started, no tick` and exited 0.

## 4. Concepts and data model

From `docs/GLOSSARY.md` (one line each):

- **module** - one runtime component with start/tick/stop, registered in `main.build_registry`.
- **tick** - one pass of the loop: read sensors, fuse, decide, emit at most one motion command.
  `loop.tick_hz` is ticks per second.
- **context** - the `RuntimeContext` dict every module reads and writes; its keys are a contract.
- **HAL** - hardware abstraction layer; the only code allowed to touch `pidog`/`robot_hat`.
  `FakeDogHAL` is the test stand-in.
- **intent / intent board** - a producer's request to move; a ranked table with one slot per
  source, expiring unless refreshed.
- **gateway** - `motion_gateway`: ranks intents, runs the winner through the interlock, publishes
  `motion_command`.
- **interlock** - the non-optional veto layer before a servo (tilt, obstacle, low battery, mode,
  expired command).
- **deadman** - a motion command's expiry; a dropped connection cannot leave the dog walking.
- **veto** - reason a command did not run: `obstacle`, `tilt`, `low_voltage`, `sag`, `mode`,
  `expired`.
- **action / repertoire** - a named thing the dog can do; the full catalogue
  (`config/actions.jsonc`).
- **routine** - a JSON file listing steps the dog plays; data, never code.
- **place** - a named spot taught by heading and distance.
- **profile** - board profile (`pi4`, `pi5`), resolved from the device tree when `profile: auto`.
- **control plane** - the single HTTP + WebSocket listener on 8420; the only network surface.
- **device token / pairing code / ticket** - auth: token at `~/.houndmind/api_token` (0600);
  six-digit five-minute single-use pairing code; single-use 60 s camera ticket.
- **decision record** - one tick's answer to "what won, what was refused, why", behind
  `/decisions`.

One tick, end to end:

```
sensors -> HAL -> modules -> intent board -> motion_gateway -> interlock -> servo
                                            |                          |
                                            |                          v
                                            |                  motion_command (published)
                                            v
                                       veto reasons (obstacle, tilt, low_voltage, sag, mode, expired)
```

**State on disk (authored vs derived):**

- **Authored**: `config/settings.jsonc` (the only user-facing config), `config/actions.jsonc`,
  routine files, `~/.houndmind/api_token`, `~/.houndmind/places/views`, `~/.houndmind/face/`
  (biometric).
- **Derived**: `logs/houndmind.log`, `logs/houndmind_events.jsonl`, `logs/houndmind_decisions.jsonl`,
  `data/home_map.json`, `data/calibration.json`, clip dirs (`clip.jsonl` + `manifest.json`).
- **Reset/clean**: delete the derived files; the token is regenerated on first start. There is no
  `make clean`. Calibration reset is `python -m tools.imu_calibrate --reset`, and re-trim via
  `calibrate_servos`.

## 5. Command reference

Every verb and flag, condensed from `docs/TOOLS.md` (27 tools) and `src/houndmind_ai/main.py`.
All tools run as `python -m tools.<name>` after `pip install -e .`; from a bare checkout use
`PYTHONPATH=src python -m tools.<name>`.

### 5.1 Runtime

`python -m houndmind_ai [--config PATH] [--dry-run]` (console script `houndmind` ->
`houndmind_ai.main:main`, `pyproject.toml:40`).

| Flag | Default | Meaning |
|---|---|---|
| `--config PATH` | none | settings file other than `config/settings.jsonc` |
| `--dry-run` | off | load/validate config, list modules, exit without ticking (`main.py:232,238`) |

Exit codes: 0 normal; 2 config load error (`main.py:250`); 3 servo bus already held by another
process (`main.py:279`).

### 5.2 Motion-risk rule

No motion-capable tool moves the dog unless asked. `hardware_checkup` moves unless `--skip-motion`;
`smoke_test` moves only with `--include-motion`; `calibrate_servos` with `--interactive`;
`servo_level` with `--apply`; `step_calibrate` unless `--fake`. Everything else is read-only.

### 5.3 Device CLIs

- **installer_verify** - prove imports and the HAT speaker route. Flags: `--preset {lite,full}`
  (default `lite`); `--chain`; `--run-chain`. Exit 0 = OK.
- **hardware_checkup** - read each sensor once, then (unless skipped) stand/turn/sweep. Flags:
  `--skip-motion`; `--pause <s>` (default 0.6); `--config <path>`. Exit 0 all answered, 1
  no-reading, 2 no dog.
- **smoke_test** - run the runtime N cycles, motion off. Flags: `--config`; `--cycles <n>` (20);
  `--tick-hz <n>` (5); `--include-motion`. Pass = `[smoke] PASS`.
- **camera_check** - probe/capture one frame. Flags: `--list-devices`; `--max-index <n>` (5);
  `--index <n>` (0); `--save <path>`.
- **list_audio_devices** - list sound devices. No flags.
- **collect_support_bundle** `[output.zip]` - zip logs + `metadata.json` + config.
- **replay_decisions** `[path]` - replay a decision log through a fake plane (no dog). Flags:
  `--corpus <dir>`; `--speed <x>` (1.0, 0 = no wait); `--limit <n>` (0 = all); `--check`;
  `--host`/`--port`; `--token-path`; `--linger <s>`. Exit 0 passed, 1 case failed, 2 manifest.
- **download_opencv_models** - fetch the SSD-MobileNet COCO model. Flags: `--dest <dir>` (models).
- **validate_rtabmap_adapter** - probe RTAB-Map. Flags: `--camera <i>`; `--image <path>`;
  `--count <n>` (5).
- **calibrate_servos** - read/save servo trim. Flags: `--set JOINT=DEG` (repeatable, clamp +-20);
  `--apply` (save); `--interactive` (moves); `--only JOINT`; `--step DEG` (0.44). Exit 0 saved or
  nothing, 1 write-back mismatch, 2 usage/no trim/no dog.
- **imu_calibrate** - measure IMU bias/scale on six faces (you rotate, not the tool). Flags:
  `--apply`; `--reset`; `--seconds` (2.0); `--samples` (20). Exit 0 measured/reset, 1
  incomplete/IMU/write, 2 usage.
- **servo_level** - solve leg trim against the IMU. Flags: `--apply` (moves); `--iterations` (3);
  `--probe-deg` (2.0); `--target` (1.0); `--max-trim` (20.0). Exit 0 done/dry, 1 prereq/IMU/solve,
  2 usage.
- **audio_check** - did sound leave the speaker (records while playing). Flags: `--list`;
  `--verify`; `--device NAME` (default); `--mic NAME` (plughw:3,0); `--tone HZ`; `--say TEXT`;
  `--play FILE`; `--analyse FILE`; `--amp on|off`; `--pin PIN` (20; Robot HAT V5 needs 12);
  `--no-amp`; `--seconds S` (2.0); `--min-delta DB` (10); `--json`. Exit 0 EMITTED, 1 SILENT,
  2 usage.
- **schema_export** - print/write the settings JSON Schema 2020-12. Flags: `--out <path>`;
  `--indent 0`.
- **bench_tick** - tick the module list on a FakeDogHAL. Flags: `--ticks <n>` (300); `--hz <n>`
  (10); `--disable <names>`; `--json`.
- **map_inspect** `[path]` - print a home map's contents. Flags: `--json`; `--width`; `--wall-cm`.
  Exit 0 loads, 1 does not.
- **step_calibrate** - measure cm per `forward` gait cycle against a wall (moves unless `--fake`).
  Flags: `--confirm-clearance` (mandatory on hardware); `--measure {distance,reverse,head-zero}`;
  `--surface NAME`; `--commands <n>` (5); `--stop-at <cm>` (45); `--speed`; `--min-volts` (7.9);
  `--record-trace`; `--pause`; `--fake-step-cm`; `--config`; `--apply`; `--json`; `--fake`.
  Exit 2 if no `--confirm-clearance` and no `--fake`.
- **place_match** `<views-dir> <frames-dir>` - score frames against taught place views. Flags:
  `--min-score` (0.45); `--json`. Exit 0 scored, 1 no views/frames/not-image.
- **camera_record** - record a clip for SLAM measurement (needs camera, not legs). Flags:
  `--out DIR` (data/clips); `--seconds S` (60); `--frames N`; `--tick-hz N`; `--config`; `--json`.
  Exit 0 recorded, 1 no frames, 2 usage, 3 servo bus held.
- **slam_replay** `<clip>` - replay a clip. Flags: `--verify` (offline) or `--host {pi,pi5,pc}`;
  `--backend NAME`; `--speed F` (1.0); `--max-frames N`; `--drain-s F` (1.0); `--tick-hz N`;
  `--config`; `--out`; `--tolerance-pct F` (25); `--json`. Exactly one of `--verify`/`--host`,
  else exit 2. Exit 0 verified/replayed, 1 bad clip/no frame, 2 usage, 3 servo bus held.
- **validate_phrases** - check every voice phrase reaches an action. Flags: `--config`; `--json`.
  Exit 0 resolves, 1 dead target, 2 config won't load.
- **validate_config** - would the runtime start from this file. Flags: `--config`; `--json`.
  Exit 0 loads, 1 schema refused, 2 missing/unreadable/unparseable.
- **validate_calibration** - check saved servo trim vs twelve channels. Flags: `--file`;
  `--config`; `--json`. Exit 0 consistent/absent, 1 finding, 2 config/read fail.
- **soak_run** - tick the registry on a fake dog for N ticks (no HAL, no listener). Flags:
  `--config`; `--ticks N` (2000); `--warmup N` (30); `--script NAME|PATH`; `--json`. Exit 0
  report, 1 no timing, 2 flag/script/config refused.
- **validate_routines** - load a routines dir the way the runtime does. Flags: `--dir PATH`;
  `--config`. Exit 0 all loaded, 1 refused, 2 dir missing/config won't load.
- **soak_thermal** - sample `vcgencmd measure_temp` and `get_throttled` through a thermal soak,
  write a CSV, and fail when the supply or cooling is not holding. Flags: `--duration-s N` (1800;
  0 takes one sample); `--interval-s S` (1.0); `--out PATH` (`logs/soak_thermal.csv`);
  `--temp-limit-c C` (80.0); `--sustained-samples N` (5). Exit 0 clean, 1 thermal, voltage,
  throttle or missing reading, 2 refused arguments, unwritable CSV or `vcgencmd` failure. It only
  reads the vendor commands and writes the CSV; it never touches the servos or the API.
- **soak_report** - check an SE5 device soak's `summary.md` and print its numbers. Flags: `--json`.
  Exit 0 complete and clean, 1 a missing, repeated or out-of-order phase, an empty phase, a finding,
  a missing number or an unnamed commit, 2 unreadable or not an SE5 report. Read-only; it reads the
  report file only and never runs the soak or touches the dog.

## 6. Configuration and environment

- **Config file**: `config/settings.jsonc` (JSONC with comments; the only user-facing file). Loaded
  by `houndmind_ai.core.config.load_config`; the schema is generated from `kernel/config_schema.py`
  (the same tree the loader enforces, `docs/TOOLS.md` section 16).
- **Structure**: `profile` (auto|pi4|pi5|pet), `profiles.*`, `loop.tick_hz` (default 5 in the file,
  10 in the pi4/pi5/pet profiles), `modules.<name>.enabled/required`, and `settings.*` for tuning.
- **Environment variables**: `HOUNDMIND_PROFILE` (override profile); `HOUNDMIND_TRACE_ID` (trace
  id); `RUN_I2SAMP=1` (installer); `LLM_API_KEY` (assistant key, never in the file).
- **Precedence**: `HOUNDMIND_PROFILE` wins over `profile: auto` device-tree detection; the assistant
  key environment wins over the 0600 key file (`settings.jsonc` assistant block).
- **Scope**: everything is per-install on the Pi. No machine-wide config. The web app, config and
  schema are packaged inside the wheel (`pyproject.toml` `[tool.setuptools.package-data]`).
- **Local-only/secret**: `~/.houndmind/api_token` (0600, written on first start, never logged);
  `~/.houndmind/llm_key`; `~/.houndmind/face/` (biometric). Token path via `settings.api.token_path`.
- **Config validation**: `python -m tools.validate_config` (whole file) vs
  `POST /api/v1/config/validate` (one PATCH section). Both judge with the same specs.

## 7. Input and output formats

- **Settings schema**: JSON Schema draft 2020-12, generated by `tools.schema_export`. Verified:
  output begins `{"$schema": "https://json-schema.org/draft/2020-12/schema", ...}` and declares
  `additionalProperties: false` on strict sections and `minimum`/`maximum` on numerics.
- **Runtime log**: `logs/houndmind.log`, one JSON object per line. Four context fields:
  `device_id`, `trace_id`, `runtime_tick`, `tick_ts` (`docs/LOGGING.md` "Record fields").
- **Event JSONL**: `logs/houndmind_events.jsonl`, one snapshot per interval.
- **Decision JSONL**: `logs/houndmind_decisions.jsonl`, one record per tick (off by default,
  `decision_log_file_enabled: false`; the `/decisions` ring runs regardless).
- **Home map**: `data/home_map.json` (version, saved-at, cell size, grid, samples; read by
  `map_inspect` and the runtime's `mapping/home_map.py`).
- **Calibration**: `data/calibration.json`, key `last_result.servo_zero_offsets` (twelve channels).
- **Routines**: JSON files listing steps (`docs/ROUTINES.md`).
- **SLAM clip**: `clip.jsonl` plus `manifest.json` (resolution, cadence, IMU magnitude/gyro bias,
  host, commit).

## 8. Typical workflows and recipes

- **First use**: install -> `installer_verify` -> `hardware_checkup --skip-motion` -> `smoke_test`
  -> start runtime -> open web app (the seven steps in section 3).
- **Daily loop**: start runtime; watch `/api/v1/state`; drive via the web app; `Ctrl+C` to stop.
- **First motion, safely**: follow `docs/HARDWARE_TEST.md` (six-step ladder); the first motion run
  is deliberately not on the quickstart page.
- **Calibrate**: `calibrate_servos` (read, then `--apply` or `--interactive`), `imu_calibrate
  --apply`, then `servo_level --apply` on a flat surface; verify with `validate_calibration`.
- **Debug "why did it do that"**: enable the decision JSONL, then `replay_decisions
  logs/houndmind_decisions.jsonl --check` (or `--speed 4`).
- **Recovery/report**: `collect_support_bundle out.zip` and send it.
- **Automation/soak before enabling safety modules**: `python -m tools.soak_run --ticks 5000`.

## 9. Errors and troubleshooting

Common refusals and failures (`README.md` "Troubleshooting (Quick)", `docs/TOOLS.md`):

| Message | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: pidog` | pidog is not on PyPI | run the guided installer (clones sunfounder/pidog into the same env) |
| `ERROR: Could not find a version that satisfies the requirement pidog` | same | use the installer |
| Camera not opening | camera not enabled or wrong device | enable Camera in `raspi-config`; try another device index |
| Port in use | 8420 is the only listener | change `settings.api.port` or set `modules.api.enabled = false` |
| face_recognition/dlib/pyaudio/vosk build errors | newer OS toolchain | use Bookworm or `--preset lite` |
| Bad config stops the process (exit 2) | config refused before touching hardware (`main.py:250`) | run `validate_config` to see every problem without booting |
| First distance reading is `None` on a healthy dog | vendor caches the ultrasonic sample (#108) | re-run `hardware_checkup --skip-motion` |

**Evidence**: logs under `logs/`; the support bundle; the decision ring at `/api/v1/decisions`.

## 10. Limits, guarantees and caveats

- **Hardware only**: no simulation mode; Pi 3 and older refused (`README.md:7`,
  `docs/QUICKSTART.md`).
- **Plaintext HTTP**: the token crosses the LAN in the clear; enable `"tls_enabled": true` for a
  self-signed cert, and keep 8420 off the internet either way (`README.md` "Control plane").
- **Watchdog never poses the dog**: on stale data it holds motion with a `stop` and restarts
  modules with backoff (`README.md` "Notes").
- **Optional vision/voice/Pi4 modules are disabled by default**; safety/throttling are opt-in.
- **SLAM**: the `rtabmap` backend is not installable from PyPI (#181); the module falls back to
  `stub` (dead reckoning). The A* helper `astar` is a library function, not wired to the runtime
  (#121).
- **Audio**: on the bench dog the HAT speaker `--verify` has never reached `EMITTED` (#254); a
  SILENT verdict is that defect, not evidence against a fresh install (`docs/TOOLS.md` section 15).
- **Decision JSONL is off by default** (about 9 MB/hour at 10 Hz, `docs/LOGGING.md:22`); turn it on
  before you need it.
- **Uninstall/cleanup**: no packaged uninstall; see [Uninstalling](INSTALL.md#uninstalling) in the
  install guide - stop and disable the service, then remove the checkout and `~/.houndmind/`.

## 11. For skill authors

- **Verbs an agent calls**: the 27 device CLIs in section 5, all with a `main(argv) -> int` entry
  point so `python -m tools.<name>` and a test can both call it (`docs/TOOLS.md` "Adding a tool").
- **What an agent must never do**: move the dog without the explicit motion flag; run
  `hardware_checkup` without `--skip-motion`; run `step_calibrate` without `--confirm-clearance`;
  kill a moving dog with `kill -9` (let it stop cleanly, `docs/QUICKSTART.md`).
- **Gates**: prefer the read-only ladder (`installer_verify`, `hardware_checkup --skip-motion`,
  `smoke_test`); `--dry-run` / `--check` / `--json` are the no-side-effect forms; every
  motion-capable tool defaults to dry and requires an explicit flag.
- **Source of truth**: `docs/TOOLS.md` (flag reference and exit codes), `docs/HARDWARE_TEST.md`
  (order and pass criteria), `docs/FEATURES_GUIDE.md` (module behavior), `kernel/config_schema.py`
  (settings schema), `src/houndmind_ai/main.py` (runtime flags and exit codes).

## 12. Proof appendix

| Assertion | Evidence |
|---|---|
| Version is 2026.11.16 | `pyproject.toml:7`; `README.md:5` "Release: v2026.11.16" |
| Python 3.11-3.13 | `pyproject.toml:15` `requires-python = ">=3.11,<3.14"` |
| Runtime deps json5 + aiohttp | `pyproject.toml:22`; `python -c "import json5, aiohttp"` -> `json5 0.17.3`, `aiohttp 3.14.5` |
| License GPL-3.0 | `LICENSE:1-2` "GNU GENERAL PUBLIC LICENSE ... Version 3" |
| Repo URL | `git remote -v` -> `origin https://github.com/seven-lynx/HoundMind.git` |
| Tree is ahead of tag | `git describe --tags` (at research time -> `v2026.11.16-89-g186f483`) |
| Entry point | `pyproject.toml:40` `houndmind = "houndmind_ai.main:main"`; `__main__.py` calls `main()` |
| Runtime flags `--config`, `--dry-run` | `src/houndmind_ai/main.py:232,238` |
| Runtime exit 2 on bad config | `src/houndmind_ai/main.py:250` `raise SystemExit(2)` |
| Runtime exit 3 on bus busy | `src/houndmind_ai/main.py:279` `raise SystemExit(3)` |
| 39 modules built on shipped config | `python -m houndmind_ai --dry-run` -> `Dry run: 39 modules built, nothing started, no tick` (exit 0) |
| No board -> pi4 profile fallback | dry-run stderr `No Raspberry Pi board detected; using the 'pi4' profile` |
| Shipped config is valid | `python -m tools.validate_config` -> `0 error(s), 0 warning(s)` (exit 0) |
| Schema is JSON Schema 2020-12 | `python -m tools.schema_export --indent 0` -> `{"$schema": "https://json-schema.org/draft/2020-12/schema", ...}` |
| Venv Python 3.13.13 | `.venv-313\Scripts\python.exe --version` -> `Python 3.13.13` |
| Installer flags | `docs/INSTALL.md:185-198` (`--preset`, `--run-i2samp`, `--auto-system-deps`, `--build-rtabmap`); `scripts/install_houndmind.sh:52,70` |
| 27 device CLIs | `src/tools/` listing; `docs/TOOLS.md` sections 3-29 |
| Token at ~/.houndmind/api_token, port 8420 | `README.md` "Control plane"; `config/settings.jsonc` `api` block |
| Decision JSONL ~9 MB/hour at 10 Hz | `docs/LOGGING.md:22` (also `docs/FEATURES_GUIDE.md:1094`) |

### Unverified

- The "pet" value of `profile` appears in `config/settings.jsonc`/schema; its runtime behavior is
  not exercised in this checkout and is carried forward from the brief without a separate command
  output. Treat `pet` as unverified until run on matching hardware.

---

## Suggested reading

- `docs/TOOLS.md` - the full flag and exit-code reference for every device CLI (primary source for
  section 5).
- `docs/QUICKSTART.md` - the seven read-only commands from a flashed card to a dog that answers.
- `docs/FEATURES_GUIDE.md` - what each module does and how to enable/disable it.
- `docs/CONTROL_API.md` - the REST/WebSocket contract, scopes, pairing, and endpoints.
- `docs/HARDWARE_TEST.md` - the six-step bench ladder and pass criteria before each step.
- `src/houndmind_ai/main.py` - the runtime entry point, module registry order, and exit codes.
