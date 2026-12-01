# Architecture & System Design — Magic AI Audio Studio V1.0

## 1. Core Design Principles

1. **Isolated Engine Environments (`uv`):** Heavy AI models (ACE-Step 1.5, Chatterbox, RVC v2, Demucs, Faster-Whisper) often pin incompatible PyTorch, CUDA, `transformers`, or Python versions (`3.11` vs `3.12`). Each runs inside its own virtual environment under `environments/<engine>/`, invoked via `engines/common.py` (`run_json_worker`).
2. **Drive & Cache Containment:** `build_isolated_env()` and `start.bat` redirect `HF_HOME`, `HUGGINGFACE_HUB_CACHE`, `TORCH_HOME`, `ACESTEP_CACHE_DIR`, `ACESTEP_TMPDIR`, `TRITON_CACHE_DIR`, `TORCHINDUCTOR_CACHE_DIR`, and `UV_CACHE_DIR` into `<studio_root>/model_cache/` so the Windows `C:` system drive does not fill with cached weights or pip wheels.
3. **Single-GPU Sequential Execution:** `ResourceManager.acquire_gpu()` acquires a reentrant lock (`_gpu_lock`), unloads Ollama models (`keep_alive=0`) via `/api/generate`, runs registered shutdown hooks for competing engines, and runs heavy GPU steps one at a time while permitting up to 2 lightweight CPU jobs (`_cpu_semaphore`) concurrently.
4. **Restart-Safe SQLite WAL Persistence:** All projects, voice profiles, songs, audio assets, datasets, training sessions, job definitions, job event logs, and settings live in `studio.db` (`WAL` mode with foreign keys enabled).

---

## 2. Isolated Subprocess IPC (`engines/common.py`)

When the FastAPI backend or `PersistentJobQueue` runs an engine task:
1. `StudioContext` calls an adapter (e.g., `ChatterboxAdapter`, `AceStepAdapter`, `RVCAdapter`, `DemucsAdapter`, `WhisperAdapter`).
2. `run_json_worker(env_name, worker_script, payload, ...)` resolves `environments/<env_name>/Scripts/python.exe`.
3. Payload JSON is written to `logs/worker_ipc/<ipc_id>_req.json` and the worker writes its structured output to `<ipc_id>_res.json`.
4. Environment variables isolate HuggingFace/PyTorch/Triton caches inside `model_cache/` and enforce `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8`.
5. Temporary IPC files are cleaned up in a `finally:` block, and non-zero exit codes or missing `ok: true` raise a descriptive `RuntimeError`.

---

## 3. SQLite Schema (`backend/database/migrations.py`)

Applied idempotently on startup via `apply_migrations(conn)`:

| Table | Purpose |
|---|---|
| `schema_migrations` | Applied migration versions (`1_initial_schema`) |
| `projects` | Workspace folders (`name`, `description`, `tags_json`, `status`) |
| `voice_profiles` | Persistent authorized voices (`original_path`, `processed_path`, `embedding_path`, `rvc_checkpoint_path`, `rvc_index_path`, `default_pitch`, `quality_report_json`, `compatibility_json`) |
| `songs` | Generated songs/instrumentals (`prompt`, `lyrics`, `style`, `bpm`, `key_scale`, `steps`, `guidance_scale`, `output_path`, `stems_json`) |
| `audio_assets` | All tracked outputs (`kind`, `file_path`, `format`, `sample_rate`, `channels`, `duration_sec`, `lufs`, `peak_db`) |
| `model_versions` | Model status tracking |
| `downloads` | Download progress and error history |
| `datasets` | Dataset metadata (`kind`, `language`, `license`, `provenance`, `folder_path`, `stats_json`, `splits_json`) |
| `dataset_items` | Per-clip audio path, transcript, duration, sample rate, quality flags & `train`/`val`/`test` split |
| `training_sessions` | Local fine-tuning state (`domain`, `engine`, `epoch`, `step`, `train_loss`, `val_loss`, `latest_checkpoint`, `logs_path`) |
| `training_checkpoints` | Saved epochs/checkpoints and associated `.index` paths |
| `jobs` | Persistent bulk/async jobs (`job_type`, `payload_json`, `priority`, `status`, `progress_pct`, `stage`, `retries`, `resource_class`) |
| `job_events` | Detailed step/OOM/retry audit trail linked to `jobs(id)` |
| `edit_history` | Non-destructive audio edit & mastering operations log |
| `settings` | Key/value studio configuration overrides |

Backup and restore endpoints (`POST /api/system/backup`, `POST /api/system/restore`) use `StudioDatabase.backup()` and `.restore()` inside `projects/backups/`.

---

## 4. Resource Manager & OOM Recovery (`resource_manager/manager.py`)

- **Telemetry (`get_live_telemetry`):** Polls `psutil` CPU/RAM, `shutil.disk_usage`, and `nvidia-smi` GPU metrics (`name`, `vram_total_mb`, `vram_free_mb`, `vram_used_mb`, `temperature_c`, `utilization_pct`), plus active GPU engine/job ID.
- **Hardware Profiling (`hardware_check.py`):** Assigns VRAM tiers automatically:
  - **Tier 2 (`6.0 GB` VRAM, e.g., RTX 4050):** Forces `sequential_gpu_only=true`, `ace_step.offload_to_cpu=true`, `offload_dit_to_cpu=true`, `quantization="int8_weight_only"`, `init_llm=false`, `max_batch_size=1`, `demucs.segment_seconds=7`, `whisper.compute_type="int8_float16"`.
- **OOM Retry Ladder (`build_oom_fallback_params`):** When `is_cuda_oom_error()` matches `cuda out of memory`, `cublas_status_alloc_failed`, etc.:
  - `ace_step`: Attempt 1 enables INT8 + CPU/DiT offload + `batch_size=1` + `thinking=False`; Attempt 2 falls back to `device="cpu"`.
  - `demucs`: Attempt 1 shrinks `segment=5`; Attempt 2 switches to `device="cpu"`.
  - `whisper`: Attempt 1 switches to `int8`, `beam_size=1`; Attempt 2 switches to CPU `int8`.
  - `chatterbox` / `rvc`: Switches to `device="cpu"`, `is_half=False`.

---

## 5. Persistent Job Queue (`job_queue/queue.py`)

- On startup (`start(auto_recover=True)`), `recover_interrupted_jobs()` scans any jobs left in `status="running"` (from crash or restart), resets them to `status="queued"` (`stage="recovered_after_restart"`), and inserts a warning event in `job_events`.
- Supports individual pause/resume/cancel/retry/skip/duplicate/priority adjustment, global queue pause/resume, batch submission (`enqueue_batch`), and ZIP bundling of outputs (`export_results_zip`).

---

## 6. Resumable Download Manager (`download_manager/manager.py`)

- Reads all model definitions from `model_registry.json` (`source_type`: `huggingface`, `direct_url`, `ollama`, `system`).
- Streams large files into `<dest>.part` temporary files, resuming interrupted transfers using HTTP `Range: bytes=<offset>-` headers, and validates file size and SHA-256 checksums before atomic rename.
- Supports pause/cancel flags, `HF_TOKEN` auth, and HuggingFace Hub live model/dataset search (`/api/huggingface/search`).

---

## 7. Security Boundaries (`backend/api/deps.py` & `voices_projects_media.py`)

- `sanitize_filename()` strips traversal characters (`..`, slashes) before saving uploaded files or parsing scripts.
- `StudioContext.ensure_safe_path()` enforces that `/api/files` and local path operations resolve strictly inside approved studio directories (returning `403 Forbidden` on host traversal such as `C:/Windows/win.ini`).
- `MAX_UPLOAD_BYTES` caps uploads at `500 MB` (`413 Payload Too Large`) filtered by `ALLOWED_UPLOAD_EXTS`.

---

## 8. Frontend Architecture (`frontend/src/`)

Built with React 18, TypeScript, Vite (`vite.config.ts`), Tailwind CSS, and Lucide icons:
- **Navigation Shell (`App.tsx`):** Collapsible sidebar with 22 modules (`NAV_ITEMS`), live telemetry strip, English/Hindi (`en`/`hi`) language switcher (`i18n/translations.ts`), Dark/Light theme toggle, persistent bottom `WaveformPlayer`, and live WebSocket updates (`/ws/events`) with 5s polling fallback.
- **View Modules:**
  - `views/GenerationViews.tsx`: Song Generator, Lyrics Generator, Voiceover Studio, Cover Songs (+ Instrumental view)
  - `views/VoiceAndMediaViews.tsx`: Voice Cloning (`MicRecorder`), Voice Library, Dubbing, Stem Separator, Audio Editor, Audio Mastering, Lyrics Video Generator
  - `views/StudioOpsViews.tsx`: Dashboard, Training Studio, Dataset Manager, Bulk Queue, Projects Library, Model Manager, Download Manager, Settings, System Monitor, Logs & Diagnostics
