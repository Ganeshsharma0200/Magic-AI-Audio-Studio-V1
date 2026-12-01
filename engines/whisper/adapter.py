"""Adapter invoking the isolated Faster-Whisper environment."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root, run_json_worker


class WhisperAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()
        self.worker_script = Path(__file__).resolve().parent / "worker.py"

    def transcribe(
        self,
        audio_path: str,
        model_size: str = "small",
        language: Optional[str] = None,
        word_timestamps: bool = True,
        srt_output_path: Optional[str] = None,
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
        beam_size: int = 5,
    ) -> Dict[str, Any]:
        local_model_dir = self.studio_root / "models" / "whisper" / model_size
        model_arg = str(local_model_dir) if (local_model_dir / "model.bin").is_file() else model_size
        payload = {
            "audio_path": str(Path(audio_path).resolve()),
            "model_path": model_arg,
            "model_size": model_size,
            "language": language,
            "word_timestamps": word_timestamps,
            "srt_output_path": srt_output_path,
            "device": device,
            "compute_type": compute_type,
            "beam_size": beam_size,
        }
        return run_json_worker("whisper", self.worker_script, payload, timeout_sec=1800, studio_root=self.studio_root)
