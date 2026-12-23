# HoundMind release announcement (draft)

Status: **reference** — the draft announcement for the next tag; the version and links are checked
against the tree. Pairs with `CHANGELOG.md` (the full history) and
[`WEBAPP_GUIDE.md`](WEBAPP_GUIDE.md) (the console tour).

## HoundMind v2026.11.16

HoundMind is a modular AI framework for the SunFounder PiDog: a safety stack, behaviour and
navigation in the runtime, and a browser console that talks to the dog over its own REST and
WebSocket API. The tree currently carries **v2026.11.16**; this draft is the announcement to cut at
the next tag.

### Highlights

- **Safety you can prove offline.** The safety evidence harness drives a soak against the fake dog
  and a sag-aware battery veto, with the thermal and power limits recorded in
  [`HARDWARE_TEST.md`](HARDWARE_TEST.md).
- **Behaviour that follows the animal-learning evidence.** Cue timing, reward contingency, marker
  pairing and per-cue habituation are configurable under `behavior.training` and pinned by tests.
- **Navigation with a way home.** Return home when the pose degrades, obstacle single-pass and the
  explore envelope put bounded autonomy around the map.
- **Inference where it fits.** [`INFERENCE.md`](INFERENCE.md) names the Pi, LAN/cloud host and
  accelerator tiers, and the loader refuses a host-tier model on the Pi.
- **A console for every surface.** One page, with a panel for each control-plane feature — including
  the About panel, which shows the running version and the licence.

### Try it

- Install on a Pi 4 or Pi 5: [`INSTALL.md`](INSTALL.md), then the
  [`QUICKSTART.md`](QUICKSTART.md).
- Open the console and walk the panels: [`WEBAPP_GUIDE.md`](WEBAPP_GUIDE.md).
- See the console in motion: the [demo reel](art/demo.gif).

### Licence and questions

HoundMind is released under the GPL-3.0; see [`LICENSE`](../LICENSE). Questions and bug reports go
to the GitHub issue tracker, and security reports follow [`SECURITY.md`](SECURITY.md).
