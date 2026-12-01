# User Manual — Magic AI Audio Studio V1.0

## 1. AI Song & Instrumental Generation
- **Simple Mode:** Describe your song in plain language (e.g., *"three-minute emotional Hindi romantic song with male vocals, piano, acoustic guitar and cinematic drums"*). Ollama drafts Title / Style / Lyrics (`qwen2.5:7b`) and unloads from VRAM (`keep_alive=0`) before ACE-Step 1.5 runs.
- **Advanced Mode:** Edit `[intro]`, `[verse]`, `[pre-chorus]`, `[chorus]`, `[bridge]`, `[outro]` structured lyrics, genre, mood, BPM, key/scale, time signature, duration (`10s–600s`), inference steps, guidance scale, seed, `1–4` variations, cover/repaint source audio, or custom LoRA checkpoints.
- **Instrumental Mode:** Enable **Instrumental Only** in **AI Song Generator** or open the dedicated **Instrumental Generator** view.
- **Consistent Voice Across Multiple Songs:** Attach a trained RVC `.pth` checkpoint to a saved Voice Profile and select that Voice Profile during song generation (`ACE-Step -> Demucs Vocal Separation -> RVC RMVPE/FAISS Conversion -> Mix & Master`).

---

## 2. Persistent Voice Cloning & AI Voiceover Studio
1. Open **Voice Cloning**, upload WAV/MP3/FLAC/M4A or record live audio with the built-in **MicRecorder**.
2. Confirm explicit speaker authorization, select **Speech**, **Singing**, or **Both**, choose default language (`hi`, `en`, etc.), and create the profile.
3. The untouched recording is archived under `voice_library/<id>/`, alongside preprocessed `processed_ref.wav` and saved Chatterbox embeddings (`chatterbox_conds.pt`) stored in `studio.db` across restarts.
4. Manage profiles in **Voice Library**: search, preview, duplicate, export portable `.zip`, import `.zip`, or attach trained RVC `.pth` + `.index` files.
5. In **AI Voiceover**, enter scripts or import `.txt`, `.csv`, `.json`, `.srt`, or `.docx`, build multi-speaker dialogue turns, adjust speed/pitch/pause/exaggeration, export segmented clips, and auto-generate `.srt` subtitles.

---

## 3. Cover Songs, Dubbing & Stem Separation
- **AI Cover Songs:** Convert lead vocals in an existing song to a target Voice Profile with optional Demucs instrumental separation and pitch shifting (`-12` to `+12` semitones).
- **AI Dubbing:** Transcribes source speech/video via Faster-Whisper, translates via Ollama, synthesizes target-language voiceovers via Chatterbox, and optionally preserves background music stems.
- **Audio Separator:** Split any track into 4 stems (`vocals`, `drums`, `bass`, `other` via `htdemucs`) or 6 stems (`htdemucs_6s`).

---

## 4. Audio Editor, Mastering & MP4 Lyrics Video
- **Audio Editor:** Non-destructive trim, crop, fade-in/out, silence removal, gain, pitch shift, tempo scaling, multi-track mixing, and WAV/MP3/FLAC export (original source preserved).
- **Audio Mastering:** Apply 8 presets (`YouTube`, `Podcast`, `Streaming`, `Voiceover`, `Bhajan`, `Rap`, `Cinematic`, `Custom`) with EQ, compression, stereo width, noise reduction, LUFS target, and true-peak limiting.
- **Lyrics Video Generator:** Render local MP4 videos (`16:9`, `9:16`, `1:1`; `720p`, `1080p`, `4K`) using FFmpeg with synchronized SRT/line highlights and audio waveform overlays.

---

## 5. Datasets, Model Training, Bulk Queue & Operations
- **Dataset Manager:** Organize authorized singing/speech/music datasets, import audio folders/files, auto-segment long clips, batch-transcribe with Faster-Whisper, review/edit transcripts, split `train`/`val`/`test`, and export HuggingFace/CSV/JSON manifests.
- **Model Training Studio:** Launch local RVC v2 or ACE-Step LoRA/LoKr fine-tuning sessions with live log streaming and checkpoint registration, or download portable Colab/Kaggle notebooks from `training/notebooks/`.
- **Bulk Job Queue & Projects:** Queue batch songs/voiceovers/videos, pause/resume/re-prioritize/retry jobs, inspect per-job OOM/stage events, and download completed outputs as a `.zip` bundle.
- **System Controls:** Toggle **English / Hindi** UI and **Dark / Light** themes from the top bar; monitor GPU VRAM/CPU/RAM/Disk live in **System Monitor** and **Logs & Diagnostics**.
