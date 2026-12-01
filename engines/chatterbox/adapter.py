"""Adapter invoking the isolated Chatterbox environment for TTS, voice cloning, and VC."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root, run_json_worker


class ChatterboxAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()
        self.worker_script = Path(__file__).resolve().parent / "worker.py"
        self.ckpt_dir = self.studio_root / "models" / "chatterbox" / "multilingual_v3"

    def extract_embedding(
        self,
        reference_wav: str,
        embedding_out: str,
        exaggeration: float = 0.5,
        device: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "action": "extract_embedding",
            "ckpt_dir": str(self.ckpt_dir),
            "reference_wav": str(Path(reference_wav).resolve()),
            "embedding_out": str(Path(embedding_out).resolve()),
            "exaggeration": exaggeration,
            "device": device,
        }
        return run_json_worker("chatterbox", self.worker_script, payload, timeout_sec=600, studio_root=self.studio_root)

    def synthesize(
        self,
        text: str,
        output_path: str,
        language: str = "hi",
        reference_wav: Optional[str] = None,
        embedding_path: Optional[str] = None,
        engine: str = "chatterbox",
        pause_ms: int = 250,
        exaggeration: float = 0.5,
        cfg_weight: float = 0.5,
        temperature: float = 0.8,
        export_segments: bool = False,
        srt_output_path: Optional[str] = None,
        device: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "action": "tts",
            "engine": engine,
            "ckpt_dir": str(self.ckpt_dir),
            "text": text,
            "language": language,
            "output_path": str(Path(output_path).resolve()),
            "reference_wav": str(Path(reference_wav).resolve()) if reference_wav else None,
            "embedding_path": str(Path(embedding_path).resolve()) if embedding_path else None,
            "pause_ms": pause_ms,
            "exaggeration": exaggeration,
            "cfg_weight": cfg_weight,
            "temperature": temperature,
            "export_segments": export_segments,
            "srt_output_path": str(Path(srt_output_path).resolve()) if srt_output_path else None,
            "device": device,
        }
        return run_json_worker("chatterbox", self.worker_script, payload, timeout_sec=1800, studio_root=self.studio_root)

    def voice_convert(
        self,
        source_audio_path: str,
        target_voice_path: str,
        output_path: str,
        device: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "action": "vc",
            "source_audio_path": str(Path(source_audio_path).resolve()),
            "target_voice_path": str(Path(target_voice_path).resolve()),
            "output_path": str(Path(output_path).resolve()),
            "device": device,
        }
        return run_json_worker("chatterbox", self.worker_script, payload, timeout_sec=1200, studio_root=self.studio_root)
