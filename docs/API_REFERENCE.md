# REST & WebSocket API Reference — Magic AI Audio Studio V1.0

**Base URL:** `http://127.0.0.1:8765`  
**Interactive OpenAPI Docs:** `http://127.0.0.1:8765/docs`  
**WebSocket Stream:** `ws://127.0.0.1:8765/ws/events` (send `"telemetry"` for on-demand telemetry; receives `hello`, `telemetry`, `job_update`, and `download_update` events).

---

## 1. System, Hardware, Settings & Backups (`backend/api/system.py`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service liveness, version (`1.0.0`), and resolved `studio_root` |
| `GET` | `/api/system/hardware` | Static hardware report + live CPU/RAM/VRAM/disk/active-engine telemetry |
| `GET` | `/api/system/environment` | Isolated Python environment status across all engines |
| `GET` | `/api/system/logs?lines=150` | Tail contents of `*.log` files under `logs/` |
| `GET` | `/api/settings` | Merge `config/studio_defaults.json` with SQLite `settings` overrides |
| `PUT` | `/api/settings` | Persist settings JSON (syncs `hf_token` into `HF_TOKEN` env var) |
| `POST` | `/api/system/backup` | Create SQLite backup inside `projects/backups/` |
| `POST` | `/api/system/restore` | Restore SQLite DB from validated backup path (`{"backup_path": "..."}`) |

---

## 2. Models, Downloads & HuggingFace Hub (`backend/api/models_downloads.py`)

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/models` | Lists install modes, all `model_registry.json` models + local verification & download state, optional adapters, and storage stats |
| `POST` | `/api/models/{model_id}/download` | Starts background resumable download (`{"force": false, "hf_token": "..."}`) |
| `POST` | `/api/models/{model_id}/pause` | Pauses active download (preserves `.part` file) |
| `POST` | `/api/models/{model_id}/cancel` | Cancels active download |
| `POST` | `/api/models/{model_id}/verify` | Checks required files & checksums on disk |
| `DELETE` | `/api/models/{model_id}` | Deletes local model weights for `model_id` |
| `GET` | `/api/downloads` | Lists active task states, download history, and storage usage |
| `GET` | `/api/huggingface/search?query=...&kind=model&limit=10` | Live search of HuggingFace models or datasets (`HfApi`) |

---

## 3. Generation & Audio/Video Pipelines (`backend/api/generation.py`)

| Method | Path | Request / Parameters |
|---|---|---|
| `GET` | `/api/ollama/models` | Checks whether Ollama (`:11434`) is running, installed tags, and default model |
| `POST` | `/api/ollama/unload` | Unloads VRAM-resident Ollama models (`keep_alive=0`) |
| `POST` | `/api/lyrics/generate` | `LyricsGenerateRequest` (`task`: `lyrics`, `script`, `translate`, `enhance_prompt`, `song_blueprint`) |
| `GET` | `/api/songs` | Lists generated songs (`project_id`, `search`) |
| `POST` | `/api/songs/generate` | `SongGenerateRequest` (Simple/Advanced mode, `variations` 1–4, `instrumental_only`, optional `voice_profile_id` for RVC conversion, `async_job`) |
| `POST` | `/api/voiceovers/parse-script` | Multipart `.txt`/`.csv`/`.json`/`.srt`/`.docx` upload parsed into script segments |
| `POST` | `/api/voiceovers/generate` | `VoiceoverRequest` (`chatterbox` / `chatterbox_turbo`, `dialogue_turns`, `export_segments`, `generate_srt`, LUFS normalization) |
| `POST` | `/api/singing/convert` | `SingingConvertRequest` (Demucs vocal separation + RVC RMVPE pitch & FAISS conversion + mix) |
| `POST` | `/api/separate` | `SeparateRequest` (`htdemucs` or `htdemucs_6s`) |
| `POST` | `/api/transcribe` | `TranscribeRequest` (Faster-Whisper `word_timestamps`, `.srt` export) |
| `POST` | `/api/dubbing/run` | `DubbingRequest` (Whisper transcription -> Ollama translation -> Chatterbox synthesis -> optional background preservation) |
| `POST` | `/api/lyrics-video/render` | `LyricsVideoRequest` (`16:9` / `9:16` / `1:1`, `720p` / `1080p` / `4k`, animated lyrics, waveform, FFmpeg MP4) |

---

## 4. Uploads, Files, Projects, Voices, Editing & Mastering (`backend/api/voices_projects_media.py`)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/uploads?category=general` | Multipart upload (max `500 MB`, sanitized filenames & extension whitelist) |
| `GET` | `/api/files?path=...` | Safe file streaming restricted inside approved studio folders (`403` outside) |
| `GET` / `POST` / `PATCH` / `DELETE` | `/api/projects`, `/api/projects/{project_id}` | Project CRUD (`ProjectCreate`, `ProjectUpdate`) |
| `GET` | `/api/assets` | Lists registered `audio_assets` (`project_id`, `kind`) |
| `GET` / `POST` / `PATCH` / `DELETE` | `/api/voices`, `/api/voices/{voice_id}` | Persistent authorized voice profiles CRUD (`VoiceProfileCreateRequest`) |
| `POST` | `/api/voices/test` | Preview synthesis with selected `voice_profile_id` |
| `POST` | `/api/voices/{voice_id}/duplicate` | Clones an existing voice profile & its artifacts |
| `GET` | `/api/voices/{voice_id}/export` | Exports portable voice profile `.zip` |
| `POST` | `/api/voices/import` | Imports voice profile `.zip` into `voice_library/` |
| `POST` | `/api/voices/{voice_id}/attach-rvc` | Attaches trained RVC `.pth` checkpoint & `.index` file to a voice profile |
| `POST` | `/api/audio/analyze` | Returns duration, sample rate, channels, LUFS & peak dB |
| `POST` | `/api/audio/edit` | `AudioEditRequest` (`operations` list: trim, fade, gain, pitch, tempo, mix, etc.) |
| `GET` | `/api/mastering/presets` | Returns the 8 presets (`youtube`, `podcast`, `streaming`, `voiceover`, `bhajan`, `rap`, `cinematic`, `custom`) |
| `POST` | `/api/audio/master` | `MasteringRequest` (EQ, compression, stereo width, reverb, noise reduction, LUFS target, true-peak ceiling) |

---

## 5. Datasets, Training Studio & Bulk Job Queue (`backend/api/training_datasets_jobs.py`)

| Method | Path | Description |
|---|---|---|
| `GET` / `POST` / `GET` | `/api/datasets`, `/api/datasets/{dataset_id}` | Create/list datasets (`kind`: `music`, `singing`, `speech`, `audio_transcript`, `instrumental`) |
| `POST` | `/api/datasets/{dataset_id}/import-files` | Multipart audio clip import |
| `POST` | `/api/datasets/{dataset_id}/import-folder` | Local studio-scoped folder import |
| `POST` | `/api/datasets/{dataset_id}/segment` | Auto-segment long audio (`max_chunk_sec`) |
| `POST` | `/api/datasets/{dataset_id}/transcribe` | Auto-transcribe dataset items via Faster-Whisper |
| `PATCH` | `/api/datasets/items/{item_id}` | Edit item transcript/approval/split |
| `POST` | `/api/datasets/{dataset_id}/split` | Split items into `train` / `val` / `test` (`train_ratio`, `val_ratio`, `seed`) |
| `GET` | `/api/datasets/{dataset_id}/export?fmt=huggingface` | Export dataset manifest (`huggingface` / CSV / JSON) |
| `GET` | `/api/training/sessions` | List local training sessions & available Colab/Kaggle notebooks |
| `POST` | `/api/training/start` | `TrainingStartRequest` (`ace_step`, `rvc`, `speech_adapter`) |
| `POST` | `/api/training/{session_id}/stop` | Stop running training subprocess |
| `GET` | `/api/training/{session_id}/logs` | Tail session training log |
| `GET` | `/api/training/{session_id}/checkpoints` | List saved checkpoints per session |
| `GET` | `/api/training/notebooks/{notebook_name}` | Download `.ipynb` notebook (`ace_step_lora_colab_kaggle.ipynb`, `rvc_singing_voice_colab_kaggle.ipynb`, `speech_tts_finetune_colab_kaggle.ipynb`) |
| `GET` | `/api/jobs` | List persistent jobs & global pause flag (`status`, `limit`) |
| `POST` | `/api/jobs/batch` | `BulkBatchRequest` to enqueue bulk jobs |
| `POST` | `/api/jobs/queue/pause`, `/resume` | Global queue pause/resume |
| `POST` | `/api/jobs/restart-interrupted` | Re-queue failed/interrupted jobs |
| `POST` | `/api/jobs/export-zip` | Download ZIP archive of completed job audio/video results |
| `POST` | `/api/jobs/{job_id}/{pause,resume,cancel,retry,skip,duplicate}` | Per-job lifecycle controls |
| `PATCH` | `/api/jobs/{job_id}/priority` | Adjust job priority integer |
| `GET` | `/api/jobs/{job_id}/events` | Inspect stage progress & OOM retry history for a job |
