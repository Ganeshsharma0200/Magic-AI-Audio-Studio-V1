"""Adapter invoking the isolated ACE-Step 1.5 environment."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from engines.common import get_studio_root, run_json_worker


class AceStepAdapter:
    def __init__(self, studio_root: Optional[Path] = None) -> None:
        self.studio_root = studio_root or get_studio_root()
        self.worker_script = Path(__file__).resolve().parent / "worker.py"
        self.repo_dir = self.studio_root / "repositories" / "ACE-Step-1.5"
        self.checkpoints_dir = self.studio_root / "models" / "ace_step" / "checkpoints"

    def generate(
        self,
        caption: str,
        lyrics: str,
        output_dir: str,
        duration_sec: float = 60.0,
        bpm: Optional[int] = None,
        key_scale: str = "",
        time_signature: str = "",
        vocal_language: str = "hi",
        instrumental: bool = False,
        seed: int = -1,
        inference_steps: int = 8,
        guidance_scale: float = 7.0,
        task_type: str = "text2music",
        src_audio_path: Optional[str] = None,
        reference_audio_path: Optional[str] = None,
        lora_path: Optional[str] = None,
        lora_scale: float = 1.0,
        batch_size: int = 1,
        model_variant: str = "acestep-v15-turbo",
        offload_to_cpu: bool = True,
        offload_dit_to_cpu: bool = True,
        quantization: Optional[str] = "int8_weight_only",
        thinking: bool = False,
        lm_model_path: Optional[str] = None,
        device: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "repo_dir": str(self.repo_dir),
            "checkpoints_dir": str(self.checkpoints_dir),
            "caption": caption,
            "lyrics": lyrics,
            "output_dir": str(Path(output_dir).resolve()),
            "duration_sec": duration_sec,
            "bpm": bpm,
            "key_scale": key_scale,
            "time_signature": time_signature,
            "vocal_language": vocal_language,
            "instrumental": instrumental,
            "seed": seed,
            "inference_steps": inference_steps,
            "guidance_scale": guidance_scale,
            "task_type": task_type,
            "src_audio_path": src_audio_path,
            "reference_audio_path": reference_audio_path,
            "lora_path": lora_path,
            "lora_scale": lora_scale,
            "batch_size": batch_size,
            "model_variant": model_variant,
            "offload_to_cpu": offload_to_cpu,
            "offload_dit_to_cpu": offload_dit_to_cpu,
            "quantization": quantization,
            "thinking": thinking,
            "lm_model_path": lm_model_path,
            "device": device,
        }
        return run_json_worker("ace_step", self.worker_script, payload, timeout_sec=2400, studio_root=self.studio_root)
