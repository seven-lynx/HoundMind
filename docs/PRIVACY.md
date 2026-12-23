# Privacy Policy

Status: **reference** - what HoundMind sends off the device, what stays local, and the switches that
control it.
Pairs with: `docs/SECURITY.md` (threat model and reporting route), `docs/FEATURES_GUIDE.md` (feature
switches).

## Summary

HoundMind is a local-first robot runtime. There is no account, no telemetry and no cloud relay. A
fresh install makes no outbound call: `modules.assistant` and `settings.voice_assistant.stt.enabled`
both ship `false`. The outbound paths below are opt-in, and each one has a local alternative.

## 1. Voice assistant language model (opt-in)

Trigger: `modules.assistant` is enabled, `settings.assistant.backend` is `openai_compatible`, and
`settings.assistant.base_url` and `settings.assistant.model` are set.

| Data | Sent |
|---|---|
| The utterance the phrase map does not own | As the `user` message to `<base_url>/chat/completions` |
| `settings.assistant.system_prompt` | As the `system` message |
| The model name and API key | As request fields and the `Authorization` header |

The configured provider sees that text, the model name, the request metadata and the device's IP
address, under that provider's own retention and privacy terms. The reply is returned, spoken and
published in runtime state.

Not sent: the device token, camera frames, face embeddings or images, sensor readings, the config
file, or logs. The assistant holds no route access and cannot command motion.

The API key is read from the environment variable named by `settings.assistant.api_key_env` or from
the 0600 file at `settings.assistant.api_key_path`; it is never stored in `config/settings.jsonc` and
never logged.

Keep it local: point `settings.assistant.base_url` at a box on your own LAN (for example
`http://192.168.1.10:11434/v1` with Ollama) and nothing leaves the network. To stop the feature
entirely, set `settings.assistant.backend` to `none` or disable `modules.assistant`.

## 2. Speech-to-text (opt-in)

`settings.voice_assistant.stt.enabled` ships `false`. When it is enabled with
`settings.voice_assistant.stt.backend` set to `speech_recognition` (or `auto`, which tries it first),
the runtime uses the SpeechRecognition library's default network recognizer, which uploads the
recorded audio to Google.

Keep it local: set `settings.voice_assistant.stt.backend` to `vosk` and point
`settings.voice_assistant.stt.vosk_model_path` at a local VOSK model; audio is then transcribed on the
device. Disable `settings.voice_assistant.stt.enabled` to stop the listening loop.

## 3. Camera and sensor data

Camera frames are served only on the LAN console, behind the device token and single-use camera
tickets. The assistant request contains text only, so no frame or sensor reading is attached to it.

## 4. Data stored on the device

| Where | What | Rule |
|---|---|---|
| `config/settings.jsonc` | WiFi credentials and runtime settings | Never commit a real passphrase; never paste it into an issue |
| `~/.houndmind/api_token` | Device token, mode 0600 | Never print, log or share it |
| `~/.houndmind/face/` | Face embeddings and reference images (biometric) | Copy none of it off the device; delete it if the dog changes hands |
| `~/.houndmind/places.json`, `routines/` | Room names and household routines | Personal; review before sharing logs or bundles |
| `logs/` | Runtime logs | Review before sharing; strip anything identifying |

No route serves `/face/`, and no support bundle contains an embedding.

## 5. Your choices

- Leave the assistant and speech-to-text disabled (the shipped defaults).
- Use a LAN `settings.assistant.base_url` and a local VOSK model to keep both features offline.
- Delete `~/.houndmind/face/` when the dog changes hands.
- Review `logs/` and support bundles before sending them anywhere.

## 6. Reporting a problem

Report a vulnerability privately through the repository's Security advisory page, as described in
`docs/SECURITY.md` (section 10), rather than in a public issue.
