"""Persistent Voice Library management: preprocessing, embedding storage, export/import, and reuse."""

from __future__ import annotations

import json
import shutil
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from backend.database.db import StudioDatabase
from engines.chatterbox.adapter import ChatterboxAdapter
from engines.mastering.processor import AudioProcessor
from resource_manager.manager import ResourceManager


class VoiceLibraryService:
    """Handles persistent voice profiles (speech + singing) across restarts."""

    def __init__(self, db: StudioDatabase, rm: ResourceManager, studio_root: Path) -> None:
        self.db = db
        self.rm = rm
        self.studio_root = Path(studio_root).resolve()
        self.voices_root = self.studio_root / "voice_library"
        self.voices_root.mkdir(parents=True, exist_ok=True)
        self.chatterbox = ChatterboxAdapter(self.studio_root)

    def create_profile(
        self,
        name: str,
        source_audio_path: str,
        voice_type: str = "both",
        language: str = "hi",
        description: str = "",
        authorization_confirmed: bool = False,
        authorization_note: str = "",
        default_pitch: int = 0,
        preprocess: bool = True,
        extract_embedding: bool = True,
    ) -> Dict[str, Any]:
        if not authorization_confirmed:
            raise ValueError(
                "Authorization confirmation is required. Only clone voices you own or have explicit permission to use."
            )

        src = Path(source_audio_path).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Reference audio not found: {src}")

        vid = f"vp_{uuid.uuid4().hex[:10]}"
        profile_dir = self.voices_root / vid
        profile_dir.mkdir(parents=True, exist_ok=True)

        # Preserve original reference audio untouched
        orig_dest = profile_dir / f"original{src.suffix.lower() or '.wav'}"
        shutil.copy2(src, orig_dest)

        proc_dest = profile_dir / "processed_ref.wav"
        if preprocess:
            quality_report = AudioProcessor.preprocess_voice_reference(orig_dest, proc_dest, target_sr=24000)
        else:
            y, sr = AudioProcessor.load_audio(orig_dest, sr=24000, mono=True)
            AudioProcessor.save_audio(y, sr, proc_dest, output_format="wav")
            quality_report = AudioProcessor.analyze_audio(proc_dest)

        emb_dest = profile_dir / "chatterbox_conds.pt"
        embedding_path = ""
        emb_status = "skipped"
        if extract_embedding and voice_type in ("speech", "both"):
            try:
                with self.rm.acquire_gpu("chatterbox"):
                    self.chatterbox.extract_embedding(str(proc_dest), str(emb_dest))
                embedding_path = str(emb_dest)
                emb_status = "ready"
            except Exception as exc:
                emb_status = f"deferred: {exc}"

        compat = {
            "chatterbox_speech": True,
            "chatterbox_embedding": emb_status,
            "rvc_singing": "requires_rvc_checkpoint" if voice_type in ("singing", "both") else "speech_only",
        }

        profile = self.db.create_voice_profile(
            {
                "id": vid,
                "name": name,
                "voice_type": voice_type,
                "language": language,
                "description": description,
                "authorization_confirmed": True,
                "authorization_note": authorization_note or "Confirmed by studio operator",
                "original_path": str(orig_dest),
                "processed_path": str(proc_dest),
                "embedding_path": embedding_path,
                "default_pitch": default_pitch,
                "settings": {"exaggeration": 0.5, "cfg_weight": 0.5, "index_rate": 0.75},
                "quality_report": quality_report,
                "compatibility": compat,
            }
        )
        return profile

    def duplicate_profile(self, voice_id: str, new_name: Optional[str] = None) -> Dict[str, Any]:
        orig = self.db.get_voice_profile(voice_id)
        if not orig:
            raise FileNotFoundError(f"Voice profile not found: {voice_id}")
        new_id = f"vp_{uuid.uuid4().hex[:10]}"
        src_dir = self.voices_root / voice_id
        dst_dir = self.voices_root / new_id
        if src_dir.is_dir():
            shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
        else:
            dst_dir.mkdir(parents=True, exist_ok=True)

        def _remap(path_str: str) -> str:
            if not path_str:
                return ""
            p = Path(path_str)
            candidate = dst_dir / p.name
            return str(candidate) if candidate.is_file() else path_str

        return self.db.create_voice_profile(
            {
                "id": new_id,
                "name": new_name or f"{orig['name']} (Copy)",
                "voice_type": orig["voice_type"],
                "language": orig["language"],
                "description": orig["description"],
                "authorization_confirmed": bool(orig["authorization_confirmed"]),
                "authorization_note": orig.get("authorization_note", ""),
                "original_path": _remap(orig["original_path"]),
                "processed_path": _remap(orig.get("processed_path", "")),
                "embedding_path": _remap(orig.get("embedding_path", "")),
                "rvc_checkpoint_path": _remap(orig.get("rvc_checkpoint_path", "")),
                "rvc_index_path": _remap(orig.get("rvc_index_path", "")),
                "default_pitch": orig.get("default_pitch", 0),
                "settings": orig.get("settings", {}),
                "quality_report": orig.get("quality_report", {}),
                "compatibility": orig.get("compatibility", {}),
            }
        )

    def delete_profile(self, voice_id: str) -> bool:
        deleted = self.db.delete_voice_profile(voice_id)
        pdir = self.voices_root / voice_id
        if deleted and pdir.is_dir():
            shutil.rmtree(pdir, ignore_errors=True)
        return deleted

    def export_profile_zip(self, voice_id: str) -> Path:
        prof = self.db.get_voice_profile(voice_id)
        if not prof:
            raise FileNotFoundError(f"Voice profile not found: {voice_id}")
        out_dir = self.studio_root / "outputs" / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        zip_path = out_dir / f"voice_profile_{voice_id}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            manifest = dict(prof)
            for key in ("original_path", "processed_path", "embedding_path", "rvc_checkpoint_path", "rvc_index_path"):
                val = prof.get(key) or ""
                if val and Path(val).is_file():
                    p = Path(val)
                    zf.write(p, arcname=f"files/{p.name}")
                    manifest[f"{key}_rel"] = f"files/{p.name}"
            zf.writestr("voice_profile.json", json.dumps(manifest, indent=2))
        return zip_path

    def import_profile_zip(self, zip_path: Path) -> Dict[str, Any]:
        zip_path = Path(zip_path).resolve()
        new_id = f"vp_{uuid.uuid4().hex[:10]}"
        dest_dir = self.voices_root / new_id
        dest_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_path, "r") as zf:
            # Safe archive extraction (prevent zip-slip)
            for member in zf.infolist():
                target = (dest_dir / member.filename).resolve()
                if not str(target).startswith(str(dest_dir.resolve())):
                    raise ValueError(f"Unsafe zip member path rejected: {member.filename}")
            zf.extractall(dest_dir)

        meta_file = dest_dir / "voice_profile.json"
        if not meta_file.is_file():
            raise ValueError("Invalid voice profile archive: missing voice_profile.json")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))

        def _rel_or_empty(rel_key: str) -> str:
            rel = meta.get(rel_key)
            if not rel:
                return ""
            candidate = (dest_dir / rel).resolve()
            return str(candidate) if candidate.is_file() else ""

        return self.db.create_voice_profile(
            {
                "id": new_id,
                "name": meta.get("name", "Imported Voice"),
                "voice_type": meta.get("voice_type", "both"),
                "language": meta.get("language", "hi"),
                "description": meta.get("description", ""),
                "authorization_confirmed": bool(meta.get("authorization_confirmed", True)),
                "authorization_note": meta.get("authorization_note", "Imported profile"),
                "original_path": _rel_or_empty("original_path_rel"),
                "processed_path": _rel_or_empty("processed_path_rel"),
                "embedding_path": _rel_or_empty("embedding_path_rel"),
                "rvc_checkpoint_path": _rel_or_empty("rvc_checkpoint_path_rel"),
                "rvc_index_path": _rel_or_empty("rvc_index_path_rel"),
                "default_pitch": meta.get("default_pitch", 0),
                "settings": meta.get("settings", {}),
                "quality_report": meta.get("quality_report", {}),
                "compatibility": meta.get("compatibility", {}),
            }
        )

    def attach_rvc_checkpoint(self, voice_id: str, checkpoint_path: str, index_path: str = "") -> Dict[str, Any]:
        prof = self.db.get_voice_profile(voice_id)
        if not prof:
            raise FileNotFoundError(f"Voice profile not found: {voice_id}")
        pdir = self.voices_root / voice_id
        pdir.mkdir(parents=True, exist_ok=True)

        ckpt_src = Path(checkpoint_path).resolve()
        if not ckpt_src.is_file():
            raise FileNotFoundError(f"RVC checkpoint not found: {ckpt_src}")
        ckpt_dst = pdir / ckpt_src.name
        if ckpt_src != ckpt_dst:
            shutil.copy2(ckpt_src, ckpt_dst)

        idx_dst_str = ""
        if index_path and Path(index_path).is_file():
            idx_src = Path(index_path).resolve()
            idx_dst = pdir / idx_src.name
            if idx_src != idx_dst:
                shutil.copy2(idx_src, idx_dst)
            idx_dst_str = str(idx_dst)

        compat = dict(prof.get("compatibility") or {})
        compat["rvc_singing"] = "ready"
        updated = self.db.update_voice_profile(
            voice_id,
            rvc_checkpoint_path=str(ckpt_dst),
            rvc_index_path=idx_dst_str,
            compatibility=compat,
        )
        return updated or prof
