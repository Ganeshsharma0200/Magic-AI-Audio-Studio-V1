"""Isolated Faster-Whisper transcription worker."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _register_windows_nvidia_dlls() -> None:
    """Expose pip-installed nvidia-cublas-cu12 / nvidia-cudnn-cu12 DLLs inside isolated venv on Windows."""
    if sys.platform != "win32":
        return
    nvidia_root = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not nvidia_root.is_dir():
        return
    bin_dirs = [str(p) for p in nvidia_root.glob("*/bin") if p.is_dir()]
    if not bin_dirs:
        return
    os.environ["PATH"] = os.pathsep.join(bin_dirs) + os.pathsep + os.environ.get("PATH", "")
    for b in bin_dirs:
        try:
            os.add_dll_directory(b)
        except (OSError, AttributeError):
            pass


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    args = parser.parse_args()

    req = json.loads(Path(args.request).read_text(encoding="utf-8"))
    res_path = Path(args.response)

    try:
        _register_windows_nvidia_dlls()
        import ctranslate2
        from faster_whisper import WhisperModel

        audio_path = req["audio_path"]
        model_path_or_size = req.get("model_path") or req.get("model_size") or "small"
        device = req.get("device") or ("cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu")
        compute_type = req.get("compute_type") or ("int8_float16" if device == "cuda" else "int8")
        language = req.get("language") or None
        word_timestamps = bool(req.get("word_timestamps", True))
        beam_size = int(req.get("beam_size", 5))

        def _run_transcribe(dev: str, ctype: str):
            mdl = WhisperModel(model_path_or_size, device=dev, compute_type=ctype)
            segs_it, tr_info = mdl.transcribe(
                audio_path,
                language=language,
                beam_size=beam_size,
                word_timestamps=word_timestamps,
                vad_filter=True,
            )
            return list(segs_it), tr_info

        try:
            segments_list, info = _run_transcribe(device, compute_type)
        except Exception as gpu_exc:
            if device != "cpu":
                device = "cpu"
                compute_type = "int8"
                segments_list, info = _run_transcribe("cpu", "int8")
            else:
                raise gpu_exc

        segments = []
        full_text_parts = []
        srt_lines = []
        for idx, seg in enumerate(segments_list, start=1):
            text = seg.text.strip()
            full_text_parts.append(text)
            words = []
            if word_timestamps and seg.words:
                words = [
                    {"word": w.word, "start": round(float(w.start), 3), "end": round(float(w.end), 3), "prob": round(float(w.probability), 3)}
                    for w in seg.words
                ]
            segments.append(
                {
                    "id": idx,
                    "start": round(float(seg.start), 3),
                    "end": round(float(seg.end), 3),
                    "text": text,
                    "words": words,
                }
            )
            srt_lines.append(f"{idx}\n{_format_srt_ts(seg.start)} --> {_format_srt_ts(seg.end)}\n{text}\n")

        srt_text = "\n".join(srt_lines)
        srt_path = req.get("srt_output_path")
        if srt_path:
            Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
            Path(srt_path).write_text(srt_text, encoding="utf-8")

        res_path.write_text(
            json.dumps(
                {
                    "ok": True,
                    "language": info.language,
                    "language_probability": round(float(info.language_probability), 4),
                    "duration": round(float(info.duration), 3),
                    "device_used": device,
                    "compute_type": compute_type,
                    "text": " ".join(full_text_parts).strip(),
                    "segments": segments,
                    "srt": srt_text,
                    "srt_path": srt_path or "",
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
