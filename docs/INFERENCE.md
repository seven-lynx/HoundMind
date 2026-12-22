# Inference tiers on a Raspberry Pi 4

Status: **reference** — where each inference workload runs, with the measured limits behind the split.
Pairs with: `docs/FEATURES_GUIDE.md` [§19](FEATURES_GUIDE.md#19-voice-assistant-pi4) (assistant and STT/TTS), `docs/BOARD.md` (Pi 4/5 hardware)

The Pi 4 is a 4-core Cortex-A72 with **no NPU and no PCIe**; accelerators attach over USB. A Pi 5
adds PCIe for AI HATs. The split below keeps always-on speech and light vision on the Pi, and sends
language-model and heavy/batch inference to a host or cloud.

## 1. The three tiers

| Tier | Runs where | What runs there | Measured limit behind it |
|---|---|---|---|
| **Pi (always-on)** | Pi 4/5 | openWakeWord, Vosk small streaming ASR, Piper TTS, OpenCV LBPH faces and ORB place matching; optional low-rate YOLOv8n NCNN at ≤320-416 px | Vosk small is a 40 MB model using ~300 MB RAM (WER 9.85 test-clean). openWakeWord runs 15-20 models in real time on one Pi 3 core. YOLOv8n NCNN FP32 on a Pi 4 is 414.73 ms/image at 640 (~2.4 fps); TF Lite is 950.29 ms/image (2024 Ultralytics benchmark). |
| **Host (LAN or cloud)** | another PC / LAN server / cloud | Assistant LLM (`openai_compatible`), Whisper batch transcription, full-resolution or large vision models | A 7B Llama-class model is ~1 token/s on an 8 GB Pi 4 and ~10 s/token on a 4 GB board that swapped. whisper.cpp tiny.en / base.en on a 2 GB Pi 4 took 7,882 / 16,328 ms to encode one 30 s chunk (2023; full transcription adds decoder time) - slower than real time. |
| **Add-on accelerator** | USB on Pi 4 (or PCIe on Pi 5) | Coral USB Edge TPU for real-time detection; only if the low-rate CPU path is not enough | Coral on a Pi 4B 2 GB measured 32.2 ms @320 px and 73.5 ms @512 px for YOLOv8n (73.5 ms std lib; 60.7 ms max lib); 640 px falls back to the CPU. Coral's remaining code is legacy/unmaintained, and cooling is advised for the "max" library. |

## 2. Why each tier

- **Speech fits on the Pi.** openWakeWord is cheap at 80 ms frames, Vosk small streams offline, and
  Piper is built for the Raspberry Pi 4. Whisper is the ASR exception: on a Pi 4 it is slower than
  real time and small/medium/large need 852 MB / 2.1 GB / 3.9 GB RAM.
- **Vision fits only at low cadence.** The full-resolution camera pipeline already costs ~45% of
  one core (206-207 MiB RSS at 6.8 fps on a Pi 4B 8 GB); run detection on downscaled frames on a
  schedule, or on a host. Use OpenCV Haar/LBPH and ORB matching on the Pi by default.
- **The language model belongs on a host.** HoundMind already supports any OpenAI-compatible
  endpoint: `settings.assistant.base_url` can be cloud (e.g. `https://api.openai.com/v1`) or a LAN
  host (e.g. `http://<your-pc>:11434/v1` for Ollama, llama.cpp `llama-server` or LM Studio). Keep
  the host optional: the dog's reflex loop must still run when the host is absent.

## 3. Config checks

The loader refuses a host-tier model configured to run on the Pi itself, before anything starts:

- `settings.assistant.backend: "openai_compatible"` with a `base_url` whose host is loopback or
  this device (`localhost`, `127.0.0.1`, `::1`, `0.0.0.0`, the board's own hostname) is refused at
  `config.settings.assistant.base_url`. Point it at a LAN host or cloud URL instead.
- `settings.voice_assistant.stt.backend` naming `whisper` / `whisper_cpp` / `faster_whisper`, or
  `settings.voice_assistant.stt.vosk_model_path` naming a Whisper / `ggml-` model, is refused with
  the measured whisper.cpp numbers. Use `vosk` with the small model on the Pi, or send audio to a
  host Whisper.
- A LAN or cloud `base_url`, and Vosk small on the Pi, are allowed.

The same rule applies to a live section write through the control plane's config route.

## 4. Budget check (Pi 4)

| Item | Memory / disk | Note |
|---|---|---|
| Pi 4 RAM options | 1, 2, 4, 8 GB | 1 GB is too tight for vision+speech |
| Vosk small | 40 MB disk / ~300 MB RAM | vendor runtime figure |
| whisper.cpp tiny / base / small | ~273 / 388 / 852 MB RAM | small already exceeds a 4 GB board with OS+app |
| YOLOv8n NCNN | 12.2 MB disk | runtime working set not published |
| HoundMind camera + API | 72.5 MB API RSS; 206-207 MiB camera run | Pi 4B 8 GB, idle sensors, MJPEG |
| 7B Q4 llama.cpp | ~4 GB weights | swapped a 4 GB Pi 4; ~1 token/s on 8 GB |
