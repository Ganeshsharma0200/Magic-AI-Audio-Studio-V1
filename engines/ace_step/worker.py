"""Isolated ACE-Step 1.5 music generation worker."""

from __future__ import annotations

import argparse
import json
import os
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
        repo_dir = Path(req["repo_dir"]).resolve()
        ckpt_dir = Path(req["checkpoints_dir"]).resolve()
        os.environ["ACESTEP_CHECKPOINTS_DIR"] = str(ckpt_dir)
        os.environ["TORCHAUDIO_USE_BACKEND"] = "ffmpeg"

        if str(repo_dir) not in sys.path:
            sys.path.insert(0, str(repo_dir))

        import torch
        from acestep.handler import AceStepHandler
        from acestep.inference import GenerationConfig, GenerationParams, generate_music

        device = req.get("device") or ("cuda" if torch.cuda.is_available() else "cpu")
        config_path = req.get("model_variant") or "acestep-v15-turbo"
        offload_to_cpu = bool(req.get("offload_to_cpu", True))
        offload_dit_to_cpu = bool(req.get("offload_dit_to_cpu", True))
        quantization = req.get("quantization")
        if device == "cpu":
            quantization = None
            offload_to_cpu = False
            offload_dit_to_cpu = False

        dit_handler = AceStepHandler()
        # Keep compile_model=False on Windows unless explicitly requested to avoid MSVC/Triton compile stalls
        compile_model = bool(req.get("compile_model", False))
        status_msg, ok = dit_handler.initialize_service(
            project_root=str(repo_dir),
            config_path=config_path,
            device=device,
            use_flash_attention=False,
            compile_model=compile_model,
            offload_to_cpu=offload_to_cpu,
            offload_dit_to_cpu=offload_dit_to_cpu,
            quantization=quantization,
            use_mlx_dit=False,
        )
        if not ok:
            # Retry without quantization if torchao fails on current setup
            if quantization is not None:
                status_msg, ok = dit_handler.initialize_service(
                    project_root=str(repo_dir),
                    config_path=config_path,
                    device=device,
                    use_flash_attention=False,
                    compile_model=False,
                    offload_to_cpu=True,
                    offload_dit_to_cpu=True,
                    quantization=None,
                    use_mlx_dit=False,
                )
            if not ok:
                raise RuntimeError(f"ACE-Step initialize_service failed: {status_msg}")

        lora_path = req.get("lora_path")
        if lora_path and Path(lora_path).exists():
            dit_handler.load_lora(str(Path(lora_path).resolve()))
            dit_handler.set_use_lora(True)
            dit_handler.set_lora_scale(float(req.get("lora_scale", 1.0)))

        llm_handler = None
        thinking = bool(req.get("thinking", False))
        if thinking and req.get("lm_model_path"):
            from acestep.llm_inference import LLMHandler

            llm_handler = LLMHandler()
            llm_msg, llm_ok = llm_handler.initialize(
                checkpoint_dir=str(ckpt_dir),
                lm_model_path=req["lm_model_path"],
                backend=req.get("lm_backend", "pt"),
                device=device,
                offload_to_cpu=offload_to_cpu,
            )
            if not llm_ok:
                llm_handler = None
                thinking = False

        seed_val = int(req.get("seed", -1))
        use_random_seed = seed_val < 0

        params = GenerationParams(
            task_type=req.get("task_type", "text2music"),
            caption=req.get("caption", ""),
            lyrics=req.get("lyrics", ""),
            instrumental=bool(req.get("instrumental", False)),
            vocal_language=req.get("vocal_language", "hi") or "unknown",
            bpm=req.get("bpm"),
            keyscale=req.get("key_scale", "") or "",
            timesignature=req.get("time_signature", "") or "",
            duration=float(req.get("duration_sec", 60.0)),
            inference_steps=int(req.get("inference_steps", 8)),
            guidance_scale=float(req.get("guidance_scale", 7.0)),
            seed=seed_val,
            reference_audio=req.get("reference_audio_path") or None,
            src_audio=req.get("src_audio_path") or None,
            thinking=thinking,
            use_cot_metas=thinking,
            use_cot_caption=thinking,
            use_cot_language=thinking,
        )

        out_dir = Path(req["output_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        config = GenerationConfig(
            batch_size=int(req.get("batch_size", 1)),
            use_random_seed=use_random_seed,
            seeds=None if use_random_seed else [seed_val],
            audio_format="wav",
        )

        result = generate_music(dit_handler, llm_handler, params, config, save_dir=str(out_dir))
        if not result.success or not result.audios:
            raise RuntimeError(result.error or result.status_message or "ACE-Step returned no audio")

        first = result.audios[0]
        audio_path = first.get("path") or ""
        if not audio_path or not Path(audio_path).is_file():
            raise RuntimeError(f"Generated file missing on disk: {audio_path}")

        res_path.write_text(
            json.dumps(
                {
                    "ok": True,
                    "output_path": str(Path(audio_path).resolve()),
                    "all_outputs": [a.get("path") for a in result.audios if a.get("path")],
                    "seed": (first.get("params") or {}).get("seed", seed_val),
                    "status_message": result.status_message,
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
