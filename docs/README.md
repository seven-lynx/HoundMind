# HoundMind Documentation

Status: **index** ΓÇö the map of `docs/`. If a file is not listed here, it should not exist.
Pairs with: `README.md` (the front door), `ROADMAP.md` (what is planned)

Thirty-three documents plus one reference set, each with one job. Start at the row that matches what
you are doing; do not read the whole directory.

---

## Where to start

| I want to… | Read | Status |
|---|---|---|
| Read one end-to-end guide to HoundMind as a user | [`user-guide.md`](user-guide.md) | guide |
| See the product page copy, download links and preview card | [`PRODUCT.md`](PRODUCT.md) | reference |
| Read the draft release announcement | [`ANNOUNCEMENT.md`](ANNOUNCEMENT.md) | reference |
| Go from a flashed SD card to a running dog, safely, in ten minutes | [`QUICKSTART.md`](QUICKSTART.md) | guide |
| Open the browser console, connect to it, and use every panel | [`WEBAPP_GUIDE.md`](WEBAPP_GUIDE.md) | guide |
| Install HoundMind on a Pi and get it running | [`INSTALL.md`](INSTALL.md) | guide |
| Install over SSH with no monitor on the dog, and the traps that cost time | [`SSH_INSTALL_AND_BRINGUP.md`](SSH_INSTALL_AND_BRINGUP.md) | guide |
| Back up and restore user data before an upgrade or reinstall | [`BACKUP.md`](BACKUP.md) | guide |
| Run the full hardware test on a dog, step by step | [`HARDWARE_TEST.md`](HARDWARE_TEST.md) | guide |
| Make the dog's body match its idea of itself: servo trim, IMU, stride | [`CALIBRATION.md`](CALIBRATION.md) | guide |
| Know what a feature does and how to turn it off | [`FEATURES_GUIDE.md`](FEATURES_GUIDE.md) | reference |
| Know which inference runs on the Pi and which belongs on a host | [`INFERENCE.md`](INFERENCE.md) | reference |
| Write code against the runtime (modules, context keys, config sections) | [`HOUNDMIND_PROGRAMMING_GUIDE.md`](HOUNDMIND_PROGRAMMING_GUIDE.md) | guide |
| Run the tests, or know what CI cannot prove | [`TESTING.md`](TESTING.md) | guide |
| Know the license and source of each third-party package HoundMind declares | [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) | reference |
| Know what a release must prove, and the command or dated run behind each goal | [`RELEASE_GOALS.md`](RELEASE_GOALS.md) | reference |
| Know how a release is announced, who covers first-days support, and what to do if it regresses | [`ANNOUNCEMENT_PLAN.md`](ANNOUNCEMENT_PLAN.md) | guide |
| Install and exercise a built wheel or sdist from a clean environment | [`ACCEPTANCE.md`](ACCEPTANCE.md) | guide |
| Drive the `pidog` library directly, with no HoundMind in the loop | [`PIDOG_PROGRAMMING_GUIDE.md`](PIDOG_PROGRAMMING_GUIDE.md) | guide |
| Build a client against the REST/WebSocket API | [`CONTROL_API.md`](CONTROL_API.md) | **contract** |
| Write the routine files the dog plays | [`ROUTINES.md`](ROUTINES.md) | **contract** |
| Understand why the code is shaped this way | [`ARCHITECTURE.md`](ARCHITECTURE.md) | design |
| Something is broken and I do not know which file owns it | [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) | runbook |
| Read the JSON logs or build a support bundle | [`LOGGING.md`](LOGGING.md) | runbook |
| Know what the device exposes, or report a vulnerability | [`SECURITY.md`](SECURITY.md) | runbook |
| Know what leaves the device and how to keep the assistant local | [`PRIVACY.md`](PRIVACY.md) | reference |
| Know what the project looked like before the 2026.11 refactor | [`BASELINE.md`](BASELINE.md) | **historical** |
| Use the HoundMind brand mark, palette and contrast tokens | [`branding/README.md`](branding/README.md) | reference |

## Look-ups

One question each. Open the row, read the table, close the file.

| Question | Read |
|---|---|
| Which actions exist, what do they cost, which parameters do they take? | [`REPERTOIRE.md`](REPERTOIRE.md) |
| What does this tool's flag do, and can it move the dog? | [`TOOLS.md`](TOOLS.md) |
| Which module reads or writes this context key? | [`MODULES.md`](MODULES.md) |
| What does this word mean? | [`GLOSSARY.md`](GLOSSARY.md) |
| Pi 4 or Pi 5, which HAT, and what does the profile change? | [`BOARD.md`](BOARD.md) |
| An exact `pidog` / `robot_hat` signature, pin, limit or trap | [`pidog/INDEX.md`](pidog/INDEX.md) – **reference set** |
| What each console panel looks like | [`screenshots/`](screenshots/) |

## The status field

Every document opens with a `Status:` line under its title. The status says who the file binds,
which is what makes it safe to quote:

| Status | Means | If it is wrong |
|---|---|---|
| `contract` | Two clients code against it. Additive changes only within `v1`. | A test fails; fix the contract and the code together |
| `design` | Explains the layer boundaries. Prose, not code. | Fix the file — the tree is the authority |
| `reference` | Describes behaviour and configuration keys. | Fix the file against `config/settings.jsonc` |
| `guide` | Step-by-step for a human at a keyboard. | Fix the file; a command that does not resolve is a bug |
| `runbook` | What to do when something has already gone wrong. | Fix the file |
| `index` | This page. Navigation only, no facts of its own. | Add the missing row |
| `historical` | A measurement at a fixed commit. **Append, never rewrite.** | Add an addendum section |

The `Release:` line in `README.md` tracks `pyproject.toml` and `CHANGELOG.md`. All three change in
the same commit, or none of them do.

## Rules for this directory

1. **One job per file.** A document that describes both the wire contract and the install steps
   will be wrong about one of them.
2. **A new file needs a row in the table above**, in the same commit. An unlisted document is
   unreachable and rots.
3. **No document may point outside the repository.** Plans, notes and scratch work live in
   `.houndmind-local/`, which is gitignored; a tracked file that cites a path under it is broken
   for every reader but the author.
4. **Facts come from the tree.** Every command, key and default in these files must be checkable:
   `config/settings.jsonc` for defaults, `src/houndmind_ai/services/api_routes.py` for routes,
   `pyproject.toml` for the interpreter range.
5. **Delete, do not deprecate — with one bounded exception.** A guide for a feature that no longer
   exists is a second source of truth, so removals are recorded in `CHANGELOG.md`. A removed feature
   may keep a stub of a few lines in `FEATURES_GUIDE.md` naming what it was, what replaced it (a
   table if a route moved) and the load-time error an old config now gets. It never documents keys as
   if they still existed, and anything longer than that belongs in `CHANGELOG.md`.
6. **`docs/pidog/` is one set with its own index.** It documents the two SunFounder libraries at
   API level, split so a reader opens one file and one section. A new file in that directory gets
   a row in its `INDEX.md` file map, not a row here — only the set's entry point is listed above.

## Outside `docs/`

| File | Holds |
|---|---|
| `README.md` | What the project is, the install one-liner, and the feature table |
| `CHANGELOG.md` | Every release, newest first. The only place history is kept |
| `ROADMAP.md` | Planned and completed work, with findings referenced by id |
| `config/settings.jsonc` | The defaults, with a comment on each key |
| `config/actions.jsonc` | The action catalog that `behavior` and `POST /api/v1/command` draw from |
| `examples/` | Runnable demos: `houndmind_mapping_demo.py`, `pidog_programming_examples.py`, `sound_attention_demo.py` |
