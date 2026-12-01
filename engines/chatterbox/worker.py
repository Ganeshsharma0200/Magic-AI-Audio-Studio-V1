"""Isolated Chatterbox worker for voice embedding extraction, multilingual TTS, Turbo/Nano, and VC."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import List


def split_script_into_chunks(text: str, max_chars: int = 220) -> List[str]:
    """Split long narration/dialogue text cleanly on paragraph and sentence boundaries."""
    paragraphs = [p.strip() for p in re.split(r"\n+", text.strip()) if p.strip()]
    chunks: List[str] = []
    for para in paragraphs:
        sentences = re.split(r"(?<=[.!?।॥])\s+", para)
        buf = ""
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            if len(sent) > max_chars:
                if buf:
                    chunks.append(buf)
                    buf = ""
                clauses = re.split(r"(?<=[,;:])\s+", sent)
                cbuf = ""
                for cl in clauses:
                    if len(cbuf) + len(cl) + 1 <= max_chars:
                        cbuf = f"{cbuf} {cl}".strip()
                    else:
                        if cbuf:
                            chunks.append(cbuf)
                        while len(cl) > max_chars:
                            chunks.append(cl[:max_chars].strip())
                            cl = cl[max_chars:].strip()
                        cbuf = cl
                if cbuf:
                    chunks.append(cbuf)
            elif len(buf) + len(sent) + 1 <= max_chars:
                buf = f"{buf} {sent}".strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = sent
        if buf:
            chunks.append(buf)
    return chunks or [text.strip()]


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _load_mtl_model(ckpt_dir: Path, device: str):
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    required = [
        "ve.pt",
        "s3gen.pt",
        "t3_mtl23ls_v3.safetensors",
        "grapheme_mtl_merged_expanded_v1.json",
    ]
    if ckpt_dir.is_dir() and all((ckpt_dir / fn).is_file() for fn in required):
        return ChatterboxMultilingualTTS.from_local(ckpt_dir, device=device, t3_model="v3")
    return ChatterboxMultilingualTTS.from_pretrained(device=device, t3_model="v3")


def _join_chunks_with_crossfade(arrays, sr: int, pause_ms: int, fade_ms: int = 12):
    import numpy as np

    fade_n = min(int(sr * fade_ms / 1000), 512)
    pause_n = max(0, int(sr * pause_ms / 1000))
    pieces = []
    timings = []
    cursor_sec = 0.0

    for idx, arr in enumerate(arrays):
        a = np.asarray(arr, dtype=np.float32).squeeze()
        if a.ndim > 1:
            a = a.mean(axis=0)
        if len(a) > 2 * fade_n and fade_n > 0:
            a = a.copy()
            a[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
            a[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
        dur = len(a) / float(sr)
        timings.append((cursor_sec, cursor_sec + dur))
        pieces.append(a)
        cursor_sec += dur
        if idx < len(arrays) - 1 and pause_n > 0:
            pieces.append(np.zeros(pause_n, dtype=np.float32))
            cursor_sec += pause_n / float(sr)

    full = np.concatenate(pieces) if pieces else np.zeros(1, dtype=np.float32)
    return full, timings


def _normalize_lufs(audio, sr: int, target_lufs: float = -16.0):
    import numpy as np
    import pyloudnorm as pyln

    if len(audio) < int(0.5 * sr):
        peak = float(np.max(np.abs(audio))) if len(audio) else 1.0
        return audio * (0.89 / peak) if peak > 0 else audio
    meter = pyln.Meter(sr)
    loudness = meter.integrated_loudness(audio)
    if np.isfinite(loudness) and loudness > -70.0:
        normed = pyln.normalize.loudness(audio, loudness, target_lufs)
    else:
        normed = audio
    peak = float(np.max(np.abs(normed)))
    if peak > 0.95:
        normed = normed * (0.95 / peak)
    return normed.astype(np.float32)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    args = parser.parse_args()

    req = json.loads(Path(args.request).read_text(encoding="utf-8"))
    res_path = Path(args.response)

    try:
        import numpy as np
        import soundfile as sf
        import torch

        action = req.get("action", "tts")
        device = req.get("device") or ("cuda" if torch.cuda.is_available() else "cpu")
        ckpt_dir = Path(req.get("ckpt_dir", ""))

        if action == "extract_embedding":
            ref_wav = req["reference_wav"]
            emb_out = Path(req["embedding_out"])
            emb_out.parent.mkdir(parents=True, exist_ok=True)
            exaggeration = float(req.get("exaggeration", 0.5))

            model = _load_mtl_model(ckpt_dir, device)
            model.prepare_conditionals(ref_wav, exaggeration=exaggeration)
            model.conds.save(emb_out)
            res_path.write_text(
                json.dumps({"ok": True, "embedding_path": str(emb_out), "device_used": device, "sr": int(model.sr)}),
                encoding="utf-8",
            )
            return 0

        if action == "vc":
            from chatterbox.vc import ChatterboxVC

            model = ChatterboxVC.from_pretrained(device=device)
            wav = model.generate(audio=req["source_audio_path"], target_voice_path=req["target_voice_path"])
            out_wav = Path(req["output_path"])
            out_wav.parent.mkdir(parents=True, exist_ok=True)
            arr = wav.squeeze(0).detach().cpu().numpy().astype(np.float32)
            sf.write(str(out_wav), arr, int(model.sr))
            res_path.write_text(
                json.dumps({"ok": True, "output_path": str(out_wav), "sample_rate": int(model.sr), "device_used": device}),
                encoding="utf-8",
            )
            return 0

        # TTS / Long-form Voiceover
        engine = req.get("engine", "chatterbox")
        text = req["text"]
        language = (req.get("language") or "en").lower()
        # Normalize Hinglish / Punjabi fallback to Hindi/English tokenizer tokens
        lang_map = {"hinglish": "hi", "pa": "hi", "ur": "hi"}
        lang_id = lang_map.get(language, language)

        out_path = Path(req["output_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        pause_ms = int(req.get("pause_ms", 250))
        exaggeration = float(req.get("exaggeration", 0.5))
        cfg_weight = float(req.get("cfg_weight", 0.5))
        temperature = float(req.get("temperature", 0.8))
        ref_wav = req.get("reference_wav") or None
        emb_path = req.get("embedding_path") or None
        export_segments = bool(req.get("export_segments", False))
        srt_out_path = req.get("srt_output_path")

        if engine in ("chatterbox_turbo", "chatterbox_nano"):
            from chatterbox.tts_turbo import ChatterboxTurboTTS

            is_nano = engine == "chatterbox_nano"
            model = ChatterboxTurboTTS.from_pretrained(device=("cpu" if is_nano else device), nano=is_nano)
            chunks = split_script_into_chunks(text, max_chars=240)
            audio_chunks = []
            for ch in chunks:
                wav = model.generate(ch, audio_prompt_path=ref_wav) if ref_wav else model.generate(ch)
                audio_chunks.append(wav.squeeze(0).detach().cpu().numpy())
            sr = int(model.sr)
        else:
            from chatterbox.mtl_tts import Conditionals

            model = _load_mtl_model(ckpt_dir, device)
            if emb_path and Path(emb_path).is_file():
                model.conds = Conditionals.load(Path(emb_path), map_location=device).to(device)
                prompt_arg = None
            elif ref_wav:
                model.prepare_conditionals(ref_wav, exaggeration=exaggeration)
                prompt_arg = None
            else:
                prompt_arg = None

            if lang_id not in model.get_supported_languages():
                lang_id = "en"

            chunks = split_script_into_chunks(text, max_chars=210)
            audio_chunks = []
            for idx, ch in enumerate(chunks):
                wav = model.generate(
                    ch,
                    language_id=lang_id,
                    audio_prompt_path=prompt_arg,
                    exaggeration=exaggeration,
                    cfg_weight=cfg_weight,
                    temperature=temperature,
                )
                audio_chunks.append(wav.squeeze(0).detach().cpu().numpy())
            sr = int(model.sr)

        full_audio, timings = _join_chunks_with_crossfade(audio_chunks, sr=sr, pause_ms=pause_ms)
        full_audio = _normalize_lufs(full_audio, sr=sr, target_lufs=-16.0)
        sf.write(str(out_path), full_audio, sr)

        segment_paths = []
        if export_segments:
            seg_dir = out_path.parent / f"{out_path.stem}_segments"
            seg_dir.mkdir(parents=True, exist_ok=True)
            for idx, arr in enumerate(audio_chunks, start=1):
                sp = seg_dir / f"segment_{idx:03d}.wav"
                sf.write(str(sp), _normalize_lufs(arr.astype(np.float32), sr=sr), sr)
                segment_paths.append(str(sp))

        if srt_out_path:
            srt_lines = []
            for idx, (ch_text, (st, en)) in enumerate(zip(chunks, timings), start=1):
                srt_lines.append(f"{idx}\n{_format_srt_ts(st)} --> {_format_srt_ts(en)}\n{ch_text}\n")
            Path(srt_out_path).parent.mkdir(parents=True, exist_ok=True)
            Path(srt_out_path).write_text("\n".join(srt_lines), encoding="utf-8")

        duration_sec = round(len(full_audio) / float(sr), 3)
        res_path.write_text(
            json.dumps(
                {
                    "ok": True,
                    "output_path": str(out_path),
                    "sample_rate": sr,
                    "duration_sec": duration_sec,
                    "chunks_count": len(chunks),
                    "segment_paths": segment_paths,
                    "srt_path": srt_out_path or "",
                    "device_used": device,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return 0
    except Exception as exc:
        res_path.write_text(json.dumps({"ok": False, "error": str(exc)}), encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
