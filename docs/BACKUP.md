# Backup and restore

Status: **guide** - how to back up and restore the user data a HoundMind install keeps

Pairs with: [`INSTALL.md`](INSTALL.md) (what a re-run keeps and how to upgrade),
[`user-guide.md`](user-guide.md) (limits and caveats)

A HoundMind install keeps its user data in two places: the repository checkout's
`config/settings.jsonc` and `data/`, and the service user's home directory under `~/.houndmind/`.
Stop the service before copying anything; the runtime holds `~/.houndmind/run.lock` and writes
`~/.houndmind/session.json` while it runs.

## What to back up

| Path | What lives there | Back it up? |
|---|---|---|
| `config/settings.jsonc` | your configuration, including keys this version does not know | yes |
| `data/home_map.json` | the home map: rooms, occupancy grid, last sweep and sample window | yes |
| `data/calibration.json` | persisted calibration state | yes |
| `~/.houndmind/places.json` | taught places (`settings.places.path`) | yes |
| `~/.houndmind/places/views/` | place view descriptors (`settings.places.views_dir`) | yes |
| `~/.houndmind/routines/` | saved routines, one JSON file each (`settings.routines.dir`) | yes |
| `~/.houndmind/face/` | the face roster: embeddings, LBPH model, label map and dataset | yes (biometric) |
| `~/.houndmind/session.json` | runtime session state | no; written at start |
| `~/.houndmind/run.lock` | the runtime's run lock | no; never copy it |
| `~/.houndmind/api_token` | the device token, mode `0600` (`settings.api.token_path`) | secret; copy protected or let the runtime regenerate |
| `~/.houndmind/llm_key` | the assistant API key (`settings.assistant.api_key_path`) | secret; copy protected |
| `~/.houndmind/tls/` | the self-signed TLS certificate and key | secret; copy protected or let the runtime regenerate |

`~` is the home directory of the user that runs `houndmind.service` (the `User=` line in
`packaging/systemd/houndmind.service`). The settings file, home map, calibration, places, routines
and face data are the files that cannot be regenerated from the repository; a lost `api_token`
only means re-pairing every browser. The face directory is biometric data: treat a backup of it the
way you treat any other personal data, and delete it if you want to reset the roster
(`GET /api/v1/people` reports the embeddings path).

The home map and calibration files live under `data/`, which is gitignored and exists only after
the runtime writes one of those files. Omit `data` from the archive on an install that has not
written it yet.

## Stop the service

```bash
sudo systemctl stop houndmind
```

## Back up

From the repository checkout, with `REPO` set to its path and `STAMP` to today's date:

```bash
REPO=~/HoundMind
STAMP=$(date +%F)
mkdir -p ~/houndmind-backups

tar czf ~/houndmind-backups/repo-$STAMP.tar.gz \
  -C "$REPO" config/settings.jsonc data

tar czf ~/houndmind-backups/home-$STAMP.tar.gz \
  -C "$HOME" .houndmind/places.json .houndmind/places/views \
  .houndmind/routines .houndmind/face
```

Copy the archives somewhere off the Pi (a USB drive or your workstation). The token, assistant key
and TLS private key are credentials: back them up only into an archive you protect, or leave them
out and let the runtime regenerate them.

```bash
tar czf ~/houndmind-backups/secrets-$STAMP.tar.gz \
  -C "$HOME" .houndmind/api_token .houndmind/llm_key .houndmind/tls
chmod 600 ~/houndmind-backups/secrets-$STAMP.tar.gz
```

## Restore

Restore onto the same version or a newer one. If the checkout or environment was rebuilt, run the
installer first, then stop the service and restore over it; the installer is additive and never
writes the files below.

```bash
sudo systemctl stop houndmind
tar xzf ~/houndmind-backups/repo-$STAMP.tar.gz -C "$REPO"
tar xzf ~/houndmind-backups/home-$STAMP.tar.gz -C "$HOME"
```

If you backed up `secrets-$STAMP.tar.gz`, extract it too and keep it private:

```bash
tar xzf ~/houndmind-backups/secrets-$STAMP.tar.gz -C "$HOME"
chmod 600 "$HOME/.houndmind/api_token"
```

Give the restored files back to the service user, then start the service and check it:

```bash
SERVICE_USER=$(systemctl show -p User --value houndmind.service)
sudo chown -R "$SERVICE_USER":"$SERVICE_USER" "$HOME/.houndmind" "$REPO/data"
sudo systemctl start houndmind
curl -s http://127.0.0.1:8420/api/v1/state
```

On the device, `python -m tools.installer_verify --run-chain` is the read-only check that the
restored install still passes its chain. Confirm the places, routines and people panels in the web
console after the first start; a missing routine or place means the archive was extracted under
the wrong home directory.
