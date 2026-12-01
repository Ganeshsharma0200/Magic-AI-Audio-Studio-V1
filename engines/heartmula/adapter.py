"""Optional HeartMuLa / heartlib adapter (Apache-2.0, opt-in alternative)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root


class HeartMuLaAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()

    def status(self) -> Dict[str, Any]:
        env_py = self.studio_root / "environments" / "heartmula" / "Scripts" / "python.exe"
        repo = self.studio_root / "repositories" / "heartlib"
        return {
            "id": "heartmula",
            "installed": env_py.is_file() and repo.is_dir(),
            "license": "Apache-2.0",
            "commercial_use": True,
            "min_vram_gb": 12.0,
            "opt_in_only": True,
        }

    def generate(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        raise RuntimeError(
            "Optional HeartMuLa is not installed and requires >=12 GB VRAM. Use ACE-Step 1.5 (MIT, 6GB-optimized) as the primary music generator."
        )
