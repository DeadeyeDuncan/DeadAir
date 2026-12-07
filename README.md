<p align="center">
  <img src="host/DeadAir.App/Assets/deadair-logo.jpg" alt="DeadAir — skull-waveform logo" width="380"/>
</p>

# DeadAir

Fully-local, hold-to-talk voice dictation for Windows 11 — a self-hosted take on Wispr Flow.
Hold a key, speak, release: your words are transcribed on-device, cleaned up by a local LLM, and typed at your cursor.
No audio, transcript, or text ever leaves your machine.

## Features

- **Hold-to-talk hotkey** — hold **Right Ctrl**, speak, release; text lands in whatever app has focus.
- **On-device speech recognition** — whisper.cpp on the GPU (Vulkan: AMD, Nvidia or Intel) or faster-whisper on the CPU.
- **Automatic CPU fallback** — `engine = auto` tries the GPU first and drops to CPU on any failure, with a one-time toast.
- **Silence trimming** — Silero VAD drops non-speech before transcription.
- **Local LLM cleanup** — Ollama (default `qwen3:8b`) removes fillers and fixes punctuation, in **Faithful** or **Polished** mode.
- **Output language** — speak English, insert text in one of 12 listed languages, in the same single LLM call.
- **Live pill overlay** — a red Nebula voice scope and interim transcript while you talk, then status captions until the text is sent.
- **Custom dictionary** — your terms bias Whisper and are kept exactly by the LLM.
- **Words are never lost** — if Ollama is down the raw transcript is inserted; if insertion fails the text stays on the clipboard.

## Quick start

**Requirements:** Windows 11, .NET 8 SDK, Python 3.11+, and [Ollama](https://ollama.com) running locally.
GPU transcription also needs `whisper-server.exe` and a GGML model — see [GPU backends](#gpu-backends-amd--nvidia--intel). Without them DeadAir runs on the CPU.

1. Set up the Python sidecar:
   ```powershell
   cd sidecar
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
2. Pull the cleanup model:
   ```powershell
   ollama pull qwen3:8b
   ```
3. Build the host:
   ```powershell
   cd ..\host
   dotnet build DeadAir.App/DeadAir.App.csproj -c Release
   ```
4. Run the built `DeadAir.App.exe`. A tray icon appears; the host starts the sidecar itself.

## Usage

- **Hold Right Ctrl → speak → release.** Cleaned text is inserted at the cursor.
- The pill shows `transcribing…`, `cleaning…` / `polishing…` / `translating…`, then `sent` (or why it failed).

| Tray menu item | What it does |
|---|---|
| **Polished mode** | Checked = Polished, unchecked = Faithful. |
| **Translate →** | Pick the output language, or **Off (English)**. |
| **Settings…** | Opens the Settings window. |
| **Exit** | Quits DeadAir. |

**Settings** covers the hotkey, ASR engine (auto/gpu/cpu), Ollama model (listed live from Ollama), default cleanup mode, output language, three Nebula scope dials and the custom dictionary.
Changes apply live, except the hotkey, which needs an app restart.

## Configuration

Config lives at `%APPDATA%\DeadAir\config.json` (written the first time you save Settings). Logs go to `%APPDATA%\DeadAir\logs\`.

| Setting | Default | What it does |
|---|---|---|
| `hotkey.key` | `RControl` | Hold-to-talk key. Restart to apply. |
| `asr.engine` | `auto` | `auto`, `gpu` or `cpu`. |
| `ollama.model` | `qwen3:8b` | Cleanup / translation model. |
| `cleanup.mode` | `Faithful` | `Faithful` or `Polished`. |
| `cleanup.outputLanguage` | `English` | `English` = translation off. |
| `dictionary` | `[]` | Terms to preserve exactly. |

The full key list is under [All configuration keys](#all-configuration-keys) below.

<details>
<summary><b>More about features</b></summary>

- **GPU engine** — a whisper.cpp `whisper-server` subprocess keeps a `large-v3-turbo` GGML model resident in VRAM. Vulkan is cross-vendor, so one binary covers AMD, Nvidia and Intel GPUs with no CUDA/ROCm requirement, and all features (GPU ASR + the GPU-only live pill text) work on any of them.
- **CPU engine** — `faster-whisper` (`small`, int8) in-process, the guaranteed-works baseline and fallback. Runs on any modern x86-64 CPU, AMD or Intel, using AVX2/AVX-512 where available.
- **VAD** — Silero VAD via faster-whisper's vendored, onnxruntime-based copy (no PyTorch).
- **Cleanup modes** — *Faithful* removes fillers, fixes punctuation/casing/light grammar, keeps self-corrections, and preserves wording and technical terms. *Polished* also lightly rephrases awkward or run-on sentences.
- **Skip-guard** — transcripts under 50 characters go straight through un-cleaned. If Ollama is down or slow the raw transcript is injected (connect attempts are capped, so a stopped Ollama fails over near-instantly) and a toast names the model that was skipped.
- **Translation** — the UI lists 12 languages (English, Spanish, Mandarin Chinese, Hindi, Arabic, French, Bengali, Portuguese, Russian, Urdu, Indonesian, German); the config value is free-form, and a hand-edited language stays listed. Faithful/Polished still applies (literal vs natural translation), and dictionary and technical terms stay in English.
- **Translation caveat** — the skip-guard is bypassed while translating, so short phrases make the LLM call and gain its latency. If Ollama is unavailable the raw English is injected with a "translation skipped" toast.
- **Cursor injection** — clipboard-paste first (fast, format-safe), Unicode `SendInput` as a fallback (emoji go through as surrogate pairs). On a failed insert the text stays on the clipboard with a *press Ctrl+V* toast.
- **Live pill** — the Nebula scope (ported from DeadEye's node map) fades in on press, fans wide and ripples while you speak, settles when you pause, and retracts on release. It is driven by loudness, not the literal waveform. The interim text is a preview only and is never injected; the scope works on all engines, live text is GPU-only.
- **Resilience** — single-instance guard, sidecar crash-restart with capped backoff, whisper-server self-heal/respawn, per-utterance timeout with an explicit "timed out" report, and structured logging.

</details>

<details>
<summary><b>How it works</b></summary>

```
DeadAir.App.exe (C#/.NET 8 WPF)            asr_sidecar (Python)
  hotkey hook, tray, settings   stdio        mic capture (sounddevice)
  config, orchestrator, inject  JSON-lines   Silero VAD
  Ollama HTTP client          <──────────>   engine selector:
                                               GPU → whisper-server (Vulkan)
        │ HTTP                                 CPU → faster-whisper
        ▼                                             │ spawns (GPU path)
  Ollama server (127.0.0.1:11434)                     ▼
  qwen3:8b, transcript cleanup            whisper-server, model warm in VRAM
```

- The host (a native C#/WPF tray app) owns everything Win32-native and user-facing.
- The sidecar owns everything ASR-native and keeps the model warm between utterances; it is never spawned per-utterance.
- Only small JSON control/result messages cross the process boundary — raw PCM never does.
- The host launches the sidecar itself (`python -m asr_sidecar`, using `sidecar\.venv\Scripts\python.exe` by default).
- Relative asset paths in the config are resolved by walking up from the exe directory, so Debug vs Release build depth doesn't matter.
- See `docs/spec.md` for the full design, IPC message table, and error-handling matrix.

### Project structure

```
host/                         C#/.NET 8 solution (DeadAir.slnx)
  DeadAir.App/                WPF tray app: App, tray, Settings + recording-indicator windows
  DeadAir.Core/               engine-agnostic host logic
    Hotkey/                   low-level keyboard hook + hold state machine + key map
    Sidecar/                  process manager, IPC commands/events, path resolver
    Cleanup/                  OllamaClient + prompt builder
    Inject/                   clipboard-paste + Unicode SendInput injectors
    Config/                   AppConfig schema + JSON store + language catalog
    Orchestrator.cs           Idle→Recording→Transcribing→Cleaning→Injecting state machine
  DeadAir.Core.Tests/         xUnit tests
sidecar/                      Python ASR sidecar (package: asr_sidecar)
  asr_sidecar/
    __main__.py               IPC loop (run with `python -m asr_sidecar`)
    capture.py, audio.py      mic capture + WAV helpers
    vad.py                    Silero VAD wrapper
    engines/                  base + gpu_whispercpp + cpu_fasterwhisper + selector
    partials.py, waveform.py  live-pill interim decode + oscilloscope emitter
    ipc.py, config.py         stdio JSON protocol + sidecar config
  tests/                      pytest suite (incl. a jfk.wav fixture)
docs/                         spec.md + design/plan documents
models/                       GGML Whisper model goes here (gitignored)
tools/whisper/                whisper-server.exe goes here (gitignored)
```

</details>

## GPU backends (AMD · Nvidia · Intel)

<details>
<summary>Which <code>whisper-server.exe</code> build to use, and tested hardware</summary>

For the GPU engine, put a whisper.cpp `whisper-server.exe` in `tools/whisper/` and a GGML model at `models/ggml-large-v3-turbo.bin`.
Both are gitignored — download or build them yourself.
The GPU engine just spawns that binary and talks HTTP to it, so the backend is chosen by *which build you supply*:

| Your GPU | Low-friction (all features) | Optional fast-path |
|---|---|---|
| **AMD** | Vulkan build | — (ROCm on Windows is unreliable) |
| **Nvidia** | Vulkan build | **CUDA** build (`-DGGML_CUDA=1`) |
| **Intel** (Arc / Iris Xe) | Vulkan build | **SYCL** build (`-DGGML_SYCL=1`) |

- **Vulkan is the default recommendation for every vendor** — one cross-vendor binary, no toolkit install, and *all* features (GPU ASR and the GPU-only live pill text). Get a prebuilt Vulkan binary or build upstream [whisper.cpp](https://github.com/ggml-org/whisper.cpp) with `-DGGML_VULKAN=1`.
- **CUDA / SYCL** builds are only *faster* on their vendor's hardware, not more capable. Build upstream whisper.cpp with `-DGGML_CUDA=1` (Nvidia) or `-DGGML_SYCL=1` (Intel oneAPI), or grab a matching prebuilt release.
- **Multi-GPU machines** (e.g. laptop iGPU + dGPU): the Vulkan build honors `GGML_VK_VISIBLE_DEVICES` and the CUDA build honors `CUDA_VISIBLE_DEVICES`. The sidecar inherits the host environment, so you can pin the right device without any code change.

> **Tested-hardware note:** DeadAir is developed on an AMD RX 6800 XT. The AMD-Vulkan and CPU paths are exercised directly.
> The Nvidia (Vulkan/CUDA) and Intel-GPU (Vulkan/SYCL) paths are documented from whisper.cpp's published, backend-independent CLI/HTTP contract and have **not** been tested on that hardware here. Reports welcome.

</details>

<details>
<summary><b>Requirements in detail</b></summary>

- **Windows 11.** The GPU path needs a Vulkan-capable GPU (AMD, Nvidia or Intel); the CPU path works on any x86-64 machine.
- **.NET 8 SDK** — the host targets `net8.0-windows` (WPF).
- **Python 3.11+** for the sidecar.
- **Ollama** running locally (`docs/spec.md` recommends ≥ 0.12.11) with the cleanup model pulled: `ollama pull qwen3:8b`.
- An existing `config.json` keeps its stored model until changed in Settings (no auto-migration).

</details>

<details>
<summary><b>All configuration keys</b></summary>

### All configuration keys

Keys are camelCase.

| Section | Key | Default | Notes |
|---|---|---|---|
| `hotkey` | `key` | `RControl` | Single key only. Supported: `RControl`, `LControl`, `RAlt`, `LAlt`, `RShift`, `LShift`, `CapsLock`, `Scroll`, `Pause`, `F13`–`F24`. Unknown → falls back to `RControl`. Change requires app restart. |
| `asr` | `engine` | `auto` | `auto` \| `gpu` \| `cpu`. |
| `asr` | `gpuServerExe` / `gpuModelPath` | `..\..\tools\whisper\whisper-server.exe` / `..\..\models\ggml-large-v3-turbo.bin` | Resolved relative to the exe. |
| `asr` | `partials`, `partialIntervalMs`, `partialMinMs`, `partialWindowSeconds` | `true`, 600, 700, 30 | Live-pill interim decode (GPU only). |
| `ollama` | `url` / `model` | `http://127.0.0.1:11434` / `qwen3:8b` | `127.0.0.1`, not `localhost` (avoids a Winsock IPv6-first retry stall). |
| `ollama` | `numCtx`, `temperature`, `keepAlive`, `timeoutSeconds` | 8192, 0.1, `30m`, 20 | |
| `cleanup` | `mode` / `skipGuardChars` | `Faithful` / 50 | Transcripts shorter than the guard bypass the LLM. |
| `cleanup` | `outputLanguage` | `English` | Target language for injected text. `English` = translation off. Free-form (UI lists the 12-language catalog). |
| `pill` | `fanGain`, `wiggle`, `wiggleSpeed` | 3.0, 0.6, 1.0 | Nebula scope dials (also in Settings). |
| `dictionary` | | `[]` | Terms to preserve exactly. |

Logs are named `deadair-YYYYMMDD.log`.

**Reserved but not yet honored** (persisted, currently ignored): `modeToggleHotkey`, `hotkey.mode` (hold is the only mode), and `inject.method` / `inject.pasteHotkey` (injection is always clipboard-paste with a SendInput fallback).

</details>

<details>
<summary><b>Development / tests</b></summary>

```powershell
# Host tests (xUnit)
cd host
dotnet test DeadAir.Core.Tests/DeadAir.Core.Tests.csproj

# Sidecar tests (pytest)
cd ..\sidecar
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

- Tests marked `slow` download models / need network on first run; `integration` tests spawn real subprocesses.
- The host test `DefaultConfig_ResolvesToRealRepoRootAssets` also requires the gitignored GPU server and model files listed above.
- A fresh clone without those files fails that asset-resolution check even when the other host tests pass. Install the assets before using the full host suite as a release gate.

</details>

## Known limitations

- **Elevated/admin windows:** Windows UIPI blocks a non-elevated app from typing or pasting into an elevated window. The text is left on the clipboard with a "press Ctrl+V" toast.
- **Hotkey changes require an app restart.**
- **Injection method is fixed** to clipboard-paste-then-SendInput; the method/paste-key config knobs are reserved.
- **Live interim text is GPU-only** — on the CPU engine you get the scope but no live transcript.

## Status

- Latest tagged version: **v0.2.1** (full dictation loop plus the Phase 1 live pill).
- Unreleased on `master` since then: output-language translation, the Nebula pill look and DeadAir identity, pill status captions, the `qwen3:8b` default and the live Ollama model list in Settings.
- Per `docs/spec.md`, later phases scope per-app tone context, a voice-command mode, and polish such as a signed UIAccess build for elevated-window typing.

*DeadAir is a personal, local-first project and is not affiliated with Wispr Flow or any other product.*
