"""Isolated RVC v2 worker for RMVPE singing/speech conversion and custom voice training."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Dict, List


def _sync_rvc_assets(models_assets_dir: Path, rvc_repo_dir: Path) -> None:
    """Ensure RVC repository assets/ and logs/mute match downloaded Magic Studio model weights."""
    repo_assets = rvc_repo_dir / "assets"
    repo_assets.mkdir(parents=True, exist_ok=True)

    # 1. hubert_base directory
    src_hubert = models_assets_dir / "hubert_base"
    dst_hubert = repo_assets / "hubert_base"
    if src_hubert.is_dir():
        dst_hubert.mkdir(parents=True, exist_ok=True)
        for f in src_hubert.iterdir():
            if f.is_file() and not (dst_hubert / f.name).exists():
                shutil.copy2(f, dst_hubert / f.name)

    # 2. rmvpe.pt
    dst_rmvpe_dir = repo_assets / "rmvpe"
    dst_rmvpe_dir.mkdir(parents=True, exist_ok=True)
    for cand in (models_assets_dir / "rmvpe.pt", models_assets_dir / "rmvpe" / "rmvpe.pt"):
        if cand.is_file() and not (dst_rmvpe_dir / "rmvpe.pt").is_file():
            shutil.copy2(cand, dst_rmvpe_dir / "rmvpe.pt")

    # 3. pretrained_v2
    src_p2 = models_assets_dir / "pretrained_v2"
    dst_p2 = repo_assets / "pretrained_v2"
    if src_p2.is_dir():
        dst_p2.mkdir(parents=True, exist_ok=True)
        for f in src_p2.iterdir():
            if f.is_file() and not (dst_p2 / f.name).exists():
                shutil.copy2(f, dst_p2 / f.name)

    # 4. mute.zip -> logs/mute
    mute_zip = models_assets_dir / "mute.zip"
    logs_dir = rvc_repo_dir / "logs"
    mute_dir = logs_dir / "mute"
    if mute_zip.is_file() and not mute_dir.is_dir():
        logs_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(mute_zip, "r") as zf:
            zf.extractall(logs_dir)


def _run_cmd(cmd: List[str], cwd: Path, env: Dict[str, str]) -> str:
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{out[-2000:]}")
    return out


def _build_rvc_config_and_filelist(rvc_repo_dir: Path, exp_name: str, sr_tag: str = "40k", has_f0: bool = True, version: str = "v2") -> None:
    exp_dir = rvc_repo_dir / "logs" / exp_name
    gt_wavs_dir = exp_dir / "0_gt_wavs"
    feat_dir = exp_dir / ("3_feature768" if version == "v2" else "3_feature256")
    f0_dir = exp_dir / "2a_f0"
    f0nsf_dir = exp_dir / "2b-f0nsf"

    gt_names = {p.stem for p in gt_wavs_dir.glob("*.wav")}
    feat_names = {p.stem for p in feat_dir.glob("*.npy")}
    names = gt_names & feat_names
    if has_f0:
        f0_names = {p.name[:-8] for p in f0_dir.glob("*.wav.npy")}
        f0nsf_names = {p.name[:-8] for p in f0nsf_dir.glob("*.wav.npy")}
        names = names & f0_names & f0nsf_names

    if not names:
        raise RuntimeError(f"No valid preprocessed training segments found in {exp_dir}")

    lines: List[str] = []
    for name in sorted(names):
        if has_f0:
            lines.append(
                f"{str(gt_wavs_dir / (name + '.wav')).replace('\\', '\\\\')}|"
                f"{str(feat_dir / (name + '.npy')).replace('\\', '\\\\')}|"
                f"{str(f0_dir / (name + '.wav.npy')).replace('\\', '\\\\')}|"
                f"{str(f0nsf_dir / (name + '.wav.npy')).replace('\\', '\\\\')}|0"
            )
        else:
            lines.append(
                f"{str(gt_wavs_dir / (name + '.wav')).replace('\\', '\\\\')}|"
                f"{str(feat_dir / (name + '.npy')).replace('\\', '\\\\')}|0"
            )

    mute_dir = rvc_repo_dir / "logs" / "mute"
    fea_dim = 768 if version == "v2" else 256
    if (mute_dir / "0_gt_wavs" / f"mute{sr_tag}.wav").is_file():
        for _ in range(2):
            if has_f0:
                lines.append(
                    f"{mute_dir}/0_gt_wavs/mute{sr_tag}.wav|{mute_dir}/3_feature{fea_dim}/mute.npy|"
                    f"{mute_dir}/2a_f0/mute.wav.npy|{mute_dir}/2b-f0nsf/mute.wav.npy|0"
                )
            else:
                lines.append(f"{mute_dir}/0_gt_wavs/mute{sr_tag}.wav|{mute_dir}/3_feature{fea_dim}/mute.npy|0")

    (exp_dir / "filelist.txt").write_text("\n".join(lines), encoding="utf-8")

    cfg_src = rvc_repo_dir / "configs" / ("v1" if version == "v1" or sr_tag == "40k" else "v2") / f"{sr_tag}.json"
    cfg_dst = exp_dir / "config.json"
    if cfg_src.is_file() and not cfg_dst.is_file():
        shutil.copy2(cfg_src, cfg_dst)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    args = parser.parse_args()

    req = json.loads(Path(args.request).read_text(encoding="utf-8"))
    res_path = Path(args.response)

    try:
        import torch

        rvc_repo = Path(req["repo_dir"]).resolve()
        models_assets = Path(req["models_assets_dir"]).resolve()
        _sync_rvc_assets(models_assets, rvc_repo)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(rvc_repo)
        env["rmvpe_root"] = str(rvc_repo / "assets" / "rmvpe")
        env["outside_index_root"] = str(rvc_repo / "assets" / "indices")
        env["RVC_CUDA_GRAPH"] = "0"
        env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

        action = req.get("action", "convert")
        if action == "convert":
            cmd = [
                sys.executable,
                "-m",
                "infer.cli",
                "--model",
                req["model_path"],
                "--input",
                req["input_path"],
                "--output",
                req["output_path"],
                "--pitch",
                str(int(req.get("pitch", 0))),
                "--f0-method",
                req.get("f0_method", "rmvpe"),
                "--index-rate",
                str(float(req.get("index_rate", 0.75))) if req.get("index_path") else "0",
                "--rms-mix-rate",
                str(float(req.get("rms_mix_rate", 0.5))),
                "--protect",
                str(float(req.get("protect", 0.33))),
                "--format",
                req.get("output_format", "wav"),
                "--overwrite",
            ]
            if req.get("index_path") and Path(req["index_path"]).is_file():
                cmd.extend(["--index", req["index_path"]])

            _run_cmd(cmd, cwd=rvc_repo, env=env)
            out_p = Path(req["output_path"])
            if not out_p.is_file():
                raise RuntimeError(f"RVC output file not produced: {out_p}")
            res_path.write_text(json.dumps({"ok": True, "output_path": str(out_p)}, indent=2), encoding="utf-8")
            return 0

        # Train RVC v2 singing/speech voice model
        exp_name = req["exp_name"]
        sr = int(req.get("sample_rate", 40000))
        sr_tag = {32000: "32k", 40000: "40k", 48000: "48k"}.get(sr, "40k")
        epochs = int(req.get("epochs", 20))
        save_every = min(epochs, max(1, int(req.get("save_every_epoch", 5))))
        batch_size = int(req.get("batch_size", 4))
        f0_method = req.get("f0_method", "rmvpe")
        has_cuda = torch.cuda.is_available() and req.get("device") != "cpu"

        out_dir = Path(req["output_dir"]).resolve()
        dataset_stage = out_dir / "dataset_input"
        dataset_stage.mkdir(parents=True, exist_ok=True)
        for idx, fstr in enumerate(req["audio_files"]):
            fp = Path(fstr)
            if fp.is_file():
                shutil.copy2(fp, dataset_stage / f"{idx:03d}_{fp.name}")

        exp_dir = rvc_repo / "logs" / exp_name
        exp_dir.mkdir(parents=True, exist_ok=True)

        # 1. Preprocess (run as module so rvc_repo/train/train.py does not shadow package 'train')
        _run_cmd(
            [sys.executable, "-m", "train.preprocess", str(dataset_stage), str(sr), "1", str(exp_dir), "True", "3.7"],
            cwd=rvc_repo,
            env=env,
        )

        # 2. Extract F0
        if has_cuda and f0_method == "rmvpe":
            _run_cmd(
                [sys.executable, "-m", "train.dataset.extract_f0", "cuda", "1", "0", "0", str(exp_dir), "True"],
                cwd=rvc_repo,
                env=env,
            )
        else:
            _run_cmd(
                [sys.executable, "-m", "train.dataset.extract_f0", "cpu", str(exp_dir), "1", f0_method],
                cwd=rvc_repo,
                env=env,
            )

        # 3. Extract HuBERT features
        _run_cmd(
            [
                sys.executable,
                "-m",
                "train.dataset.extract_hubert_feature",
                "cuda" if has_cuda else "cpu",
                "1",
                "0",
                "0" if has_cuda else str(exp_dir),
                *(
                    [str(exp_dir), "v2", "True"]
                    if has_cuda
                    else ["v2", "False"]
                ),
            ],
            cwd=rvc_repo,
            env=env,
        )

        # 4. Filelist & Config
        _build_rvc_config_and_filelist(rvc_repo, exp_name=exp_name, sr_tag=sr_tag, has_f0=True, version="v2")

        # 5. Train (with automatic CUDA OOM batch=1 / CPU fallback)
        pg = f"assets/pretrained_v2/f0G{sr_tag}.pth"
        pd = f"assets/pretrained_v2/f0D{sr_tag}.pth"
        train_wrapper = Path(__file__).resolve().parent / "train_wrapper.py"

        def _build_train_cmd(bs_val: int, use_gpu: bool) -> List[str]:
            cmd = [
                sys.executable,
                str(train_wrapper),
                "-e",
                exp_name,
                "-sr",
                sr_tag,
                "-f0",
                "1",
                "-bs",
                str(bs_val),
                "-te",
                str(epochs),
                "-se",
                str(save_every),
                "-l",
                "1",
                "-c",
                "0",
                "-sw",
                "1",
                "-v",
                "v2",
            ]
            if use_gpu:
                cmd.extend(["-g", "0"])
            if (rvc_repo / pg).is_file():
                cmd.extend(["-pg", pg])
            if (rvc_repo / pd).is_file():
                cmd.extend(["-pd", pd])
            return cmd

        try:
            train_out = _run_cmd(_build_train_cmd(batch_size, has_cuda), cwd=rvc_repo, env=env)
        except RuntimeError as exc:
            err_l = str(exc).lower()
            if has_cuda and ("cuda out of memory" in err_l or "outofmemoryerror" in err_l):
                if batch_size > 1:
                    try:
                        train_out = _run_cmd(_build_train_cmd(1, True), cwd=rvc_repo, env=env)
                    except RuntimeError as exc2:
                        err_l2 = str(exc2).lower()
                        if "cuda out of memory" in err_l2 or "outofmemoryerror" in err_l2:
                            train_out = _run_cmd(_build_train_cmd(1, False), cwd=rvc_repo, env=env)
                        else:
                            raise
                else:
                    train_out = _run_cmd(_build_train_cmd(1, False), cwd=rvc_repo, env=env)
            else:
                raise

        # 6. Train FAISS index
        _run_cmd(
            [sys.executable, "-m", "train.train_index", exp_name, "v2", str(rvc_repo / "assets" / "indices"), "1", "auto"],
            cwd=rvc_repo,
            env=env,
        )

        # Locate exported .pth in assets/weights and .index
        weights_dir = rvc_repo / "assets" / "weights"
        pths = sorted(weights_dir.glob(f"{exp_name}*.pth"), key=lambda p: p.stat().st_mtime)
        if not pths:
            raise RuntimeError("RVC training completed but no final .pth weight was exported.")
        latest_pth = pths[-1]
        dst_pth = out_dir / f"{exp_name}.pth"
        shutil.copy2(latest_pth, dst_pth)

        idxs = sorted(exp_dir.glob("added_*.index"), key=lambda p: p.stat().st_mtime)
        dst_idx = ""
        if idxs:
            target_idx = out_dir / idxs[-1].name
            shutil.copy2(idxs[-1], target_idx)
            dst_idx = str(target_idx)

        # Extract final loss metric if logged
        loss_matches = re.findall(r"loss_gen=([0-9.]+)|loss_tot=([0-9.]+)", train_out)
        res_path.write_text(
            json.dumps(
                {
                    "ok": True,
                    "checkpoint_path": str(dst_pth),
                    "index_path": dst_idx,
                    "total_steps": epochs,
                    "metrics": {"loss_matches": len(loss_matches)},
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
