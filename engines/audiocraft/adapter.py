"""Optional AudioCraft / MusicGen adapter (Code MIT, Weights CC-BY-NC-4.0 non-commercial)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root


class AudioCraftAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()

    def status(self) -> Dict[str, Any]:
        env_py = self.studio_root / "environments" / "audiocraft" / "Scripts" / "python.exe"
        repo = self.studio_root / "repositories" / "audiocraft"
        weights = self.studio_root / "models" / "audiocraft" / "musicgen-small"
        return {
            "id": "audiocraft-musicgen-small",
            "installed": env_py.is_file() and repo.is_dir() and weights.is_dir(),
            "license": "Code: MIT | Weights: CC-BY-NC-4.0",
            "commercial_use": False,
            "noncommercial_warning": "Pretrained MusicGen weights carry CC-BY-NC-4.0 (non-commercial only). Use ACE-Step 1.5 (MIT) for commercial instrumentals.",
            "opt_in_only": True,
        }

    def generate(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        st = self.status()
        if not st["installed"]:
            raise RuntimeError(
                "Optional AudioCraft/MusicGen is not installed (note: CC-BY-NC-4.0 weights). Use ACE-Step 1.5 instrumental mode or install 'audiocraft-musicgen-small' in Model Manager."
            )
        raise NotImplementedError("MusicGen inference requires installing the optional audiocraft environment.")
