"""Isolated Demucs stem separation worker."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    args = parser.parse_args()

    req = json.loads(Path(args.request).read_text(encoding="utf-8"))
    res_path = Path(args.response)

    try:
        import torch

        audio_path = Path(req["audio_path"]).resolve()
        out_dir = Path(req["output_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        model_name = req.get("model") or "htdemucs"
        device = req.get("device") or ("cuda" if torch.cuda.is_available() else "cpu")
        segment = req.get("segment")
        shifts = int(req.get("shifts", 1))
        out_fmt = (req.get("output_format") or "wav").lower()

        cmd = [
            sys.executable,
            "-m",
            "demucs.separate",
            "-n",
            model_name,
            "-d",
            device,
            "--shifts",
            str(shifts),
            "-o",
            str(out_dir),
        ]
        if segment:
            cmd.extend(["--segment", str(int(segment))])
        if out_fmt == "mp3":
            cmd.append("--mp3")
        elif out_fmt == "flac":
            cmd.append("--flac")
        if req.get("two_stems"):
            cmd.extend(["--two-stems", str(req["two_stems"])])
        cmd.append(str(audio_path))

        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr or proc.stdout or f"Demucs exited with code {proc.returncode}")

        track_dir = out_dir / model_name / audio_path.stem
        stems = {}
        if track_dir.is_dir():
            for f in sorted(track_dir.iterdir()):
                if f.is_file():
                    stems[f.stem] = str(f.resolve())

        if not stems:
            raise RuntimeError(f"No separated stems found in {track_dir}")

        res_path.write_text(
            json.dumps(
                {
                    "ok": True,
                    "model": model_name,
                    "device_used": device,
                    "output_dir": str(track_dir),
                    "stems": stems,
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
