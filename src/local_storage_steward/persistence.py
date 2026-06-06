from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3


SCHEMA_VERSION = 2


@dataclass(slots=True)
class SQLiteDatabase:
    path: Path

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            self._initialize(connection)

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(str(self.path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self, connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                migration_name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS storage_items (
                stable_id TEXT PRIMARY KEY,
                path TEXT NOT NULL UNIQUE,
                size_bytes INTEGER NOT NULL,
                kind TEXT NOT NULL,
                created_time TEXT,
                modified_time TEXT,
                last_accessed_time TEXT,
                owner_app TEXT,
                file_type TEXT,
                hash_value TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS policy_rules (
                rule_id TEXT PRIMARY KEY,
                path_contains TEXT,
                kinds TEXT,
                min_age_days INTEGER,
                min_size_bytes INTEGER,
                action TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL DEFAULT 'system',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                is_active INTEGER NOT NULL DEFAULT 1,
                path_regex TEXT,
                file_extensions TEXT,
                owner_apps TEXT,
                max_size_bytes INTEGER,
                description TEXT NOT NULL DEFAULT '',
                schedule_window TEXT
            );

            CREATE TABLE IF NOT EXISTS quarantine_ledger (
                quarantine_id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                original_path TEXT NOT NULL,
                quarantined_path TEXT NOT NULL,
                quarantine_time TEXT NOT NULL,
                retention_expiry TEXT NOT NULL,
                restore_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'quarantined',
                metadata TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (item_id) REFERENCES storage_items(stable_id)
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                action TEXT NOT NULL,
                subject TEXT NOT NULL,
                details TEXT,
                user_id TEXT,
                session_id TEXT
            );

            CREATE TABLE IF NOT EXISTS directory_cache (
                path TEXT PRIMARY KEY,
                semantic_kind TEXT NOT NULL,
                confidence REAL NOT NULL,
                reasoning TEXT NOT NULL,
                last_evaluated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # --- Schema migrations ---
        existing = connection.execute("SELECT version FROM schema_version ORDER BY version DESC LIMIT 1").fetchone()
        current_version = existing["version"] if existing else 0

        if current_version < 1:
            connection.execute(
                "INSERT INTO schema_version (version, migration_name) VALUES (?, ?)",
                (1, "initial_schema"),
            )

        if current_version < 2:
            # Add rich policy columns (idempotent — ignore if already present)
            new_columns = [
                ("path_regex", "TEXT"),
                ("file_extensions", "TEXT"),
                ("owner_apps", "TEXT"),
                ("max_size_bytes", "INTEGER"),
                ("description", "TEXT NOT NULL DEFAULT ''"),
                ("schedule_window", "TEXT"),
            ]
            for col_name, col_type in new_columns:
                try:
                    connection.execute(f"ALTER TABLE policy_rules ADD COLUMN {col_name} {col_type}")
                except Exception:
                    pass  # Column already exists
            connection.execute(
                "INSERT OR IGNORE INTO schema_version (version, migration_name) VALUES (?, ?)",
                (2, "rich_policy_fields"),
            )
