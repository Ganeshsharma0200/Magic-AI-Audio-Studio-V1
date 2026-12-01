"""System monitoring, environment verification, settings, logs, and SQLite backup/restore routes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from backend.api.deps import get_context
from environment_check import collect_environment_report
from hardware_check import collect_hardware_report

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> Dict[str, Any]:
    ctx = get_context()
    return {
        "status": "ok",
        "service": "Magic AI Audio Studio",
        "version": "1.0.0",
        "studio_root": str(ctx.studio_root),
    }


@router.get("/system/hardware")
def get_hardware() -> Dict[str, Any]:
    ctx = get_context()
    return {
        "report": collect_hardware_report(ctx.studio_root),
        "live": ctx.rm.get_live_telemetry(),
    }


@router.get("/system/environment")
def get_environment() -> Dict[str, Any]:
    ctx = get_context()
    return collect_environment_report(ctx.studio_root)


@router.get("/system/logs")
def get_logs(lines: int = 150) -> Dict[str, Any]:
    ctx = get_context()
    logs: Dict[str, str] = {}
    for p in sorted(ctx.logs_dir.glob("*.log")):
        content = p.read_text(encoding="utf-8", errors="replace").splitlines()
        logs[p.name] = "\n".join(content[-lines:])
    return {"logs_dir": str(ctx.logs_dir), "files": logs}


@router.get("/settings")
def get_settings() -> Dict[str, Any]:
    ctx = get_context()
    defaults = json.loads((ctx.studio_root / "config" / "studio_defaults.json").read_text(encoding="utf-8"))
    saved = ctx.db.get_all_settings()
    defaults.update(saved)
    return defaults


@router.put("/settings")
def update_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    ctx = get_context()
    for k, v in payload.items():
        if k == "hf_token" and isinstance(v, str):
            import os

            os.environ["HF_TOKEN"] = v
        ctx.db.set_setting(k, v)
    return get_settings()


@router.post("/system/backup")
def create_backup() -> Dict[str, Any]:
    ctx = get_context()
    import time

    backup_dir = ctx.studio_root / "projects" / "backups"
    dest = ctx.db.backup(backup_dir / f"studio_backup_{int(time.time())}.db")
    return {"backup_path": str(dest), "size_bytes": dest.stat().st_size}


@router.post("/system/restore")
def restore_backup(body: Dict[str, str]) -> Dict[str, Any]:
    ctx = get_context()
    p = ctx.ensure_safe_path(body["backup_path"])
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Backup file not found")
    ctx.db.restore(p)
    return {"restored": True, "path": str(p)}
