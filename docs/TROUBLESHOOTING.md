# Troubleshooting — Magic AI Audio Studio V1.0

## 1. Windows Native Crashes (`3221225477` / Silent Exit Loading Large Models on 16 GB RAM)
- **Symptom:** Loading ACE-Step 1.5 (`~6.0 GB` checkpoints) or Chatterbox Multilingual V3 (`~3.2 GB`) terminates silently during checkpoint loading or exits with Windows code `3221225477` (`0xC0000005`).
- **Cause:** On `16 GB` RAM Windows laptops running browsers/IDEs simultaneously, available Windows virtual commit memory (`FreeVirtualMemory`) can drop below `5 GB`, causing C++ allocations or safetensors loading to fail before Python catches an exception.
- **Fix:**
  1. Close heavy browser/IDE tabs before running ACE-Step or Chatterbox.
  2. Configure a generous system-managed or manual Windows Pagefile (e.g., `16384–32768 MB` on `D:`).
  3. Reproduce directly with `PYTHONFAULTHANDLER=1` in the target environment (`environments/chatterbox/Scripts/python.exe` or `environments/ace_step/Scripts/python.exe`) if a native DLL fault persists.

## 2. CUDA Out of Memory (OOM) on 6 GB VRAM GPUs
- `ResourceManager` enforces `max_concurrent_gpu_jobs=1` and automatically unloads Ollama (`keep_alive=0`) before any heavy audio GPU job runs.
- On OOM errors, `PersistentJobQueue` triggers `build_oom_fallback_params()` to switch ACE-Step to INT8 + CPU/DiT offload (`batch=1`, `thinking=False`), shrink Demucs `segment` length, or fall back to CPU (`whisper`, `chatterbox`, `rvc`, `demucs`) and logs notices into `job_events`.

## 3. Faster-Whisper CUDA DLL Not Found on Windows
- `engines/whisper/worker.py` explicitly registers pip-installed `nvidia/cublas/bin` and `nvidia/cudnn/bin` directories via `os.add_dll_directory()` and `PATH`, and automatically retries `device="cpu", compute_type="int8"` if CUDA initialization raises a library error.

## 4. Ollama Connection Timeouts / Startup Stalls on Windows
- `start.bat` and `OllamaAdapter` set `OLLAMA_VULKAN=0` so multi-GPU (Intel iGPU + NVIDIA dGPU) Vulkan probing does not stall `ollama serve`.

## 5. RVC v2 Training Crashes or Module Shadowing
- Upstream `Retrieval-based-Voice-Conversion-WebUI` contains `train/train.py`, which shadows the `train` package if executed as a file path, and hardcodes `DataLoader(num_workers=4)` + heavy `matplotlib` spectrogram plots.
- Magic AI Audio Studio solves both without modifying the upstream clone: `engines/rvc/worker.py` invokes modules via `-m train.*`, and `engines/rvc/train_wrapper.py` forces `num_workers=0` and lightweight spectrogram placeholders.

## 6. Interrupted Downloads
- `DownloadManager` writes partial transfers to `.part` files and resumes automatically with HTTP `Range` headers and SHA-256 verification. Run `repair.bat` or click **Resume** in the Download Manager tab.

## 7. Non-Commercial Opt-In Model Warning
- `F5-TTS` and `AudioCraft/MusicGen` pretrained weights carry **CC-BY-NC-4.0** (non-commercial) licenses and are strictly opt-in. Use **ACE-Step 1.5** (MIT) and **Chatterbox** (MIT) for commercially permissive pipelines.
