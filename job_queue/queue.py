"""Persistent, restart-safe job queue supporting sequential GPU and concurrent CPU workers."""

from __future__ import annotations

import json
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from backend.database.db import StudioDatabase
from resource_manager.manager import ResourceManager, is_cuda_oom_error


JobHandler = Callable[[Dict[str, Any], Callable[[float, str], None]], Dict[str, Any]]


class PersistentJobQueue:
    """SQLite-backed batch and background job runner with crash recovery and OOM retry."""

    def __init__(
        self,
        db: StudioDatabase,
        resource_manager: ResourceManager,
        studio_root: Path,
        event_broadcaster: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.db = db
        self.rm = resource_manager
        self.studio_root = Path(studio_root).resolve()
        self.event_broadcaster = event_broadcaster
        self._handlers: Dict[str, JobHandler] = {}
        self._stop_event = threading.Event()
        self._paused_queue = threading.Event()
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._worker_thread: Optional[threading.Thread] = None
        self._cpu_threads: List[threading.Thread] = []
        self._lock = threading.RLock()

    def register_handler(self, job_type: str, handler: JobHandler) -> None:
        self._handlers[job_type] = handler

    def recover_interrupted_jobs(self) -> List[str]:
        """Reset any jobs that were mid-execution when the app crashed or restarted."""
        recovered: List[str] = []
        for job in self.db.list_jobs(status="running", limit=500):
            jid = job["id"]
            self.db.update_job(
                jid,
                status="queued",
                stage="recovered_after_restart",
                error="Recovered automatically after application restart.",
            )
            self.db.add_job_event(
                jid,
                "Job was interrupted during previous session and re-queued for recovery.",
                stage="recovered_after_restart",
                progress_pct=float(job.get("progress_pct") or 0.0),
                level="warning",
            )
            recovered.append(jid)
        return recovered

    def start(self, auto_recover: bool = True) -> None:
        if auto_recover:
            self.recover_interrupted_jobs()
        self._stop_event.clear()
        self._paused_queue.clear()
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._worker_thread = threading.Thread(target=self._loop, name="JobQueueScheduler", daemon=True)
        self._worker_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=5.0)

    def pause_all(self) -> None:
        self._paused_queue.set()

    def resume_all(self) -> None:
        self._paused_queue.clear()

    def is_queue_paused(self) -> bool:
        return self._paused_queue.is_set()

    def enqueue(
        self,
        job_type: str,
        title: str,
        payload: Dict[str, Any],
        project_id: Optional[str] = None,
        mode: str = "standard",
        priority: int = 5,
        resource_class: str = "gpu_heavy",
        max_retries: int = 2,
    ) -> Dict[str, Any]:
        job = self.db.create_job(
            {
                "project_id": project_id or "default",
                "job_type": job_type,
                "mode": mode,
                "title": title,
                "payload": payload,
                "priority": priority,
                "resource_class": resource_class,
                "max_retries": max_retries,
                "status": "queued",
            }
        )
        self.db.add_job_event(job["id"], f"Queued job '{title}' ({job_type})", stage="queued", progress_pct=0.0)
        self._broadcast({"type": "job_update", "job": job})
        return job

    def enqueue_batch(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        created: List[Dict[str, Any]] = []
        for idx, item in enumerate(items):
            created.append(
                self.enqueue(
                    job_type=item["job_type"],
                    title=item.get("title") or f"Batch Job #{idx + 1}",
                    payload=item.get("payload", {}),
                    project_id=item.get("project_id"),
                    mode=item.get("mode", "batch"),
                    priority=int(item.get("priority", 5)),
                    resource_class=item.get("resource_class", "gpu_heavy"),
                    max_retries=int(item.get("max_retries", 2)),
                )
            )
        return created

    def pause_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self.db.get_job(job_id)
        if not job:
            return None
        if job["status"] == "queued":
            updated = self.db.update_job(job_id, status="paused", stage="paused")
            self.db.add_job_event(job_id, "Job paused by user.", stage="paused", progress_pct=job["progress_pct"])
            self._broadcast({"type": "job_update", "job": updated})
            return updated
        return job

    def resume_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self.db.get_job(job_id)
        if not job:
            return None
        if job["status"] in ("paused", "failed", "cancelled", "skipped"):
            updated = self.db.update_job(job_id, status="queued", stage="queued", error=None)
            self.db.add_job_event(job_id, "Job resumed/re-queued.", stage="queued", progress_pct=0.0)
            self._broadcast({"type": "job_update", "job": updated})
            return updated
        return job

    def cancel_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        ev = self._cancel_flags.setdefault(job_id, threading.Event())
        ev.set()
        updated = self.db.update_job(job_id, status="cancelled", stage="cancelled", finished_at=time.time())
        if updated:
            self.db.add_job_event(job_id, "Job cancelled.", stage="cancelled", progress_pct=updated["progress_pct"])
            self._broadcast({"type": "job_update", "job": updated})
        return updated

    def skip_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        updated = self.db.update_job(job_id, status="skipped", stage="skipped", finished_at=time.time())
        if updated:
            self.db.add_job_event(job_id, "Job skipped.", stage="skipped", progress_pct=updated["progress_pct"])
            self._broadcast({"type": "job_update", "job": updated})
        return updated

    def retry_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self.db.get_job(job_id)
        if not job:
            return None
        updated = self.db.update_job(
            job_id,
            status="queued",
            stage="retry_queued",
            progress_pct=0.0,
            error=None,
            retries=int(job.get("retries", 0)) + 1,
        )
        self.db.add_job_event(job_id, "Manual retry triggered.", stage="retry_queued", progress_pct=0.0)
        self._broadcast({"type": "job_update", "job": updated})
        return updated

    def prioritize_job(self, job_id: str, priority: int) -> Optional[Dict[str, Any]]:
        updated = self.db.update_job(job_id, priority=priority)
        if updated:
            self._broadcast({"type": "job_update", "job": updated})
        return updated

    def duplicate_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self.db.get_job(job_id)
        if not job:
            return None
        return self.enqueue(
            job_type=job["job_type"],
            title=f"{job['title']} (Copy)",
            payload=job.get("payload", {}),
            project_id=job.get("project_id"),
            mode=job.get("mode", "standard"),
            priority=int(job.get("priority", 5)),
            resource_class=job.get("resource_class", "gpu_heavy"),
            max_retries=int(job.get("max_retries", 2)),
        )

    def restart_all_interrupted(self) -> List[Dict[str, Any]]:
        restarted: List[Dict[str, Any]] = []
        for job in self.db.list_jobs(limit=500):
            if job["status"] in ("failed", "paused") or (
                job["status"] == "queued" and job.get("stage") == "recovered_after_restart"
            ):
                upd = self.db.update_job(job["id"], status="queued", stage="restarted", error=None)
                if upd:
                    restarted.append(upd)
        return restarted

    def export_results_zip(self, job_ids: Optional[List[str]] = None) -> Path:
        export_dir = self.studio_root / "outputs" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        zip_path = export_dir / f"batch_export_{int(time.time())}.zip"
        jobs = self.db.list_jobs(limit=1000)
        if job_ids:
            wanted = set(job_ids)
            jobs = [j for j in jobs if j["id"] in wanted]

        manifest = []
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for job in jobs:
                manifest.append(
                    {
                        "id": job["id"],
                        "title": job["title"],
                        "job_type": job["job_type"],
                        "status": job["status"],
                        "output_path": job.get("output_path"),
                        "payload": job.get("payload"),
                        "result": job.get("result"),
                    }
                )
                out_p = job.get("output_path")
                if out_p:
                    p = Path(out_p)
                    if p.is_file():
                        zf.write(p, arcname=f"files/{job['id']}_{p.name}")
            zf.writestr("batch_manifest.json", json.dumps(manifest, indent=2))
        return zip_path

    def _next_queued_job(self, resource_class: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.db.session() as conn:
            if resource_class:
                row = conn.execute(
                    "SELECT * FROM jobs WHERE status = 'queued' AND resource_class = ? ORDER BY priority DESC, created_at ASC LIMIT 1",
                    (resource_class,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM jobs WHERE status = 'queued' ORDER BY priority DESC, created_at ASC LIMIT 1"
                ).fetchone()
            if not row:
                return None
            # Reuse db decode via get_job
            jid = row["id"]
        return self.db.get_job(jid)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            if self._paused_queue.is_set():
                time.sleep(0.5)
                continue

            # Dispatch lightweight CPU jobs in background if slots available
            cpu_job = self._next_queued_job(resource_class="cpu_light")
            if cpu_job:
                # Claim atomically before spawning thread
                self.db.update_job(cpu_job["id"], status="running", stage="starting", started_at=time.time())
                t = threading.Thread(target=self._execute_job, args=(cpu_job,), daemon=True)
                t.start()
                self._cpu_threads = [th for th in self._cpu_threads if th.is_alive()] + [t]

            gpu_job = self._next_queued_job(resource_class="gpu_heavy")
            if gpu_job:
                self.db.update_job(gpu_job["id"], status="running", stage="starting", started_at=time.time())
                self._execute_job(gpu_job)
                continue

            time.sleep(0.4)

    def _execute_job(self, job: Dict[str, Any]) -> None:
        jid = job["id"]
        jtype = job["job_type"]
        cancel_ev = self._cancel_flags.setdefault(jid, threading.Event())
        cancel_ev.clear()

        handler = self._handlers.get(jtype)
        if not handler:
            err = f"No registered handler for job_type '{jtype}'"
            upd = self.db.update_job(jid, status="failed", stage="error", error=err, finished_at=time.time())
            self.db.add_job_event(jid, err, stage="error", progress_pct=0.0, level="error")
            self._broadcast({"type": "job_update", "job": upd})
            return

        def progress_cb(pct: float, stage: str) -> None:
            if cancel_ev.is_set():
                raise RuntimeError("Job cancelled by user")
            upd = self.db.update_job(jid, progress_pct=round(float(pct), 2), stage=stage)
            self.db.add_job_event(jid, f"{stage} ({pct:.1f}%)", stage=stage, progress_pct=float(pct))
            if upd:
                self._broadcast({"type": "job_update", "job": upd})

        res_cls = job.get("resource_class", "gpu_heavy")
        ctx = self.rm.acquire_gpu(jtype, job_id=jid) if res_cls == "gpu_heavy" else self.rm.acquire_cpu_slot()

        try:
            with ctx:
                payload = dict(job.get("payload") or {})
                max_attempts = int(job.get("max_retries", 2)) + 1
                last_exc: Optional[Exception] = None
                notices: List[str] = []

                for attempt in range(1, max_attempts + 1):
                    try:
                        job_runtime = dict(job)
                        job_runtime["payload"] = payload
                        result = handler(job_runtime, progress_cb)
                        if notices:
                            result = dict(result or {})
                            result["resource_notices"] = notices
                        out_path = str((result or {}).get("output_path") or "")
                        upd = self.db.update_job(
                            jid,
                            status="completed",
                            progress_pct=100.0,
                            stage="completed",
                            output_path=out_path,
                            result=result or {},
                            finished_at=time.time(),
                        )
                        self.db.add_job_event(jid, "Completed successfully.", stage="completed", progress_pct=100.0)
                        self._broadcast({"type": "job_update", "job": upd})
                        return
                    except Exception as exc:
                        last_exc = exc
                        if cancel_ev.is_set():
                            break
                        if is_cuda_oom_error(str(exc)) and attempt < max_attempts:
                            payload, notice = self.rm.build_oom_fallback_params(
                                payload.get("engine", jtype), payload, attempt
                            )
                            notices.append(notice)
                            self.db.add_job_event(jid, notice, stage="oom_recovery", progress_pct=0.0, level="warning")
                            continue
                        break

                if cancel_ev.is_set():
                    upd = self.db.update_job(jid, status="cancelled", stage="cancelled", finished_at=time.time())
                    self._broadcast({"type": "job_update", "job": upd})
                    return

                err_msg = str(last_exc) if last_exc else "Unknown failure"
                upd = self.db.update_job(jid, status="failed", stage="failed", error=err_msg, finished_at=time.time())
                self.db.add_job_event(jid, err_msg, stage="failed", progress_pct=0.0, level="error")
                self._broadcast({"type": "job_update", "job": upd})

        except Exception as outer_exc:
            upd = self.db.update_job(jid, status="failed", stage="failed", error=str(outer_exc), finished_at=time.time())
            self.db.add_job_event(jid, str(outer_exc), stage="failed", progress_pct=0.0, level="error")
            self._broadcast({"type": "job_update", "job": upd})

    def _broadcast(self, message: Dict[str, Any]) -> None:
        if self.event_broadcaster:
            try:
                self.event_broadcaster(message)
            except Exception:
                pass
