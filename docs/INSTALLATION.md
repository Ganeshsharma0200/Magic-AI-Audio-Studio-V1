# Installation Guide — Magic AI Audio Studio V1.0

## Prerequisites (Checked by `hardware_check.py` / `install.ps1`)
- **OS:** Windows 10 or Windows 11 (64-bit)
- **Tools:** Git, Python `3.11+`, `uv` (provisions isolated Python `3.11` & `3.12` environments), Node.js & `npm` (for `frontend/` build), FFmpeg & FFprobe
- **GPU (Recommended):** NVIDIA GPU with CUDA 12+ drivers (e.g., 6 GB+ VRAM). CPU fallbacks exist for Whisper, Demucs, and DSP tools; systems with `16 GB` RAM should maintain ample free virtual memory/pagefile when loading multi-GB checkpoints.
- **Optional Local LLM:** Ollama (`ollama pull qwen2.5:7b`) for offline lyrics and song blueprints.

## Installation Modes
Run `install.bat` (interactive or defaults to `Recommended`), or run PowerShell directly:
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode Recommended
```
Available modes from `model_registry.json`:
- **Minimal (`-Mode Minimal`):** `backend`, `ace_step`, `whisper`, FFmpeg (~6.6 GB weights)
- **Recommended (`-Mode Recommended`, Default):** `Minimal` + `chatterbox-multilingual-v3`, `rvc-core`, `rvc-pretrained-v2`, `demucs-htdemucs`, `ollama-local` (~12.6 GB weights)
- **Full (`-Mode Full`):** `Recommended` + `ace-step-1.5-base`, `ace-step-5hz-lm-0.6b`, `chatterbox-turbo`, `demucs-htdemucs-6s`, `faster-whisper-large-v3-turbo`
- **Custom (`-Mode Custom`):** Select specific IDs with `.\environments\backend\Scripts\python.exe download_models.py --models <id1> <id2>`

## Storage & C: Drive Protection
All isolated environments (`environments/`), upstream clones (`repositories/`), model weights (`models/`), and HuggingFace/PyTorch/`uv` caches (`model_cache/`) are created inside your `Magic-AI-Audio-Studio/` directory (e.g., on `D:`) so `C:` remains clean.

## Verification & Launch
```powershell
# Verify all 6 environments and recommended weights
.\environments\backend\Scripts\python.exe verify_installation.py --mode recommended

# One-click launch (Backend + built React UI on http://127.0.0.1:8765)
start.bat
```
To run frontend development hot-reload alongside the `:8765` backend:
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

## Maintenance Scripts
- `start.bat`: Sets cache env vars + `OLLAMA_VULKAN=0`, starts Ollama if present, launches `uvicorn backend.main:app --host 127.0.0.1 --port 8765`, and opens `http://127.0.0.1:8765`.
- `update.bat`: Refreshes Python dependencies and `frontend/` build without removing voices, projects, or weights.
- `repair.bat`: Re-runs hardware/env checks and resumes partial `.part` model downloads.
- `uninstall.bat`: Removes `environments/` and `model_cache/` while preserving user `voice_library/`, `projects/`, `datasets/`, and `outputs/`.
