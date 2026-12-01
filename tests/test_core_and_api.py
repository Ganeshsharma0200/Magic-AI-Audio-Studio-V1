"""Comprehensive automated test suite for Magic AI Audio Studio backend, DSP, queue, downloader, video, and API."""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from backend.database.db import StudioDatabase
from backend.main import create_app
from backend.services.lyrics_video import generate_lyrics_video
from download_manager.manager import DownloadManager
from engines.mastering.processor import AudioProcessor
from hardware_check import collect_hardware_report, compute_hardware_profile
from job_queue.queue import PersistentJobQueue
from resource_manager.manager import ResourceManager, is_cuda_oom_error


def _make_test_wav(path: Path, freq: float = 220.0, duration_sec: float = 2.0, sr: int = 24000) -> Path:
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False, dtype=np.float32)
    # Harmonic tone with slow amplitude modulation so VAD / LUFS / pitch detect cleanly
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 2.0 * t)
    wav = (0.35 * env * (np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * freq * 2 * t))).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), wav, sr)
    return path


def test_hardware_tiers_and_detection():
    report = collect_hardware_report(STUDIO_ROOT)
    assert "system" in report and "gpu" in report and "recommended_profile" in report
    prof6 = compute_hardware_profile({"primary_gpu": {"name": "RTX 4050", "vram_total_gb": 6.0}}, {"ram_total_gb": 16.0})
    assert prof6["tier"] == "tier_2_low_vram_6gb"
    assert prof6["ace_step"]["offload_to_cpu"] is True
    assert prof6["ace_step"]["quantization"] == "int8_weight_only"
    assert prof6["max_concurrent_gpu_jobs"] == 1


def test_interrupted_download_resume_and_checksum(tmp_path: Path):
    # Prepare fake studio root with minimal registry & HTTP range server
    payload_bytes = (b"MAGIC_AUDIO_STUDIO_WEIGHT_CHUNK_" * 4096)  # ~128 KB
    src_dir = tmp_path / "srv"
    src_dir.mkdir()
    src_file = src_dir / "weights.bin"
    src_file.write_bytes(payload_bytes)
    expected_sha = DownloadManager.compute_sha256(src_file)

    class RangeHandler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path):
            return str(src_dir / Path(path).name)

        def do_GET(self):
            range_hdr = self.headers.get("Range")
            if range_hdr and range_hdr.startswith("bytes="):
                start = int(range_hdr.split("=", 1)[1].split("-")[0])
                chunk = payload_bytes[start:]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{len(payload_bytes)-1}/{len(payload_bytes)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload_bytes)))
            self.end_headers()
            self.wfile.write(payload_bytes)

        def log_message(self, *args):
            pass

    studio_tmp = tmp_path / "studio"
    studio_tmp.mkdir()
    shutil.copy2(STUDIO_ROOT / "model_registry.json", studio_tmp / "model_registry.json")
    dm = DownloadManager(studio_tmp)

    dest = studio_tmp / "models" / "test_weights.bin"
    part = Path(f"{dest}.part")
    part.parent.mkdir(parents=True, exist_ok=True)
    # Simulate interrupted download at 35%
    split_at = len(payload_bytes) // 3
    part.write_bytes(payload_bytes[:split_at])

    with socketserver.TCPServer(("127.0.0.1", 0), RangeHandler) as httpd:
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            out = dm.download_url_resumable(
                url=f"http://127.0.0.1:{port}/weights.bin",
                dest_path=dest,
                model_id="test-model",
                expected_size=len(payload_bytes),
                expected_sha256=expected_sha,
            )
        finally:
            httpd.shutdown()

    assert out.is_file()
    assert not part.exists()
    assert out.read_bytes() == payload_bytes


def test_audio_dsp_edit_master_and_export_formats(tmp_path: Path):
    src_wav = _make_test_wav(tmp_path / "input.wav", freq=261.6, duration_sec=2.5)
    preproc = tmp_path / "proc.wav"
    rep = AudioProcessor.preprocess_voice_reference(src_wav, preproc, target_sr=24000)
    assert rep["duration_sec"] > 0.5
    assert rep["sample_rate"] == 24000

    for fmt in ("wav", "mp3", "flac"):
        out_p = tmp_path / f"edited.{fmt}"
        ed = AudioProcessor.apply_edit_operations(
            src_wav,
            [
                {"type": "trim", "start_sec": 0.1, "end_sec": 2.0},
                {"type": "fade", "fade_in_ms": 50, "fade_out_ms": 50},
                {"type": "gain", "gain_db": -1.5},
            ],
            out_p,
            output_format=fmt,
        )
        assert Path(ed["output_path"]).is_file()
        assert Path(ed["output_path"]).stat().st_size > 1000

    mastered = AudioProcessor.master_audio(src_wav, tmp_path / "mastered.wav", preset="bhajan", output_format="wav")
    assert Path(mastered["output_path"]).is_file()
    assert mastered["peak_db"] <= -0.8


def test_lyrics_video_mp4_generation(tmp_path: Path):
    audio = _make_test_wav(tmp_path / "song.wav", duration_sec=3.0)
    mp4_out = tmp_path / "lyrics_video.mp4"
    res = generate_lyrics_video(
        audio_path=audio,
        output_path=mp4_out,
        title="Test Song",
        artist="Magic Studio",
        lyrics="Line one of test song\nLine two with highlights",
        aspect_ratio="16:9",
        resolution="720p",
        show_waveform=True,
        use_gpu_encoder=False,
    )
    assert Path(res["output_path"]).is_file()
    assert res["size_bytes"] > 5000
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", res["output_path"]],
        capture_output=True,
        text=True,
        check=True,
    )
    streams = [s["codec_type"] for s in json.loads(probe.stdout)["streams"]]
    assert "video" in streams and "audio" in streams


def test_database_persistence_and_job_queue_recovery(tmp_path: Path):
    db_file = tmp_path / "studio.db"
    db = StudioDatabase(db_file)
    vp = db.create_voice_profile(
        {
            "name": "Persistent Singer",
            "voice_type": "both",
            "language": "hi",
            "authorization_confirmed": True,
            "original_path": str(tmp_path / "ref.wav"),
        }
    )
    # Simulate running job at crash time + completed job
    j_crash = db.create_job({"job_type": "song", "title": "Crash Job", "payload": {"x": 1}, "status": "running"})
    j_done = db.create_job({"job_type": "song", "title": "Done Job", "payload": {"x": 2}, "status": "completed"})

    # Re-open DB (restart simulation)
    db2 = StudioDatabase(db_file)
    rm = ResourceManager(STUDIO_ROOT)
    q = PersistentJobQueue(db2, rm, tmp_path)

    # Batch enqueue 12 jobs
    batch = q.enqueue_batch([{"job_type": "noop", "title": f"Batch {i}", "payload": {"i": i}, "resource_class": "cpu_light"} for i in range(12)])
    assert len(batch) == 12

    recovered = q.recover_interrupted_jobs()
    assert j_crash["id"] in recovered
    assert db2.get_job(j_crash["id"])["status"] == "queued"
    assert db2.get_job(j_done["id"])["status"] == "completed"
    assert db2.get_voice_profile(vp["id"])["name"] == "Persistent Singer"
    assert is_cuda_oom_error("torch.OutOfMemoryError: CUDA out of memory.")


def test_fastapi_endpoints_and_security(tmp_path: Path):
    # Copy required config/registry files into isolated temp studio root
    for rel in ("model_registry.json",):
        shutil.copy2(STUDIO_ROOT / rel, tmp_path / rel)
    (tmp_path / "config").mkdir()
    shutil.copy2(STUDIO_ROOT / "config" / "studio_defaults.json", tmp_path / "config" / "studio_defaults.json")
    (tmp_path / "training" / "notebooks").mkdir(parents=True)

    app = create_app(start_queue=False, studio_root=tmp_path)
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/models").status_code == 200
    assert client.get("/api/projects").status_code == 200

    # Safe path check blocks arbitrary host path
    resp_forbidden = client.get("/api/files", params={"path": "C:/Windows/win.ini"})
    assert resp_forbidden.status_code == 403

    # Upload WAV and create authorized voice profile
    wav_path = _make_test_wav(tmp_path / "mic_sample.wav", duration_sec=2.0)
    with open(wav_path, "rb") as f:
        up = client.post("/api/uploads?category=voice_refs", files={"file": ("../evil_name.wav", f, "audio/wav")})
    assert up.status_code == 200
    uploaded_path = up.json()["file_path"]
    assert ".." not in Path(uploaded_path).name

    vp_resp = client.post(
        "/api/voices",
        json={
            "name": "API Voice",
            "voice_type": "both",
            "language": "hi",
            "authorization_confirmed": True,
            "source_audio_path": uploaded_path,
            "preprocess": True,
            "extract_chatterbox_embedding": False,
        },
    )
    assert vp_resp.status_code == 200
    vid = vp_resp.json()["id"]
    assert client.get("/api/voices").json()["voices"][0]["id"] == vid

    # Export and re-import voice ZIP
    exp = client.get(f"/api/voices/{vid}/export")
    assert exp.status_code == 200
    imp = client.post("/api/voices/import", files={"file": ("voice.zip", exp.content, "application/zip")})
    assert imp.status_code == 200
    assert len(client.get("/api/voices").json()["voices"]) == 2
