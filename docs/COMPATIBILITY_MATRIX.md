# Compatibility Matrix & Feature Readiness — Magic AI Audio Studio V1.0

## Reference Machine Profile
- **OS:** Windows 11 Home Single Language 64-bit (`10.0.26200`)
- **CPU:** Intel Core i5-13420H (8 physical / 12 logical cores)
- **GPU:** NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` / `6.0 GB` VRAM), Driver `595.79`, CUDA `13.2`
- **RAM:** `15.71 GB` system RAM

## Engine Matrix (6 GB VRAM Defaults & Verified State)

| Engine | Isolated Env | Python | License (Code / Weights) | Observed Status | 6 GB VRAM / Host Notes |
|---|---|---|---|---|---|
| **ACE-Step 1.5 (`acestep-v15-turbo`)** | `environments/ace_step` | `3.11` | MIT / MIT | Weights verified; runtime load failed on low free-RAM host | Tier 2 defaults: DiT-only (`thinking=False`), `int8_weight_only`, `offload_to_cpu=True`, `offload_dit_to_cpu=True`. Ensure >=8 GB free RAM/pagefile when loading. |
| **Chatterbox Multilingual V3** | `environments/chatterbox` | `3.11` | MIT / MIT | Weights verified; worker exited `3221225477` during acceptance test | Persists `Conditionals` embeddings on disk; requires free virtual memory/debug verification on reference host. |
| **RVC v2 + RMVPE** | `environments/rvc` | `3.12` | MIT / MIT (base) | Pretrained weights verified; training reached Epoch 1 via `train_wrapper.py` (halted mid-run) | Uses HuBERT (`pytorch_model.bin`) + RMVPE + `-m train.*` + `num_workers=0` wrapper; needs completed run for full `.pth` export. |
| **Demucs (`htdemucs`)** | `environments/demucs` | `3.11` | MIT / MIT | **Verified Working** (4-stem CUDA separation) | Chunked `segment=7s` on 6 GB VRAM with CPU fallback. |
| **Faster-Whisper (`small`)** | `environments/whisper` | `3.11` | MIT / MIT | **Verified Working** (CUDA `int8_float16`) | Registers Windows `nvidia/*/bin` DLLs with automatic CPU `int8` fallback. |
| **Ollama (`qwen2.5:7b`)** | System Ollama | N/A | MIT / Apache-2.0 | **Verified Working** | Set `OLLAMA_VULKAN=0`; auto-unloads (`keep_alive=0`) before audio GPU tasks. |
| **Audio DSP, Mastering & FFmpeg Video** | `environments/backend` | `3.11` | Mixed (`pedalboard` GPL-3.0) | **Verified Working** | WAV/MP3/FLAC export, LUFS metering, and `1280x720` MP4 lyrics video verified in `pytest` & acceptance checks. |
| **OpenVoice V2** | `environments/openvoice` | `3.10` | MIT / MIT | Opt-in / Adapter Only | Not installed or runtime-tested by default. |
| **F5-TTS** | `environments/f5_tts` | `3.11` | MIT / **CC-BY-NC-4.0** | Opt-in / Adapter Only | Non-commercial pretrained weights; excluded from default install. |
| **AudioCraft / MusicGen** | `environments/audiocraft` | `3.11` | MIT / **CC-BY-NC-4.0** | Opt-in / Adapter Only | Non-commercial pretrained weights; excluded from default install. |
| **YuE 7B / HeartMuLa** | `environments/yue`, `heartmula` | `3.11` | Apache-2.0 / Apache-2.0 | Incompatible on 6 GB VRAM | Requires >=16–24 GB VRAM (`>=16 GB` YuE); opt-in adapters only. |
