"""Optional F5-TTS adapter (Code MIT, Weights CC-BY-NC-4.0 non-commercial)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root


class F5TTSAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()

    def status(self) -> Dict[str, Any]:
        env_py = self.studio_root / "environments" / "f5_tts" / "Scripts" / "python.exe"
        repo = self.studio_root / "repositories" / "F5-TTS"
        weights = self.studio_root / "models" / "f5_tts"
        return {
            "id": "f5-tts",
            "installed": env_py.is_file() and repo.is_dir() and weights.is_dir(),
            "license": "Code: MIT | Weights: CC-BY-NC-4.0",
            "commercial_use": False,
            "noncommercial_warning": "Official pretrained F5-TTS weights are licensed CC-BY-NC-4.0 (non-commercial only).",
            "opt_in_only": True,
        }

    def synthesize(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        st = self.status()
        if not st["installed"]:
            raise RuntimeError(
                "Optional engine F5-TTS is not installed (note: weights are CC-BY-NC-4.0). Install 'f5-tts' in Model Manager to use."
            )
        raise NotImplementedError("F5-TTS inference requires installing the optional f5_tts environment and checkpoints.")
