"""Resumable, checksum-verifying download manager for Hugging Face, GitHub, and direct URLs."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


@dataclass
class DownloadTaskState:
    model_id: str
    status: str = "queued"  # queued | downloading | paused | completed | failed | cancelled
    progress_pct: float = 0.0
    downloaded_bytes: int = 0
    total_bytes: int = 0
    speed_mb_s: float = 0.0
    eta_seconds: Optional[float] = None
    current_file: str = ""
    target_dir: str = ""
    error: Optional[str] = None
    attempts: int = 0
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    files_verified: int = 0
    files_total: int = 0
    sha256_manifest: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DownloadCancelled(Exception):
    """Raised when a user cancels or pauses an active download."""


class DownloadManager:
    """Manages local model registry, resumable HTTP/HF downloads, cache routing, and verification."""

    def __init__(self, studio_root: Path, custom_models_dir: Optional[Path] = None) -> None:
        self.studio_root = Path(studio_root).resolve()
        self.registry_path = self.studio_root / "model_registry.json"
        self.custom_models_dir = Path(custom_models_dir).resolve() if custom_models_dir else None
        self.cache_dir = self.studio_root / "model_cache"
        self.hf_home = self.cache_dir / "huggingface"
        self.torch_home = self.cache_dir / "torch"
        self.history_path = self.cache_dir / "download_history.json"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hf_home.mkdir(parents=True, exist_ok=True)
        self.torch_home.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._tasks: Dict[str, DownloadTaskState] = {}
        self._pause_flags: Dict[str, threading.Event] = {}
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._configure_cache_env()

    def _configure_cache_env(self) -> None:
        os.environ["HF_HOME"] = str(self.hf_home)
        os.environ["HUGGINGFACE_HUB_CACHE"] = str(self.hf_home / "hub")
        os.environ["TORCH_HOME"] = str(self.torch_home)
        os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "0"

    def load_registry(self) -> Dict[str, Any]:
        if not self.registry_path.is_file():
            raise FileNotFoundError(f"Missing model registry: {self.registry_path}")
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def list_models(self) -> List[Dict[str, Any]]:
        return self.load_registry().get("models", [])

    def get_model_entry(self, model_id: str) -> Dict[str, Any]:
        for entry in self.list_models():
            if entry["id"] == model_id:
                return entry
        raise KeyError(f"Unknown model ID: {model_id}")

    def resolve_target_dir(self, entry: Dict[str, Any]) -> Path:
        local_subdir = entry.get("local_subdir") or f"models/{entry['id']}"
        if self.custom_models_dir and local_subdir.startswith("models/"):
            rel = local_subdir[len("models/") :]
            return (self.custom_models_dir / rel).resolve()
        return (self.studio_root / local_subdir).resolve()

    def get_storage_stats(self) -> Dict[str, Any]:
        usage = shutil.disk_usage(str(self.studio_root))
        models_bytes = 0
        for folder in (self.studio_root / "models", self.hf_home, self.torch_home):
            if folder.exists():
                for root, _, files in os.walk(folder):
                    for fn in files:
                        try:
                            models_bytes += (Path(root) / fn).stat().st_size
                        except OSError:
                            pass
        return {
            "drive_free_gb": round(usage.free / (1024**3), 2),
            "drive_total_gb": round(usage.total / (1024**3), 2),
            "models_and_cache_gb": round(models_bytes / (1024**3), 2),
        }

    def check_model_status(self, model_id: str) -> Dict[str, Any]:
        entry = self.get_model_entry(model_id)
        source_type = entry.get("source_type")

        if source_type == "system_binary":
            ffmpeg_ok = bool(shutil.which("ffmpeg"))
            return {
                "id": model_id,
                "installed": ffmpeg_ok,
                "verified": ffmpeg_ok,
                "partial": False,
                "target_dir": shutil.which("ffmpeg") or "",
                "missing_files": [] if ffmpeg_ok else ["ffmpeg"],
                "size_mismatches": [],
            }

        if source_type == "ollama":
            ollama_bin = shutil.which("ollama") or str(
                Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
            )
            has_bin = bool(ollama_bin and Path(ollama_bin).is_file())
            manifests_dir = Path.home() / ".ollama" / "models" / "manifests"
            has_models = manifests_dir.exists() and any(manifests_dir.rglob("*"))
            return {
                "id": model_id,
                "installed": has_bin and has_models,
                "verified": has_bin and has_models,
                "partial": has_bin and not has_models,
                "target_dir": str(manifests_dir),
                "missing_files": [] if has_models else ["ollama_model"],
                "size_mismatches": [],
            }

        target_dir = self.resolve_target_dir(entry)
        req_files = entry.get("required_files") or []
        missing: List[str] = []
        mismatches: List[Dict[str, Any]] = []
        partial_found = False

        if not req_files:
            # Snapshot-based optional repo: installed if directory has non-empty model files
            has_files = target_dir.exists() and any(
                p.is_file() and p.stat().st_size > 0 and not p.name.endswith(".part")
                for p in target_dir.rglob("*")
            )
            partial_found = target_dir.exists() and any(target_dir.rglob("*.part"))
            return {
                "id": model_id,
                "installed": has_files and not partial_found,
                "verified": has_files and not partial_found,
                "partial": partial_found,
                "target_dir": str(target_dir),
                "missing_files": [] if has_files else ["model_weights"],
                "size_mismatches": [],
            }

        for item in req_files:
            rel_path = item["path"]
            fpath = target_dir / rel_path
            part_path = target_dir / f"{rel_path}.part"
            if part_path.exists():
                partial_found = True
            if not fpath.is_file():
                missing.append(rel_path)
                continue
            expected_size = item.get("size_bytes")
            actual_size = fpath.stat().st_size
            if actual_size == 0 or (expected_size is not None and actual_size != int(expected_size)):
                mismatches.append(
                    {"file": rel_path, "expected": expected_size, "actual": actual_size}
                )
            expected_sha = item.get("sha256")
            if expected_sha and fpath.is_file():
                actual_sha = self.compute_sha256(fpath)
                if actual_sha.lower() != expected_sha.lower():
                    mismatches.append(
                        {"file": rel_path, "expected_sha256": expected_sha, "actual_sha256": actual_sha}
                    )

        installed = len(missing) == 0 and len(mismatches) == 0
        return {
            "id": model_id,
            "installed": installed,
            "verified": installed,
            "partial": partial_found or (len(missing) > 0 and len(missing) < len(req_files)),
            "target_dir": str(target_dir),
            "missing_files": missing,
            "size_mismatches": mismatches,
        }

    @staticmethod
    def compute_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()

    def get_task_state(self, model_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            state = self._tasks.get(model_id)
            return state.to_dict() if state else None

    def list_task_states(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [s.to_dict() for s in self._tasks.values()]

    def pause_download(self, model_id: str) -> bool:
        flag = self._pause_flags.get(model_id)
        if flag:
            flag.set()
            return True
        return False

    def cancel_download(self, model_id: str) -> bool:
        flag = self._cancel_flags.get(model_id)
        if flag:
            flag.set()
            return True
        return False

    def delete_model(self, model_id: str) -> Dict[str, Any]:
        entry = self.get_model_entry(model_id)
        target_dir = self.resolve_target_dir(entry)
        req_files = entry.get("required_files") or []
        removed: List[str] = []
        if req_files and target_dir.exists():
            for item in req_files:
                for p in (target_dir / item["path"], target_dir / f"{item['path']}.part"):
                    if p.is_file():
                        p.unlink()
                        removed.append(str(p))
        elif target_dir.exists() and str(target_dir) != str(self.studio_root):
            shutil.rmtree(target_dir)
            removed.append(str(target_dir))
        self._append_history({"action": "delete", "model_id": model_id, "removed": removed, "ts": time.time()})
        return {"model_id": model_id, "removed_count": len(removed)}

    def _append_history(self, event: Dict[str, Any]) -> None:
        history: List[Dict[str, Any]] = []
        if self.history_path.is_file():
            try:
                history = json.loads(self.history_path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                history = []
        history.append(event)
        history = history[-200:]
        tmp = self.history_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(history, indent=2), encoding="utf-8")
        tmp.replace(self.history_path)

    def get_history(self) -> List[Dict[str, Any]]:
        if not self.history_path.is_file():
            return []
        try:
            return json.loads(self.history_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return []

    def download_url_resumable(
        self,
        url: str,
        dest_path: Path,
        model_id: str,
        expected_size: Optional[int] = None,
        expected_sha256: Optional[str] = None,
        max_retries: int = 4,
        token: Optional[str] = None,
        progress_cb: Optional[Callable[[DownloadTaskState], None]] = None,
        offset_base_bytes: int = 0,
        grand_total_bytes: int = 0,
    ) -> Path:
        """Download a URL to dest_path using .part temporary files and HTTP Range resume."""
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        part_path = Path(f"{dest_path}.part")

        if dest_path.is_file():
            actual = dest_path.stat().st_size
            if expected_size is None or actual == expected_size:
                if not expected_sha256 or self.compute_sha256(dest_path).lower() == expected_sha256.lower():
                    return dest_path
            dest_path.unlink(missing_ok=True)

        pause_ev = self._pause_flags.setdefault(model_id, threading.Event())
        cancel_ev = self._cancel_flags.setdefault(model_id, threading.Event())
        pause_ev.clear()
        cancel_ev.clear()

        for attempt in range(1, max_retries + 1):
            if cancel_ev.is_set():
                raise DownloadCancelled("cancelled")
            if pause_ev.is_set():
                raise DownloadCancelled("paused")

            existing = part_path.stat().st_size if part_path.is_file() else 0
            headers = {"User-Agent": "MagicAIAudioStudio/1.0"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"

            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    status = getattr(resp, "status", 200)
                    content_length = resp.headers.get("Content-Length")
                    file_total = expected_size or (
                        (existing + int(content_length)) if (content_length and status == 206) else (int(content_length) if content_length else 0)
                    )
                    mode = "ab" if (existing > 0 and status == 206) else "wb"
                    if mode == "wb":
                        existing = 0

                    t0 = time.monotonic()
                    session_bytes = 0
                    with open(part_path, mode) as out_f:
                        while True:
                            if cancel_ev.is_set():
                                raise DownloadCancelled("cancelled")
                            if pause_ev.is_set():
                                raise DownloadCancelled("paused")
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            existing += len(chunk)
                            session_bytes += len(chunk)
                            elapsed = max(time.monotonic() - t0, 1e-3)
                            speed_bps = session_bytes / elapsed
                            self._update_task_progress(
                                model_id=model_id,
                                current_file=dest_path.name,
                                downloaded=offset_base_bytes + existing,
                                total=grand_total_bytes or file_total,
                                speed_mb_s=round(speed_bps / (1024 * 1024), 2),
                                eta_seconds=(
                                    round(((grand_total_bytes or file_total) - (offset_base_bytes + existing)) / speed_bps, 1)
                                    if speed_bps > 0 and (grand_total_bytes or file_total) > 0
                                    else None
                                ),
                                progress_cb=progress_cb,
                            )

                if expected_size is not None and part_path.stat().st_size != expected_size:
                    raise IOError(
                        f"Incomplete download for {dest_path.name}: got {part_path.stat().st_size}, expected {expected_size}"
                    )
                if expected_sha256:
                    actual_sha = self.compute_sha256(part_path)
                    if actual_sha.lower() != expected_sha256.lower():
                        part_path.unlink(missing_ok=True)
                        raise ValueError(f"Checksum mismatch for {dest_path.name}")

                part_path.replace(dest_path)
                return dest_path

            except DownloadCancelled:
                raise
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, IOError, OSError) as exc:
                if attempt >= max_retries:
                    raise RuntimeError(f"Failed downloading {url} after {attempt} attempts: {exc}") from exc
                time.sleep(min(2**attempt, 10))

        raise RuntimeError(f"Failed downloading {url}")

    def _update_task_progress(
        self,
        model_id: str,
        current_file: str,
        downloaded: int,
        total: int,
        speed_mb_s: float,
        eta_seconds: Optional[float],
        progress_cb: Optional[Callable[[DownloadTaskState], None]] = None,
    ) -> None:
        with self._lock:
            state = self._tasks.get(model_id)
            if not state:
                return
            state.current_file = current_file
            state.downloaded_bytes = downloaded
            state.total_bytes = total
            state.speed_mb_s = speed_mb_s
            state.eta_seconds = eta_seconds
            state.progress_pct = round((downloaded / total) * 100.0, 2) if total > 0 else 0.0
            snapshot = DownloadTaskState(**asdict(state))
        if progress_cb:
            progress_cb(snapshot)

    def download_model(
        self,
        model_id: str,
        hf_token: Optional[str] = None,
        force_reinstall: bool = False,
        progress_cb: Optional[Callable[[DownloadTaskState], None]] = None,
    ) -> Dict[str, Any]:
        entry = self.get_model_entry(model_id)
        source_type = entry.get("source_type")
        target_dir = self.resolve_target_dir(entry)

        if force_reinstall and source_type not in ("system_binary", "ollama"):
            self.delete_model(model_id)

        req_files = entry.get("required_files") or []
        grand_total = sum(int(f.get("size_bytes") or 0) for f in req_files)

        state = DownloadTaskState(
            model_id=model_id,
            status="downloading",
            total_bytes=grand_total or int(float(entry.get("expected_size_gb", 0)) * (1024**3)),
            target_dir=str(target_dir),
            started_at=time.time(),
            files_total=len(req_files),
            attempts=1,
        )
        with self._lock:
            self._tasks[model_id] = state
            self._pause_flags.setdefault(model_id, threading.Event()).clear()
            self._cancel_flags.setdefault(model_id, threading.Event()).clear()

        try:
            if source_type == "system_binary":
                ok = bool(shutil.which("ffmpeg"))
                if not ok:
                    raise RuntimeError("FFmpeg not found on PATH. Run install.ps1 to install FFmpeg.")
                state.status = "completed"
                state.progress_pct = 100.0
                state.finished_at = time.time()
                return self.check_model_status(model_id)

            if source_type == "ollama":
                # Check if user already has a supported Ollama model locally; pull default only if none present
                import subprocess

                ollama_bin = shutil.which("ollama") or str(
                    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
                )
                if not Path(ollama_bin).is_file():
                    raise RuntimeError("Ollama binary not found. Install from https://ollama.com.")
                manifests_dir = Path.home() / ".ollama" / "models" / "manifests"
                if manifests_dir.exists() and any(manifests_dir.rglob("*")):
                    state.status = "completed"
                    state.progress_pct = 100.0
                    state.finished_at = time.time()
                    return self.check_model_status(model_id)
                model_tag = entry.get("default_model", "qwen2.5:3b")
                state.current_file = model_tag
                proc = subprocess.run([ollama_bin, "pull", model_tag], check=False)
                if proc.returncode != 0:
                    raise RuntimeError(f"ollama pull {model_tag} failed with code {proc.returncode}")
                state.status = "completed"
                state.progress_pct = 100.0
                state.finished_at = time.time()
                return self.check_model_status(model_id)

            if source_type == "torch_hub_demucs":
                target_dir.mkdir(parents=True, exist_ok=True)
                offset = 0
                for idx, f_item in enumerate(req_files):
                    dest = target_dir / f_item["path"]
                    self.download_url_resumable(
                        url=f_item["url"],
                        dest_path=dest,
                        model_id=model_id,
                        expected_size=f_item.get("size_bytes"),
                        expected_sha256=f_item.get("sha256"),
                        progress_cb=progress_cb,
                        offset_base_bytes=offset,
                        grand_total_bytes=grand_total,
                    )
                    offset += dest.stat().st_size
                    with self._lock:
                        self._tasks[model_id].files_verified = idx + 1

            elif source_type == "huggingface":
                hf_repo = entry["hf_repo_id"]
                target_dir.mkdir(parents=True, exist_ok=True)
                if req_files:
                    offset = 0
                    for idx, f_item in enumerate(req_files):
                        rel = f_item["path"]
                        dest = target_dir / rel
                        url = f"https://huggingface.co/{hf_repo}/resolve/main/{rel}"
                        self.download_url_resumable(
                            url=url,
                            dest_path=dest,
                            model_id=model_id,
                            expected_size=f_item.get("size_bytes"),
                            expected_sha256=f_item.get("sha256"),
                            token=hf_token or os.environ.get("HF_TOKEN"),
                            progress_cb=progress_cb,
                            offset_base_bytes=offset,
                            grand_total_bytes=grand_total,
                        )
                        offset += dest.stat().st_size
                        with self._lock:
                            self._tasks[model_id].files_verified = idx + 1
                else:
                    from huggingface_hub import snapshot_download

                    snapshot_download(
                        repo_id=hf_repo,
                        local_dir=str(target_dir),
                        token=hf_token or os.environ.get("HF_TOKEN"),
                    )
            else:
                raise ValueError(f"Unsupported source_type: {source_type}")

            status = self.check_model_status(model_id)
            if not status["verified"]:
                raise RuntimeError(f"Post-download verification failed: {status}")

            with self._lock:
                s = self._tasks[model_id]
                s.status = "completed"
                s.progress_pct = 100.0
                s.finished_at = time.time()
                s.speed_mb_s = 0.0
                s.eta_seconds = 0.0
            self._append_history(
                {"action": "download", "model_id": model_id, "status": "completed", "target": str(target_dir), "ts": time.time()}
            )
            return status

        except DownloadCancelled as cancel_exc:
            reason = str(cancel_exc)
            with self._lock:
                s = self._tasks[model_id]
                s.status = "paused" if reason == "paused" else "cancelled"
                s.error = f"Download {reason}; partial files preserved for resume."
                s.finished_at = time.time()
            self._append_history({"action": "download", "model_id": model_id, "status": reason, "ts": time.time()})
            raise
        except Exception as exc:
            with self._lock:
                s = self._tasks[model_id]
                s.status = "failed"
                s.error = str(exc)
                s.finished_at = time.time()
            self._append_history({"action": "download", "model_id": model_id, "status": "failed", "error": str(exc), "ts": time.time()})
            raise
