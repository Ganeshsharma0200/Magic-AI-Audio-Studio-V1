"""AI generation routes: Lyrics, Songs, Instrumentals, Voiceovers, Covers, Separation, Transcription, Dubbing, Lyrics Video."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.api.deps import get_context, sanitize_filename
from backend.schemas.models import (
    DubbingRequest,
    LyricsGenerateRequest,
    LyricsVideoRequest,
    SeparateRequest,
    SingingConvertRequest,
    SongGenerateRequest,
    TranscribeRequest,
    VoiceoverRequest,
)
from backend.services.voiceover_service import parse_script_file

router = APIRouter(prefix="/api", tags=["generation"])


@router.get("/ollama/models")
def list_ollama_models() -> Dict[str, Any]:
    ctx = get_context()
    return {
        "running": ctx.ollama.is_running(),
        "models": ctx.ollama.list_models(),
        "default_model": ctx.ollama.select_default_model(),
    }


@router.post("/ollama/unload")
def unload_ollama() -> Dict[str, Any]:
    ctx = get_context()
    return {"unloaded": ctx.ollama.unload_all()}


@router.post("/lyrics/generate")
def generate_lyrics(req: LyricsGenerateRequest) -> Dict[str, Any]:
    ctx = get_context()
    try:
        if req.task == "song_blueprint":
            return ctx.ollama.generate_song_blueprint(
                description=req.prompt,
                language=req.language,
                genre=req.genre,
                mood=req.mood,
                structure=req.structure,
                model=req.model,
            )
        if req.task == "translate":
            translated = ctx.ollama.translate_text(
                req.prompt, source_language="auto", target_language=req.language, model=req.model
            )
            return {"text": translated, "language": req.language}
        if req.task == "enhance_prompt":
            res = ctx.ollama.generate_text(
                f"Enhance this music generation prompt with rich instruments, tempo, mood, vocal style, and production cues (return concise 1-paragraph prompt only):\n{req.prompt}",
                model=req.model,
                unload_after=True,
            )
            return res

        sections = ", ".join(f"[{s}]" for s in req.structure)
        sys_prompt = (
            f"You are an acclaimed {req.language} songwriter and scriptwriter. "
            f"Write original, expressive {req.genre} ({req.mood}) lyrics or script with rhyme, rhythm, and clear sections ({sections}). "
            "Include a catchy Title on the first line as 'Title: ...'."
        )
        res = ctx.ollama.generate_text(req.prompt, system_prompt=sys_prompt, model=req.model, unload_after=True)
        return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/songs")
def list_songs(project_id: str | None = None, search: str = "") -> Dict[str, Any]:
    ctx = get_context()
    return {"songs": ctx.db.list_songs(project_id=project_id, search=search)}


@router.post("/songs/generate")
def generate_song(req: SongGenerateRequest) -> Dict[str, Any]:
    ctx = get_context()
    if req.engine in ("yue", "heartmula", "audiocraft"):
        raise HTTPException(
            status_code=400,
            detail=f"Optional engine '{req.engine}' is opt-in and not installed by default. Use 'ace_step' or install it in Model Manager.",
        )

    payload = req.model_dump()
    if req.async_job:
        jobs = []
        for v in range(req.variations):
            p = dict(payload)
            if v > 0 and p.get("seed", -1) >= 0:
                p["seed"] = int(p["seed"]) + v
            title = req.title or (req.prompt[:42] if req.prompt else f"{req.mood} {req.genre}")
            suffix = f" (Var {v + 1})" if req.variations > 1 else ""
            jtype = "instrumental" if req.instrumental_only else "song"
            jobs.append(
                ctx.queue.enqueue(
                    job_type=jtype,
                    title=f"{title}{suffix}",
                    payload=p,
                    project_id=req.project_id,
                    mode=req.mode,
                    resource_class="gpu_heavy",
                )
            )
        return {"queued": True, "jobs": jobs, "job_id": jobs[0]["id"]}

    try:
        res = ctx.songs.generate_song(payload)
        return {"queued": False, **res}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/voiceovers/parse-script")
async def parse_voiceover_script(file: UploadFile = File(...)) -> Dict[str, Any]:
    ctx = get_context()
    safe_name = sanitize_filename(file.filename or "script.txt")
    dest = ctx.uploads_dir / f"script_{uuid.uuid4().hex[:8]}_{safe_name}"
    dest.write_bytes(await file.read())
    try:
        items = parse_script_file(dest)
        return {"items": items, "file_path": str(dest)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/voiceovers/generate")
def generate_voiceover(req: VoiceoverRequest) -> Dict[str, Any]:
    ctx = get_context()
    if req.engine in ("openvoice", "f5_tts"):
        raise HTTPException(
            status_code=400,
            detail=f"Optional speech adapter '{req.engine}' is not installed. Use 'chatterbox' or install in Model Manager.",
        )
    if req.async_job:
        job = ctx.queue.enqueue(
            job_type="voiceover",
            title=f"Voiceover ({req.language}): {req.text[:36]}...",
            payload=req.model_dump(),
            project_id=req.project_id,
            resource_class="gpu_heavy",
        )
        return {"queued": True, "job": job, "job_id": job["id"]}

    try:
        res = ctx.voiceover.generate_voiceover(
            text=req.text,
            project_id=req.project_id,
            voice_profile_id=req.voice_profile_id,
            language=req.language,
            engine=req.engine,
            speed=req.speed,
            pitch_semitones=req.pitch_semitones,
            pause_ms=req.pause_ms,
            exaggeration=req.exaggeration,
            cfg_weight=req.cfg_weight,
            output_format=req.output_format,
            export_segments=req.export_segments,
            generate_srt=req.generate_srt,
            dialogue_turns=req.dialogue_turns,
        )
        return {"queued": False, **res}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/singing/convert")
def convert_singing(req: SingingConvertRequest) -> Dict[str, Any]:
    ctx = get_context()
    ctx.ensure_safe_path(req.source_audio_path)
    if req.async_job:
        job = ctx.queue.enqueue(
            job_type="singing_convert",
            title=f"AI Cover ({Path(req.source_audio_path).name})",
            payload=req.model_dump(),
            project_id=req.project_id,
            resource_class="gpu_heavy",
        )
        return {"queued": True, "job": job, "job_id": job["id"]}
    try:
        res = ctx.songs.convert_singing_pipeline(**req.model_dump(exclude={"project_id", "async_job"}))
        return {"queued": False, **res}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/separate")
def separate_stems(req: SeparateRequest) -> Dict[str, Any]:
    ctx = get_context()
    ctx.ensure_safe_path(req.audio_path)
    if req.async_job:
        job = ctx.queue.enqueue(
            job_type="separate",
            title=f"Demucs ({req.model}): {Path(req.audio_path).name}",
            payload=req.model_dump(),
            project_id=req.project_id,
            resource_class="gpu_heavy",
        )
        return {"queued": True, "job": job, "job_id": job["id"]}
    try:
        out_dir = ctx.studio_root / "outputs" / "stems" / f"sep_{uuid.uuid4().hex[:8]}"
        with ctx.rm.acquire_gpu("demucs"):
            res = ctx.demucs.separate(
                req.audio_path,
                str(out_dir),
                model=req.model,
                segment=ctx.rm.hardware_profile["demucs"].get("segment_seconds"),
                output_format=req.output_format,
            )
        return {"queued": False, **res}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/transcribe")
def transcribe_audio(req: TranscribeRequest) -> Dict[str, Any]:
    ctx = get_context()
    src = ctx.ensure_safe_path(req.audio_path)
    srt_out = str(src.with_suffix(".srt")) if req.export_srt else None
    try:
        with ctx.rm.acquire_gpu("whisper"):
            return ctx.whisper.transcribe(
                str(src),
                model_size=req.model_size,
                language=req.language,
                word_timestamps=req.word_timestamps,
                srt_output_path=srt_out,
                device=ctx.rm.hardware_profile["whisper"]["device"],
                compute_type=ctx.rm.hardware_profile["whisper"]["compute_type"],
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/dubbing/run")
def run_dubbing(req: DubbingRequest) -> Dict[str, Any]:
    ctx = get_context()
    ctx.ensure_safe_path(req.media_path)
    if req.async_job:
        job = ctx.queue.enqueue(
            job_type="dubbing",
            title=f"AI Dub -> {req.target_language}: {Path(req.media_path).name}",
            payload=req.model_dump(),
            project_id=req.project_id,
            resource_class="gpu_heavy",
        )
        return {"queued": True, "job": job, "job_id": job["id"]}
    try:
        return ctx.dubbing.run_dubbing(
            media_path=req.media_path,
            target_language=req.target_language,
            source_language=req.source_language,
            voice_profile_id=req.voice_profile_id,
            preserve_background=req.preserve_background,
            export_srt=req.export_srt,
            output_format=req.output_format,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/lyrics-video/render")
def render_lyrics_video(req: LyricsVideoRequest) -> Dict[str, Any]:
    ctx = get_context()
    ctx.ensure_safe_path(req.audio_path)
    if req.async_job:
        job = ctx.queue.enqueue(
            job_type="lyrics_video",
            title=f"Lyrics Video ({req.aspect_ratio} {req.resolution}): {req.title}",
            payload=req.model_dump(),
            project_id=req.project_id,
            resource_class="cpu_light",
        )
        return {"queued": True, "job": job, "job_id": job["id"]}
    try:
        from backend.services.lyrics_video import generate_lyrics_video

        out_path = ctx.studio_root / "outputs" / "videos" / f"video_{uuid.uuid4().hex[:8]}.mp4"
        return generate_lyrics_video(
            audio_path=Path(req.audio_path),
            output_path=out_path,
            title=req.title,
            artist=req.artist,
            lyrics=req.lyrics,
            srt_path=Path(req.srt_path) if req.srt_path else None,
            aspect_ratio=req.aspect_ratio,
            resolution=req.resolution,
            background_path=Path(req.background_path) if req.background_path else None,
            bg_color=req.bg_color,
            accent_color=req.accent_color,
            text_color=req.text_color,
            watermark=req.watermark,
            show_waveform=req.show_waveform,
            use_gpu_encoder=req.use_gpu_encoder,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
