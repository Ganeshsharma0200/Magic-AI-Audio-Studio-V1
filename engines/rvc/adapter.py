"""Adapter invoking the isolated RVC v2 Python 3.12 environment."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from engines.common import get_studio_root, run_json_worker


class RvcAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()
        self.worker_script = Path(__file__).resolve().parent / "worker.py"
        self.repo_dir = self.studio_root / "repositories" / "Retrieval-based-Voice-Conversion-WebUI"
        self.models_assets_dir = self.studio_root / "models" / "rvc" / "assets"

    def convert(
        self,
        model_path: str,
        input_path: str,
        output_path: str,
        index_path: Optional[str] = None,
        pitch: int = 0,
        f0_method: str = "rmvpe",
        index_rate: float = 0.75,
        rms_mix_rate: float = 0.5,
        protect: float = 0.33,
        output_format: str = "wav",
    ) -> Dict[str, Any]:
        payload = {
            "action": "convert",
            "repo_dir": str(self.repo_dir),
            "models_assets_dir": str(self.models_assets_dir),
            "model_path": str(Path(model_path).resolve()),
            "input_path": str(Path(input_path).resolve()),
            "output_path": str(Path(output_path).resolve()),
            "index_path": str(Path(index_path).resolve()) if index_path else None,
            "pitch": pitch,
            "f0_method": f0_method,
            "index_rate": index_rate,
            "rms_mix_rate": rms_mix_rate,
            "protect": protect,
            "output_format": output_format,
        }
        return run_json_worker("rvc", self.worker_script, payload, timeout_sec=1800, studio_root=self.studio_root)

    def train_voice_model(
        self,
        exp_name: str,
        audio_files: List[str],
        output_dir: Path,
        epochs: int = 20,
        batch_size: int = 4,
        sample_rate: int = 40000,
        f0_method: str = "rmvpe",
        save_every_epoch: int = 5,
        log_cb: Optional[Callable[[str], None]] = None,
        progress_cb: Optional[Callable[[int, int, int, Optional[float]], None]] = None,
    ) -> Dict[str, Any]:
        if log_cb:
            log_cb(f"Starting RVC v2 isolated training worker for {exp_name} ({epochs} epochs)...")
        payload = {
            "action": "train",
            "repo_dir": str(self.repo_dir),
            "models_assets_dir": str(self.models_assets_dir),
            "exp_name": exp_name,
            "audio_files": [str(Path(f).resolve()) for f in audio_files],
            "output_dir": str(Path(output_dir).resolve()),
            "epochs": epochs,
            "batch_size": batch_size,
            "sample_rate": sample_rate,
            "f0_method": f0_method,
            "save_every_epoch": save_every_epoch,
        }
        res = run_json_worker("rvc", self.worker_script, payload, timeout_sec=14400, studio_root=self.studio_root)
        if progress_cb:
            progress_cb(epochs, epochs, epochs, None)
        return res
