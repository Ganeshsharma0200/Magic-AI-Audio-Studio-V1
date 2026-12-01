# Acceptance Test & Verification Report — Magic AI Audio Studio V1.0

**Report Date:** 2026-12-01  
**Target Reference Host:** Windows 11 (`10.0.26200`), Intel i5-13420H, `15.71 GB` RAM, NVIDIA RTX 4050 Laptop GPU (`6.0 GB` VRAM, Driver `595.79`, CUDA `13.2`), workspace on `D:`

---

## Executive Summary

Per project verification runs completed prior to halting execution:
1. **Environment & Weight Verification (`verify_installation.py --mode recommended`):** **PASSED** (`Overall Ready: True` for all 6 isolated `uv` environments and all 8 recommended models/tools).
2. **Automated Backend, Security, DSP & Video Unit/Integration Suite (`pytest tests/test_core_and_api.py -v`):** **6 / 6 PASSED** (run prior to final `index.css` & `DEVELOPMENT_STATUS.md` edits).
3. **Frontend Production Build (`npm run build`):** **PASSED** (`tsc && vite build` in `6.82s`).
4. **Real GPU Acceptance Suite (`tests/run_acceptance_tests.py`):** **Partial Run Stopped / Mixed Results** — Utility, export, FFmpeg video, DB persistence, and resumable download checks passed (`#09–#12`), standalone Demucs/Whisper/Ollama checks passed earlier, while heavy GPU checkpoint steps (`#01–#03`) failed under host memory/native worker errors (`3221225477` / checkpoint load abort) and RVC training (`#06`) was stopped during Epoch 1 when execution was halted.

---

## 12-Item Acceptance Matrix (Strictly Observed Results)

| # | Acceptance Criterion | Result | Observed Details & Evidence |
|---|---|---|---|
| **#01** | Hindi song generation with vocals & instruments | **FAILED** | `engines/ace_step/worker.py` reached `[initialize_service] Attempting to load model with attention implementation: sdpa` and terminated without output (`task-485.log`). Host had `2.50 GB` free RAM / `4.76 GB` free Windows virtual commit when loading ~6 GB checkpoints; root cause requires debugging with higher free RAM/pagefile. |
| **#02** | Original English instrumental track | **FAILED** | Same silent worker termination inside `acestep` model loading at `sdpa` checkpoint initialization (`task-485.log`). |
| **#03** | Authorized persistent voice profile creation | **FAILED** | `engines/chatterbox/worker.py` (`extract_embedding`) exited with Windows status code `3221225477` (`0xC0000005`). End-to-end `chatterbox_conds.pt` extraction not completed. *(SQLite + WAV preprocessing path verified separately in `pytest`.)* |
| **#04** | Three scripts spoken with same voice profile | **UNVERIFIED** | Skipped because `#03` failed to extract `chatterbox_conds.pt`. |
| **#05** | Reuse saved voice profile after restart | **UNVERIFIED** | Chatterbox inference reuse blocked by `#03`; SQLite voice profile persistence across DB reopen verified separately in `pytest`. |
| **#06** | Custom singing voice smoke-test training (RVC v2) | **PARTIAL / HALTED** | Fixed upstream `DataLoader(num_workers=4)` + `matplotlib` memory crash using `engines/rvc/train_wrapper.py`. Run succeeded through `preprocess`, `extract_f0` (`rmvpe`), `extract_hubert_feature`, loaded `f0G40k.pth`/`f0D40k.pth`, and logged Epoch 1 (`loss_disc=4.432, loss_gen=2.705`) in `acc_rvc_smoke/train.log` before execution was stopped per user instruction. |
| **#07** | Singing voice conversion (Demucs + RVC) | **UNVERIFIED** | Combined Demucs + RVC conversion not executed because `#06` checkpoint was halted mid-run. Standalone Demucs 4-stem CUDA separation (`vocals`, `drums`, `bass`, `other`) passed earlier. |
| **#08** | Batch queue execution (>=2 songs) | **UNVERIFIED (GPU) / PASSED (Queue)** | Multi-song GPU generation blocked by `#01`; SQLite-backed batch enqueuing (12 jobs) and crash recovery passed in `pytest`. |
| **#09** | Non-destructive editing, mastering & WAV/MP3/FLAC export | **PASSED** | `acceptance_report.json` verified `export_check.wav`, `export_check.mp3`, `export_check.flac`; `pytest` verified trim/fade/gain + `bhajan` preset mastering (`peak_db <= -0.8`). |
| **#10** | Playable MP4 lyrics video generation | **PASSED** | Rendered real `1280x720` H.264/AAC MP4 (`acceptance_lyrics_video.mp4`, `89,640 bytes`) verified with `ffprobe` (`video` + `audio` streams). |
| **#11** | Interrupted download recovery & SHA-256 verification | **PASSED** | `pytest` verified HTTP `Range` (`206 Partial Content`) `.part` resume and SHA-256 verification against a local range server; real model downloads resumed cleanly on disk. |
| **#12** | Completed jobs persist after restart; running jobs recover | **PASSED** | `pytest` confirmed SQLite reopen preserves `completed` jobs & voice profiles while re-queuing `running` jobs as `queued` (`recovered_after_restart`). |

---

## Standalone Environment & Tool Checks Observed

- **`verify_installation.py --mode recommended` (`task-454`):**
  - `Env [PASS] backend -> backend ok`
  - `Env [PASS] ace_step -> ace_step ok cuda=True`
  - `Env [PASS] chatterbox -> chatterbox ok cuda=True`
  - `Env [PASS] rvc -> rvc ok cuda=True`
  - `Env [PASS] demucs -> demucs ok cuda=True`
  - `Env [PASS] whisper -> whisper ok cuda_devs=1`
  - `Model [PASS]` for all 8 recommended items: `ace-step-1.5-turbo`, `chatterbox-multilingual-v3`, `rvc-core`, `rvc-pretrained-v2`, `demucs-htdemucs`, `faster-whisper-small`, `ollama-local`, `ffmpeg-system`.
- **Demucs (`environments/demucs`):** Separated `vocals`, `drums`, `bass`, `other` on CUDA.
- **Faster-Whisper (`environments/whisper`):** Verified CUDA `int8_float16` transcription after adding Windows `nvidia/*/bin` DLL directories in `engines/whisper/worker.py`.
- **Ollama (`qwen2.5:7b`):** Verified Hindi couplet generation and VRAM unloading (`keep_alive=0`) with `OLLAMA_VULKAN=0`.

---

## Known Host Issues & Follow-Up Recommendations

1. **Windows Commit Charge / Virtual Memory Limit (ACE-Step & Chatterbox):** During `#01–#03`, `Win32_OperatingSystem` reported `FreePhysicalMemory = 2.50 GB` and `FreeVirtualMemory = 4.76 GB / 30.69 GB` because multiple Chromium/IDE processes were open concurrently. Closing heavy apps or increasing the Windows pagefile (e.g., `16–32 GB` on `D:`) is recommended before re-testing ACE-Step (`~6 GB`) and Chatterbox (`~3.2 GB`) checkpoint loading.
2. **Chatterbox Native Exit `3221225477` (`0xC0000005`):** Should be reproduced directly with `faulthandler` / `PYTHONFAULTHANDLER=1` on GPU vs `--device cpu` once free memory is reclaimed to confirm whether the fault was commit exhaustion or a native wheel/DLL call inside `resemble-perth` / `torchaudio`.
3. **RVC Smoke Training Completion:** `train_wrapper.py` successfully resolved the upstream `num_workers=4` + `matplotlib` memory crash (`task-398`); finish a full 2+ epoch run and FAISS index build when ready to verify `#06` and `#07` end-to-end.
