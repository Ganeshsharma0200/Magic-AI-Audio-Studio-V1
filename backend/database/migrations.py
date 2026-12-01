"""Idempotent SQLite schema migrations for Magic AI Audio Studio."""

from __future__ import annotations

import sqlite3
from typing import List, Tuple

MIGRATIONS: List[Tuple[int, str, str]] = [
    (
        1,
        "initial_schema",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            tags_json TEXT DEFAULT '[]',
            status TEXT DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS voice_profiles (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            voice_type TEXT NOT NULL DEFAULT 'both',
            language TEXT NOT NULL DEFAULT 'hi',
            description TEXT DEFAULT '',
            authorization_confirmed INTEGER NOT NULL DEFAULT 0,
            authorization_note TEXT DEFAULT '',
            original_path TEXT NOT NULL,
            processed_path TEXT DEFAULT '',
            embedding_path TEXT DEFAULT '',
            rvc_checkpoint_path TEXT DEFAULT '',
            rvc_index_path TEXT DEFAULT '',
            default_pitch INTEGER DEFAULT 0,
            settings_json TEXT DEFAULT '{}',
            quality_report_json TEXT DEFAULT '{}',
            compatibility_json TEXT DEFAULT '{}',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS songs (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            title TEXT NOT NULL,
            mode TEXT DEFAULT 'simple',
            prompt TEXT DEFAULT '',
            lyrics TEXT DEFAULT '',
            style TEXT DEFAULT '',
            genre TEXT DEFAULT '',
            mood TEXT DEFAULT '',
            language TEXT DEFAULT 'hi',
            vocal_type TEXT DEFAULT 'male',
            voice_profile_id TEXT,
            duration_sec REAL DEFAULT 60.0,
            bpm INTEGER,
            key_scale TEXT DEFAULT '',
            time_signature TEXT DEFAULT '',
            engine TEXT DEFAULT 'ace_step',
            seed INTEGER DEFAULT -1,
            steps INTEGER DEFAULT 8,
            guidance_scale REAL DEFAULT 7.0,
            output_path TEXT DEFAULT '',
            stems_json TEXT DEFAULT '{}',
            metadata_json TEXT DEFAULT '{}',
            status TEXT DEFAULT 'pending',
            created_at REAL NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL,
            FOREIGN KEY(voice_profile_id) REFERENCES voice_profiles(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS audio_assets (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            song_id TEXT,
            kind TEXT NOT NULL,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            format TEXT DEFAULT 'wav',
            sample_rate INTEGER DEFAULT 44100,
            channels INTEGER DEFAULT 2,
            duration_sec REAL DEFAULT 0.0,
            lufs REAL,
            peak_db REAL,
            metadata_json TEXT DEFAULT '{}',
            created_at REAL NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL,
            FOREIGN KEY(song_id) REFERENCES songs(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS model_versions (
            id TEXT PRIMARY KEY,
            model_id TEXT NOT NULL,
            version TEXT DEFAULT '',
            local_path TEXT DEFAULT '',
            status TEXT DEFAULT 'not_installed',
            verified INTEGER DEFAULT 0,
            size_bytes INTEGER DEFAULT 0,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS downloads (
            id TEXT PRIMARY KEY,
            model_id TEXT NOT NULL,
            status TEXT NOT NULL,
            progress_pct REAL DEFAULT 0.0,
            downloaded_bytes INTEGER DEFAULT 0,
            total_bytes INTEGER DEFAULT 0,
            target_dir TEXT DEFAULT '',
            error TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS datasets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'singing',
            language TEXT DEFAULT 'hi',
            license TEXT NOT NULL DEFAULT 'Authorized Personal / Custom',
            provenance TEXT NOT NULL DEFAULT '',
            folder_path TEXT NOT NULL,
            stats_json TEXT DEFAULT '{}',
            splits_json TEXT DEFAULT '{}',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dataset_items (
            id TEXT PRIMARY KEY,
            dataset_id TEXT NOT NULL,
            file_path TEXT NOT NULL,
            transcript TEXT DEFAULT '',
            duration_sec REAL DEFAULT 0.0,
            sample_rate INTEGER DEFAULT 0,
            quality_flags_json TEXT DEFAULT '{}',
            split TEXT DEFAULT 'train',
            approved INTEGER DEFAULT 1,
            created_at REAL NOT NULL,
            FOREIGN KEY(dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS training_sessions (
            id TEXT PRIMARY KEY,
            domain TEXT NOT NULL,
            name TEXT NOT NULL,
            dataset_id TEXT,
            voice_profile_id TEXT,
            engine TEXT NOT NULL,
            config_json TEXT DEFAULT '{}',
            status TEXT DEFAULT 'queued',
            current_epoch INTEGER DEFAULT 0,
            total_epochs INTEGER DEFAULT 0,
            current_step INTEGER DEFAULT 0,
            total_steps INTEGER DEFAULT 0,
            train_loss REAL,
            val_loss REAL,
            learning_rate REAL,
            checkpoint_dir TEXT DEFAULT '',
            latest_checkpoint TEXT DEFAULT '',
            logs_path TEXT DEFAULT '',
            error TEXT,
            started_at REAL,
            finished_at REAL,
            created_at REAL NOT NULL,
            FOREIGN KEY(dataset_id) REFERENCES datasets(id) ON DELETE SET NULL,
            FOREIGN KEY(voice_profile_id) REFERENCES voice_profiles(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS training_checkpoints (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            epoch INTEGER DEFAULT 0,
            step INTEGER DEFAULT 0,
            file_path TEXT NOT NULL,
            index_path TEXT DEFAULT '',
            metrics_json TEXT DEFAULT '{}',
            created_at REAL NOT NULL,
            FOREIGN KEY(session_id) REFERENCES training_sessions(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            job_type TEXT NOT NULL,
            mode TEXT DEFAULT 'standard',
            title TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            priority INTEGER DEFAULT 5,
            status TEXT NOT NULL DEFAULT 'queued',
            progress_pct REAL DEFAULT 0.0,
            stage TEXT DEFAULT 'queued',
            retries INTEGER DEFAULT 0,
            max_retries INTEGER DEFAULT 2,
            error TEXT,
            output_path TEXT DEFAULT '',
            result_json TEXT DEFAULT '{}',
            resource_class TEXT DEFAULT 'gpu_heavy',
            started_at REAL,
            finished_at REAL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS job_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            level TEXT DEFAULT 'info',
            stage TEXT DEFAULT '',
            message TEXT NOT NULL,
            progress_pct REAL DEFAULT 0.0,
            created_at REAL NOT NULL,
            FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS edit_history (
            id TEXT PRIMARY KEY,
            asset_id TEXT,
            project_id TEXT,
            operation TEXT NOT NULL,
            params_json TEXT DEFAULT '{}',
            input_path TEXT NOT NULL,
            output_path TEXT NOT NULL,
            created_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_jobs_status_priority ON jobs(status, priority DESC, created_at ASC);
        CREATE INDEX IF NOT EXISTS idx_songs_project ON songs(project_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_assets_project ON audio_assets(project_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_dataset_items_dataset ON dataset_items(dataset_id);
        """,
    ),
]


def apply_migrations(conn: sqlite3.Connection) -> List[str]:
    import time

    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at REAL NOT NULL
        );
        """
    )
    applied = {
        row[0]
        for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
    }
    newly_applied: List[str] = []
    for version, name, sql in MIGRATIONS:
        if version in applied:
            continue
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (version, name, time.time()),
        )
        conn.commit()
        newly_applied.append(f"{version}_{name}")
    return newly_applied
