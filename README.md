# Magic AI Audio Studio V1.0

**Local-First AI Music, Persistent Voice Cloning, Singing Conversion, Dubbing, Audio Mastering, Dataset Management & Fine-Tuning Studio**

Magic AI Audio Studio is a modular Windows 10/11 desktop-style web application powered by a **FastAPI + SQLite + WebSocket backend** (`http://127.0.0.1:8765`), a **React 18 + TypeScript + Tailwind CSS Studio UI** (22 workspace modules with English / Hindi UI toggle and Dark / Light themes), and **isolated per-engine Python environments** (`uv`) so heavy PyTorch/CUDA stacks never conflict.

> **Important Honesty & Hardware Notice**
> This repository contains the complete source architecture, installers, isolated engine workers, tests, and documentation. While core infrastructure (`backend`, all 6 isolated `uv` environments, resumable model downloader, `pytest` unit/API suite, Demucs stem separation, Faster-Whisper CUDA transcription, Ollama lyrics generation, DSP mastering, WAV/MP3/FLAC exports, and FFmpeg MP4 lyrics video generation) was verified on the reference laptop (**RTX 4050 6 GB VRAM / 15.71 GB RAM**), heavy checkpoint inference acceptance runs for **ACE-Step 1.5**, **Chatterbox**, and **RVC v2 smoke training** encountered host virtual-memory/exit errors or were halted before completion. See [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md) and [`docs/ACCEPTANCE_TEST_REPORT.md`](docs/ACCEPTANCE_TEST_REPORT.md) for the exact, unembellished status of every component.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + Vite + Tailwind UI<br/>(22 Modules, EN/HI, Dark/Light)<br/>http://127.0.0.1:8765"]
    API["FastAPI + WebSocket (/ws/events)<br/>backend/main.py & backend/api/*"]
    DB["SQLite WAL Database<br/>studio.db (12 Tables)"]
    RM["ResourceManager<br/>Single-GPU RLock, Telemetry, OOM Ladder"]
    JQ["PersistentJobQueue<br/>Crash Recovery, Batch Execution"]
    DM["DownloadManager<br/>HTTP Range .part Resume + SHA-256"]

    UI <-->|REST + WebSocket| API
    API --> DB
    API --> JQ
    API --> DM
    JQ --> RM

    RM -->|keep_alive=0 before audio| OL["Ollama (qwen2.5:7b)<br/>http://127.0.0.1:11434"]
    JQ -->|JSON File IPC| ACE["environments/ace_step (Py 3.11)<br/>ACE-Step 1.5"]
    JQ -->|JSON File IPC| CB["environments/chatterbox (Py 3.11)<br/>Chatterbox Multilingual V3"]
    JQ -->|JSON File IPC| RVC["environments/rvc (Py 3.12)<br/>RVC v2 + RMVPE"]
    JQ -->|JSON File IPC| DEM["environments/demucs (Py 3.11)<br/>Demucs htdemucs"]
    JQ -->|JSON File IPC| WH["environments/whisper (Py 3.11)<br/>Faster-Whisper CUDA"]
    JQ -->|Direct / Subprocess| DSP["FFmpeg + Librosa + Pyloudnorm<br/>DSP, Mastering & MP4 Video"]
```

---

## Key Capabilities & Stack

| Domain | Engine / Stack | License | Features |
|---|---|---|---|
| **AI Song & Instrumental** | [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) (`acestep-v15-turbo`) | MIT | Simple & Advanced prompt/lyrics modes, BPM/key/duration controls, variations, cover/repaint/LoRA parameters, Tier 2 INT8 + CPU offload policy |
| **Voice Cloning & Voiceover** | [Chatterbox Multilingual V3](https://github.com/resemble-ai/chatterbox) | MIT | 23+ languages (incl. Hindi `hi` & English `en`), persistent `Conditionals` embedding save (`voice_library/`), long-form text chunking, multi-speaker dialogue, SRT export |
| **Singing Conversion & Training** | [RVC WebUI v2](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | MIT | HuBERT (`pytorch_model.bin`) + RMVPE pitch extraction, FAISS index matching, isolated Python 3.12 env, single-process DataLoader wrapper (`train_wrapper.py`) |
| **Stem Separation** | [Demucs](https://github.com/facebookresearch/demucs) | MIT | 4-stem (`htdemucs`) & optional 6-stem (`htdemucs_6s`) separation with chunked GPU segmenting & CPU fallback |
| **Transcription & Subtitles** | [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | CUDA `int8_float16` / CPU `int8`, word timestamps, auto `.srt` export |
| **Local Lyrics & Planning LLM** | [Ollama](https://github.com/ollama/ollama) (`qwen2.5:7b`) | MIT / Apache-2.0 | Hindi/English/Hinglish songwriting, translation, prompt expansion, song blueprints; auto-unloaded from VRAM before audio tasks |
| **Audio Editor, Mastering & Video** | FFmpeg, Librosa, SoundFile, SciPy, Pyloudnorm, Pedalboard | Mixed (see `THIRD_PARTY_LICENSES.md`) | Non-destructive trim/fade/gain/pitch/tempo/mix, 8 mastering presets with LUFS & true-peak metering, WAV/MP3/FLAC export, animated MP4 karaoke lyrics video |
| **Datasets, Training & Cloud** | Dataset Manager + Training Studio | Project Code | Audio slicing, Whisper auto-transcription, train/val/test split, HuggingFace/CSV/JSON export, Colab/Kaggle `.ipynb` notebooks |
| **Optional Opt-In Engines** | OpenVoice V2, F5-TTS, AudioCraft, YuE, HeartMuLa | Mixed (**F5-TTS & AudioCraft weights are CC-BY-NC-4.0**) | Scaffolded adapters in `engines/` — strictly opt-in and excluded from default installation |

---

## Project Structure

```text
Magic-AI-Audio-Studio/
├── backend/
│   ├── main.py                       # FastAPI entrypoint, CORS, static UI, WebSocket /ws/events
│   ├── api/                          # Modular REST routers (system, models, generation, voices/media, training/jobs)
│   ├── database/                     # SQLite WAL connection & idempotent migrations (12 tables)
│   ├── schemas/models.py             # Pydantic v2 request schemas
│   └── services/                     # Song pipeline, voiceover, voice library, dubbing, datasets, training, lyrics video
├── config/
│   ├── studio_defaults.json          # Default ports, storage paths, concurrency & VRAM thresholds
│   ├── dependency_locks.json         # Pinned repo URLs, commits & PyTorch/Python lock versions
│   ├── backend_requirements.lock.txt # Backend Python 3.11 dependencies
│   └── rvc_requirements.cleaned.txt  # Python 3.12 cleaned dependencies for RVC env
├── docs/
│   ├── ARCHITECTURE.md               # System internals, IPC protocol, DB schema & OOM design
│   ├── API_REFERENCE.md              # All REST endpoints & WebSocket event contract
│   ├── INSTALLATION.md               # Windows setup modes, scripts & C:-drive protection
│   ├── USER_MANUAL.md                # End-to-end workflow guide
│   ├── COMPATIBILITY_MATRIX.md       # Hardware tiers, engine requirements & licenses
│   ├── TROUBLESHOOTING.md            # Windows CUDA DLLs, Vulkan Ollama hang, Commit Charge & OOM fixes
│   └── ACCEPTANCE_TEST_REPORT.md     # Honest record of verified vs failed/unverified checks
├── download_manager/                 # HTTP Range resumable downloader with .part & SHA-256 verification
├── engines/
│   ├── common.py                     # Subprocess isolated-venv JSON IPC runner & cache env isolation
│   ├── ace_step/                     # ACE-Step 1.5 adapter & worker
│   ├── chatterbox/                   # Chatterbox adapter & worker (extract_embedding, tts, vc)
│   ├── rvc/                          # RVC adapter, inference/preprocess worker & safe DataLoader train_wrapper
│   ├── demucs/                       # Demucs 4/6-stem adapter & worker
│   ├── whisper/                      # Faster-Whisper adapter & worker (Windows CUDA DLL registration)
│   ├── ollama/                       # Ollama local HTTP adapter with auto VRAM unload
│   ├── mastering/                    # Audio DSP edit, LUFS/true-peak analysis & 8 mastering presets
│   └── {openvoice,f5_tts,audiocraft,yue,heartmula}/ # Optional opt-in status adapters
├── frontend/                         # React + TypeScript + Vite + Tailwind CSS Studio UI (22 views)
├── job_queue/                        # Persistent SQLite-backed scheduler, batch queue & ZIP export
├── resource_manager/                 # Single-GPU RLock, psutil/nvidia-smi telemetry & OOM fallback builder
├── scripts/
│   ├── setup_environments.py         # Provisions all 6 isolated uv virtualenvs & clones pinned repos
│   └── package_source_zip.py         # Builds clean source archive excluding weights/caches/venvs
├── tests/
│   ├── test_core_and_api.py          # Automated pytest unit & FastAPI integration suite
│   └── run_acceptance_tests.py       # 12-item real hardware acceptance runner
├── training/notebooks/               # Portable Colab/Kaggle Jupyter notebooks (ACE-Step LoRA, RVC v2, Speech TTS)
├── model_registry.json               # Verified model weights, sizes, HF repos, licenses & install groups
├── hardware_check.py                 # Dynamic OS/CPU/RAM/GPU/Disk inspector & Tier 1/2/3 recommender
├── environment_check.py              # Isolated python env & import readiness checker
├── download_models.py                # CLI downloader for minimal / recommended / full / custom groups
├── verify_installation.py            # End-to-end env & weight readiness verifier
├── install.bat / install.ps1         # Automated Windows installer
├── start.bat / update.bat / repair.bat / uninstall.bat
├── DEVELOPMENT_STATUS.md
└── THIRD_PARTY_LICENSES.md
```

---

## Quick Start (Windows 10/11)

### Prerequisites
- Windows 10 or Windows 11 (64-bit)
- **Git**, **Python 3.11+**, **`uv`**, **Node.js (npm)**, **FFmpeg & FFprobe**
- NVIDIA GPU recommended (e.g., 6 GB+ VRAM with CUDA 12+ drivers; CPU fallbacks exist for Whisper/Demucs/DSP; **16 GB RAM hosts should ensure sufficient Windows pagefile / free RAM before loading 6 GB+ checkpoints**)
- Optional: **Ollama** (`ollama pull qwen2.5:7b`) for offline lyrics/prompt generation

### 1. One-Click Install & Weight Download
```bat
cd /d Magic-AI-Audio-Studio
install.bat
```
Or run PowerShell directly for the **Recommended** profile (~12.6 GB model weights, stored inside `models/` rather than `C:\Users\...`):
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode Recommended
.\environments\backend\Scripts\python.exe verify_installation.py --mode recommended
```

### 2. Launch the Studio
Double-click **`start.bat`** (starts Ollama with `OLLAMA_VULKAN=0` if available, launches FastAPI backend + built frontend at `http://127.0.0.1:8765`, and opens your browser), or run manually in PowerShell:
```powershell
$env:HF_HOME="$PWD\model_cache\huggingface"
$env:HUGGINGFACE_HUB_CACHE="$PWD\model_cache\huggingface\hub"
$env:TORCH_HOME="$PWD\model_cache\torch"
$env:UV_CACHE_DIR="$PWD\model_cache\uv_cache"
$env:OLLAMA_VULKAN="0"
.\environments\backend\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```
For frontend hot-reload development (`http://127.0.0.1:5173` proxied to `:8765`):
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

---

## Documentation Index

- **[Architecture & Internals](docs/ARCHITECTURE.md)** — Backend context, IPC worker lifecycle, database schema, resource lock & frontend architecture
- **[REST & WebSocket API Reference](docs/API_REFERENCE.md)** — Complete endpoint catalog and schemas
- **[Installation Guide](docs/INSTALLATION.md)** — Setup modes, maintenance scripts & drive isolation
- **[User Manual](docs/USER_MANUAL.md)** — Workflows for songs, voice cloning, singing covers, dubbing, mastering, datasets & training
- **[Compatibility Matrix](docs/COMPATIBILITY_MATRIX.md)** — Hardware tier matrix, 6 GB VRAM defaults & model licensing
- **[Troubleshooting Guide](docs/TROUBLESHOOTING.md)** — Common Windows issues (CUDA DLLs, pagefile/commit limit, `OLLAMA_VULKAN=0`, OOM)
- **[Development Status](DEVELOPMENT_STATUS.md)** & **[Acceptance Test Report](docs/ACCEPTANCE_TEST_REPORT.md)** — Verified test outputs and known unverified items
- **[Third-Party Licenses](THIRD_PARTY_LICENSES.md)** — Code vs weight license boundaries (MIT / Apache-2.0 / GPL-3.0 / CC-BY-NC-4.0)
