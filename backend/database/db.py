"""Thread-safe SQLite database access layer with atomic backup & CRUD helpers."""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from backend.database.migrations import apply_migrations


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k in row.keys():
        val = row[k]
        if k.endswith("_json") and isinstance(val, str):
            try:
                out[k[:-5]] = json.loads(val)
            except ValueError:
                out[k[:-5]] = val
        out[k] = val
    return out


class StudioDatabase:
    """Central SQLite repository for Magic AI Audio Studio."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                apply_migrations(conn)
                now = time.time()
                existing_default = conn.execute(
                    "SELECT id FROM projects WHERE id = 'default'"
                ).fetchone()
                if not existing_default:
                    conn.execute(
                        "INSERT INTO projects (id, name, description, tags_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            "default",
                            "Default Studio Workspace",
                            "Primary local workspace for Magic AI Audio Studio generations.",
                            '["default"]',
                            "active",
                            now,
                            now,
                        ),
                    )
                    conn.commit()
            finally:
                conn.close()

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def backup(self, dest_path: Path) -> Path:
        dest_path = Path(dest_path).resolve()
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_path.with_suffix(".tmp")
        with self._lock:
            src = self._connect()
            dst = sqlite3.connect(str(tmp_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
        tmp_path.replace(dest_path)
        return dest_path

    def restore(self, backup_path: Path) -> None:
        backup_path = Path(backup_path).resolve()
        if not backup_path.is_file():
            raise FileNotFoundError(f"Backup not found: {backup_path}")
        with self._lock:
            shutil.copy2(backup_path, self.db_path)
            self._init_db()

    # ---------------- Projects ----------------
    def list_projects(self, include_archived: bool = False) -> List[Dict[str, Any]]:
        with self.session() as conn:
            if include_archived:
                rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM projects WHERE status != 'archived' ORDER BY updated_at DESC"
                ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def create_project(self, name: str, description: str = "", tags: Optional[List[str]] = None) -> Dict[str, Any]:
        pid = uuid.uuid4().hex[:12]
        now = time.time()
        with self.session() as conn:
            conn.execute(
                "INSERT INTO projects (id, name, description, tags_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', ?, ?)",
                (pid, name, description, json.dumps(tags or []), now, now),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
            return _row_to_dict(row)

    def update_project(self, project_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"name", "description", "status", "tags_json"}
        updates = {}
        for k, v in fields.items():
            if k == "tags":
                updates["tags_json"] = json.dumps(v)
            elif k in allowed and v is not None:
                updates[k] = v
        if not updates:
            return self.get_project(project_id)
        updates["updated_at"] = time.time()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        with self.session() as conn:
            conn.execute(f"UPDATE projects SET {set_clause} WHERE id = ?", (*updates.values(), project_id))
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def delete_project(self, project_id: str) -> bool:
        if project_id == "default":
            raise ValueError("Cannot delete default workspace project.")
        with self.session() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cur.rowcount > 0

    # ---------------- Voice Profiles ----------------
    def create_voice_profile(self, data: Dict[str, Any]) -> Dict[str, Any]:
        vid = data.get("id") or f"vp_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO voice_profiles (
                    id, name, voice_type, language, description,
                    authorization_confirmed, authorization_note,
                    original_path, processed_path, embedding_path,
                    rvc_checkpoint_path, rvc_index_path, default_pitch,
                    settings_json, quality_report_json, compatibility_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vid,
                    data["name"],
                    data.get("voice_type", "both"),
                    data.get("language", "hi"),
                    data.get("description", ""),
                    1 if data.get("authorization_confirmed") else 0,
                    data.get("authorization_note", ""),
                    data["original_path"],
                    data.get("processed_path", ""),
                    data.get("embedding_path", ""),
                    data.get("rvc_checkpoint_path", ""),
                    data.get("rvc_index_path", ""),
                    int(data.get("default_pitch", 0)),
                    json.dumps(data.get("settings", {})),
                    json.dumps(data.get("quality_report", {})),
                    json.dumps(data.get("compatibility", {})),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (vid,)).fetchone()
            return _row_to_dict(row)

    def list_voice_profiles(self, search: str = "", voice_type: str = "") -> List[Dict[str, Any]]:
        query = "SELECT * FROM voice_profiles WHERE 1=1"
        params: List[Any] = []
        if search:
            query += " AND (LOWER(name) LIKE ? OR LOWER(description) LIKE ?)"
            q = f"%{search.lower()}%"
            params.extend([q, q])
        if voice_type:
            query += " AND (voice_type = ? OR voice_type = 'both')"
            params.append(voice_type)
        query += " ORDER BY updated_at DESC"
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute(query, params).fetchall()]

    def get_voice_profile(self, voice_id: str) -> Optional[Dict[str, Any]]:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def update_voice_profile(self, voice_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        updates: Dict[str, Any] = {}
        direct_fields = {
            "name",
            "voice_type",
            "language",
            "description",
            "authorization_confirmed",
            "authorization_note",
            "original_path",
            "processed_path",
            "embedding_path",
            "rvc_checkpoint_path",
            "rvc_index_path",
            "default_pitch",
        }
        for k, v in fields.items():
            if k in direct_fields and v is not None:
                updates[k] = (1 if v else 0) if k == "authorization_confirmed" else v
            elif k in ("settings", "quality_report", "compatibility") and v is not None:
                updates[f"{k}_json"] = json.dumps(v)
        if not updates:
            return self.get_voice_profile(voice_id)
        updates["updated_at"] = time.time()
        clause = ", ".join(f"{k} = ?" for k in updates)
        with self.session() as conn:
            conn.execute(f"UPDATE voice_profiles SET {clause} WHERE id = ?", (*updates.values(), voice_id))
            row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def delete_voice_profile(self, voice_id: str) -> bool:
        with self.session() as conn:
            cur = conn.execute("DELETE FROM voice_profiles WHERE id = ?", (voice_id,))
            return cur.rowcount > 0

    # ---------------- Songs & Audio Assets ----------------
    def create_song(self, data: Dict[str, Any]) -> Dict[str, Any]:
        sid = data.get("id") or f"song_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO songs (
                    id, project_id, title, mode, prompt, lyrics, style, genre, mood,
                    language, vocal_type, voice_profile_id, duration_sec, bpm,
                    key_scale, time_signature, engine, seed, steps, guidance_scale,
                    output_path, stems_json, metadata_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    data.get("project_id") or "default",
                    data.get("title") or "Untitled Song",
                    data.get("mode", "simple"),
                    data.get("prompt", ""),
                    data.get("lyrics", ""),
                    data.get("style", ""),
                    data.get("genre", ""),
                    data.get("mood", ""),
                    data.get("language", "hi"),
                    data.get("vocal_type", "male"),
                    data.get("voice_profile_id"),
                    float(data.get("duration_sec", 60.0)),
                    data.get("bpm"),
                    data.get("key_scale", ""),
                    data.get("time_signature", ""),
                    data.get("engine", "ace_step"),
                    int(data.get("seed", -1)),
                    int(data.get("steps", 8)),
                    float(data.get("guidance_scale", 7.0)),
                    data.get("output_path", ""),
                    json.dumps(data.get("stems", {})),
                    json.dumps(data.get("metadata", {})),
                    data.get("status", "completed"),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM songs WHERE id = ?", (sid,)).fetchone()
            return _row_to_dict(row)

    def list_songs(self, project_id: Optional[str] = None, search: str = "") -> List[Dict[str, Any]]:
        q = "SELECT * FROM songs WHERE 1=1"
        params: List[Any] = []
        if project_id:
            q += " AND project_id = ?"
            params.append(project_id)
        if search:
            q += " AND (LOWER(title) LIKE ? OR LOWER(prompt) LIKE ? OR LOWER(genre) LIKE ?)"
            s = f"%{search.lower()}%"
            params.extend([s, s, s])
        q += " ORDER BY created_at DESC"
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute(q, params).fetchall()]

    def register_audio_asset(self, data: Dict[str, Any]) -> Dict[str, Any]:
        aid = data.get("id") or f"aud_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO audio_assets (
                    id, project_id, song_id, kind, filename, file_path, format,
                    sample_rate, channels, duration_sec, lufs, peak_db, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    data.get("project_id") or "default",
                    data.get("song_id"),
                    data.get("kind", "generated"),
                    data["filename"],
                    data["file_path"],
                    data.get("format", "wav"),
                    int(data.get("sample_rate", 44100)),
                    int(data.get("channels", 2)),
                    float(data.get("duration_sec", 0.0)),
                    data.get("lufs"),
                    data.get("peak_db"),
                    json.dumps(data.get("metadata", {})),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM audio_assets WHERE id = ?", (aid,)).fetchone()
            return _row_to_dict(row)

    def list_audio_assets(self, project_id: Optional[str] = None, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        q = "SELECT * FROM audio_assets WHERE 1=1"
        params: List[Any] = []
        if project_id:
            q += " AND project_id = ?"
            params.append(project_id)
        if kind:
            q += " AND kind = ?"
            params.append(kind)
        q += " ORDER BY created_at DESC"
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute(q, params).fetchall()]

    def record_edit_history(
        self, operation: str, params: Dict[str, Any], input_path: str, output_path: str, asset_id: Optional[str] = None, project_id: Optional[str] = None
    ) -> str:
        eid = f"edit_{uuid.uuid4().hex[:10]}"
        with self.session() as conn:
            conn.execute(
                "INSERT INTO edit_history (id, asset_id, project_id, operation, params_json, input_path, output_path, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (eid, asset_id, project_id or "default", operation, json.dumps(params), input_path, output_path, time.time()),
            )
        return eid

    # ---------------- Datasets ----------------
    def create_dataset(self, data: Dict[str, Any]) -> Dict[str, Any]:
        did = data.get("id") or f"ds_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO datasets (id, name, kind, language, license, provenance, folder_path, stats_json, splits_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    did,
                    data["name"],
                    data.get("kind", "singing"),
                    data.get("language", "hi"),
                    data.get("license", "Authorized Custom"),
                    data.get("provenance", "User-provided authorized audio"),
                    data["folder_path"],
                    json.dumps(data.get("stats", {})),
                    json.dumps(data.get("splits", {"train": 0.85, "val": 0.1, "test": 0.05})),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
            return _row_to_dict(row)

    def list_datasets(self) -> List[Dict[str, Any]]:
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute("SELECT * FROM datasets ORDER BY updated_at DESC").fetchall()]

    def get_dataset(self, dataset_id: str) -> Optional[Dict[str, Any]]:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def add_dataset_item(self, dataset_id: str, item: Dict[str, Any]) -> Dict[str, Any]:
        iid = item.get("id") or f"dsi_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO dataset_items (id, dataset_id, file_path, transcript, duration_sec, sample_rate, quality_flags_json, split, approved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iid,
                    dataset_id,
                    item["file_path"],
                    item.get("transcript", ""),
                    float(item.get("duration_sec", 0.0)),
                    int(item.get("sample_rate", 0)),
                    json.dumps(item.get("quality_flags", {})),
                    item.get("split", "train"),
                    1 if item.get("approved", True) else 0,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM dataset_items WHERE id = ?", (iid,)).fetchone()
            return _row_to_dict(row)

    def list_dataset_items(self, dataset_id: str) -> List[Dict[str, Any]]:
        with self.session() as conn:
            rows = conn.execute(
                "SELECT * FROM dataset_items WHERE dataset_id = ? ORDER BY created_at ASC", (dataset_id,)
            ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def update_dataset_item(self, item_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        updates: Dict[str, Any] = {}
        for k in ("transcript", "split", "approved"):
            if k in fields and fields[k] is not None:
                updates[k] = (1 if fields[k] else 0) if k == "approved" else fields[k]
        if "quality_flags" in fields and fields["quality_flags"] is not None:
            updates["quality_flags_json"] = json.dumps(fields["quality_flags"])
        if not updates:
            return None
        clause = ", ".join(f"{k} = ?" for k in updates)
        with self.session() as conn:
            conn.execute(f"UPDATE dataset_items SET {clause} WHERE id = ?", (*updates.values(), item_id))
            row = conn.execute("SELECT * FROM dataset_items WHERE id = ?", (item_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def update_dataset_stats(self, dataset_id: str, stats: Dict[str, Any]) -> None:
        with self.session() as conn:
            conn.execute(
                "UPDATE datasets SET stats_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(stats), time.time(), dataset_id),
            )

    # ---------------- Training Sessions ----------------
    def create_training_session(self, data: Dict[str, Any]) -> Dict[str, Any]:
        tid = data.get("id") or f"trn_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO training_sessions (
                    id, domain, name, dataset_id, voice_profile_id, engine,
                    config_json, status, total_epochs, learning_rate, checkpoint_dir,
                    logs_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    data["domain"],
                    data["name"],
                    data.get("dataset_id"),
                    data.get("voice_profile_id"),
                    data["engine"],
                    json.dumps(data.get("config", {})),
                    data.get("status", "queued"),
                    int(data.get("total_epochs", 10)),
                    data.get("learning_rate"),
                    data.get("checkpoint_dir", ""),
                    data.get("logs_path", ""),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM training_sessions WHERE id = ?", (tid,)).fetchone()
            return _row_to_dict(row)

    def update_training_session(self, session_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {
            "status",
            "current_epoch",
            "total_epochs",
            "current_step",
            "total_steps",
            "train_loss",
            "val_loss",
            "learning_rate",
            "checkpoint_dir",
            "latest_checkpoint",
            "logs_path",
            "error",
            "started_at",
            "finished_at",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_training_session(session_id)
        clause = ", ".join(f"{k} = ?" for k in updates)
        with self.session() as conn:
            conn.execute(f"UPDATE training_sessions SET {clause} WHERE id = ?", (*updates.values(), session_id))
            row = conn.execute("SELECT * FROM training_sessions WHERE id = ?", (session_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def get_training_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM training_sessions WHERE id = ?", (session_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def list_training_sessions(self) -> List[Dict[str, Any]]:
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute("SELECT * FROM training_sessions ORDER BY created_at DESC").fetchall()]

    def add_training_checkpoint(self, session_id: str, epoch: int, step: int, file_path: str, index_path: str = "", metrics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        cid = f"ckpt_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                "INSERT INTO training_checkpoints (id, session_id, epoch, step, file_path, index_path, metrics_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (cid, session_id, epoch, step, file_path, index_path, json.dumps(metrics or {}), now),
            )
            row = conn.execute("SELECT * FROM training_checkpoints WHERE id = ?", (cid,)).fetchone()
            return _row_to_dict(row)

    def list_training_checkpoints(self, session_id: str) -> List[Dict[str, Any]]:
        with self.session() as conn:
            rows = conn.execute(
                "SELECT * FROM training_checkpoints WHERE session_id = ? ORDER BY epoch DESC, step DESC", (session_id,)
            ).fetchall()
            return [_row_to_dict(r) for r in rows]

    # ---------------- Jobs ----------------
    def create_job(self, data: Dict[str, Any]) -> Dict[str, Any]:
        jid = data.get("id") or f"job_{uuid.uuid4().hex[:10]}"
        now = time.time()
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, project_id, job_type, mode, title, payload_json, priority,
                    status, progress_pct, stage, retries, max_retries, resource_class,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0.0, 'queued', 0, ?, ?, ?, ?)
                """,
                (
                    jid,
                    data.get("project_id") or "default",
                    data["job_type"],
                    data.get("mode", "standard"),
                    data.get("title") or data["job_type"],
                    json.dumps(data.get("payload", {})),
                    int(data.get("priority", 5)),
                    data.get("status", "queued"),
                    int(data.get("max_retries", 2)),
                    data.get("resource_class", "gpu_heavy"),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
            return _row_to_dict(row)

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self.session() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def list_jobs(self, status: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
        q = "SELECT * FROM jobs"
        params: List[Any] = []
        if status:
            q += " WHERE status = ?"
            params.append(status)
        q += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self.session() as conn:
            return [_row_to_dict(r) for r in conn.execute(q, params).fetchall()]

    def update_job(self, job_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"status", "progress_pct", "stage", "retries", "priority", "error", "output_path", "started_at", "finished_at"}
        updates: Dict[str, Any] = {k: v for k, v in fields.items() if k in allowed}
        if "result" in fields and fields["result"] is not None:
            updates["result_json"] = json.dumps(fields["result"])
        if "payload" in fields and fields["payload"] is not None:
            updates["payload_json"] = json.dumps(fields["payload"])
        if not updates:
            return self.get_job(job_id)
        updates["updated_at"] = time.time()
        clause = ", ".join(f"{k} = ?" for k in updates)
        with self.session() as conn:
            conn.execute(f"UPDATE jobs SET {clause} WHERE id = ?", (*updates.values(), job_id))
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def add_job_event(self, job_id: str, message: str, stage: str = "", progress_pct: float = 0.0, level: str = "info") -> None:
        with self.session() as conn:
            conn.execute(
                "INSERT INTO job_events (job_id, level, stage, message, progress_pct, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, level, stage, message, progress_pct, time.time()),
            )

    def list_job_events(self, job_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        with self.session() as conn:
            rows = conn.execute(
                "SELECT * FROM job_events WHERE job_id = ? ORDER BY id DESC LIMIT ?", (job_id, limit)
            ).fetchall()
            return [_row_to_dict(r) for r in reversed(rows)]

    # ---------------- Settings ----------------
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.session() as conn:
            row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value_json"])
            except ValueError:
                return default

    def set_setting(self, key: str, value: Any) -> None:
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), time.time()),
            )

    def get_all_settings(self) -> Dict[str, Any]:
        with self.session() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
            out: Dict[str, Any] = {}
            for r in rows:
                try:
                    out[r["key"]] = json.loads(r["value_json"])
                except ValueError:
                    out[r["key"]] = r["value_json"]
            return out
