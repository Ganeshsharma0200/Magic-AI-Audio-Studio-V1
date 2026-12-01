"""Long-form, multi-speaker, and batch voiceover orchestration built on Chatterbox + DSP."""

from __future__ import annotations

import csv
import io
import json
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from backend.database.db import StudioDatabase
from engines.chatterbox.adapter import ChatterboxAdapter
from engines.mastering.processor import AudioProcessor
from resource_manager.manager import ResourceManager


def parse_script_file(file_path: Path) -> List[Dict[str, str]]:
    """Parse TXT, CSV, JSON, SRT, or DOCX into voiceover items/turns."""
    ext = file_path.suffix.lower()
    if ext == ".txt":
        text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        return [{"speaker": "default", "text": text}] if text else []

    if ext == ".json":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [
                {"speaker": str(item.get("speaker", "default")), "text": str(item.get("text", "")), "language": str(item.get("language", ""))}
                for item in data
                if str(item.get("text", "")).strip()
            ]
        if isinstance(data, dict) and data.get("text"):
            return [{"speaker": str(data.get("speaker", "default")), "text": str(data["text"])}]
        return []

    if ext == ".csv":
        content = file_path.read_text(encoding="utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(content))
        out = []
        for row in reader:
            txt = (row.get("text") or row.get("script") or row.get("line") or "").strip()
            if txt:
                out.append({"speaker": (row.get("speaker") or row.get("voice") or "default").strip(), "text": txt, "language": (row.get("language") or "").strip()})
        return out

    if ext == ".srt":
        import srt

        subs = list(srt.parse(file_path.read_text(encoding="utf-8", errors="replace")))
        return [{"speaker": "default", "text": sub.content.replace("\n", " ").strip()} for sub in subs if sub.content.strip()]

    if ext == ".docx":
        import docx

        doc = docx.Document(str(file_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return [{"speaker": "default", "text": "\n".join(paragraphs)}] if paragraphs else []

    raise ValueError(f"Unsupported script file format: {ext}")


class VoiceoverService:
    def __init__(self, db: StudioDatabase, rm: ResourceManager, studio_root: Path) -> None:
        self.db = db
        self.rm = rm
        self.studio_root = Path(studio_root).resolve()
        self.chatterbox = ChatterboxAdapter(self.studio_root)

    def generate_voiceover(
        self,
        text: str,
        project_id: str = "default",
        voice_profile_id: Optional[str] = None,
        language: str = "hi",
        engine: str = "chatterbox",
        speed: float = 1.0,
        pitch_semitones: float = 0.0,
        pause_ms: int = 250,
        exaggeration: float = 0.5,
        cfg_weight: float = 0.5,
        output_format: str = "wav",
        export_segments: bool = False,
        generate_srt: bool = False,
        dialogue_turns: Optional[List[Dict[str, Any]]] = None,
        progress_cb: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        run_id = uuid.uuid4().hex[:10]
        out_dir = self.studio_root / "outputs" / "voiceovers" / f"vo_{run_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        raw_wav = out_dir / "voiceover_raw.wav"
        srt_path = str(out_dir / "voiceover.srt") if generate_srt else None

        def _prog(pct: float, stage: str) -> None:
            if progress_cb:
                progress_cb(pct, stage)

        if dialogue_turns and len(dialogue_turns) > 0:
            _prog(10.0, "synthesizing_dialogue")
            turn_paths: List[Path] = []
            srt_entries: List[str] = []
            cursor_sec = 0.0
            for idx, turn in enumerate(dialogue_turns, start=1):
                turn_text = (turn.get("text") or "").strip()
                if not turn_text:
                    continue
                t_vid = turn.get("voice_profile_id") or voice_profile_id
                t_lang = turn.get("language") or language
                ref_wav = None
                emb_path = None
                if t_vid:
                    vp = self.db.get_voice_profile(t_vid)
                    if vp:
                        ref_wav = vp.get("processed_path") or vp.get("original_path")
                        emb_path = vp.get("embedding_path") or None
                turn_wav = out_dir / f"turn_{idx:03d}.wav"
                with self.rm.acquire_gpu("chatterbox"):
                    self.chatterbox.synthesize(
                        text=turn_text,
                        output_path=str(turn_wav),
                        language=t_lang,
                        reference_wav=None if emb_path else ref_wav,
                        embedding_path=emb_path,
                        engine=engine,
                        pause_ms=100,
                        exaggeration=float(turn.get("exaggeration", exaggeration)),
                        cfg_weight=float(turn.get("cfg_weight", cfg_weight)),
                    )
                turn_paths.append(turn_wav)
                info = AudioProcessor.analyze_audio(turn_wav)
                dur = float(info["duration_sec"])
                if generate_srt:
                    srt_entries.append(f"{idx}\n{self._srt_ts(cursor_sec)} --> {self._srt_ts(cursor_sec + dur)}\n{turn_text}\n")
                cursor_sec += dur + (pause_ms / 1000.0)
                _prog(10.0 + 70.0 * (idx / len(dialogue_turns)), f"dialogue_turn_{idx}/{len(dialogue_turns)}")

            if not turn_paths:
                raise ValueError("Dialogue turns contained no speakable text.")
            # Concatenate all turns cleanly with pauses
            arrays = []
            target_sr = 24000
            pause_n = max(0, int(target_sr * pause_ms / 1000))
            for idx, tp in enumerate(turn_paths):
                y, sr = AudioProcessor.load_audio(tp, sr=target_sr, mono=True)
                arrays.append(y[0])
                if idx < len(turn_paths) - 1 and pause_n > 0:
                    arrays.append(np.zeros(pause_n, dtype=np.float32))
            full_mono = np.concatenate(arrays)
            AudioProcessor.save_audio(full_mono, target_sr, raw_wav, output_format="wav")
            if generate_srt and srt_path:
                Path(srt_path).write_text("\n".join(srt_entries), encoding="utf-8")
            synth_res: Dict[str, Any] = {
                "segment_paths": [str(p) for p in turn_paths] if export_segments else [],
                "srt_path": srt_path or "",
                "chunks_count": len(turn_paths),
            }
        else:
            ref_wav = None
            emb_path = None
            if voice_profile_id:
                vp = self.db.get_voice_profile(voice_profile_id)
                if not vp:
                    raise FileNotFoundError(f"Voice profile not found: {voice_profile_id}")
                ref_wav = vp.get("processed_path") or vp.get("original_path")
                emb_path = vp.get("embedding_path") or None

            _prog(15.0, "synthesizing_speech")
            with self.rm.acquire_gpu("chatterbox"):
                synth_res = self.chatterbox.synthesize(
                    text=text,
                    output_path=str(raw_wav),
                    language=language,
                    reference_wav=None if emb_path else ref_wav,
                    embedding_path=emb_path,
                    engine=engine,
                    pause_ms=pause_ms,
                    exaggeration=exaggeration,
                    cfg_weight=cfg_weight,
                    export_segments=export_segments,
                    srt_output_path=srt_path,
                )

        # Apply optional speed/pitch post-DSP and export requested format
        _prog(85.0, "post_processing_export")
        ops: List[Dict[str, Any]] = []
        if abs(speed - 1.0) > 1e-2:
            ops.append({"type": "tempo", "rate": speed})
        if abs(pitch_semitones) > 1e-2:
            ops.append({"type": "pitch", "semitones": pitch_semitones})
        ops.append({"type": "normalize", "target_lufs": -16.0})

        final_out = out_dir / f"voiceover_{run_id}.{output_format}"
        analysis = AudioProcessor.apply_edit_operations(raw_wav, ops, final_out, output_format=output_format)

        asset = self.db.register_audio_asset(
            {
                "project_id": project_id,
                "kind": "voiceover",
                "filename": Path(analysis["output_path"]).name,
                "file_path": analysis["output_path"],
                "format": output_format,
                "sample_rate": analysis["sample_rate"],
                "channels": analysis["channels"],
                "duration_sec": analysis["duration_sec"],
                "lufs": analysis.get("lufs"),
                "peak_db": analysis.get("peak_db"),
                "metadata": {"voice_profile_id": voice_profile_id, "language": language, "engine": engine},
            }
        )
        _prog(100.0, "completed")
        return {
            "output_path": analysis["output_path"],
            "asset_id": asset["id"],
            "duration_sec": analysis["duration_sec"],
            "sample_rate": analysis["sample_rate"],
            "srt_path": synth_res.get("srt_path", ""),
            "segment_paths": synth_res.get("segment_paths", []),
            "chunks_count": synth_res.get("chunks_count", 1),
            "waveform_peaks": analysis["waveform_peaks"],
        }

    @staticmethod
    def _srt_ts(sec: float) -> str:
        ms_total = max(0, int(round(sec * 1000)))
        hrs, rem = divmod(ms_total, 3600000)
        mins, rem = divmod(rem, 60000)
        secs, ms = divmod(rem, 1000)
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"
