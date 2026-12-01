#!/usr/bin/env python3
"""Hardware inspection and GPU VRAM tier detection for Magic AI Audio Studio."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


STUDIO_ROOT = Path(__file__).resolve().parent


def _run_cmd(cmd: List[str], timeout: int = 10) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return 1, "", str(exc)


def detect_os_and_cpu() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_cores_logical": os.cpu_count() or 1,
        "cpu_cores_physical": None,
        "cpu_name": platform.processor() or "Unknown CPU",
        "ram_total_gb": 0.0,
        "ram_free_gb": 0.0,
    }
    try:
        import psutil

        vm = psutil.virtual_memory()
        info["ram_total_gb"] = round(vm.total / (1024**3), 2)
        info["ram_free_gb"] = round(vm.available / (1024**3), 2)
        info["cpu_cores_physical"] = psutil.cpu_count(logical=False)
    except ImportError:
        if platform.system() == "Windows":
            rc, out, _ = _run_cmd(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "$os = Get-CimInstance Win32_OperatingSystem; "
                    "$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1; "
                    "@{name=$cpu.Name; phys=$cpu.NumberOfCores; total=$os.TotalVisibleMemorySize; free=$os.FreePhysicalMemory} | ConvertTo-Json -Compress",
                ],
                timeout=10,
            )
            if rc == 0 and out:
                try:
                    data = json.loads(out)
                    info["cpu_name"] = str(data.get("name") or info["cpu_name"]).strip()
                    info["cpu_cores_physical"] = data.get("phys")
                    info["ram_total_gb"] = round(float(data.get("total", 0)) / (1024**2), 2)
                    info["ram_free_gb"] = round(float(data.get("free", 0)) / (1024**2), 2)
                except (ValueError, TypeError):
                    pass
    return info


def detect_nvidia_gpus() -> Dict[str, Any]:
    """Query NVIDIA GPUs via nvidia-smi without requiring PyTorch."""
    gpus: List[Dict[str, Any]] = []
    driver_version: Optional[str] = None
    cuda_version: Optional[str] = None

    rc, out, err = _run_cmd(
        [
            "nvidia-smi",
            "--query-gpu=index,name,memory.total,memory.free,memory.used,driver_version,temperature.gpu,utilization.gpu",
            "--format=csv,noheader,nounits",
        ]
    )
    if rc == 0 and out:
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 6:
                continue
            try:
                total_mb = float(parts[2])
                free_mb = float(parts[3])
                used_mb = float(parts[4])
            except ValueError:
                total_mb = free_mb = used_mb = 0.0
            temp_c: Optional[float] = None
            util_pct: Optional[float] = None
            if len(parts) >= 7:
                try:
                    temp_c = float(parts[6])
                except ValueError:
                    temp_c = None
            if len(parts) >= 8:
                try:
                    util_pct = float(parts[7])
                except ValueError:
                    util_pct = None

            driver_version = parts[5] or driver_version
            gpus.append(
                {
                    "index": int(parts[0]) if parts[0].isdigit() else len(gpus),
                    "name": parts[1],
                    "vram_total_mb": total_mb,
                    "vram_free_mb": free_mb,
                    "vram_used_mb": used_mb,
                    "vram_total_gb": round(total_mb / 1024.0, 2),
                    "vram_free_gb": round(free_mb / 1024.0, 2),
                    "driver_version": parts[5],
                    "temperature_c": temp_c,
                    "utilization_pct": util_pct,
                }
            )

    # Parse CUDA Driver API version reported in nvidia-smi header
    rc_smi, out_smi, _ = _run_cmd(["nvidia-smi"])
    if rc_smi == 0 and out_smi:
        for line in out_smi.splitlines():
            if "CUDA Version:" in line:
                segment = line.split("CUDA Version:", 1)[1].strip()
                cuda_version = segment.split()[0] if segment else None
                break

    return {
        "has_nvidia_gpu": len(gpus) > 0,
        "gpus": gpus,
        "primary_gpu": gpus[0] if gpus else None,
        "driver_version": driver_version,
        "cuda_driver_version": cuda_version,
        "nvidia_smi_error": None if gpus else (err or "nvidia-smi not available"),
    }


def detect_disks(studio_root: Path = STUDIO_ROOT) -> Dict[str, Any]:
    studio_usage = shutil.disk_usage(str(studio_root))
    disks: Dict[str, Any] = {
        "studio_drive": os.path.splitdrive(str(studio_root))[0] or str(studio_root),
        "studio_free_gb": round(studio_usage.free / (1024**3), 2),
        "studio_total_gb": round(studio_usage.total / (1024**3), 2),
        "studio_used_gb": round(studio_usage.used / (1024**3), 2),
    }
    sys_drive = os.environ.get("SystemDrive", "C:") + "\\"
    if os.path.exists(sys_drive):
        sys_usage = shutil.disk_usage(sys_drive)
        disks["system_drive"] = sys_drive.rstrip("\\")
        disks["system_free_gb"] = round(sys_usage.free / (1024**3), 2)
        disks["system_total_gb"] = round(sys_usage.total / (1024**3), 2)
    return disks


def compute_hardware_profile(gpu_info: Dict[str, Any], sys_info: Dict[str, Any]) -> Dict[str, Any]:
    primary = gpu_info.get("primary_gpu")
    vram_gb = float(primary["vram_total_gb"]) if primary else 0.0
    ram_gb = float(sys_info.get("ram_total_gb") or 0.0)

    if not primary or vram_gb <= 0:
        tier = "cpu_only"
        ace_tier = "cpu"
        offload = True
        int8 = False
        lm_enabled = False
        whisper_device = "cpu"
        whisper_compute = "int8"
        rvc_fp16 = False
    elif vram_gb <= 4.5:
        tier = "tier_1_ultra_low_vram"
        ace_tier = "tier1"
        offload = True
        int8 = True
        lm_enabled = False
        whisper_device = "cuda"
        whisper_compute = "int8"
        rvc_fp16 = True
    elif vram_gb <= 6.5:
        tier = "tier_2_low_vram_6gb"
        ace_tier = "tier2"
        offload = True
        int8 = True
        lm_enabled = False
        whisper_device = "cuda"
        whisper_compute = "int8_float16"
        rvc_fp16 = True
    elif vram_gb <= 8.5:
        tier = "tier_3_entry_8gb"
        ace_tier = "tier3"
        offload = True
        int8 = True
        lm_enabled = True
        whisper_device = "cuda"
        whisper_compute = "float16"
        rvc_fp16 = True
    elif vram_gb <= 16.5:
        tier = "tier_5_mid_16gb"
        ace_tier = "tier5"
        offload = vram_gb < 15.5
        int8 = True
        lm_enabled = True
        whisper_device = "cuda"
        whisper_compute = "float16"
        rvc_fp16 = True
    else:
        tier = "tier_6_high_vram"
        ace_tier = "tier6b"
        offload = False
        int8 = False
        lm_enabled = True
        whisper_device = "cuda"
        whisper_compute = "float16"
        rvc_fp16 = True

    warnings: List[str] = []
    if primary and vram_gb < 8.0:
        warnings.append(
            f"Detected {vram_gb:.2f} GB VRAM ({primary['name']}). "
            "Sequential model loading, INT8 quantization, and CPU offloading are enabled automatically."
        )
    if ram_gb and ram_gb < 16.5:
        warnings.append(
            f"Detected {ram_gb:.2f} GB system RAM. Keep only one heavy model loaded at a time and unload Ollama before audio inference."
        )

    return {
        "tier": tier,
        "vram_gb": vram_gb,
        "ram_gb": ram_gb,
        "sequential_gpu_only": True,
        "max_concurrent_gpu_jobs": 1,
        "ace_step": {
            "tier": ace_tier,
            "recommended_dit": "acestep-v15-turbo",
            "offload_to_cpu": offload,
            "offload_dit_to_cpu": vram_gb <= 8.5,
            "quantization": "int8_weight_only" if int8 else None,
            "init_llm": lm_enabled,
            "lm_model": "acestep-5Hz-lm-0.6B" if lm_enabled else None,
            "lm_backend": "pt" if vram_gb <= 8.5 else "vllm",
            "max_duration_seconds": 360 if vram_gb <= 4.5 else 480,
            "max_batch_size": 1 if vram_gb <= 6.5 else 2,
        },
        "chatterbox": {
            "device": "cuda" if primary and vram_gb >= 3.5 else "cpu",
            "default_model": "multilingual_v3",
        },
        "rvc": {
            "device": "cuda:0" if primary and vram_gb >= 3.0 else "cpu",
            "is_half": rvc_fp16,
            "f0_method": "rmvpe",
            "train_batch_size_recommended": 4 if vram_gb <= 6.5 else 8,
        },
        "demucs": {
            "device": "cuda" if primary and vram_gb >= 3.0 else "cpu",
            "default_model": "htdemucs",
            "segment_seconds": 7 if vram_gb <= 6.5 else None,
        },
        "whisper": {
            "device": whisper_device,
            "compute_type": whisper_compute,
            "default_model": "small",
        },
        "warnings": warnings,
    }


def collect_hardware_report(studio_root: Path = STUDIO_ROOT) -> Dict[str, Any]:
    sys_info = detect_os_and_cpu()
    gpu_info = detect_nvidia_gpus()
    disks = detect_disks(studio_root)
    profile = compute_hardware_profile(gpu_info, sys_info)

    if disks.get("system_free_gb") is not None and disks["system_free_gb"] < 20.0:
        profile["warnings"].append(
            f"System drive {disks.get('system_drive')} has only {disks['system_free_gb']} GB free. "
            f"All model caches and environments are directed to {disks['studio_drive']}."
        )

    return {
        "system": sys_info,
        "gpu": gpu_info,
        "disks": disks,
        "recommended_profile": profile,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect hardware for Magic AI Audio Studio.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    parser.add_argument("--save", type=str, default=None, help="Optional path to save report JSON.")
    args = parser.parse_args()

    report = collect_hardware_report()
    if args.save:
        out_path = Path(args.save)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    sys_i = report["system"]
    gpu_i = report["gpu"]
    disks = report["disks"]
    prof = report["recommended_profile"]

    print("=== Magic AI Audio Studio Hardware Check ===")
    print(f"OS       : {sys_i['system']} {sys_i['release']} ({sys_i['version']}) [{sys_i['machine']}]")
    print(f"CPU      : {sys_i['cpu_name']} ({sys_i['cpu_cores_physical']}P / {sys_i['cpu_cores_logical']}L)")
    print(f"RAM      : {sys_i['ram_total_gb']} GB total | {sys_i['ram_free_gb']} GB available")
    if gpu_i["primary_gpu"]:
        g = gpu_i["primary_gpu"]
        print(
            f"GPU      : {g['name']} | {g['vram_total_gb']} GB VRAM ({g['vram_free_gb']} GB free) "
            f"| Driver {g['driver_version']} | CUDA {gpu_i['cuda_driver_version']}"
        )
    else:
        print(f"GPU      : None detected ({gpu_i.get('nvidia_smi_error')})")
    print(f"Disk     : Studio {disks['studio_drive']} {disks['studio_free_gb']} GB free / {disks['studio_total_gb']} GB total")
    if "system_free_gb" in disks:
        print(f"Sys Disk : {disks['system_drive']} {disks['system_free_gb']} GB free / {disks['system_total_gb']} GB total")
    print(f"Profile  : {prof['tier']} (ACE-Step {prof['ace_step']['tier']}, offload={prof['ace_step']['offload_to_cpu']}, int8={bool(prof['ace_step']['quantization'])})")
    for w in prof["warnings"]:
        print(f"[WARN] {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
