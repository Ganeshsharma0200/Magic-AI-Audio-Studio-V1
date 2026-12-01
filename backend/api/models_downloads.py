"""Model Registry, Resumable Download Manager, and Hugging Face Hub discovery routes."""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException

from backend.api.deps import get_context
from engines.audiocraft.adapter import AudioCraftAdapter
from engines.f5_tts.adapter import F5TTSAdapter
from engines.heartmula.adapter import HeartMuLaAdapter
from engines.openvoice.adapter import OpenVoiceAdapter
from engines.yue.adapter import YuEAdapter

router = APIRouter(prefix="/api", tags=["models_downloads"])


@router.get("/models")
def list_models() -> Dict[str, Any]:
    ctx = get_context()
    reg = ctx.dm.load_registry()
    items = []
    for entry in reg.get("models", []):
        st = ctx.dm.check_model_status(entry["id"])
        dl = ctx.dm.get_task_state(entry["id"])
        items.append({**entry, "status": st, "download": dl})

    optional_adapters = [
        OpenVoiceAdapter(ctx.studio_root).status(),
        F5TTSAdapter(ctx.studio_root).status(),
        AudioCraftAdapter(ctx.studio_root).status(),
        YuEAdapter(ctx.studio_root).status(),
        HeartMuLaAdapter(ctx.studio_root).status(),
    ]
    return {
        "install_modes": reg.get("install_modes", {}),
        "models": items,
        "optional_adapters": optional_adapters,
        "storage": ctx.dm.get_storage_stats(),
    }


@router.post("/models/{model_id}/download")
def start_model_download(model_id: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ctx = get_context()
    try:
        ctx.dm.get_model_entry(model_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown model_id: {model_id}")

    force = bool((body or {}).get("force", False))
    hf_token = (body or {}).get("hf_token") or ctx.db.get_setting("hf_token")

    def _run() -> None:
        try:
            ctx.dm.download_model(
                model_id,
                hf_token=hf_token,
                force_reinstall=force,
                progress_cb=lambda st: ctx.hub.broadcast_sync({"type": "download_update", "download": st.to_dict()}),
            )
            ctx.hub.broadcast_sync({"type": "download_update", "download": ctx.dm.get_task_state(model_id)})
        except Exception:
            ctx.hub.broadcast_sync({"type": "download_update", "download": ctx.dm.get_task_state(model_id)})

    threading.Thread(target=_run, daemon=True).start()
    return {"started": True, "model_id": model_id}


@router.post("/models/{model_id}/pause")
def pause_download(model_id: str) -> Dict[str, Any]:
    ctx = get_context()
    return {"paused": ctx.dm.pause_download(model_id), "model_id": model_id}


@router.post("/models/{model_id}/cancel")
def cancel_download(model_id: str) -> Dict[str, Any]:
    ctx = get_context()
    return {"cancelled": ctx.dm.cancel_download(model_id), "model_id": model_id}


@router.post("/models/{model_id}/verify")
def verify_model(model_id: str) -> Dict[str, Any]:
    ctx = get_context()
    try:
        return ctx.dm.check_model_status(model_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown model_id: {model_id}")


@router.delete("/models/{model_id}")
def delete_model(model_id: str) -> Dict[str, Any]:
    ctx = get_context()
    try:
        return ctx.dm.delete_model(model_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown model_id: {model_id}")


@router.get("/downloads")
def get_downloads() -> Dict[str, Any]:
    ctx = get_context()
    return {
        "tasks": ctx.dm.list_task_states(),
        "history": ctx.dm.get_history(),
        "storage": ctx.dm.get_storage_stats(),
    }


@router.get("/huggingface/search")
def search_huggingface(query: str, kind: str = "model", limit: int = 10) -> Dict[str, Any]:
    try:
        from huggingface_hub import HfApi

        api = HfApi()
        if kind == "dataset":
            items = [
                {"id": d.id, "downloads": getattr(d, "downloads", 0), "likes": getattr(d, "likes", 0), "tags": list(getattr(d, "tags", []) or [])[:8]}
                for d in api.list_datasets(search=query, limit=min(limit, 25))
            ]
        else:
            items = [
                {"id": m.id, "downloads": getattr(m, "downloads", 0), "likes": getattr(m, "likes", 0), "tags": list(getattr(m, "tags", []) or [])[:8]}
                for m in api.list_models(search=query, limit=min(limit, 25))
            ]
        return {"query": query, "kind": kind, "results": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"HuggingFace Hub query failed: {exc}")
