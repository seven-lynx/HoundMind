# Release announcement plan

Status: **guide** - how a tagged release is announced, who covers first-days support, and what to
do when a release-day regression blocks the tag.
Pairs with: [`RELEASE_GOALS.md`](RELEASE_GOALS.md) (the proofs a tag must carry),
[`SECURITY.md`](SECURITY.md) (private vulnerability reporting), [`INSTALL.md`](INSTALL.md) (the
supported install) and [`CHANGELOG.md`](../CHANGELOG.md) (the release notes).

## Who covers first-days support

The repository maintainer, `seven-lynx`, is the named support owner for the first 14 calendar days
after a tag. `seven-lynx` is the only named first-days contact; no team, mailbox or on-call rotation
is assumed.

| Window | Owner | Channel | Covers |
|---|---|---|---|
| First 14 calendar days after the tag | `seven-lynx` (repository maintainer) | GitHub Issues | installation, upgrade and regressions in the tagged release |
| First 14 calendar days after the tag | `seven-lynx` (repository maintainer) | Private GitHub security advisory ([`SECURITY.md`](SECURITY.md)) | vulnerability reports; never a public issue |
| After day 14 | `seven-lynx`, best effort | Same channels | normal backlog |

In scope: clean installs on supported Pi 4 / Pi 5 Bookworm, upgrades from the previous release, and
defects introduced by this tag. Out of scope: Pi 3 and older boards, simulation mode, local hardware
modifications and feature requests.

## Announcement sequence

1. Confirm every row in [`RELEASE_GOALS.md`](RELEASE_GOALS.md) has its proof at the tag commit.
2. Publish the GitHub release page for the tag with its [`CHANGELOG.md`](../CHANGELOG.md) section,
   artifact checksums and the unsigned-artifact notice when no signing key is used.
3. Publish the release announcement copy from the repository, linking the install guide, the
   console guide, the demo reel and the licence.
4. Keep the release announcement link in `README.md` and `docs/README.md` current.
5. Watch GitHub Issues and the private advisory channel for the first 14 days, with `seven-lynx`
   as the named owner.

## Before announcing

- [ ] the tag exists and `CHANGELOG.md` carries its section
- [ ] every release goal has a green command or a dated owner run
- [ ] artifacts and checksums are attached to the release page
- [ ] the release notes say unsigned when no signing key is used
- [ ] the announcement names the version, GPL-3.0 licence, install guide and console guide
- [ ] `seven-lynx` has confirmed the first-14-day support window is open
- [ ] `SECURITY.md` still points at the private advisory channel

## Correction plan

If a blocking regression appears during the first 14 days, `seven-lynx` marks the release as a
pre-release or withdraws the affected asset, opens a tracked issue, and posts the correction on
the same channels as the announcement. Security reports follow `SECURITY.md` and stay private
until a fixed release is available.
