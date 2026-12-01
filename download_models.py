#!/usr/bin/env python3
"""CLI entrypoint for downloading, verifying, and managing Magic AI Audio Studio models."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

STUDIO_ROOT = Path(__file__).resolve().parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from download_manager.manager import DownloadManager, DownloadTaskState


def _print_progress(state: DownloadTaskState) -> None:
    eta = f"{state.eta_seconds:.0f}s" if state.eta_seconds is not None else "?"
    mb_done = state.downloaded_bytes / (1024 * 1024)
    mb_tot = state.total_bytes / (1024 * 1024)
    print(
        f"\r[{state.model_id}] {state.current_file}: {state.progress_pct:5.1f}% "
        f"({mb_done:.1f}/{mb_tot:.1f} MB) @ {state.speed_mb_s:.2f} MB/s ETA {eta}   ",
        end="",
        flush=True,
    )


def resolve_mode_models(dm: DownloadManager, mode: str, explicit_models: List[str]) -> List[str]:
    if explicit_models:
        return explicit_models
    reg = dm.load_registry()
    mode_cfg = reg.get("install_modes", {}).get(mode)
    if not mode_cfg:
        raise ValueError(f"Unknown mode '{mode}'. Choose minimal, recommended, full, or custom.")
    return list(mode_cfg.get("models", []))


def main() -> int:
    parser = argparse.ArgumentParser(description="Magic AI Audio Studio Model Download Manager")
    parser.add_argument("--mode", default="recommended", choices=["minimal", "recommended", "full", "custom"])
    parser.add_argument("--models", nargs="*", default=[], help="Explicit model IDs to download/check.")
    parser.add_argument("--models-dir", default=None, help="Custom directory for downloaded model weights.")
    parser.add_argument("--dry-run", action="store_true", help="Show models, licenses, and sizes without downloading.")
    parser.add_argument("--verify", action="store_true", help="Verify existing model downloads.")
    parser.add_argument("--force", action="store_true", help="Force clean re-download.")
    parser.add_argument("--delete", type=str, default=None, help="Delete a downloaded model by ID.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    dm = DownloadManager(STUDIO_ROOT, custom_models_dir=Path(args.models_dir) if args.models_dir else None)

    if args.delete:
        res = dm.delete_model(args.delete)
        print(json.dumps(res, indent=2) if args.json else f"Deleted {args.delete}: {res['removed_count']} paths removed.")
        return 0

    target_ids = resolve_mode_models(dm, args.mode, args.models)
    if args.verify:
        statuses = [dm.check_model_status(mid) for mid in target_ids]
        if args.json:
            print(json.dumps({"storage": dm.get_storage_stats(), "models": statuses}, indent=2))
        else:
            for st in statuses:
                badge = "VERIFIED" if st["verified"] else ("PARTIAL" if st["partial"] else "MISSING")
                print(f"[{badge:8s}] {st['id']} -> {st['target_dir']}")
                if st["missing_files"]:
                    print(f"           missing: {', '.join(st['missing_files'])}")
                if st["size_mismatches"]:
                    print(f"           mismatch: {st['size_mismatches']}")
        return 0 if all(s["verified"] for s in statuses) else 1

    if args.dry_run:
        plan = []
        total_gb = 0.0
        for mid in target_ids:
            entry = dm.get_model_entry(mid)
            total_gb += float(entry.get("expected_size_gb", 0.0))
            plan.append(
                {
                    "id": mid,
                    "name": entry["name"],
                    "expected_size_gb": entry.get("expected_size_gb", 0.0),
                    "license": entry.get("license"),
                    "commercial_use": entry.get("commercial_use", True),
                    "status": dm.check_model_status(mid)["verified"],
                }
            )
        storage = dm.get_storage_stats()
        if args.json:
            print(json.dumps({"total_estimated_gb": round(total_gb, 2), "storage": storage, "plan": plan}, indent=2))
        else:
            print(f"Download Plan ({args.mode}): ~{total_gb:.2f} GB | Free disk: {storage['drive_free_gb']} GB")
            for p in plan:
                mark = "INSTALLED" if p["status"] else "PENDING"
                nc = "" if p["commercial_use"] else " [NON-COMMERCIAL]"
                print(f" - [{mark:9s}] {p['id']} ({p['expected_size_gb']} GB) | License: {p['license']}{nc}")
        return 0

    failures = []
    for mid in target_ids:
        entry = dm.get_model_entry(mid)
        if not entry.get("commercial_use", True):
            print(f"[LICENSE NOTICE] {mid}: {entry.get('license_notes')}")
        print(f"==> Processing {mid} ({entry['name']})...")
        try:
            dm.download_model(mid, force_reinstall=args.force, progress_cb=None if args.json else _print_progress)
            if not args.json:
                print(f"\n[OK] Verified {mid}")
        except Exception as exc:
            if not args.json:
                print(f"\n[ERROR] {mid}: {exc}")
            failures.append({"id": mid, "error": str(exc)})

    if args.json:
        print(json.dumps({"completed": [m for m in target_ids if all(f["id"] != m for f in failures)], "failures": failures}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
