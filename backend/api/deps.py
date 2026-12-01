"""Shared backend dependency container, WebSocket broadcaster, and path security guards."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket

from backend.database.db import StudioDatabase
from backend.services.dataset_manager import DatasetManagerService
from backend.services.dubbing import DubbingService
from backend.services.lyrics_video import generate_lyrics_video
from backend.services.song_pipeline import SongPipelineService
from backend.services.training_studio import TrainingStudioService
from backend.services.voice_library import VoiceLibraryService
from backend.services.voiceover_service import VoiceoverService
from download_manager.manager import DownloadManager
from engines.demucs.adapter import DemucsAdapter
from engines.mastering.processor import AudioProcessor
from engines.ollama.adapter import OllamaAdapter
from engines.whisper.adapter import WhisperAdapter
from job_queue.queue import PersistentJobQueue
from resource_manager.manager import ResourceManager


SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(name: str, default: str = "upload.bin") -> str:
    base = Path(name or default).name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or default


class EventHub:
    """Thread-safe WebSocket broadcaster bridged to FastAPI's asyncio event loop."""

    def __init__(self) -> None:
        self._clients: Set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock = threading.Lock()

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        with self._lock:
            self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        with self._lock:
            self._clients.discard(ws)

    def broadcast_sync(self, payload: Dict[str, Any]) -> None:
        loop = self._loop
        if not loop or loop.is_closed():
            return
        msg = json.dumps(payload, default=str)
        with self._lock:
            clients = list(self._clients)
        for ws in clients:
            asyncio.run_coroutine_threadsafe(self._safe_send(ws, msg), loop)

    async def _safe_send(self, ws: WebSocket, text: str) -> None:
        try:
            await ws.send_text(text)
        except Exception:
            self.disconnect(ws)


class StudioContext:
    """Holds all initialized studio singletons and registers job handlers."""

    def __init__(self, studio_root: Path) -> None:
        self.studio_root = Path(studio_root).resolve()
        self.logs_dir = self.studio_root / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir = self.studio_root / "projects" / "uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

        self.db = StudioDatabase(self.studio_root / "studio.db")
        custom_models = self.db.get_setting("custom_models_dir")
        self.dm = DownloadManager(
            self.studio_root,
            custom_models_dir=Path(custom_models) if custom_models else None,
        )
        ollama_url = self.db.get_setting("ollama_url") or "http://127.0.0.1:11434"
        self.rm = ResourceManager(self.studio_root, ollama_url=ollama_url)
        self.hub = EventHub()
        self.queue = PersistentJobQueue(
            self.db,
            self.rm,
            self.studio_root,
            event_broadcaster=self.hub.broadcast_sync,
        )

        self.ollama = OllamaAdapter(base_url=ollama_url)
        self.whisper = WhisperAdapter(self.studio_root)
        self.demucs = DemucsAdapter(self.studio_root)
        self.voice_library = VoiceLibraryService(self.db, self.rm, self.studio_root)
        self.voiceover = VoiceoverService(self.db, self.rm, self.studio_root)
        self.songs = SongPipelineService(self.db, self.rm, self.studio_root)
        self.dubbing = DubbingService(self.db, self.rm, self.studio_root)
        self.datasets = DatasetManagerService(self.db, self.rm, self.studio_root)
        self.training = TrainingStudioService(self.db, self.rm, self.studio_root)

        self._register_job_handlers()

    def ensure_safe_path(self, raw_path: str) -> Path:
        p = Path(raw_path).resolve()
        # Allow paths inside studio_root or explicitly registered dataset/voice directories
        if str(p).startswith(str(self.studio_root)):
            return p
        raise PermissionError(f"Path outside Magic AI Audio Studio workspace is blocked: {p}")

    def _register_job_handlers(self) -> None:
        self.queue.register_handler("song", self._handle_song_job)
        self.queue.register_handler("instrumental", self._handle_song_job)
        self.queue.register_handler("voiceover", self._handle_voiceover_job)
        self.queue.register_handler("singing_convert", self._handle_singing_convert_job)
        self.queue.register_handler("separate", self._handle_separate_job)
        self.queue.register_handler("dubbing", self._handle_dubbing_job)
        self.queue.register_handler("lyrics_video", self._handle_lyrics_video_job)

    def _handle_song_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        payload = dict(job.get("payload") or {})
        payload.setdefault("project_id", job.get("project_id") or "default")
        if job.get("job_type") == "instrumental":
            payload["instrumental_only"] = True
        return self.songs.generate_song(payload, progress_cb=progress_cb)

    def _handle_voiceover_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        p = dict(job.get("payload") or {})
        return self.voiceover.generate_voiceover(
            text=p.get("text", ""),
            project_id=p.get("project_id") or job.get("project_id") or "default",
            voice_profile_id=p.get("voice_profile_id"),
            language=p.get("language", "hi"),
            engine=p.get("engine", "chatterbox"),
            speed=float(p.get("speed", 1.0)),
            pitch_semitones=float(p.get("pitch_semitones", 0.0)),
            pause_ms=int(p.get("pause_ms", 250)),
            exaggeration=float(p.get("exaggeration", 0.5)),
            cfg_weight=float(p.get("cfg_weight", 0.5)),
            output_format=p.get("output_format", "wav"),
            export_segments=bool(p.get("export_segments", False)),
            generate_srt=bool(p.get("generate_srt", False)),
            dialogue_turns=p.get("dialogue_turns"),
            progress_cb=progress_cb,
        )

    def _handle_singing_convert_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        p = dict(job.get("payload") or {})
        res = self.songs.convert_singing_pipeline(
            source_audio_path=p["source_audio_path"],
            voice_profile_id=p["voice_profile_id"],
            pitch_shift=int(p.get("pitch_shift", 0)),
            f0_method=p.get("f0_method", "rmvpe"),
            index_rate=float(p.get("index_rate", 0.75)),
            rms_mix_rate=float(p.get("rms_mix_rate", 0.5)),
            protect=float(p.get("protect", 0.33)),
            separate_instrumental=bool(p.get("separate_instrumental", True)),
            vocal_gain_db=float(p.get("vocal_gain_db", 0.0)),
            instrumental_gain_db=float(p.get("instrumental_gain_db", 0.0)),
            output_format=p.get("output_format", "wav"),
            progress_cb=progress_cb,
        )
        if res.get("output_path"):
            an = res.get("analysis") or {}
            self.db.register_audio_asset(
                {
                    "project_id": job.get("project_id") or "default",
                    "kind": "cover",
                    "filename": Path(res["output_path"]).name,
                    "file_path": res["output_path"],
                    "format": p.get("output_format", "wav"),
                    "sample_rate": an.get("sample_rate", 44100),
                    "channels": an.get("channels", 2),
                    "duration_sec": an.get("duration_sec", 0.0),
                    "lufs": an.get("lufs"),
                    "peak_db": an.get("peak_db"),
                }
            )
        return res

    def _handle_separate_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        p = dict(job.get("payload") or {})
        progress_cb(15.0, "demucs_running")
        out_dir = self.studio_root / "outputs" / "stems" / job["id"]
        res = self.demucs.separate(
            audio_path=p["audio_path"],
            output_dir=str(out_dir),
            model=p.get("model", "htdemucs"),
            device=p.get("device"),
            segment=p.get("segment") or self.rm.hardware_profile["demucs"].get("segment_seconds"),
            output_format=p.get("output_format", "wav"),
        )
        progress_cb(100.0, "completed")
        stems = res.get("stems") or {}
        first_stem = next(iter(stems.values()), "")
        return {"output_path": first_stem, "stems": stems, "model": res.get("model")}

    def _handle_dubbing_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        p = dict(job.get("payload") or {})
        return self.dubbing.run_dubbing(
            media_path=p["media_path"],
            target_language=p.get("target_language", "hi"),
            source_language=p.get("source_language"),
            voice_profile_id=p.get("voice_profile_id"),
            preserve_background=bool(p.get("preserve_background", True)),
            export_srt=bool(p.get("export_srt", True)),
            output_format=p.get("output_format", "wav"),
            progress_cb=progress_cb,
        )

    def _handle_lyrics_video_job(self, job: Dict[str, Any], progress_cb) -> Dict[str, Any]:
        p = dict(job.get("payload") or {})
        progress_cb(20.0, "rendering_mp4_video")
        out_path = self.studio_root / "outputs" / "videos" / f"video_{job['id']}.mp4"
        res = generate_lyrics_video(
            audio_path=Path(p["audio_path"]),
            output_path=out_path,
            title=p.get("title", "Magic AI Audio Studio"),
            artist=p.get("artist", "AI Vocal Studio"),
            lyrics=p.get("lyrics", ""),
            srt_path=Path(p["srt_path"]) if p.get("srt_path") else None,
            aspect_ratio=p.get("aspect_ratio", "16:9"),
            resolution=p.get("resolution", "1080p"),
            background_path=Path(p["background_path"]) if p.get("background_path") else None,
            bg_color=p.get("bg_color", "#0b1020"),
            accent_color=p.get("accent_color", "#38bdf8"),
            text_color=p.get("text_color", "#f8fafc"),
            watermark=p.get("watermark", "Magic AI Audio Studio"),
            show_waveform=bool(p.get("show_waveform", True)),
            use_gpu_encoder=bool(p.get("use_gpu_encoder", True)),
        )
        if res.get("output_path"):
            self.db.register_audio_asset(
                {
                    "project_id": job.get("project_id") or "default",
                    "kind": "video",
                    "filename": Path(res["output_path"]).name,
                    "file_path": res["output_path"],
                    "format": "mp4",
                    "duration_sec": res.get("duration_sec", 0.0),
                }
            )
        progress_cb(100.0, "completed")
        return res


_ctx: Optional[StudioContext] = None


def init_context(studio_root: Path) -> StudioContext:
    global _ctx
    _ctx = StudioContext(studio_root)
    return _ctx


def get_context() -> StudioContext:
    assert _ctx is not None, "StudioContext not initialized"
    return _ctx
