"""Authorized audio/video dubbing pipeline: extract -> separate -> transcribe -> translate -> synthesize -> align -> mix."""

from __future__ import annotations

import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import librosa
import numpy as np
import soundfile as sf

from backend.database.db import StudioDatabase
from engines.chatterbox.adapter import ChatterboxAdapter
from engines.demucs.adapter import DemucsAdapter
from engines.mastering.processor import AudioProcessor
from engines.ollama.adapter import OllamaAdapter
from engines.whisper.adapter import WhisperAdapter
from resource_manager.manager import ResourceManager


VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi"}


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


class DubbingService:
    def __init__(self, db: StudioDatabase, rm: ResourceManager, studio_root: Path) -> None:
        self.db = db
        self.rm = rm
        self.studio_root = Path(studio_root).resolve()
        self.whisper = WhisperAdapter(self.studio_root)
        self.demucs = DemucsAdapter(self.studio_root)
        self.chatterbox = ChatterboxAdapter(self.studio_root)
        self.ollama = OllamaAdapter()

    def run_dubbing(
        self,
        media_path: str,
        target_language: str = "hi",
        source_language: Optional[str] = None,
        voice_profile_id: Optional[str] = None,
        preserve_background: bool = True,
        export_srt: bool = True,
        output_format: str = "wav",
        progress_cb: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        src = Path(media_path).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Media file not found: {src}")

        run_id = uuid.uuid4().hex[:10]
        work_dir = self.studio_root / "outputs" / "dubbed_audio" / f"dub_{run_id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        is_video = src.suffix.lower() in VIDEO_EXTENSIONS

        def _prog(pct: float, stage: str) -> None:
            if progress_cb:
                progress_cb(pct, stage)

        # 1. Extract PCM WAV from input audio/video
        _prog(5.0, "extracting_audio")
        extracted_wav = work_dir / "source_extracted.wav"
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100", str(extracted_wav)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not extracted_wav.is_file():
            raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr}")

        # 2. Separate vocals & background if requested
        vocal_src = extracted_wav
        background_path: Optional[Path] = None
        if preserve_background:
            _prog(15.0, "separating_background")
            with self.rm.acquire_gpu("demucs"):
                sep = self.demucs.separate(
                    str(extracted_wav),
                    str(work_dir / "stems"),
                    model="htdemucs",
                    two_stems="vocals",
                    segment=self.rm.hardware_profile["demucs"].get("segment_seconds"),
                )
            stems = sep.get("stems") or {}
            if stems.get("vocals"):
                vocal_src = Path(stems["vocals"])
            if stems.get("no_vocals"):
                background_path = Path(stems["no_vocals"])

        # 3. Transcribe speech with timestamps
        _prog(35.0, "transcribing_source")
        with self.rm.acquire_gpu("whisper"):
            tr = self.whisper.transcribe(
                str(vocal_src),
                model_size=self.rm.hardware_profile["whisper"]["default_model"],
                language=source_language,
                word_timestamps=False,
            )
        detected_lang = tr.get("language") or source_language or "en"
        segments = tr.get("segments") or []
        if not segments:
            raise RuntimeError("No speech segments detected in source media.")

        # 4. Translate segments using Ollama (and unload Ollama afterwards!)
        _prog(50.0, "translating_segments")
        translated_segments: List[Dict[str, Any]] = []
        for seg in segments:
            orig_txt = seg["text"].strip()
            if not orig_txt:
                continue
            if detected_lang.lower() == target_language.lower():
                tr_txt = orig_txt
            else:
                tr_txt = self.ollama.translate_text(orig_txt, detected_lang, target_language)
            translated_segments.append(
                {
                    "start": float(seg["start"]),
                    "end": float(seg["end"]),
                    "original_text": orig_txt,
                    "translated_text": tr_txt,
                }
            )
        self.ollama.unload_all()

        # 5. Synthesize dubbed speech per segment using selected Voice Profile or extracted vocal reference
        _prog(65.0, "synthesizing_dubbed_speech")
        ref_wav = str(vocal_src)
        emb_path = None
        if voice_profile_id:
            vp = self.db.get_voice_profile(voice_profile_id)
            if vp:
                ref_wav = vp.get("processed_path") or vp["original_path"]
                emb_path = vp.get("embedding_path") or None

        src_y, src_sr = AudioProcessor.load_audio(extracted_wav)
        total_samples = src_y.shape[1]
        dub_track = np.zeros(total_samples, dtype=np.float32)

        srt_lines: List[str] = []
        for idx, seg in enumerate(translated_segments, start=1):
            seg_wav = work_dir / f"seg_{idx:03d}.wav"
            with self.rm.acquire_gpu("chatterbox"):
                self.chatterbox.synthesize(
                    text=seg["translated_text"],
                    output_path=str(seg_wav),
                    language=target_language,
                    reference_wav=None if emb_path else ref_wav,
                    embedding_path=emb_path,
                    pause_ms=0,
                )
            seg_y, _ = AudioProcessor.load_audio(seg_wav, sr=src_sr, mono=True)
            seg_mono = seg_y[0]

            # Time-fit segment cleanly into target slot
            slot_sec = max(0.3, seg["end"] - seg["start"])
            cur_sec = len(seg_mono) / float(src_sr)
            if cur_sec > slot_sec * 1.05:
                rate = min(1.35, cur_sec / slot_sec)
                seg_mono = librosa.effects.time_stretch(seg_mono, rate=rate).astype(np.float32)

            start_idx = max(0, int(seg["start"] * src_sr))
            end_idx = min(total_samples, start_idx + len(seg_mono))
            if end_idx > start_idx:
                dub_track[start_idx:end_idx] += seg_mono[: end_idx - start_idx]

            srt_lines.append(
                f"{idx}\n{_format_srt_ts(seg['start'])} --> {_format_srt_ts(seg['end'])}\n{seg['translated_text']}\n"
            )
            _prog(65.0 + 25.0 * (idx / max(len(translated_segments), 1)), f"dubbed_segment_{idx}/{len(translated_segments)}")

        # 6. Mix dubbed voice with preserved background + normalize
        _prog(92.0, "mixing_and_exporting")
        dub_stereo = np.stack([dub_track, dub_track], axis=0)
        if background_path and background_path.is_file():
            bg_y, _ = AudioProcessor.load_audio(background_path, sr=src_sr)
            if bg_y.shape[0] == 1:
                bg_y = np.repeat(bg_y, 2, axis=0)
            n = max(dub_stereo.shape[1], bg_y.shape[1])
            d_pad = np.pad(dub_stereo, ((0, 0), (0, n - dub_stereo.shape[1])))
            b_pad = np.pad(bg_y, ((0, 0), (0, n - bg_y.shape[1]))) * 0.85
            mixed = d_pad + b_pad
        else:
            mixed = dub_stereo

        dub_audio_out = work_dir / f"{src.stem}_dubbed_{target_language}.{output_format if output_format != 'mp4' else 'wav'}"
        final_audio = AudioProcessor.save_audio(mixed, src_sr, dub_audio_out, output_format=("wav" if output_format == "mp4" else output_format))

        srt_out_path = ""
        if export_srt:
            srt_file = work_dir / f"{src.stem}_dubbed_{target_language}.srt"
            srt_file.write_text("\n".join(srt_lines), encoding="utf-8")
            srt_out_path = str(srt_file)

        final_output = final_audio
        if is_video and output_format == "mp4":
            dub_video_out = work_dir / f"{src.stem}_dubbed_{target_language}.mp4"
            vcmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-i",
                str(final_audio),
                "-c:v",
                "copy",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(dub_video_out),
            ]
            vproc = subprocess.run(vcmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if vproc.returncode != 0:
                raise RuntimeError(f"Video muxing failed: {vproc.stderr}")
            final_output = dub_video_out

        _prog(100.0, "completed")
        return {
            "output_path": str(final_output),
            "dubbed_audio_path": str(final_audio),
            "srt_path": srt_out_path,
            "source_language": detected_lang,
            "target_language": target_language,
            "segments_count": len(translated_segments),
            "segments": translated_segments,
        }
