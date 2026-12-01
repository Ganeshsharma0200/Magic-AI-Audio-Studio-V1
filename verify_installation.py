#!/usr/bin/env python3
"""Verify environments, dependencies, CUDA visibility, cloned repos, and downloaded models."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from download_manager.manager import DownloadManager
from environment_check import collect_environment_report
from hardware_check import collect_hardware_report


ENV_IMPORTS: Dict[str, str] = {
    "backend": "import fastapi, uvicorn, pydantic, librosa, soundfile, scipy, pyloudnorm; print('backend ok')",
    "ace_step": "import torch, transformers, diffusers, peft, acestep; print('ace_step ok cuda=' + str(torch.cuda.is_available()))",
    "chatterbox": "import torch, chatterbox.mtl_tts, chatterbox.tts_turbo, chatterbox.vc; print('chatterbox ok cuda=' + str(torch.cuda.is_available()))",
    "rvc": "import torch, faiss, parselmouth, torchfcpe; print('rvc ok cuda=' + str(torch.cuda.is_available()))",
    "demucs": "import torch, demucs.separate; print('demucs ok cuda=' + str(torch.cuda.is_available()))",
    "whisper": "import faster_whisper, ctranslate2; print('whisper ok cuda_devs=' + str(ctranslate2.get_cuda_device_count()))",
}


def verify_env_imports(envs_report: Dict[str, Any]) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    for env_name, code in ENV_IMPORTS.items():
        info = envs_report.get(env_name, {})
        py_path = info.get("python_path")
        if not py_path:
            results[env_name] = {"ok": False, "detail": "python_missing"}
            continue
        try:
            proc = subprocess.run(
                [py_path, "-c", code],
                capture_output=True,
                text=True,
                timeout=600,
                encoding="utf-8",
                errors="replace",
            )
            out = (proc.stdout or proc.stderr or "").strip()
            results[env_name] = {"ok": proc.returncode == 0, "detail": out.splitlines()[-1] if out else f"rc={proc.returncode}"}
        except Exception as exc:
            results[env_name] = {"ok": False, "detail": str(exc)}
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Magic AI Audio Studio installation.")
    parser.add_argument("--mode", default="recommended", choices=["minimal", "recommended", "full", "custom"])
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    hw = collect_hardware_report(STUDIO_ROOT)
    env = collect_environment_report(STUDIO_ROOT)
    import_checks = verify_env_imports(env["environments"])

    dm = DownloadManager(STUDIO_ROOT)
    reg = dm.load_registry()
    mode_models = reg.get("install_modes", {}).get(args.mode, {}).get("models", [])
    model_checks = [dm.check_model_status(mid) for mid in mode_models]

    all_envs_ok = all(v["ok"] for k, v in import_checks.items() if k != "backend" or env["environments"]["backend"]["exists"])
    required_envs_ready = all(import_checks.get(e, {}).get("ok", False) for e in ("backend", "ace_step", "chatterbox", "rvc", "demucs", "whisper"))
    models_ready = all(m["verified"] for m in model_checks) if mode_models else True

    summary = {
        "hardware": hw,
        "environment": env,
        "import_checks": import_checks,
        "model_checks": model_checks,
        "required_envs_ready": required_envs_ready,
        "models_ready": models_ready,
        "overall_ready": required_envs_ready and models_ready and env["ready_for_build"],
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print("=== Verification Summary ===")
        for env_name, res in import_checks.items():
            badge = "PASS" if res["ok"] else "FAIL"
            print(f"Env   [{badge:4s}] {env_name:12s} -> {res['detail']}")
        for m in model_checks:
            badge = "PASS" if m["verified"] else ("PART" if m["partial"] else "MISS")
            print(f"Model [{badge:4s}] {m['id']}")
        print(f"Overall Ready: {summary['overall_ready']}")

    return 0 if summary["overall_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
