# HoundMind Product Page

Status: **reference** - the public product page copy, download routes and preview card for HoundMind.

HoundMind is a unified control framework for the SunFounder PiDog robot dog. One Python runtime
reads the sensors, fuses them, decides one motion command per tick, and serves a token-gated
browser console (Kennel Console) on the local network for movement, mapping, routines, perception
and safety. Simulation mode is not supported: every feature runs on real PiDog hardware.

## Supported hardware and software

- Raspberry Pi 4 or Raspberry Pi 5 on 64-bit Raspberry Pi OS Bookworm.
- Python 3.11 to 3.13; Python 3.14 is outside the supported range.
- Vision, audio and SLAM extras are optional and disabled by default; the core runtime is
  installed from a checkout with the installer below.

## Download and install

| What | Where |
|---|---|
| Latest release | <https://github.com/seven-lynx/HoundMind/releases/latest> |
| Pinned release (`v2026.11.16`) | <https://github.com/seven-lynx/HoundMind/releases/tag/v2026.11.16> |
| Source archive (`main`) | <https://github.com/seven-lynx/HoundMind/archive/refs/heads/main.tar.gz> |
| Source repository | <https://github.com/seven-lynx/HoundMind> |
| Changelog | [`CHANGELOG.md`](../CHANGELOG.md) |
| Licence (GPL-3.0) | [`LICENSE`](../LICENSE) |

Clone the repository and run the automated installer on the Pi:

```bash
git clone https://github.com/seven-lynx/HoundMind.git
cd HoundMind
bash scripts/install_houndmind.sh
```

The installer reads the board from the device tree, refuses a Pi 3 or older, and picks the
matching profile. The manual path is in [`INSTALL.md`](INSTALL.md), the short path in
[`QUICKSTART.md`](QUICKSTART.md), and the browser console in [`WEBAPP_GUIDE.md`](WEBAPP_GUIDE.md).

## Brand and preview card

The link preview card is [`social-card.png`](branding/social-card.png), a `1200x630` PNG whose
vector source is [`social-card.svg`](branding/social-card.svg). The mark, palette and contrast
tokens are documented in [`branding/README.md`](branding/README.md).

## Release

Current release: `v2026.11.16`. All notable changes are recorded in
[`CHANGELOG.md`](../CHANGELOG.md).
