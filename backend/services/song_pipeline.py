"""Song generation & singing voice conversion pipelines (ACE-Step 1.5 -> Demucs -> RVC -> Mix/Master)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from backend.database.db import StudioDatabase
from engines.ace_step.adapter import AceStepAdapter
from engines.demucs.adapter import DemucsAdapter
from engines.mastering.processor import AudioProcessor
from engines.ollama.adapter import OllamaAdapter
from engines.rvc.adapter import RvcAdapter
from resource_manager.manager import ResourceManager


class SongPipelineService:
    def __init__(self, db: StudioDatabase, rm: ResourceManager, studio_root: Path) -> None:
        self.db = db
        self.rm = rm
        self.studio_root = Path(studio_root).resolve()
        self.ace_step = AceStepAdapter(self.studio_root)
        self.demucs = DemucsAdapter(self.studio_root)
        self.rvc = RvcAdapter(self.studio_root)
        self.ollama = OllamaAdapter()

    def generate_song(
        self,
        params: Dict[str, Any],
        progress_cb: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        run_id = uuid.uuid4().hex[:10]
        project_id = params.get("project_id") or "default"
        out_dir = self.studio_root / "outputs" / "songs" / f"song_{run_id}"
        out_dir.mkdir(parents=True, exist_ok=True)

        def _prog(pct: float, stage: str) -> None:
            if progress_cb:
                progress_cb(pct, stage)

        title = (params.get("title") or "").strip()
        prompt = (params.get("prompt") or "").strip()
        lyrics = (params.get("lyrics") or "").strip()
        style = (params.get("style") or "").strip()
        genre = params.get("genre") or "bollywood"
        mood = params.get("mood") or "romantic"
        language = params.get("language") or "hi"
        instrumental_only = bool(params.get("instrumental_only", False))
        bpm = params.get("bpm")
        key_scale = params.get("key_scale") or ""
        instruments = params.get("instruments") or []

        # Simple mode or empty lyrics -> optionally plan blueprint via Ollama and unload LLM before audio GPU load
        if not instrumental_only and params.get("auto_plan_with_ollama", True) and (
            params.get("mode") == "simple" or not lyrics
        ):
            _prog(8.0, "planning_with_ollama")
            try:
                blueprint = self.ollama.generate_song_blueprint(
                    description=prompt or f"{mood} {genre} song in {language}",
                    language=language,
                    genre=genre,
                    mood=mood,
                )
                title = title or blueprint.get("title") or "Magic Studio Song"
                style = style or blueprint.get("style_prompt") or prompt
                lyrics = lyrics or blueprint.get("lyrics") or ""
                bpm = bpm or blueprint.get("bpm")
                key_scale = key_scale or blueprint.get("key_scale", "")
            except Exception:
                # Proceed cleanly without Ollama if Ollama has no pulled models or user disabled service
                pass
            finally:
                self.ollama.unload_all()

        title = title or f"{mood.title()} {genre.title()} Track"
        inst_str = ", ".join(instruments) if instruments else ""
        caption_parts = [style or prompt, genre, mood, inst_str]
        if instrumental_only:
            caption_parts.append("pure instrumental, no vocals")
        else:
            caption_parts.append(f"{params.get('vocal_type', 'expressive')} {language} vocals")
        full_caption = ", ".join(p for p in caption_parts if p)

        # Configure hardware-tier safe defaults for ACE-Step 1.5
        ace_profile = self.rm.hardware_profile["ace_step"]
        base_wav = out_dir / "acestep_base.wav"

        _prog(20.0, "generating_music_acestep")
        with self.rm.acquire_gpu("ace_step"):
            ace_res = self.ace_step.generate(
                caption=full_caption,
                lyrics="[Instrumental]" if instrumental_only else lyrics,
                output_dir=str(out_dir),
                duration_sec=float(params.get("duration_sec", 60.0)),
                bpm=bpm,
                key_scale=key_scale,
                time_signature=params.get("time_signature", ""),
                vocal_language=language,
                instrumental=instrumental_only,
                seed=int(params.get("seed", -1)),
                inference_steps=int(params.get("steps", 8)),
                guidance_scale=float(params.get("guidance_scale", 7.0)),
                task_type=params.get("task_type", "text2music"),
                src_audio_path=params.get("src_audio_path"),
                reference_audio_path=params.get("reference_audio_path"),
                lora_path=params.get("lora_path"),
                lora_scale=float(params.get("lora_scale", 1.0)),
                batch_size=1,
                offload_to_cpu=bool(params.get("offload_to_cpu", ace_profile["offload_to_cpu"])),
                offload_dit_to_cpu=bool(params.get("offload_dit_to_cpu", ace_profile["offload_dit_to_cpu"])),
                quantization=params.get("quantization", ace_profile["quantization"]),
                device=params.get("device"),
            )

        generated_path = Path(ace_res["output_path"])
        stems_dict: Dict[str, str] = {}

        # If a saved singing voice profile with RVC checkpoint is attached, run the Section 9 singing conversion pipeline!
        voice_profile_id = params.get("voice_profile_id")
        if voice_profile_id and not instrumental_only:
            vp = self.db.get_voice_profile(voice_profile_id)
            if vp and vp.get("rvc_checkpoint_path") and Path(vp["rvc_checkpoint_path"]).is_file():
                _prog(55.0, "separating_vocals_for_voice_profile")
                conv_res = self.convert_singing_pipeline(
                    source_audio_path=str(generated_path),
                    voice_profile_id=voice_profile_id,
                    pitch_shift=int(
                        params.get("rvc_pitch_shift")
                        if params.get("rvc_pitch_shift") is not None
                        else vp.get("default_pitch", 0)
                    ),
                    index_rate=float(params.get("rvc_index_rate", 0.75)),
                    separate_instrumental=True,
                    output_dir=out_dir / "rvc_cover",
                    output_format="wav",
                    progress_cb=lambda p, st: _prog(55.0 + p * 0.35, st),
                )
                generated_path = Path(conv_res["output_path"])
                stems_dict = conv_res.get("stems", {})

        # Export final requested format + loudness normalization
        _prog(92.0, "mastering_and_exporting")
        out_fmt = (params.get("output_format") or "wav").lower()
        final_file = out_dir / f"{run_id}_{title[:32].replace(' ', '_')}.{out_fmt}"
        analysis = AudioProcessor.master_audio(
            generated_path,
            final_file,
            preset="streaming",
            output_format=out_fmt,
        )

        song_record = self.db.create_song(
            {
                "id": f"song_{run_id}",
                "project_id": project_id,
                "title": title,
                "mode": params.get("mode", "simple"),
                "prompt": full_caption,
                "lyrics": lyrics,
                "style": style,
                "genre": genre,
                "mood": mood,
                "language": language,
                "vocal_type": params.get("vocal_type", "male"),
                "voice_profile_id": voice_profile_id,
                "duration_sec": analysis["duration_sec"],
                "bpm": bpm,
                "key_scale": key_scale,
                "time_signature": params.get("time_signature", ""),
                "engine": params.get("engine", "ace_step"),
                "seed": ace_res.get("seed", params.get("seed", -1)),
                "steps": params.get("steps", 8),
                "guidance_scale": params.get("guidance_scale", 7.0),
                "output_path": analysis["output_path"],
                "stems": stems_dict,
                "metadata": {"lufs": analysis.get("lufs"), "peak_db": analysis.get("peak_db"), "ace_step": ace_res},
                "status": "completed",
            }
        )
        asset = self.db.register_audio_asset(
            {
                "project_id": project_id,
                "song_id": song_record["id"],
                "kind": "instrumental" if instrumental_only else "song",
                "filename": Path(analysis["output_path"]).name,
                "file_path": analysis["output_path"],
                "format": out_fmt,
                "sample_rate": analysis["sample_rate"],
                "channels": analysis["channels"],
                "duration_sec": analysis["duration_sec"],
                "lufs": analysis.get("lufs"),
                "peak_db": analysis.get("peak_db"),
            }
        )

        _prog(100.0, "completed")
        return {
            "output_path": analysis["output_path"],
            "song": song_record,
            "asset_id": asset["id"],
            "stems": stems_dict,
            "waveform_peaks": analysis["waveform_peaks"],
            "analysis": analysis,
        }

    def convert_singing_pipeline(
        self,
        source_audio_path: str,
        voice_profile_id: str,
        pitch_shift: int = 0,
        f0_method: str = "rmvpe",
        index_rate: float = 0.75,
        rms_mix_rate: float = 0.5,
        protect: float = 0.33,
        separate_instrumental: bool = True,
        vocal_gain_db: float = 0.0,
        instrumental_gain_db: float = 0.0,
        output_dir: Optional[Path] = None,
        output_format: str = "wav",
        progress_cb: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        src = Path(source_audio_path).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Source audio not found: {src}")
        vp = self.db.get_voice_profile(voice_profile_id)
        if not vp:
            raise FileNotFoundError(f"Voice profile not found: {voice_profile_id}")
        ckpt = vp.get("rvc_checkpoint_path") or ""
        if not ckpt or not Path(ckpt).is_file():
            raise ValueError(
                f"Voice profile '{vp['name']}' does not have a trained/imported RVC singing checkpoint (.pth) yet."
            )

        run_id = uuid.uuid4().hex[:10]
        work_dir = Path(output_dir) if output_dir else (self.studio_root / "outputs" / "songs" / f"cover_{run_id}")
        work_dir.mkdir(parents=True, exist_ok=True)

        def _prog(pct: float, stage: str) -> None:
            if progress_cb:
                progress_cb(pct, stage)

        vocal_in = src
        instrumental_path: Optional[Path] = None
        stems: Dict[str, str] = {}

        if separate_instrumental:
            _prog(15.0, "demucs_separating_vocals")
            with self.rm.acquire_gpu("demucs"):
                sep = self.demucs.separate(
                    str(src),
                    str(work_dir / "stems"),
                    model="htdemucs",
                    two_stems="vocals",
                    segment=self.rm.hardware_profile["demucs"].get("segment_seconds"),
                )
            stems = sep.get("stems") or {}
            if stems.get("vocals"):
                vocal_in = Path(stems["vocals"])
            if stems.get("no_vocals"):
                instrumental_path = Path(stems["no_vocals"])

        _prog(50.0, "rvc_converting_vocals")
        converted_vocals = work_dir / "converted_vocals.wav"
        with self.rm.acquire_gpu("rvc"):
            self.rvc.convert(
                model_path=ckpt,
                input_path=str(vocal_in),
                output_path=str(converted_vocals),
                index_path=vp.get("rvc_index_path") or None,
                pitch=pitch_shift,
                f0_method=f0_method,
                index_rate=index_rate,
                rms_mix_rate=rms_mix_rate,
                protect=protect,
            )

        stems["converted_vocals"] = str(converted_vocals)
        final_out = work_dir / f"{src.stem}_rvc_{vp['name'].replace(' ', '_')}.{output_format}"

        _prog(85.0, "mixing_and_mastering")
        if instrumental_path and instrumental_path.is_file():
            mixed_tmp = work_dir / "mixed_premaster.wav"
            AudioProcessor.apply_edit_operations(
                converted_vocals,
                [
                    {
                        "type": "mix",
                        "other_path": str(instrumental_path),
                        "main_gain_db": vocal_gain_db,
                        "other_gain_db": instrumental_gain_db,
                    }
                ],
                mixed_tmp,
                output_format="wav",
            )
            analysis = AudioProcessor.master_audio(mixed_tmp, final_out, preset="streaming", output_format=output_format)
        else:
            analysis = AudioProcessor.master_audio(converted_vocals, final_out, preset="voiceover", output_format=output_format)

        _prog(100.0, "completed")
        return {
            "output_path": analysis["output_path"],
            "stems": stems,
            "analysis": analysis,
            "waveform_peaks": analysis["waveform_peaks"],
        }
