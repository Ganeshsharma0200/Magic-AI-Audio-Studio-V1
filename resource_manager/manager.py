"""Central resource manager: sequential GPU locking, VRAM/CPU telemetry, Ollama unload, and OOM recovery."""

from __future__ import annotations

import gc
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

from hardware_check import collect_hardware_report, detect_nvidia_gpus


OOM_PATTERNS = (
    "cuda out of memory",
    "outofmemoryerror",
    "cublas_status_alloc_failed",
    "cudnn_status_alloc_failed",
    "hip out of memory",
    "not enough memory",
)


def is_cuda_oom_error(message: str) -> bool:
    low = (message or "").lower()
    return any(p in low for p in OOM_PATTERNS)


class ResourceManager:
    """Enforces sequential heavy GPU execution, monitors hardware, and coordinates OOM recovery."""

    def __init__(self, studio_root: Path, ollama_url: str = "http://127.0.0.1:11434") -> None:
        self.studio_root = Path(studio_root).resolve()
        self.ollama_url = ollama_url.rstrip("/")
        self._gpu_lock = threading.RLock()
        self._cpu_semaphore = threading.Semaphore(2)
        self._active_gpu_engine: Optional[str] = None
        self._active_gpu_job_id: Optional[str] = None
        self._engine_shutdown_hooks: Dict[str, Callable[[], None]] = {}
        self._hw_snapshot = collect_hardware_report(self.studio_root)

    @property
    def hardware_profile(self) -> Dict[str, Any]:
        return self._hw_snapshot["recommended_profile"]

    def register_shutdown_hook(self, engine_name: str, hook: Callable[[], None]) -> None:
        self._engine_shutdown_hooks[engine_name] = hook

    def get_live_telemetry(self) -> Dict[str, Any]:
        gpu_info = detect_nvidia_gpus()
        ram_total = 0.0
        ram_free = 0.0
        ram_pct = 0.0
        cpu_pct = 0.0
        try:
            import psutil

            vm = psutil.virtual_memory()
            ram_total = round(vm.total / (1024**3), 2)
            ram_free = round(vm.available / (1024**3), 2)
            ram_pct = round(vm.percent, 1)
            cpu_pct = round(psutil.cpu_percent(interval=0.1), 1)
        except ImportError:
            ram_total = self._hw_snapshot["system"].get("ram_total_gb", 0.0)
            ram_free = self._hw_snapshot["system"].get("ram_free_gb", 0.0)

        disk = shutil.disk_usage(str(self.studio_root))
        return {
            "timestamp": time.time(),
            "cpu_percent": cpu_pct,
            "ram_total_gb": ram_total,
            "ram_free_gb": ram_free,
            "ram_percent": ram_pct,
            "disk_free_gb": round(disk.free / (1024**3), 2),
            "disk_total_gb": round(disk.total / (1024**3), 2),
            "gpu": gpu_info.get("primary_gpu"),
            "has_nvidia_gpu": gpu_info.get("has_nvidia_gpu", False),
            "active_gpu_engine": self._active_gpu_engine,
            "active_gpu_job_id": self._active_gpu_job_id,
            "hardware_tier": self.hardware_profile["tier"],
        }

    def unload_ollama_models(self) -> List[str]:
        """Request Ollama to unload any VRAM-resident LLMs before heavy audio GPU inference."""
        unloaded: List[str] = []
        try:
            req = urllib.request.Request(f"{self.ollama_url}/api/ps", method="GET")
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = data.get("models") or []
            for m in models:
                name = m.get("name") or m.get("model")
                if not name:
                    continue
                payload = json.dumps({"model": name, "keep_alive": 0}).encode("utf-8")
                unload_req = urllib.request.Request(
                    f"{self.ollama_url}/api/generate",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(unload_req, timeout=5.0):
                        unloaded.append(name)
                except Exception:
                    pass
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            pass
        return unloaded

    def prepare_for_gpu_engine(self, engine_name: str) -> None:
        """Stop competing persistent engine services (e.g. ACE-Step daemon / Ollama) before loading another."""
        self.unload_ollama_models()
        for other_name, hook in list(self._engine_shutdown_hooks.items()):
            if other_name != engine_name:
                try:
                    hook()
                except Exception:
                    pass
        gc.collect()

    @contextmanager
    def acquire_gpu(self, engine_name: str, job_id: Optional[str] = None) -> Iterator[Dict[str, Any]]:
        """Serialize heavy GPU jobs so only one heavy model uses the GPU at a time."""
        with self._gpu_lock:
            self.prepare_for_gpu_engine(engine_name)
            self._active_gpu_engine = engine_name
            self._active_gpu_job_id = job_id
            try:
                yield self.hardware_profile
            finally:
                self._active_gpu_engine = None
                self._active_gpu_job_id = None
                gc.collect()

    @contextmanager
    def acquire_cpu_slot(self) -> Iterator[None]:
        self._cpu_semaphore.acquire()
        try:
            yield
        finally:
            self._cpu_semaphore.release()

    def build_oom_fallback_params(self, engine_name: str, params: Dict[str, Any], attempt: int) -> tuple[Dict[str, Any], str]:
        """Return memory-reduced parameters and a user-facing quality/speed notice on CUDA OOM."""
        updated = dict(params)
        if engine_name == "ace_step":
            if attempt == 1:
                updated["offload_to_cpu"] = True
                updated["offload_dit_to_cpu"] = True
                updated["thinking"] = False
                updated["batch_size"] = 1
                updated["quantization"] = "int8_weight_only"
                return updated, "CUDA OOM detected: enabled INT8 quantization, CPU+DiT offload, batch=1, and disabled LM."
            updated["device"] = "cpu"
            updated["offload_to_cpu"] = False
            updated["quantization"] = None
            return updated, "CUDA OOM persisted: falling back to CPU execution for ACE-Step."

        if engine_name == "demucs":
            if attempt == 1:
                updated["segment"] = 5
                updated["shifts"] = 1
                return updated, "CUDA OOM detected in Demucs: reduced chunk segment length to 5s."
            updated["device"] = "cpu"
            return updated, "CUDA OOM persisted in Demucs: switched separation to CPU fallback."

        if engine_name == "whisper":
            if attempt == 1:
                updated["compute_type"] = "int8"
                updated["beam_size"] = 1
                return updated, "CUDA OOM detected in Whisper: switched compute_type to int8 and beam_size=1."
            updated["device"] = "cpu"
            updated["compute_type"] = "int8"
            return updated, "CUDA OOM persisted in Whisper: switched transcription to CPU int8."

        if engine_name in ("chatterbox", "rvc"):
            updated["device"] = "cpu"
            updated["is_half"] = False
            return updated, f"CUDA OOM detected in {engine_name}: switched inference to CPU fallback."

        updated["device"] = "cpu"
        return updated, f"CUDA OOM detected in {engine_name}: switched to CPU fallback."
