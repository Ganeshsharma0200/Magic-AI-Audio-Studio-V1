"""Dataset Manager, Model Fine-Tuning Studio, Portable Notebooks, and Persistent Bulk Job Queue routes."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from backend.api.deps import get_context, sanitize_filename
from backend.schemas.models import BulkBatchRequest, DatasetCreateRequest, TrainingStartRequest

router = APIRouter(prefix="/api", tags=["training_datasets_jobs"])


# ---------------- Datasets ----------------
@router.get("/datasets")
def list_datasets() -> Dict[str, Any]:
    ctx = get_context()
    return {"datasets": ctx.db.list_datasets()}


@router.post("/datasets")
def create_dataset(req: DatasetCreateRequest) -> Dict[str, Any]:
    ctx = get_context()
    return ctx.datasets.create_dataset(
        name=req.name,
        kind=req.kind,
        language=req.language,
        license_text=req.license,
        provenance=req.provenance,
        folder_path=req.folder_path,
    )


@router.get("/datasets/{dataset_id}")
def get_dataset_detail(dataset_id: str) -> Dict[str, Any]:
    ctx = get_context()
    ds = ctx.db.get_dataset(dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"dataset": ds, "items": ctx.db.list_dataset_items(dataset_id)}


@router.post("/datasets/{dataset_id}/import-files")
async def import_dataset_files(dataset_id: str, files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    ctx = get_context()
    ds = ctx.db.get_dataset(dataset_id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    staging = Path(ds["folder_path"]) / "incoming" / uuid.uuid4().hex[:8]
    staging.mkdir(parents=True, exist_ok=True)
    for uf in files:
        safe = sanitize_filename(uf.filename or "clip.wav")
        (staging / safe).write_bytes(await uf.read())
    return ctx.datasets.import_folder(dataset_id, staging, copy_files=True)


@router.post("/datasets/{dataset_id}/import-folder")
def import_dataset_folder(dataset_id: str, body: Dict[str, str]) -> Dict[str, Any]:
    ctx = get_context()
    folder = ctx.ensure_safe_path(body["folder_path"])
    try:
        return ctx.datasets.import_folder(dataset_id, folder, copy_files=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/datasets/{dataset_id}/segment")
def segment_dataset(dataset_id: str, body: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    ctx = get_context()
    max_s = float((body or {}).get("max_chunk_sec", 12.0))
    return ctx.datasets.segment_dataset_audio(dataset_id, max_chunk_sec=max_s)


@router.post("/datasets/{dataset_id}/transcribe")
def transcribe_dataset(dataset_id: str, body: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    ctx = get_context()
    model_size = (body or {}).get("model_size", "small")
    return ctx.datasets.auto_transcribe_dataset(dataset_id, model_size=model_size)


@router.patch("/datasets/items/{item_id}")
def update_dataset_item(item_id: str, body: Dict[str, Any]) -> Dict[str, Any]:
    ctx = get_context()
    upd = ctx.db.update_dataset_item(item_id, **body)
    if not upd:
        raise HTTPException(status_code=404, detail="Dataset item not found")
    ctx.datasets.recompute_stats(upd["dataset_id"])
    return upd


@router.post("/datasets/{dataset_id}/split")
def split_dataset(dataset_id: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ctx = get_context()
    b = body or {}
    return ctx.datasets.apply_splits(
        dataset_id,
        train_ratio=float(b.get("train_ratio", 0.85)),
        val_ratio=float(b.get("val_ratio", 0.10)),
        seed=int(b.get("seed", 42)),
    )


@router.get("/datasets/{dataset_id}/export")
def export_dataset(dataset_id: str, fmt: str = "huggingface") -> FileResponse:
    ctx = get_context()
    p = ctx.datasets.export_dataset(dataset_id, fmt=fmt)
    return FileResponse(str(p), filename=p.name)


# ---------------- Training Studio ----------------
@router.get("/training/sessions")
def list_training_sessions() -> Dict[str, Any]:
    ctx = get_context()
    notebooks = [p.name for p in sorted((ctx.studio_root / "training" / "notebooks").glob("*.ipynb"))]
    return {"sessions": ctx.db.list_training_sessions(), "notebooks": notebooks}


@router.post("/training/start")
def start_training(req: TrainingStartRequest) -> Dict[str, Any]:
    ctx = get_context()
    try:
        return ctx.training.start_training(req.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/training/{session_id}/stop")
def stop_training(session_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.training.stop_training(session_id)
    if not res:
        raise HTTPException(status_code=404, detail="Training session not found")
    return res


@router.get("/training/{session_id}/logs")
def get_training_logs(session_id: str, lines: int = 120) -> Dict[str, Any]:
    ctx = get_context()
    return {"session_id": session_id, "logs": ctx.training.get_logs(session_id, tail_lines=lines)}


@router.get("/training/{session_id}/checkpoints")
def list_training_checkpoints(session_id: str) -> Dict[str, Any]:
    ctx = get_context()
    return {"checkpoints": ctx.db.list_training_checkpoints(session_id)}


@router.get("/training/notebooks/{notebook_name}")
def download_notebook(notebook_name: str) -> FileResponse:
    ctx = get_context()
    safe = sanitize_filename(notebook_name)
    nb_path = (ctx.studio_root / "training" / "notebooks" / safe).resolve()
    if not nb_path.is_file():
        raise HTTPException(status_code=404, detail="Notebook not found")
    return FileResponse(str(nb_path), filename=nb_path.name)


# ---------------- Persistent Bulk Job Queue ----------------
@router.get("/jobs")
def list_jobs(status: Optional[str] = None, limit: int = 200) -> Dict[str, Any]:
    ctx = get_context()
    return {
        "queue_paused": ctx.queue.is_queue_paused(),
        "jobs": ctx.db.list_jobs(status=status, limit=limit),
    }


@router.post("/jobs/batch")
def enqueue_batch_jobs(req: BulkBatchRequest) -> Dict[str, Any]:
    ctx = get_context()
    items = []
    for item in req.items:
        it = dict(item)
        it.setdefault("project_id", req.project_id)
        items.append(it)
    created = ctx.queue.enqueue_batch(items)
    return {"enqueued": len(created), "jobs": created}


@router.post("/jobs/queue/pause")
def pause_queue() -> Dict[str, Any]:
    ctx = get_context()
    ctx.queue.pause_all()
    return {"queue_paused": True}


@router.post("/jobs/queue/resume")
def resume_queue() -> Dict[str, Any]:
    ctx = get_context()
    ctx.queue.resume_all()
    return {"queue_paused": False}


@router.post("/jobs/restart-interrupted")
def restart_interrupted_jobs() -> Dict[str, Any]:
    ctx = get_context()
    restarted = ctx.queue.restart_all_interrupted()
    return {"restarted_count": len(restarted), "jobs": restarted}


@router.post("/jobs/export-zip")
def export_jobs_zip(body: Optional[Dict[str, Any]] = None) -> FileResponse:
    ctx = get_context()
    zip_path = ctx.queue.export_results_zip(job_ids=(body or {}).get("job_ids"))
    return FileResponse(str(zip_path), filename=zip_path.name)


@router.post("/jobs/{job_id}/pause")
def pause_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.pause_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/jobs/{job_id}/resume")
def resume_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.resume_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.cancel_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.retry_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/jobs/{job_id}/skip")
def skip_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.skip_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/jobs/{job_id}/duplicate")
def duplicate_job(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.duplicate_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.patch("/jobs/{job_id}/priority")
def prioritize_job(job_id: str, body: Dict[str, int]) -> Dict[str, Any]:
    ctx = get_context()
    res = ctx.queue.prioritize_job(job_id, int(body.get("priority", 5)))
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str) -> Dict[str, Any]:
    ctx = get_context()
    return {"events": ctx.db.list_job_events(job_id)}
