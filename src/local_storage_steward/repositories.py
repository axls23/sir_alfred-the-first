from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Iterable
from uuid import UUID, uuid4

from .audit import AuditLogger
from .domain import ActionType, FileKind, PolicyRule, QuarantineEntry, SemanticKind, StorageItem, SemanticLabel
from .persistence import SQLiteDatabase
from .quarantine import QuarantineListener


def _to_iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(timezone.utc).isoformat()


def _from_iso(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _serialize_paths(values: tuple[str, ...]) -> str:
    return json.dumps(list(values))


def _deserialize_paths(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(json.loads(value))


def _serialize_kinds(values: tuple[SemanticKind, ...]) -> str:
    return json.dumps([kind.value for kind in values])


def _deserialize_kinds(value: str | None) -> tuple[SemanticKind, ...]:
    if not value:
        return ()
    return tuple(SemanticKind(kind) for kind in json.loads(value))


def _normalize_path(path: Path) -> str:
    try:
        return str(path.resolve())
    except OSError:
        return str(path.absolute())


@dataclass(slots=True)
class SQLiteInventoryStore:
    database: SQLiteDatabase

    def upsert(self, items: Iterable[StorageItem]) -> None:
        with self.database.connection() as connection:
            for item in items:
                connection.execute(
                    """
                    INSERT INTO storage_items (
                        stable_id, path, size_bytes, kind, created_time, modified_time,
                        last_accessed_time, owner_app, file_type, hash_value, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(path) DO UPDATE SET
                        stable_id=excluded.stable_id,
                        size_bytes=excluded.size_bytes,
                        kind=excluded.kind,
                        created_time=excluded.created_time,
                        modified_time=excluded.modified_time,
                        last_accessed_time=excluded.last_accessed_time,
                        owner_app=excluded.owner_app,
                        file_type=excluded.file_type,
                        hash_value=excluded.hash_value,
                        updated_at=CURRENT_TIMESTAMP
                    """,
                    (
                        str(item.stable_id),
                        _normalize_path(item.path),
                        item.size_bytes,
                        item.kind.value,
                        _to_iso(item.created_time),
                        _to_iso(item.modified_time),
                        _to_iso(item.last_accessed_time),
                        item.owner_app,
                        item.file_type,
                        item.hash_value,
                    ),
                )

    def get(self, item_id: UUID) -> StorageItem | None:
        with self.database.connection() as connection:
            row = connection.execute("SELECT * FROM storage_items WHERE stable_id = ?", (str(item_id),)).fetchone()
        return self._row_to_item(row) if row else None

    def list_all(self) -> list[StorageItem]:
        with self.database.connection() as connection:
            rows = connection.execute("SELECT * FROM storage_items ORDER BY size_bytes DESC").fetchall()
        return [self._row_to_item(row) for row in rows]

    def _row_to_item(self, row) -> StorageItem:
        return StorageItem(
            stable_id=UUID(row["stable_id"]),
            path=Path(row["path"]),
            size_bytes=row["size_bytes"],
            created_time=_from_iso(row["created_time"]),
            modified_time=_from_iso(row["modified_time"]),
            last_accessed_time=_from_iso(row["last_accessed_time"]),
            owner_app=row["owner_app"],
            file_type=row["file_type"],
            hash_value=row["hash_value"],
            kind=FileKind(row["kind"]),
        )


@dataclass(slots=True)
class SQLitePolicyStore:
    database: SQLiteDatabase

    def upsert(self, rules: Iterable[PolicyRule]) -> None:
        with self.database.connection() as connection:
            for rule in rules:
                connection.execute(
                    """
                    INSERT INTO policy_rules (
                        rule_id, path_contains, kinds, min_age_days, min_size_bytes, action,
                        priority, created_by, is_active,
                        path_regex, file_extensions, owner_apps, max_size_bytes, description, schedule_window
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(rule_id) DO UPDATE SET
                        path_contains=excluded.path_contains,
                        kinds=excluded.kinds,
                        min_age_days=excluded.min_age_days,
                        min_size_bytes=excluded.min_size_bytes,
                        action=excluded.action,
                        priority=excluded.priority,
                        created_by=excluded.created_by,
                        is_active=excluded.is_active,
                        path_regex=excluded.path_regex,
                        file_extensions=excluded.file_extensions,
                        owner_apps=excluded.owner_apps,
                        max_size_bytes=excluded.max_size_bytes,
                        description=excluded.description,
                        schedule_window=excluded.schedule_window
                    """,
                    (
                        str(rule.rule_id),
                        _serialize_paths(rule.path_contains),
                        _serialize_kinds(rule.kinds),
                        rule.min_age_days,
                        rule.min_size_bytes,
                        rule.action.value,
                        rule.priority,
                        rule.created_by,
                        1 if rule.is_active else 0,
                        rule.path_regex,
                        _serialize_paths(rule.file_extensions),
                        _serialize_paths(rule.owner_apps),
                        rule.max_size_bytes,
                        rule.description,
                        rule.schedule_window,
                    ),
                )

    def list_active(self) -> list[PolicyRule]:
        with self.database.connection() as connection:
            rows = connection.execute("SELECT * FROM policy_rules WHERE is_active = 1 ORDER BY priority DESC").fetchall()
        return [self._row_to_rule(row) for row in rows]

    def deactivate(self, rule_id: str) -> bool:
        """Soft-delete a rule by marking it inactive."""
        with self.database.connection() as connection:
            cursor = connection.execute(
                "UPDATE policy_rules SET is_active = 0 WHERE rule_id = ?",
                (rule_id,),
            )
        return cursor.rowcount > 0

    def _row_to_rule(self, row) -> PolicyRule:
        return PolicyRule(
            rule_id=UUID(row["rule_id"]),
            path_contains=_deserialize_paths(row["path_contains"]),
            kinds=_deserialize_kinds(row["kinds"]),
            min_age_days=row["min_age_days"],
            min_size_bytes=row["min_size_bytes"],
            action=ActionType(row["action"]),
            priority=row["priority"],
            created_by=row["created_by"],
            path_regex=row["path_regex"] if "path_regex" in row.keys() else None,
            file_extensions=_deserialize_paths(row["file_extensions"]) if "file_extensions" in row.keys() else (),
            owner_apps=_deserialize_paths(row["owner_apps"]) if "owner_apps" in row.keys() else (),
            max_size_bytes=row["max_size_bytes"] if "max_size_bytes" in row.keys() else None,
            description=row["description"] if "description" in row.keys() else "",
            schedule_window=row["schedule_window"] if "schedule_window" in row.keys() else None,
            is_active=bool(row["is_active"]) if "is_active" in row.keys() else True,
        )


@dataclass(slots=True)
class SQLiteAuditLogger(AuditLogger):
    database: SQLiteDatabase

    def append(self, action: str, subject: str, details: str = "") -> None:
        with self.database.connection() as connection:
            connection.execute(
                "INSERT INTO audit_log (action, subject, details) VALUES (?, ?, ?)",
                (action, subject, details),
            )


@dataclass(slots=True)
class SQLiteQuarantineManager:
    database: SQLiteDatabase
    root: Path
    retention_days: int = 30
    entries: dict[UUID, QuarantineEntry] = field(default_factory=dict)
    listeners: list[QuarantineListener] = field(default_factory=list)

    def quarantine(self, item: StorageItem) -> QuarantineEntry:
        from shutil import move

        self.root.mkdir(parents=True, exist_ok=True)
        quarantine_id = uuid4()
        target = self.root / f"{quarantine_id}{item.path.suffix}"
        move(str(item.path), str(target))
        entry = QuarantineEntry(
            item_id=item.stable_id,
            quarantine_id=quarantine_id,
            original_path=item.path,
            quarantined_path=target,
            quarantine_time=datetime.now(tz=timezone.utc),
            retention_expiry=datetime.now(tz=timezone.utc) + timedelta(days=self.retention_days),
            metadata={"size_bytes": item.size_bytes, "file_type": item.file_type},
        )
        self.entries[entry.quarantine_id] = entry
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO quarantine_ledger (
                    quarantine_id, item_id, original_path, quarantined_path, quarantine_time,
                    retention_expiry, restore_count, status, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'quarantined', ?)
                """,
                (
                    str(entry.quarantine_id),
                    str(entry.item_id),
                    str(entry.original_path),
                    str(entry.quarantined_path),
                    entry.quarantine_time.isoformat(),
                    entry.retention_expiry.isoformat(),
                    entry.restore_count,
                    json.dumps(entry.metadata),
                ),
            )

        # Notify listeners
        for listener in self.listeners:
            listener.on_item_quarantined(entry)

        return entry

    def restore(self, quarantine_id: UUID) -> Path:
        from shutil import move

        entry = self.entries.get(quarantine_id) or self.get(quarantine_id)
        if entry is None:
            raise KeyError(str(quarantine_id))
        entry.original_path.parent.mkdir(parents=True, exist_ok=True)
        move(str(entry.quarantined_path), str(entry.original_path))
        self.entries[quarantine_id] = entry
        with self.database.connection() as connection:
            connection.execute(
                "UPDATE quarantine_ledger SET status = 'restored', restore_count = restore_count + 1, updated_at = CURRENT_TIMESTAMP WHERE quarantine_id = ?",
                (str(quarantine_id),),
            )

        # Notify listeners
        for listener in self.listeners:
            listener.on_item_restored(entry)

        return entry.original_path

    def purge_expired(self) -> list[UUID]:
        now = datetime.now(tz=timezone.utc)
        expired: list[UUID] = []
        for entry in self.list_active():
            if entry.retention_expiry <= now:
                if entry.quarantined_path.exists():
                    entry.quarantined_path.unlink()
                with self.database.connection() as connection:
                    connection.execute(
                        "UPDATE quarantine_ledger SET status = 'purged', updated_at = CURRENT_TIMESTAMP WHERE quarantine_id = ?",
                        (str(entry.quarantine_id),),
                    )
                expired.append(entry.quarantine_id)
        return expired

    def get(self, quarantine_id: UUID) -> QuarantineEntry | None:
        with self.database.connection() as connection:
            row = connection.execute("SELECT * FROM quarantine_ledger WHERE quarantine_id = ?", (str(quarantine_id),)).fetchone()
        return self._row_to_entry(row) if row else None

    def list_active(self) -> list[QuarantineEntry]:
        with self.database.connection() as connection:
            rows = connection.execute("SELECT * FROM quarantine_ledger WHERE status = 'quarantined' ORDER BY quarantine_time DESC").fetchall()
        return [self._row_to_entry(row) for row in rows]

    def _row_to_entry(self, row) -> QuarantineEntry:
        return QuarantineEntry(
            item_id=UUID(row["item_id"]),
            quarantine_id=UUID(row["quarantine_id"]),
            original_path=Path(row["original_path"]),
            quarantined_path=Path(row["quarantined_path"]),
            quarantine_time=_from_iso(row["quarantine_time"]) or datetime.now(tz=timezone.utc),
            retention_expiry=_from_iso(row["retention_expiry"]) or datetime.now(tz=timezone.utc),
            restore_count=row["restore_count"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )


@dataclass(slots=True)
class SQLiteResultStore:
    database: SQLiteDatabase

    def save_recommendations(self, recommendations: list) -> None:
        with self.database.connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS latest_scan (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    scan_timestamp TEXT NOT NULL,
                    recommendation_count INTEGER NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            payload = [
                {
                    "item_id": str(rec.item_id),
                    "path": str(rec.path),
                    "reason": rec.reason,
                    "risk_tier": rec.risk_tier.value,
                    "confidence": rec.confidence,
                    "estimated_space": rec.estimated_space,
                    "suggested_action": rec.suggested_action.value,
                    "timestamp": rec.timestamp.isoformat(),
                }
                for rec in recommendations
            ]
            connection.execute(
                "INSERT OR REPLACE INTO latest_scan(id, scan_timestamp, recommendation_count, payload) VALUES (1, CURRENT_TIMESTAMP, ?, ?)",
                (len(recommendations), json.dumps(payload)),
            )


@dataclass(slots=True)
class SQLiteDirectoryCache:
    database: SQLiteDatabase

    def get(self, path: Path | str) -> SemanticLabel | None:
        path_str = _normalize_path(Path(path))
        with self.database.connection() as connection:
            row = connection.execute("SELECT * FROM directory_cache WHERE path = ?", (path_str,)).fetchone()
        if not row:
            return None
        return SemanticLabel(
            kind=SemanticKind(row["semantic_kind"]),
            confidence=row["confidence"],
            reasoning=row["reasoning"],
            detection_path="db_cache"
        )

    def set(self, path: Path | str, label: SemanticLabel) -> None:
        path_str = _normalize_path(Path(path))
        with self.database.connection() as connection:
            connection.execute(
                """
                INSERT INTO directory_cache (path, semantic_kind, confidence, reasoning, last_evaluated)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(path) DO UPDATE SET
                    semantic_kind=excluded.semantic_kind,
                    confidence=excluded.confidence,
                    reasoning=excluded.reasoning,
                    last_evaluated=CURRENT_TIMESTAMP
                """,
                (path_str, label.kind.value, label.confidence, label.reasoning)
            )

    def clear(self) -> None:
        with self.database.connection() as connection:
            connection.execute("DELETE FROM directory_cache")

