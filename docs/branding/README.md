# HoundMind Brand Guidelines

Status: **reference** - the canonical fleet brand mark, palette, contrast tokens and usage rules
for HoundMind.

**Concept**: A unified flat-geometric canine head in Kennel Amber (`#F0A53A`) on Kennel Slate Ink (`#0B1014`), promoted directly from `src/houndmind_ai/services/web/icon.svg` and reconciled with the Sensor Teal (`#3FBFA0`) palette of `docs/art/houndmind-logo.png` and `src/houndmind_ai/services/web/style.css` via triangular `#3FBFA0` inner-ear acoustic facets, a three-bar `#3FBFA0` forehead ultrasonic/SLAM telemetry array, `#3FBFA0` optical sensor cores inside the `#0B1014` eye sockets, and a Deep Bronze (`#B8732A`) muzzle bridge around the `#0B1014` nose.

## What Changed From Legacy Art (Palette & Geometry Reconciliation)

1. **Promoted `src/houndmind_ai/services/web/icon.svg` (`192x192` -> `512x512`)**: Preserved the hand-authored canine cranial and pointed-ear path (`M62 70 44 40v44a52 52 0 0 0 104 0V40l-18 30z`), circular eye sockets, and D-shaped nose on `--ink: #0B1014`, scaling the silhouette to the fleet-standard `512x512` coordinate grid with a transparent outer margin around the `rx="108"` tile.
2. **Reconciled `docs/art/houndmind-logo.png` (teal on black) with `style.css` (`--amber: #F0A53A` + `--teal: #3FBFA0`)**:
   - Kept `--amber: #F0A53A` as the primary canine head fill so the Kennel Console web app stays visually primary and never collides with `Videodyne`'s cyan/cobalt TV or `Submission-Autopilot`'s teal Play delta.
   - Brought the teal of `docs/art/houndmind-logo.png` into the canonical mark using `style.css`'s exact `--teal: #3FBFA0` token for the inner-ear acoustic triangles, forehead ultrasonic/SLAM telemetry pulse bars, and optical eye sensor cores (adapting the eye specular dot from `docs/art/houndmind-logo.png`).
   - Added the oval muzzle bridge from `docs/art/houndmind-logo.png` in `style.css`'s `--amber-deep: #B8732A` token to frame the `#0B1014` nose.
3. **Documented Dark & Light Theme Token Pairs**: Included both the dark-first Kennel Console tokens and the `[data-theme="light"]` accessible overrides (`#9C600F` amber and `#147A63` teal on `#F6F4EF` paper) already verified in `style.css`.

## Palette

Anchored directly in `src/houndmind_ai/services/web/style.css`:

| Token | Dark Hex | Light Hex (`[data-theme="light"]`) | Role | Contrast / Notes |
| --- | --- | --- | --- | --- |
| `--ink` | `#0B1014` | `#F6F4EF` | Kennel Slate Ink — icon tile background, eye sockets, nose, dark console canvas | 16.9:1 against `#E9EEF3` (WCAG AAA) |
| `--panel` | `#131A21` | `#FFFFFF` | Instrument Panel Slate — elevated cards and social preview frame | Structural dark surface |
| `--amber` | `#F0A53A` | `#9C600F` | Kennel Amber — primary canine head and upright ear silhouette | 9.8:1 on `#0B1014` (AAA); `#9C600F` is 5.1:1 on `#FFFFFF` (AA) |
| `--amber-deep` | `#B8732A` | `#C8862A` | Deep Muzzle Bronze — oval muzzle bridge framing the nose | Structural warm mid-tone |
| `--teal` | `#3FBFA0` | `#147A63` | Sensor Telemetry Teal — inner-ear facets, forehead SLAM/ultrasonic pulse bars, and optical eye cores | 8.7:1 on `#0B1014` (AAA); `#147A63` is 5.4:1 on `#FFFFFF` (AA) |
| `--text` | `#E9EEF3` | `#1B2027` | Console Ice — cheekbone structural accents and primary typography | 16.9:1 on `#0B1014` (WCAG AAA) |
| `--muted` | `#8FA0B0` | `#5B6572` | Muted Telemetry Slate — secondary captions and lockup subtitle | 6.8:1 on `#0B1014` (AA); 5.6:1 on `#F6F4EF` (AA) |
| `--rose` | `#E0555E` | `#B2333C` | Watchdog Alert Rose — emergency stop / tilt / stale sensor warning token | Semantic alert role |

## Typography

- **Wordmark**: `Space Grotesk Bold` or `Segoe UI Bold` (system-first stack matching Kennel Console's zero-external-font LAN requirement), set in CamelCase (`HoundMind`, `-0.02em` tracking) with `Hound` in `#0B1014` (light surface) / `#F0A53A` (dark surface) and `Mind` accented in `#147A63` (light surface) / `#3FBFA0` (dark surface).
- **Telemetry & API Endpoints**: `Cascadia Mono` / `SFMono-Regular` / `Consolas` (`--mono` in `style.css`) for `port 8420`, `/api/v1/state`, IMU headings, and pose tiers.

## Clear Space & Sizing

- Maintain clear space around the icon tile of at least `1/8` of the mark's width (`64px` on the `512px` master canvas).
- Use `favicon.svg` at `16px-24px` (where the cheekbone lines and forehead bars are condensed to a single `#3FBFA0` brow dot + `#3FBFA0` ear tips/pupils so the `#F0A53A` canine silhouette reads at `16x16`).
- Use `mark.svg` from `24px` to `512px`.

## Do / Don't

- **Do** keep both `#F0A53A` Kennel Amber (cranial silhouette) and `#3FBFA0` Sensor Teal (ear facets, brow telemetry array, optical eye cores) present in full-color marks so the web console and docs art share one unified identity.
- **Do** use `mark-mono.svg` (`currentColor`, `fill-rule="evenodd"`) for single-ink stamps, hardware labels, and terminal banners.
- **Don't** revert to an all-teal-on-black mark without `#F0A53A` amber, or an all-amber mark without `#3FBFA0` sensor accents (except in `mark-mono.svg`).
- **Don't** depict feline ear tufts or mechanical armor (`Roam` owns the armored mechanical lynx mascot).

## Canonical Assets

- [`mark.svg`](mark.svg) — Primary vector mark (`512x512` viewBox, transparent outside tile)
- [`mark-mono.svg`](mark-mono.svg) — Single-ink (`currentColor`) vector mark
- [`logo.svg`](logo.svg) — Horizontal mark + wordmark lockup (`680x160` viewBox)
- [`favicon.svg`](favicon.svg) — Small-size `32x32` icon optimized for `16px` legibility
- [`icon-512.png`](icon-512.png) — `512x512` PNG product icon
- [`social-card.png`](social-card.png) — `1200x630` PNG link preview card (`social-card.svg` source)

The web console ships raster copies beside `icon.svg` in `src/houndmind_ai/services/web/`:
`icon-192.png` (`192x192`), `icon-512.png` (`512x512`) and a multi-size `favicon.ico` (`16-256` px).
