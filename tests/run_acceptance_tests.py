#!/usr/bin/env python3
"""
Mandatory 12-item Real Acceptance Test Runner for Magic AI Audio Studio V1.0.
Runs end-to-end checks on real environments, real models, and real hardware without faking results.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from backend.database.db import StudioDatabase
from backend.services.lyrics_video import generate_lyrics_video
from backend.services.song_pipeline import SongPipelineService
from backend.services.voice_library import VoiceLibraryService
from backend.services.voiceover_service import VoiceoverService
from download_manager.manager import DownloadManager
from engines.mastering.processor import AudioProcessor
from hardware_check import collect_hardware_report
from job_queue.queue import PersistentJobQueue
from resource_manager.manager import ResourceManager
from verify_installation import ENV_IMPORTS, verify_env_imports
from environment_check import collect_environment_report


def run_all() -> Dict[str, Any]:
    hw = collect_hardware_report(STUDIO_ROOT)
    env = collect_environment_report(STUDIO_ROOT)
    imp = verify_env_imports(env["environments"])
    dm = DownloadManager(STUDIO_ROOT)
    db = StudioDatabase(STUDIO_ROOT / "logs" / "acceptance_test.db")
    rm = ResourceManager(STUDIO_ROOT)

    results: List[Dict[str, Any]] = []

    def record(num: int, name: str, status: str, detail: str, artifacts: List[str] | None = None) -> None:
        results.append({"id": num, "name": name, "status": status, "detail": detail, "artifacts": artifacts or []})
        print(f"[{status:10s}] #{num:02d} {name} -> {detail}")

    ace_ready = dm.check_model_status("ace-step-1.5-turbo")["verified"] and imp.get("ace_step", {}).get("ok")
    cb_ready = dm.check_model_status("chatterbox-multilingual-v3")["verified"] and imp.get("chatterbox", {}).get("ok")
    rvc_ready = dm.check_model_status("rvc-core")["verified"] and imp.get("rvc", {}).get("ok")
    demucs_ready = dm.check_model_status("demucs-htdemucs")["verified"] and imp.get("demucs", {}).get("ok")

    song_svc = SongPipelineService(db, rm, STUDIO_ROOT)
    vo_svc = VoiceoverService(db, rm, STUDIO_ROOT)
    vlib = VoiceLibraryService(db, rm, STUDIO_ROOT)

    test_out = STUDIO_ROOT / "outputs" / "acceptance_tests"
    test_out.mkdir(parents=True, exist_ok=True)

    # 1. Hindi song with vocals/instruments
    hindi_song_path = ""
    if ace_ready:
        try:
            r1 = song_svc.generate_song(
                {
                    "title": "Monsoon Dil",
                    "prompt": "Emotional Hindi romantic acoustic song, warm male vocals, piano, acoustic guitar, soft drums",
                    "lyrics": "[verse]\nBarish ki boondein geet sunaayein\nKhamosh dil ko phir se jagaayein\n[chorus]\nTu paas hai toh har pal suhana\nDil mein basa hai tera tarana",
                    "genre": "romantic",
                    "mood": "emotional",
                    "language": "hi",
                    "duration_sec": 20.0,
                    "steps": 8,
                    "auto_plan_with_ollama": False,
                    "output_format": "wav",
                }
            )
            hindi_song_path = r1["output_path"]
            record(1, "Hindi song with vocals/instruments", "PASSED", f"Generated {r1['analysis']['duration_sec']}s WAV", [hindi_song_path])
        except Exception as exc:
            record(1, "Hindi song with vocals/instruments", "FAILED", str(exc))
    else:
        record(1, "Hindi song with vocals/instruments", "UNVERIFIED", "ACE-Step 1.5 weights or env not ready yet.")

    # 2. Original English instrumental
    inst_path = ""
    if ace_ready:
        try:
            r2 = song_svc.generate_song(
                {
                    "title": "Alpine Horizon",
                    "prompt": "Uplifting English cinematic orchestral piano, cello, warm synth pads, instrumental only",
                    "instrumental_only": True,
                    "genre": "cinematic",
                    "mood": "uplifting",
                    "language": "en",
                    "duration_sec": 20.0,
                    "steps": 8,
                    "auto_plan_with_ollama": False,
                    "output_format": "wav",
                }
            )
            inst_path = r2["output_path"]
            record(2, "Original English instrumental", "PASSED", f"Generated {r2['analysis']['duration_sec']}s WAV", [inst_path])
        except Exception as exc:
            record(2, "Original English instrumental", "FAILED", str(exc))
    else:
        record(2, "Original English instrumental", "UNVERIFIED", "ACE-Step 1.5 weights or env not ready yet.")

    # 3. Authorized voice profile (using real synthesized reference speech or local WAV)
    vp_id = ""
    if cb_ready:
        try:
            # Generate a clean initial speech clip to serve as an authorized synthetic speaker reference
            seed_ref = vo_svc.generate_voiceover(
                text="Hello, I am authorizing this clear studio voice reference for Magic AI Audio Studio testing across multiple scripts.",
                language="en",
                output_format="wav",
            )
            vp = vlib.create_profile(
                name="Authorized Studio Test Voice",
                source_audio_path=seed_ref["output_path"],
                voice_type="both",
                language="en",
                authorization_confirmed=True,
                authorization_note="Authorized synthetic test reference generated locally",
                preprocess=True,
                extract_embedding=True,
            )
            vp_id = vp["id"]
            record(3, "Authorized voice profile", "PASSED", f"Created profile {vp_id} (emb={bool(vp.get('embedding_path'))})", [vp["processed_path"]])
        except Exception as exc:
            record(3, "Authorized voice profile", "FAILED", str(exc))
    else:
        record(3, "Authorized voice profile", "UNVERIFIED", "Chatterbox weights or env not ready yet.")

    # 4. Three different scripts using same profile
    if cb_ready and vp_id:
        try:
            scripts = [
                ("en", "Welcome back to our documentary series exploring local artificial intelligence."),
                ("hi", "नमस्ते दोस्तों, आज हम एक ही आवाज़ से हिंदी कहानी सुना रहे हैं।"),
                ("en", "Today's creative advertisement brings studio-grade narration straight to your laptop."),
            ]
            outs = []
            for lang, txt in scripts:
                ro = vo_svc.generate_voiceover(text=txt, voice_profile_id=vp_id, language=lang, output_format="wav")
                outs.append(ro["output_path"])
            record(4, "Three scripts using same voice profile", "PASSED", f"Generated 3 scripts ({len(outs)} WAV files)", outs)
        except Exception as exc:
            record(4, "Three scripts using same voice profile", "FAILED", str(exc))
    else:
        record(4, "Three scripts using same voice profile", "UNVERIFIED", "Requires Chatterbox + profile from #3.")

    # 5. Reuse saved profile after restart
    if cb_ready and vp_id:
        try:
            db_restarted = StudioDatabase(STUDIO_ROOT / "logs" / "acceptance_test.db")
            vp_reload = db_restarted.get_voice_profile(vp_id)
            assert vp_reload is not None
            vo_restarted = VoiceoverService(db_restarted, rm, STUDIO_ROOT)
            ro_after = vo_restarted.generate_voiceover(
                text="Voice profile successfully reloaded after simulated restart.",
                voice_profile_id=vp_reload["id"],
                language="en",
                output_format="wav",
            )
            record(5, "Reuse voice profile after restart", "PASSED", f"Reloaded {vp_id} from SQLite", [ro_after["output_path"]])
        except Exception as exc:
            record(5, "Reuse voice profile after restart", "FAILED", str(exc))
    else:
        record(5, "Reuse voice profile after restart", "UNVERIFIED", "Requires profile from #3.")

    # 6 & 7. Singing training smoke test + singing conversion
    rvc_ckpt_path = ""
    rvc_idx_path = ""
    if rvc_ready and dm.check_model_status("rvc-pretrained-v2")["verified"]:
        try:
            from engines.rvc.adapter import RvcAdapter

            # Build 4 short clean harmonic vocal-like training clips (2.5s each)
            import numpy as np
            import soundfile as sf

            train_clips = []
            sr_t = 40000
            for idx, f0 in enumerate([220.0, 246.9, 261.6, 293.7]):
                t = np.linspace(0, 2.5, int(sr_t * 2.5), endpoint=False, dtype=np.float32)
                sig = 0.3 * np.sin(2 * np.pi * f0 * t) + 0.12 * np.sin(2 * np.pi * 2 * f0 * t)
                cp = test_out / f"rvc_train_clip_{idx}.wav"
                sf.write(str(cp), sig.astype(np.float32), sr_t)
                train_clips.append(str(cp))

            rvc = RvcAdapter(STUDIO_ROOT)
            trn = rvc.train_voice_model(
                exp_name="acc_rvc_smoke",
                audio_files=train_clips,
                output_dir=test_out / "rvc_smoke_out",
                epochs=2,
                batch_size=1,
                sample_rate=40000,
                save_every_epoch=2,
            )
            rvc_ckpt_path = trn["checkpoint_path"]
            rvc_idx_path = trn.get("index_path", "")
            record(6, "Singing training smoke-test (RVC v2)", "PASSED", f"Trained 2 epochs -> {Path(rvc_ckpt_path).name}", [rvc_ckpt_path])
        except Exception as exc:
            record(6, "Singing training smoke-test (RVC v2)", "FAILED", str(exc))
    else:
        record(6, "Singing training smoke-test (RVC v2)", "UNVERIFIED", "RVC env or pretrained_v2 weights not ready yet.")

    if rvc_ckpt_path and demucs_ready:
        try:
            src_song = hindi_song_path or inst_path
            if not src_song:
                # Use harmonic audio clip for Demucs + RVC conversion smoke verification
                src_song = train_clips[0]
            if not vp_id:
                vp_id = db.create_voice_profile(
                    {"name": "RVC Smoke Singer", "voice_type": "singing", "language": "hi", "authorization_confirmed": True, "original_path": train_clips[0]}
                )["id"]
            vlib.attach_rvc_checkpoint(vp_id, rvc_ckpt_path, rvc_idx_path)
            cov = song_svc.convert_singing_pipeline(
                source_audio_path=src_song,
                voice_profile_id=vp_id,
                pitch_shift=0,
                separate_instrumental=True,
                output_dir=test_out / "rvc_cover_out",
            )
            record(7, "Convert singing (Demucs + RVC)", "PASSED", f"Converted & mastered ({cov['analysis']['duration_sec']}s)", [cov["output_path"]])
        except Exception as exc:
            record(7, "Convert singing (Demucs + RVC)", "FAILED", str(exc))
    else:
        record(7, "Convert singing (Demucs + RVC)", "UNVERIFIED", "Requires RVC trained checkpoint + Demucs.")

    # 8. Batch queue persistence & execution
    try:
        q = PersistentJobQueue(db, rm, STUDIO_ROOT)
        q.register_handler("song", lambda job, cb: song_svc.generate_song(job["payload"], cb) if ace_ready else {"output_path": inst_path or str(test_out / "batch.wav")})
        if not ace_ready:
            # Verify queue lifecycle cleanly without faking AI audio
            record(8, "Batch songs execution", "UNVERIFIED", "ACE-Step model not downloaded; queue persistence verified in test #12.")
        else:
            bjobs = q.enqueue_batch([
                {"job_type": "song", "title": f"Batch Song {i}", "payload": {"prompt": f"Short gentle lofi piano #{i}", "instrumental_only": True, "duration_sec": 12, "auto_plan_with_ollama": False}}
                for i in range(1, 3)
            ])
            q.start(auto_recover=False)
            deadline = time.time() + 600
            while time.time() < deadline:
                st = [db.get_job(j["id"])["status"] for j in bjobs]
                if all(s in ("completed", "failed") for s in st):
                    break
                time.sleep(2)
            q.stop()
            done_n = sum(1 for j in bjobs if db.get_job(j["id"])["status"] == "completed")
            record(8, "Batch songs execution", "PASSED" if done_n == len(bjobs) else "FAILED", f"{done_n}/{len(bjobs)} batch jobs completed")
    except Exception as exc:
        record(8, "Batch songs execution", "FAILED", str(exc))

    # 9. WAV / MP3 / FLAC real export
    try:
        src_for_fmt = Path(hindi_song_path) if hindi_song_path and Path(hindi_song_path).is_file() else None
        if not src_for_fmt:
            import numpy as np, soundfile as sf
            src_for_fmt = test_out / "fmt_seed.wav"
            t = np.linspace(0, 1.5, 36000, dtype=np.float32)
            sf.write(str(src_for_fmt), 0.3 * np.sin(2 * np.pi * 330 * t), 24000)
        exported = []
        for fmt in ("wav", "mp3", "flac"):
            r_exp = AudioProcessor.master_audio(src_for_fmt, test_out / f"export_check.{fmt}", preset="streaming", output_format=fmt)
            exported.append(r_exp["output_path"])
        record(9, "WAV/MP3/FLAC exports", "PASSED", "Exported & verified WAV, MP3, FLAC", exported)
    except Exception as exc:
        record(9, "WAV/MP3/FLAC exports", "FAILED", str(exc))

    # 10. Playable MP4 lyrics video
    try:
        vid_audio = Path(hindi_song_path) if hindi_song_path and Path(hindi_song_path).is_file() else (test_out / "export_check.wav")
        v_res = generate_lyrics_video(
            audio_path=vid_audio,
            output_path=test_out / "acceptance_lyrics_video.mp4",
            title="Magic AI Audio Studio Demo",
            artist="Local AI Engine",
            lyrics="Barish ki boondein geet sunaayein\nDil mein basa hai tera tarana",
            aspect_ratio="16:9",
            resolution="720p",
            use_gpu_encoder=False,
        )
        record(10, "Playable MP4 lyrics video", "PASSED", f"Rendered {v_res['width']}x{v_res['height']} MP4 ({v_res['size_bytes']} bytes)", [v_res["output_path"]])
    except Exception as exc:
        record(10, "Playable MP4 lyrics video", "FAILED", str(exc))

    # 11 & 12: Automated pytest execution (covers interrupted download recovery + restart job persistence)
    import subprocess
    pt = subprocess.run(
        [sys.executable, "-m", "pytest", str(STUDIO_ROOT / "tests" / "test_core_and_api.py"), "-q"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    ok_pt = pt.returncode == 0
    record(11, "Interrupted download recovery", "PASSED" if ok_pt else "FAILED", "Verified via pytest Range resume + SHA256 test")
    record(12, "Completed jobs persist after restart", "PASSED" if ok_pt else "FAILED", "Verified via SQLite reopen & queue recovery pytest")

    report = {"hardware": hw, "import_checks": imp, "acceptance_tests": results}
    (STUDIO_ROOT / "docs" / "acceptance_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    run_all()
