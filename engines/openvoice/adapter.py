"""Optional OpenVoice V2 adapter (MIT license; opt-in environment)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root


class OpenVoiceAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()

    def status(self) -> Dict[str, Any]:
        env_py = self.studio_root / "environments" / "openvoice" / "Scripts" / "python.exe"
        repo = self.studio_root / "repositories" / "OpenVoice"
        weights = self.studio_root / "models" / "openvoice"
        return {
            "id": "openvoice-v2",
            "installed": env_py.is_file() and repo.is_dir() and weights.is_dir(),
            "license": "MIT",
            "commercial_use": True,
            "opt_in_only": True,
        }

    def synthesize(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        st = self.status()
        if not st["installed"]:
            raise RuntimeError(
                "Optional engine OpenVoice V2 is not installed. Enable and install 'openvoice-v2' in Model Manager."
            )
        raise NotImplementedError("OpenVoice V2 inference requires installing the optional openvoice environment and checkpoints.")
