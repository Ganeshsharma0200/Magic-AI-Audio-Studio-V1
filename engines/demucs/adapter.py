"""Adapter invoking the isolated Demucs stem separation environment."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root, run_json_worker


class DemucsAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()
        self.worker_script = Path(__file__).resolve().parent / "worker.py"

    def separate(
        self,
        audio_path: str,
        output_dir: str,
        model: str = "htdemucs",
        device: Optional[str] = None,
        segment: Optional[int] = None,
        shifts: int = 1,
        two_stems: Optional[str] = None,
        output_format: str = "wav",
    ) -> Dict[str, Any]:
        payload = {
            "audio_path": str(Path(audio_path).resolve()),
            "output_dir": str(Path(output_dir).resolve()),
            "model": model,
            "device": device,
            "segment": segment,
            "shifts": shifts,
            "two_stems": two_stems,
            "output_format": output_format,
        }
        return run_json_worker("demucs", self.worker_script, payload, timeout_sec=1800, studio_root=self.studio_root)
