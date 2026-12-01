"""Shared isolated-environment subprocess execution helpers for AI engine workers."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


def get_studio_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_env_python(env_name: str, studio_root: Optional[Path] = None) -> Path:
    root = studio_root or get_studio_root()
    win_py = root / "environments" / env_name / "Scripts" / "python.exe"
    if win_py.is_file():
        return win_py
    nix_py = root / "environments" / env_name / "bin" / "python"
    if nix_py.is_file():
        return nix_py
    raise FileNotFoundError(
        f"Isolated environment '{env_name}' python executable not found under {root / 'environments' / env_name}. "
        f"Run install.bat or repair.bat to set up '{env_name}'."
    )


def build_isolated_env(studio_root: Optional[Path] = None, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    root = studio_root or get_studio_root()
    cache_root = root / "model_cache"
    env = os.environ.copy()
    env["HF_HOME"] = str(cache_root / "huggingface")
    env["HUGGINGFACE_HUB_CACHE"] = str(cache_root / "huggingface" / "hub")
    env["TORCH_HOME"] = str(cache_root / "torch")
    env["ACESTEP_CACHE_DIR"] = str(cache_root / "acestep")
    env["ACESTEP_TMPDIR"] = str(cache_root / "acestep" / "tmp")
    env["TRITON_CACHE_DIR"] = str(cache_root / "triton")
    env["TORCHINDUCTOR_CACHE_DIR"] = str(cache_root / "torchinductor")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update(extra)
    return env


def run_json_worker(
    env_name: str,
    worker_script: Path,
    payload: Dict[str, Any],
    timeout_sec: int = 3600,
    studio_root: Optional[Path] = None,
    extra_env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Run an isolated worker script passing JSON via temporary request/response files."""
    root = studio_root or get_studio_root()
    py_exe = get_env_python(env_name, root)
    logs_tmp = root / "logs" / "worker_ipc"
    logs_tmp.mkdir(parents=True, exist_ok=True)

    import uuid

    ipc_id = uuid.uuid4().hex[:12]
    req_path = logs_tmp / f"{ipc_id}_req.json"
    res_path = logs_tmp / f"{ipc_id}_res.json"
    req_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    try:
        proc = subprocess.run(
            [str(py_exe), str(worker_script), "--request", str(req_path), "--response", str(res_path)],
            cwd=str(root),
            env=build_isolated_env(root, extra_env),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            encoding="utf-8",
            errors="replace",
        )
        if res_path.is_file():
            result = json.loads(res_path.read_text(encoding="utf-8"))
        else:
            result = {"ok": False, "error": proc.stderr or proc.stdout or f"Worker exited with {proc.returncode}"}
        if proc.returncode != 0 or not result.get("ok"):
            err_detail = result.get("error") or proc.stderr or proc.stdout or f"Exit code {proc.returncode}"
            raise RuntimeError(f"[{env_name}] {err_detail}")
        return result
    finally:
        req_path.unlink(missing_ok=True)
        res_path.unlink(missing_ok=True)
