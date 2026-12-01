"""Authorized Dataset Manager: bulk import, quality/duplicate checks, auto-segmentation, Whisper transcription, and HF/CSV/JSON export."""

from __future__ import annotations

import csv
import hashlib
import json
import random
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import numpy as np

from backend.database.db import StudioDatabase
from engines.mastering.processor import AudioProcessor
from engines.whisper.adapter import WhisperAdapter
from resource_manager.manager import ResourceManager


SUPPORTED_AUDIO = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".opus"}


class DatasetManagerService:
    def __init__(self, db: StudioDatabase, rm: ResourceManager, studio_root: Path) -> None:
        self.db = db
        self.rm = rm
        self.studio_root = Path(studio_root).resolve()
        self.datasets_root = self.studio_root / "datasets"
        self.datasets_root.mkdir(parents=True, exist_ok=True)
        self.whisper = WhisperAdapter(self.studio_root)

    def create_dataset(
        self,
        name: str,
        kind: str = "singing",
        language: str = "hi",
        license_text: str = "Authorized Personal / Custom",
        provenance: str = "User-authorized local recordings",
        folder_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        did = f"ds_{uuid.uuid4().hex[:10]}"
        ds_dir = Path(folder_path).resolve() if folder_path else (self.datasets_root / did)
        ds_dir.mkdir(parents=True, exist_ok=True)
        ds = self.db.create_dataset(
            {
                "id": did,
                "name": name,
                "kind": kind,
                "language": language,
                "license": license_text,
                "provenance": provenance,
                "folder_path": str(ds_dir),
            }
        )
        if folder_path and Path(folder_path).is_dir():
            self.import_folder(did, Path(folder_path))
            ds = self.db.get_dataset(did) or ds
        return ds

    @staticmethod
    def _file_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(1024 * 1024):
                h.update(chunk)
        return h.hexdigest()

    def import_folder(self, dataset_id: str, source_folder: Path, copy_files: bool = True) -> Dict[str, Any]:
        ds = self.db.get_dataset(dataset_id)
        if not ds:
            raise FileNotFoundError(f"Dataset not found: {dataset_id}")
        src_dir = Path(source_folder).resolve()
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Source folder not found: {src_dir}")

        ds_dir = Path(ds["folder_path"])
        raw_dir = ds_dir / "audio"
        raw_dir.mkdir(parents=True, exist_ok=True)

        existing_hashes = set()
        for existing in self.db.list_dataset_items(dataset_id):
            p = Path(existing["file_path"])
            if p.is_file():
                existing_hashes.add(self._file_sha256(p))

        imported = 0
        duplicates = 0
        corrupted = 0
        for fpath in sorted(src_dir.rglob("*")):
            if not fpath.is_file() or fpath.suffix.lower() not in SUPPORTED_AUDIO:
                continue
            fhash = self._file_sha256(fpath)
            if fhash in existing_hashes:
                duplicates += 1
                continue
            existing_hashes.add(fhash)

            dest = (raw_dir / fpath.name) if copy_files and fpath.parent != raw_dir else fpath
            if copy_files and fpath.resolve() != dest.resolve():
                if dest.exists():
                    dest = raw_dir / f"{fpath.stem}_{uuid.uuid4().hex[:6]}{fpath.suffix}"
                shutil.copy2(fpath, dest)

            try:
                analysis = AudioProcessor.analyze_audio(dest)
            except Exception as exc:
                corrupted += 1
                self.db.add_dataset_item(
                    dataset_id,
                    {
                        "file_path": str(dest),
                        "duration_sec": 0.0,
                        "sample_rate": 0,
                        "quality_flags": {"corrupted": True, "error": str(exc)},
                        "approved": False,
                    },
                )
                continue

            # Match sibling .txt transcript if present
            txt_sidecar = fpath.with_suffix(".txt")
            transcript = txt_sidecar.read_text(encoding="utf-8").strip() if txt_sidecar.is_file() else ""

            flags = {
                "clipped": analysis["clipped_samples"] > 20,
                "high_silence": analysis["voiced_ratio"] < 0.25,
                "warnings": analysis["quality_warnings"],
                "sha256": fhash,
            }
            self.db.add_dataset_item(
                dataset_id,
                {
                    "file_path": str(dest),
                    "transcript": transcript,
                    "duration_sec": analysis["duration_sec"],
                    "sample_rate": analysis["sample_rate"],
                    "quality_flags": flags,
                    "approved": True,
                },
            )
            imported += 1

        stats = self.recompute_stats(dataset_id)
        return {"imported": imported, "duplicates_skipped": duplicates, "corrupted": corrupted, "stats": stats}

    def recompute_stats(self, dataset_id: str) -> Dict[str, Any]:
        items = self.db.list_dataset_items(dataset_id)
        total_dur = sum(float(i.get("duration_sec") or 0.0) for i in items)
        approved = sum(1 for i in items if i.get("approved"))
        transcribed = sum(1 for i in items if (i.get("transcript") or "").strip())
        flagged = sum(
            1
            for i in items
            if (i.get("quality_flags") or {}).get("corrupted")
            or (i.get("quality_flags") or {}).get("clipped")
            or (i.get("quality_flags") or {}).get("high_silence")
        )
        stats = {
            "total_items": len(items),
            "approved_items": approved,
            "transcribed_items": transcribed,
            "flagged_items": flagged,
            "total_duration_sec": round(total_dur, 2),
        }
        self.db.update_dataset_stats(dataset_id, stats)
        return stats

    def segment_dataset_audio(self, dataset_id: str, max_chunk_sec: float = 12.0, min_chunk_sec: float = 1.5) -> Dict[str, Any]:
        ds = self.db.get_dataset(dataset_id)
        if not ds:
            raise FileNotFoundError(f"Dataset not found: {dataset_id}")
        seg_dir = Path(ds["folder_path"]) / "segmented"
        seg_dir.mkdir(parents=True, exist_ok=True)
        items = self.db.list_dataset_items(dataset_id)
        created = 0

        for item in items:
            p = Path(item["file_path"])
            if not p.is_file() or float(item.get("duration_sec") or 0.0) <= max_chunk_sec:
                continue
            y, sr = AudioProcessor.load_audio(p, mono=True)
            mono = y[0]
            intervals = librosa.effects.split(mono, top_db=34)
            for idx, (st, en) in enumerate(intervals):
                cursor = st
                max_n = int(max_chunk_sec * sr)
                min_n = int(min_chunk_sec * sr)
                while cursor < en:
                    sub_end = min(en, cursor + max_n)
                    if sub_end - cursor >= min_n:
                        out_p = seg_dir / f"{p.stem}_seg{idx}_{cursor}.wav"
                        AudioProcessor.save_audio(mono[cursor:sub_end], sr, out_p, "wav")
                        info = AudioProcessor.analyze_audio(out_p)
                        self.db.add_dataset_item(
                            dataset_id,
                            {
                                "file_path": str(out_p),
                                "duration_sec": info["duration_sec"],
                                "sample_rate": info["sample_rate"],
                                "quality_flags": {"segmented_from": str(p)},
                                "approved": True,
                            },
                        )
                        created += 1
                    cursor = sub_end
        stats = self.recompute_stats(dataset_id)
        return {"segments_created": created, "stats": stats}

    def auto_transcribe_dataset(self, dataset_id: str, model_size: str = "small") -> Dict[str, Any]:
        ds = self.db.get_dataset(dataset_id)
        if not ds:
            raise FileNotFoundError(f"Dataset not found: {dataset_id}")
        items = self.db.list_dataset_items(dataset_id)
        updated = 0
        with self.rm.acquire_gpu("whisper"):
            for item in items:
                if (item.get("transcript") or "").strip():
                    continue
                if not item.get("approved") or not Path(item["file_path"]).is_file():
                    continue
                tr = self.whisper.transcribe(
                    item["file_path"],
                    model_size=model_size,
                    language=ds.get("language") or None,
                    word_timestamps=False,
                )
                txt = (tr.get("text") or "").strip()
                if txt:
                    self.db.update_dataset_item(item["id"], transcript=txt)
                    updated += 1
        stats = self.recompute_stats(dataset_id)
        return {"transcribed": updated, "stats": stats}

    def apply_splits(
        self, dataset_id: str, train_ratio: float = 0.85, val_ratio: float = 0.10, seed: int = 42
    ) -> Dict[str, int]:
        items = [i for i in self.db.list_dataset_items(dataset_id) if i.get("approved")]
        rng = random.Random(seed)
        rng.shuffle(items)
        n = len(items)
        n_train = int(round(n * train_ratio))
        n_val = int(round(n * val_ratio))
        counts = {"train": 0, "val": 0, "test": 0}
        for idx, item in enumerate(items):
            if idx < n_train:
                sp = "train"
            elif idx < n_train + n_val:
                sp = "val"
            else:
                sp = "test"
            self.db.update_dataset_item(item["id"], split=sp)
            counts[sp] += 1
        return counts

    def export_dataset(self, dataset_id: str, fmt: str = "huggingface") -> Path:
        ds = self.db.get_dataset(dataset_id)
        if not ds:
            raise FileNotFoundError(f"Dataset not found: {dataset_id}")
        ds_dir = Path(ds["folder_path"])
        export_dir = ds_dir / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        items = [i for i in self.db.list_dataset_items(dataset_id) if i.get("approved")]

        if fmt == "csv":
            out_path = export_dir / f"{ds['name']}_metadata.csv"
            with open(out_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["id", "file_path", "transcript", "duration_sec", "sample_rate", "split"])
                for it in items:
                    w.writerow([it["id"], it["file_path"], it.get("transcript", ""), it["duration_sec"], it["sample_rate"], it["split"]])
            return out_path

        if fmt == "json":
            out_path = export_dir / f"{ds['name']}_dataset.json"
            out_path.write_text(
                json.dumps({"dataset": ds, "items": items}, indent=2),
                encoding="utf-8",
            )
            return out_path

        # HuggingFace dataset folder format (metadata.jsonl + README.md dataset card)
        hf_dir = export_dir / "hf_dataset"
        hf_dir.mkdir(parents=True, exist_ok=True)
        meta_path = hf_dir / "metadata.jsonl"
        with open(meta_path, "w", encoding="utf-8") as f:
            for it in items:
                row = {
                    "file_name": Path(it["file_path"]).name,
                    "audio_path": it["file_path"],
                    "text": it.get("transcript", ""),
                    "duration_sec": it["duration_sec"],
                    "sample_rate": it["sample_rate"],
                    "split": it["split"],
                    "language": ds.get("language", "hi"),
                }
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        card = hf_dir / "README.md"
        card.write_text(
            f"---\nlicense: other\n---\n# {ds['name']}\n\n- Kind: {ds['kind']}\n- License: {ds['license']}\n- Provenance: {ds['provenance']}\n",
            encoding="utf-8",
        )
        return meta_path
