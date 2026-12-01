#!/usr/bin/env python3
"""Environment, tool, isolated venv, and repository inspector for Magic AI Audio Studio."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


STUDIO_ROOT = Path(__file__).resolve().parent


def _cmd_version(cmd: List[str], timeout: int = 8) -> Optional[str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        text = (proc.stdout or proc.stderr or "").strip()
        if not text:
            return None
        return text.splitlines()[0].strip()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def _find_uv() -> Optional[str]:
    found = shutil.which("uv")
    if found:
        return found
    candidates = [
        Path.home() / ".local" / "bin" / "uv.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python310" / "Scripts" / "uv.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python311" / "Scripts" / "uv.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python312" / "Scripts" / "uv.exe",
        Path(os.environ.get("USERPROFILE", "")) / ".cargo" / "bin" / "uv.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def check_system_tools() -> Dict[str, Any]:
    uv_path = _find_uv()
    tools = {
        "python": {
            "path": shutil.which("python"),
            "version": _cmd_version(["python", "--version"]) if shutil.which("python") else None,
        },
        "uv": {
            "path": uv_path,
            "version": _cmd_version([uv_path, "--version"]) if uv_path else None,
        },
        "git": {
            "path": shutil.which("git"),
            "version": _cmd_version(["git", "--version"]) if shutil.which("git") else None,
        },
        "ffmpeg": {
            "path": shutil.which("ffmpeg"),
            "version": _cmd_version(["ffmpeg", "-version"]) if shutil.which("ffmpeg") else None,
        },
        "ffprobe": {
            "path": shutil.which("ffprobe"),
            "version": _cmd_version(["ffprobe", "-version"]) if shutil.which("ffprobe") else None,
        },
        "node": {
            "path": shutil.which("node"),
            "version": _cmd_version(["node", "--version"]) if shutil.which("node") else None,
        },
        "npm": {
            "path": shutil.which("npm"),
            "version": _cmd_version([shutil.which("npm") or "npm", "--version"]) if shutil.which("npm") else None,
        },
        "ollama": {
            "path": shutil.which("ollama")
            or (
                str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")
                if (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe").is_file()
                else None
            ),
            "version": None,
        },
    }
    if tools["ollama"]["path"]:
        raw_ol = _cmd_version([tools["ollama"]["path"], "--version"])
        if raw_ol and "could not connect" in raw_ol.lower():
            try:
                proc = subprocess.run([tools["ollama"]["path"], "--version"], capture_output=True, text=True, timeout=6)
                lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
                ver_line = next((ln for ln in lines if "version" in ln.lower()), lines[-1] if lines else None)
                raw_ol = ver_line
            except Exception:
                pass
        tools["ollama"]["version"] = raw_ol
    return tools


def check_isolated_environments(studio_root: Path = STUDIO_ROOT) -> Dict[str, Any]:
    envs_root = studio_root / "environments"
    expected = ["backend", "ace_step", "chatterbox", "rvc", "demucs", "whisper"]
    optional = ["openvoice", "f5_tts", "audiocraft", "yue", "heartmula"]
    result: Dict[str, Any] = {}

    for env_name in expected + optional:
        env_dir = envs_root / env_name
        py_win = env_dir / "Scripts" / "python.exe"
        py_nix = env_dir / "bin" / "python"
        py_bin = py_win if py_win.is_file() else (py_nix if py_nix.is_file() else None)
        result[env_name] = {
            "required": env_name in expected,
            "exists": py_bin is not None,
            "python_path": str(py_bin) if py_bin else None,
            "python_version": _cmd_version([str(py_bin), "--version"]) if py_bin else None,
        }
    return result


def check_repositories(studio_root: Path = STUDIO_ROOT) -> Dict[str, Any]:
    registry_path = studio_root / "model_registry.json"
    repos: Dict[str, Any] = {}
    if not registry_path.is_file():
        return repos
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    seen = set()
    for entry in registry.get("models", []):
        repo_dir_rel = entry.get("repo_dir")
        if not repo_dir_rel or repo_dir_rel in seen:
            continue
        seen.add(repo_dir_rel)
        repo_path = studio_root / repo_dir_rel
        git_exists = (repo_path / ".git").exists()
        commit = None
        if git_exists:
            commit = _cmd_version(["git", "-C", str(repo_path), "rev-parse", "--short=12", "HEAD"])
        repos[repo_dir_rel] = {
            "url": entry.get("repo_url"),
            "pinned_commit": entry.get("pinned_commit"),
            "cloned": git_exists,
            "current_commit": commit,
        }
    return repos


def collect_environment_report(studio_root: Path = STUDIO_ROOT) -> Dict[str, Any]:
    tools = check_system_tools()
    envs = check_isolated_environments(studio_root)
    repos = check_repositories(studio_root)
    missing_tools = [name for name in ("python", "uv", "git", "ffmpeg", "node", "npm") if not tools[name]["path"]]
    missing_envs = [name for name, info in envs.items() if info["required"] and not info["exists"]]
    return {
        "studio_root": str(studio_root),
        "tools": tools,
        "environments": envs,
        "repositories": repos,
        "missing_required_tools": missing_tools,
        "missing_required_environments": missing_envs,
        "ready_for_build": len(missing_tools) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect environment and isolated virtualenvs.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    report = collect_environment_report()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    print("=== Magic AI Audio Studio Environment Check ===")
    for name, info in report["tools"].items():
        status = "OK" if info["path"] else "MISSING"
        print(f"Tool  [{status:7s}] {name:10s} -> {info['version'] or info['path'] or 'Not installed'}")
    print("--- Isolated Virtual Environments ---")
    for name, info in report["environments"].items():
        if not info["required"] and not info["exists"]:
            continue
        status = "READY" if info["exists"] else "MISSING"
        print(f"Venv  [{status:7s}] {name:12s} -> {info['python_version'] or info['python_path'] or 'Not created'}")
    print("--- Cloned Repositories ---")
    for name, info in report["repositories"].items():
        status = "CLONED" if info["cloned"] else "MISSING"
        print(f"Repo  [{status:7s}] {name} (commit={info['current_commit'] or 'none'}, pinned={info['pinned_commit']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
