#!/usr/bin/env python3
"""Clone official repositories and provision isolated uv virtual environments on D:/studio root."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from environment_check import _find_uv


def _base_env() -> Dict[str, str]:
    env = os.environ.copy()
    cache_root = STUDIO_ROOT / "model_cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    env["UV_CACHE_DIR"] = str(cache_root / "uv_cache")
    env["UV_PYTHON_INSTALL_DIR"] = str(cache_root / "uv_python")
    env["PIP_CACHE_DIR"] = str(cache_root / "pip_cache")
    env["HF_HOME"] = str(cache_root / "huggingface")
    env["TORCH_HOME"] = str(cache_root / "torch")
    env["TMP"] = str(cache_root / "tmp")
    env["TEMP"] = str(cache_root / "tmp")
    Path(env["TMP"]).mkdir(parents=True, exist_ok=True)
    return env


def _run(cmd: List[str], cwd: Optional[Path] = None, env: Optional[Dict[str, str]] = None) -> None:
    print(f">>> {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env or _base_env())
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def clone_or_update_repo(url: str, dest: Path, pinned_commit: Optional[str] = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        _run(["git", "clone", "--depth", "1", url, str(dest)])
    else:
        print(f"[OK] Repo already cloned: {dest}")
    if pinned_commit:
        head_proc = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            text=True,
        )
        if head_proc.returncode == 0 and head_proc.stdout.strip().startswith(pinned_commit[:12]):
            return
        rc = subprocess.run(
            ["git", "-C", str(dest), "cat-file", "-e", f"{pinned_commit}^{{commit}}"],
            capture_output=True,
        ).returncode
        if rc != 0:
            _run(["git", "-C", str(dest), "fetch", "--unshallow"])
        _run(["git", "-C", str(dest), "checkout", "--quiet", pinned_commit])


def _venv_python(env_name: str) -> Path:
    env_dir = STUDIO_ROOT / "environments" / env_name
    win_py = env_dir / "Scripts" / "python.exe"
    return win_py if win_py.is_file() else (env_dir / "bin" / "python")


def ensure_uv_venv(uv_bin: str, env_name: str, python_ver: str) -> Path:
    env_dir = STUDIO_ROOT / "environments" / env_name
    py_path = _venv_python(env_name)
    if not py_path.is_file():
        env_dir.parent.mkdir(parents=True, exist_ok=True)
        _run([uv_bin, "venv", str(env_dir), "--python", python_ver, "--seed"])
    return _venv_python(env_name)


def setup_backend(uv_bin: str, locks: Dict[str, Any]) -> None:
    cfg = locks["environments"]["backend"]
    py_bin = ensure_uv_venv(uv_bin, "backend", cfg["python"])
    req_file = STUDIO_ROOT / "config" / "backend_requirements.lock.txt"
    req_file.write_text("\n".join(cfg["packages"]) + "\n", encoding="utf-8")
    _run([uv_bin, "pip", "install", "--python", str(py_bin), "-r", str(req_file)])


def setup_ace_step(uv_bin: str, locks: Dict[str, Any], has_cuda: bool) -> None:
    cfg = locks["environments"]["ace_step"]
    repo_dir = STUDIO_ROOT / "repositories" / "ACE-Step-1.5"
    clone_or_update_repo(
        "https://github.com/ace-step/ACE-Step-1.5.git",
        repo_dir,
        pinned_commit=cfg.get("repo_commit"),
    )
    env_dir = STUDIO_ROOT / "environments" / "ace_step"
    env = _base_env()
    env["UV_PROJECT_ENVIRONMENT"] = str(env_dir)
    # Create venv explicitly first so uv sync targets our isolated path cleanly
    ensure_uv_venv(uv_bin, "ace_step", cfg["python"])
    _run([uv_bin, "sync", "--project", str(repo_dir), "--no-dev"], cwd=repo_dir, env=env)
    py_bin = _venv_python("ace_step")
    if has_cuda:
        _run(
            [
                str(py_bin),
                "-c",
                "import torch; print('ace_step torch:', torch.__version__, 'cuda:', torch.cuda.is_available())",
            ],
            env=env,
        )


def setup_chatterbox(uv_bin: str, locks: Dict[str, Any], has_cuda: bool) -> None:
    cfg = locks["environments"]["chatterbox"]
    repo_dir = STUDIO_ROOT / "repositories" / "chatterbox"
    clone_or_update_repo(
        "https://github.com/resemble-ai/chatterbox.git",
        repo_dir,
        pinned_commit=cfg.get("repo_commit"),
    )
    py_bin = ensure_uv_venv(uv_bin, "chatterbox", cfg["python"])

    # Install non-torch dependencies cleanly, then editable chatterbox without letting PyPI overwrite CUDA torch
    deps = [
        "numpy>=1.24.0,<2.0.0",
        "librosa==0.11.0",
        "s3tokenizer",
        "transformers==5.2.0",
        "diffusers==0.29.0",
        "conformer==0.3.2",
        "safetensors==0.5.3",
        "spacy-pkuseg",
        "pykakasi==2.3.0",
        "pyloudnorm",
        "omegaconf",
        "soundfile>=0.13.0",
        "resemble-perth @ git+https://github.com/resemble-ai/Perth.git@master",
    ]
    if has_cuda:
        _run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(py_bin),
                "--index-url",
                cfg["pytorch_index"],
                *cfg["torch_packages"],
            ]
        )
    else:
        _run([uv_bin, "pip", "install", "--python", str(py_bin), "torch==2.6.0", "torchaudio==2.6.0"])

    _run([uv_bin, "pip", "install", "--python", str(py_bin), *deps])
    _run([uv_bin, "pip", "install", "--python", str(py_bin), "--no-deps", "-e", str(repo_dir)])


def setup_rvc(uv_bin: str, locks: Dict[str, Any], has_cuda: bool) -> None:
    cfg = locks["environments"]["rvc"]
    repo_dir = STUDIO_ROOT / "repositories" / "Retrieval-based-Voice-Conversion-WebUI"
    clone_or_update_repo(
        "https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI.git",
        repo_dir,
        pinned_commit=cfg.get("repo_commit"),
    )
    py_bin = ensure_uv_venv(uv_bin, "rvc", cfg["python"])

    # Stage 1: torch==2.7.1+cu128 (or CPU)
    if has_cuda:
        _run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(py_bin),
                "--index-url",
                cfg["pytorch_index"],
                *cfg["torch_packages"],
            ]
        )
    else:
        _run([uv_bin, "pip", "install", "--python", str(py_bin), "torch==2.7.1", "torchaudio==2.7.1"])

    # Stage 2: clean upstream requirements file (strip regional index mirrors)
    raw_req = repo_dir / (cfg["requirements_file"] if has_cuda else cfg["cpu_requirements_file"])
    cleaned_lines: List[str] = []
    for line in raw_req.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("--index-url") or stripped.startswith("--extra-index-url"):
            continue
        # FreeSimpleGUI / Gradio GUI extras not required for headless worker, but keep core RVC deps intact
        if stripped.startswith("FreeSimpleGUI") or stripped.startswith("pymss"):
            continue
        cleaned_lines.append(stripped)

    cleaned_req = STUDIO_ROOT / "config" / "rvc_requirements.cleaned.txt"
    cleaned_req.write_text("\n".join(cleaned_lines) + "\n", encoding="utf-8")
    _run([uv_bin, "pip", "install", "--python", str(py_bin), "-r", str(cleaned_req)])


def setup_demucs(uv_bin: str, locks: Dict[str, Any], has_cuda: bool) -> None:
    cfg = locks["environments"]["demucs"]
    repo_dir = STUDIO_ROOT / "repositories" / "demucs"
    clone_or_update_repo(
        "https://github.com/facebookresearch/demucs.git",
        repo_dir,
        pinned_commit=cfg.get("repo_commit"),
    )
    py_bin = ensure_uv_venv(uv_bin, "demucs", cfg["python"])
    if has_cuda:
        _run(
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(py_bin),
                "--index-url",
                cfg["pytorch_index"],
                "torch==2.7.1+cu128",
                "torchaudio==2.7.1+cu128",
            ]
        )
    else:
        _run([uv_bin, "pip", "install", "--python", str(py_bin), "torch==2.7.1", "torchaudio==2.7.1"])

    other_pkgs = [p for p in cfg["packages"] if not p.startswith("torch")]
    _run([uv_bin, "pip", "install", "--python", str(py_bin), *other_pkgs])
    _run([uv_bin, "pip", "install", "--python", str(py_bin), "--no-deps", "-e", str(repo_dir)])


def setup_whisper(uv_bin: str, locks: Dict[str, Any], has_cuda: bool) -> None:
    cfg = locks["environments"]["whisper"]
    repo_dir = STUDIO_ROOT / "repositories" / "faster-whisper"
    clone_or_update_repo(
        "https://github.com/SYSTRAN/faster-whisper.git",
        repo_dir,
        pinned_commit=cfg.get("repo_commit"),
    )
    py_bin = ensure_uv_venv(uv_bin, "whisper", cfg["python"])
    pkgs = list(cfg["packages"])
    if not has_cuda:
        pkgs = [p for p in pkgs if not p.startswith("nvidia-")]
    _run([uv_bin, "pip", "install", "--python", str(py_bin), *pkgs])


def setup_frontend() -> None:
    fe_dir = STUDIO_ROOT / "frontend"
    pkg_json = fe_dir / "package.json"
    if not pkg_json.is_file():
        print("[SKIP] frontend/package.json not created yet.")
        return
    npm_bin = shutil.which("npm")
    if not npm_bin:
        raise RuntimeError("npm not found on PATH.")
    _run([npm_bin, "install"], cwd=fe_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up isolated environments for Magic AI Audio Studio.")
    parser.add_argument(
        "--envs",
        nargs="*",
        default=["backend", "ace_step", "chatterbox", "rvc", "demucs", "whisper"],
        help="Environments to create/update.",
    )
    parser.add_argument("--cpu-only", action="store_true", help="Install CPU PyTorch instead of CUDA.")
    parser.add_argument("--with-frontend", action="store_true", help="Also run npm install in frontend/.")
    args = parser.parse_args()

    uv_bin = _find_uv()
    if not uv_bin:
        raise RuntimeError("uv is required. Run install.ps1 or install uv first.")

    locks = json.loads((STUDIO_ROOT / "config" / "dependency_locks.json").read_text(encoding="utf-8"))
    has_cuda = (not args.cpu_only) and (shutil.which("nvidia-smi") is not None)

    handlers = {
        "backend": lambda: setup_backend(uv_bin, locks),
        "ace_step": lambda: setup_ace_step(uv_bin, locks, has_cuda),
        "chatterbox": lambda: setup_chatterbox(uv_bin, locks, has_cuda),
        "rvc": lambda: setup_rvc(uv_bin, locks, has_cuda),
        "demucs": lambda: setup_demucs(uv_bin, locks, has_cuda),
        "whisper": lambda: setup_whisper(uv_bin, locks, has_cuda),
    }

    for env_name in args.envs:
        if env_name not in handlers:
            raise ValueError(f"Unknown core environment: {env_name}")
        print(f"\n=== Setting up isolated environment: {env_name} (cuda={has_cuda}) ===")
        handlers[env_name]()

    if args.with_frontend:
        setup_frontend()

    print("\n[OK] Environment setup completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
