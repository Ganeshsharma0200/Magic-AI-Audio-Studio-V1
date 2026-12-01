"""Optional YuE 7B music generation adapter (Apache-2.0, requires >=16-24 GB VRAM)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root


class YuEAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()

    def status(self) -> Dict[str, Any]:
        env_py = self.studio_root / "environments" / "yue" / "Scripts" / "python.exe"
        repo = self.studio_root / "repositories" / "YuE"
        return {
            "id": "yue-7b",
            "installed": env_py.is_file() and repo.is_dir(),
            "license": "Apache-2.0",
            "commercial_use": True,
            "min_vram_gb": 16.0,
            "opt_in_only": True,
        }

    def generate(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        raise RuntimeError(
            "Optional YuE 7B is not installed and requires >=16 GB VRAM. Use ACE-Step 1.5 (MIT, 6GB-optimized) as the primary music generator."
        )
