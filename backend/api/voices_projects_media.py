"""Uploads, safe media serving, Voice Profiles, Projects, Audio Assets, Editing, and Mastering routes."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from backend.api.deps import get_context, sanitize_filename
from backend.schemas.models import (
    AudioEditRequest,
    MasteringRequest,
    ProjectCreate,
    ProjectUpdate,
    VoiceProfileCreateRequest,
    VoiceProfileUpdateRequest,
)
from engines.mastering.processor import MASTERING_PRESETS, AudioProcessor

router = APIRouter(prefix="/api", tags=["voices_projects_media"])

MAX_UPLOAD_BYTES = 500 * 1024 * 1024
ALLOWED_UPLOAD_EXTS = {
    ".wav", ".mp3", ".flac", ".m4a", ".ogg", ".opus", ".webm",
    ".mp4", ".mkv", ".mov", ".png", ".jpg", ".jpeg", ".webp",
    ".txt", ".csv", ".json", ".srt", ".docx", ".pth", ".index", ".safetensors", ".zip",
}


@router.post("/uploads")
async def upload_file(file: UploadFile = File(...), category: str = "general") -> Dict[str, Any]:
    ctx = get_context()
    orig = file.filename or "upload.wav"
    ext = Path(orig).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported upload extension: {ext}")

    safe_cat = sanitize_filename(category, default="general")
    safe_name = sanitize_filename(orig, default=f"file{ext}")
    dest_dir = ctx.uploads_dir / safe_cat
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"

    total = 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="Uploaded file exceeds 500 MB limit.")
            out.write(chunk)

    return {"filename": safe_name, "file_path": str(dest), "size_bytes": total}


@router.get("/files")
def serve_file(path: str = Query(...)) -> FileResponse:
    ctx = get_context()
    try:
        target = ctx.ensure_safe_path(path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(target), filename=target.name)


# ---------------- Projects & Assets ----------------
@router.get("/projects")
def list_projects(include_archived: bool = False) -> Dict[str, Any]:
    ctx = get_context()
    return {"projects": ctx.db.list_projects(include_archived=include_archived)}


@router.post("/projects")
def create_project(req: ProjectCreate) -> Dict[str, Any]:
    ctx = get_context()
    return ctx.db.create_project(req.name, req.description, req.tags)


@router.patch("/projects/{project_id}")
def update_project(project_id: str, req: ProjectUpdate) -> Dict[str, Any]:
    ctx = get_context()
    updated = ctx.db.update_project(project_id, **req.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found")
    return updated


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> Dict[str, Any]:
    ctx = get_context()
    try:
        ok = ctx.db.delete_project(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": True, "id": project_id}


@router.get("/assets")
def list_assets(project_id: Optional[str] = None, kind: Optional[str] = None) -> Dict[str, Any]:
    ctx = get_context()
    return {"assets": ctx.db.list_audio_assets(project_id=project_id, kind=kind)}


# ---------------- Persistent Voice Library ----------------
@router.get("/voices")
def list_voices(search: str = "", voice_type: str = "") -> Dict[str, Any]:
    ctx = get_context()
    return {"voices": ctx.db.list_voice_profiles(search=search, voice_type=voice_type)}


@router.post("/voices")
def create_voice_profile(req: VoiceProfileCreateRequest) -> Dict[str, Any]:
    ctx = get_context()
    ctx.ensure_safe_path(req.source_audio_path)
    try:
        return ctx.voice_library.create_profile(
            name=req.name,
            source_audio_path=req.source_audio_path,
            voice_type=req.voice_type,
            language=req.language,
            description=req.description,
            authorization_confirmed=req.authorization_confirmed,
            authorization_note=req.authorization_note,
            default_pitch=req.default_pitch,
            preprocess=req.preprocess,
            extract_embedding=req.extract_chatterbox_embedding,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/voices/test")
def generate_voice_test(body: Dict[str, Any]) -> Dict[str, Any]:
    ctx = get_context()
    vid = body.get("voice_profile_id")
    text = body.get("text") or "Hello! This is a voice profile preview generated locally in Magic AI Audio Studio."
    lang = body.get("language") or "en"
    try:
        return ctx.voiceover.generate_voiceover(
            text=text,
            voice_profile_id=vid,
            language=lang,
            output_format="wav",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.patch("/voices/{voice_id}")
def update_voice_profile(voice_id: str, req: VoiceProfileUpdateRequest) -> Dict[str, Any]:
    ctx = get_context()
    upd = ctx.db.update_voice_profile(voice_id, **req.model_dump(exclude_none=True))
    if not upd:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    return upd


@router.post("/voices/{voice_id}/duplicate")
def duplicate_voice(voice_id: str, body: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    ctx = get_context()
    try:
        return ctx.voice_library.duplicate_profile(voice_id, new_name=(body or {}).get("name"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/voices/{voice_id}/export")
def export_voice(voice_id: str) -> FileResponse:
    ctx = get_context()
    try:
        zip_p = ctx.voice_library.export_profile_zip(voice_id)
        return FileResponse(str(zip_p), filename=zip_p.name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/voices/import")
async def import_voice(file: UploadFile = File(...)) -> Dict[str, Any]:
    ctx = get_context()
    safe = sanitize_filename(file.filename or "voice.zip")
    dest = ctx.uploads_dir / f"vimp_{uuid.uuid4().hex[:8]}_{safe}"
    dest.write_bytes(await file.read())
    try:
        return ctx.voice_library.import_profile_zip(dest)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/voices/{voice_id}/attach-rvc")
def attach_rvc(voice_id: str, body: Dict[str, str]) -> Dict[str, Any]:
    ctx = get_context()
    ckpt = str(ctx.ensure_safe_path(body["checkpoint_path"]))
    idx = str(ctx.ensure_safe_path(body["index_path"])) if body.get("index_path") else ""
    try:
        return ctx.voice_library.attach_rvc_checkpoint(voice_id, ckpt, idx)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/voices/{voice_id}")
def delete_voice(voice_id: str) -> Dict[str, Any]:
    ctx = get_context()
    ok = ctx.voice_library.delete_profile(voice_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    return {"deleted": True, "id": voice_id}


# ---------------- Audio Editor & Mastering ----------------
@router.post("/audio/analyze")
def analyze_audio(body: Dict[str, str]) -> Dict[str, Any]:
    ctx = get_context()
    p = ctx.ensure_safe_path(body["file_path"])
    try:
        return AudioProcessor.analyze_audio(p)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/audio/edit")
def edit_audio(req: AudioEditRequest) -> Dict[str, Any]:
    ctx = get_context()
    src = ctx.ensure_safe_path(req.input_path)
    out_dir = ctx.studio_root / "outputs" / "edited"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{src.stem}_edit_{uuid.uuid4().hex[:8]}.{req.output_format}"
    try:
        res = AudioProcessor.apply_edit_operations(src, req.operations, out_path, output_format=req.output_format)
        ctx.db.record_edit_history("edit", {"operations": req.operations}, str(src), res["output_path"], project_id=req.project_id)
        ctx.db.register_audio_asset(
            {
                "project_id": req.project_id,
                "kind": "edited",
                "filename": Path(res["output_path"]).name,
                "file_path": res["output_path"],
                "format": req.output_format,
                "sample_rate": res["sample_rate"],
                "channels": res["channels"],
                "duration_sec": res["duration_sec"],
                "lufs": res.get("lufs"),
                "peak_db": res.get("peak_db"),
            }
        )
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/mastering/presets")
def get_mastering_presets() -> Dict[str, Any]:
    return {"presets": MASTERING_PRESETS}


@router.post("/audio/master")
def master_audio(req: MasteringRequest) -> Dict[str, Any]:
    ctx = get_context()
    src = ctx.ensure_safe_path(req.input_path)
    out_dir = ctx.studio_root / "outputs" / "mastered"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{src.stem}_master_{req.preset}_{uuid.uuid4().hex[:8]}.{req.output_format}"
    overrides = req.model_dump(exclude={"project_id", "input_path", "preset", "output_format"})
    try:
        res = AudioProcessor.master_audio(src, out_path, preset=req.preset, overrides=overrides, output_format=req.output_format)
        ctx.db.record_edit_history("master", req.model_dump(), str(src), res["output_path"], project_id=req.project_id)
        ctx.db.register_audio_asset(
            {
                "project_id": req.project_id,
                "kind": "mastered",
                "filename": Path(res["output_path"]).name,
                "file_path": res["output_path"],
                "format": req.output_format,
                "sample_rate": res["sample_rate"],
                "channels": res["channels"],
                "duration_sec": res["duration_sec"],
                "lufs": res.get("lufs"),
                "peak_db": res.get("peak_db"),
            }
        )
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
