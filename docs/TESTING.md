# Testing — the suite, what it proves, and what it cannot

Status: **guide** — how to run the tests, what a test may touch, and which claims need a dog instead.
Pairs with: [`HARDWARE_TEST.md`](HARDWARE_TEST.md) (the on-device ladder), [`TOOLS.md`](TOOLS.md) (the
validators), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (what CI runs)

## Run it

```bash
pip install -e .[lite,dev]          # once per machine
PYTHONPATH=src python -m pytest -q                       # the suite
PYTHONPATH=src python -m pytest -q tests/test_gateway.py # one file
PYTHONPATH=src python -m pytest -q -k watchdog           # one subject
```

On Windows PowerShell: `$env:PYTHONPATH='src'; python -m pytest -q`.

`pytest` alone also works: `pyproject.toml` sets `testpaths`, `python_files` and `pythonpath`, so the
package is importable without the environment variable in most shells. The gate commands are `python
-m ruff check src`, `pytest -q` and `mypy src --ignore-missing-imports` — the same three CI runs, in
that order.

CI's `package` job builds the sdist and wheel, and `artifact_smoke` downloads both, installs each
into its own clean virtual environment, and runs `houndmind --config config/settings.jsonc
--dry-run`. That is the built-artifact check on the release path: an artifact missing files or
dependencies fails the job instead of only the installed copy.

## What a test may touch

- **No dog, no camera, no speaker, no network.** `tests/` is hardware-free by rule; a test that needs
  the Pi belongs in `src/tools/`, where a human runs it.
- **`hal/fake.py::FakeDogHAL` is the sanctioned stand-in.** It records `calls`, models distance, IMU
  and battery validity, and takes the bus lock the vendor would. `test_hal_contract.py`,
  `test_hal_wiring.py` and `test_interlock.py` are built on it.
- **A dummy context is enough** for a module: `tests/test_sensor_health.py` shows the two-method
  object (`get`/`set`) a `Module` actually uses.
- **`monkeypatch` for a vendor module**: install a stand-in in `sys.modules` (`tests/test_optional_vision.py`
  does it for `vilib`), or patch the module's own seam (`tests/test_camera_check.py`).
- **Never assert on wall-clock timing without a tolerance.** A 50 ms budget asserted to the
  millisecond fails on a loaded CI box and teaches nobody anything.
- **A default the user relies on is a test.** `tests/test_shipped_defaults.py` reads
  `config/settings.jsonc` raw and asserts the value, so a shipped default cannot drift back silently.

## Credential scan

`tests/test_secrets_guard.py` scans every file `git ls-files` returns for provider token shapes
(AWS, GitHub, Slack, OpenAI, Google and a private-key header) and for quoted credential assignments
whose value carries a digit. It also walks every reachable commit with `git log -G` for the token
shapes and reads commit messages for them, so a credential in the tree or in history fails the
suite. Placeholders, code expressions, paths and letters-only values are skipped by the same rules
the ship guard uses; a finding names the file, line and rule and never the matched value. It runs
in CI through `pytest`, closing the secrets scan of release-readiness RR-15 over the tracked tree
and reachable history.

## Dependency updates

`.github/dependabot.yml` watches both the GitHub Actions pins and the Python manifests
(`pyproject.toml`, `requirements.txt`, `requirements-dev.txt`) weekly at the repository root.
Proposed bumps arrive as pull requests and must pass CI before merge; `tests/test_dependency_mirrors.py`
pins both watch blocks so a manifest cannot lose its watch silently. Two pins are held back from the
major update type on purpose: `numpy` stays below 2 and `opencv-contrib-python` below 4.12, because
Bookworm's `python3-picamera2` is built against system numpy 1.24 and opencv 4.12+ declares
`numpy>=2` (#242), so a grouped pull request that raised either could not merge and would block the
patch bumps riding with it. Patch and minor updates still arrive, and the same test pins the two
rules to that update type alone, so nothing else is silenced. `requirements-lite.txt` stays
empty on purpose - the core dependencies live in `pyproject.toml` - so there is nothing for a bot to
bump there.

## What CI cannot prove

CI runs Python **3.11** on `ubuntu-latest`, with no hardware. That leaves four kinds of claim it
cannot make, and each has a home:

| Claim | Where it is proved instead |
|---|---|
| Anything that touches the servo bus, an I2C sensor, the camera or the speaker | `docs/HARDWARE_TEST.md`, or a `src/tools/` command run by a person |
| That a start is **motionless** | `python -m houndmind_ai --dry-run` on the device (it builds the registry and ticks nothing) |
| Wall-clock behaviour: loop rate, tick budget, latency, a 30-minute soak | `tools/bench_tick.py`, `tools/soak_run.py`, `docs/LOGGING.md` and the bench logs — a CI number is a floor, not the device's |
| That `systemd`, the installer or a reboot behaves | `packaging/systemd/`, `tools/installer_verify.py`, and the device session that owns the row |

The workstation interpreter is **not** evidence either: `pyproject.toml` supports `>=3.11,<3.14`, so
a pass on a 3.14 venv is tooling evidence. Say which interpreter produced a number.

The offline half of that wall-clock row has a command: `PYTHONPATH=src python -m tools.soak_run
--ticks 2000 --json` boots the real registry on `FakeDogHAL`, applies the built-in stimulus timeline,
and reports per-module tick p50/p95/max, restarts, and four counters read after every tick — a motion
command without a verdict past its deadman, a verdict while the tilt latch was held, an expired intent
still on the board, and a restart the script did not cause. All four read zero on the shipped config,
and a deliberately broken fixture makes each one nonzero, so the report is a measurement of the
assembled loop rather than a promise. What it cannot prove is the device's half: the real HAL's cost,
the servo current draw, whether the pack's rail sags under load (the `sag` veto has only a fake rail to
judge), and the 30-minute supervised soak — those stay the owner's run in
[`HARDWARE_TEST.md`](HARDWARE_TEST.md).

**Coverage** is measured, not gated: CI prints `--cov=houndmind_ai --cov-report=term` and the last
measured total was **82 %** (13,885 statements, 2,516 missed, Python 3.14.5). There is deliberately no
`--cov-fail-under` — a threshold is a decision, not a default (#397).

### The three offline validators

Three questions used to be answerable only by booting the dog or by reading a JSON file by eye. Each now
has a command that answers it with no hardware, no network and no writes:

| Question | Command | What `0` means |
|---|---|---|
| Would the runtime start from this settings file? | [`validate_config`](TOOLS.md#24-validate_config) | the schema accepted the file and the loader resolved a profile; cross-field warnings are printed and still exit `0` |
| Does every spoken phrase reach an action the dog can perform? | [`validate_phrases`](TOOLS.md#23-validate_phrases) | every value in `command_map`/`aliases` resolves, through one alias hop, to a name in the repertoire |
| Is the saved servo trim consistent with the twelve channels? | [`validate_calibration`](TOOLS.md#25-validate_calibration) | the offsets read are in range and on known channels — a missing file is a note, because an uncalibrated dog is legal |

All three take the same exit codes: `0` clean (notes allowed), `1` at least one named finding, `2` the
question could not be asked — a missing, unreadable or unparsable file. None of them writes anything: a
repair is a measurement, not a text edit.

What they do **not** prove, and no test can: that the microphone hears the phrase and the resulting
intent survives the interlock; that the saved trim actually straightens the legs; that the IMU is
calibrated rather than merely readable — `validate_calibration` checks the *servo* trim, so `|acc|` at
rest and a 90° hand-turn stay `tools.imu_calibrate --apply` and a
[`hardware_checkup`](HARDWARE_TEST.md) run. Those are the rows above, and they stay a person's.

## Writing a test that lasts

- Name the defect or the rule, not the function: `test_a_failed_distance_read_is_zero_and_flagged_invalid`
  says what breaks if it fails.
- One behaviour per test. A test that asserts three things fails without saying which one broke.
- Assert the *published contract* (a context key, a JSON field, an exit code), not an internal call
  order, or the next refactor rewrites the suite.
- When a fixture set exists, use it: `tests/fixtures/routines/` is one file per rule, and
  `tests/test_routine_fixtures.py` asserts *which* problem each one produces.
