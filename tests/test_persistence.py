from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from local_storage_steward.domain import FileKind, PolicyRule, SemanticKind, StorageItem
from local_storage_steward.persistence import SQLiteDatabase
from local_storage_steward.repositories import SQLiteAuditLogger, SQLiteInventoryStore, SQLitePolicyStore


def test_sqlite_inventory_round_trip(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "state.db")
    store = SQLiteInventoryStore(database)
    item = StorageItem(
        stable_id=uuid4(),
        path=tmp_path / "cache.tmp",
        size_bytes=123,
        created_time=datetime.now(tz=timezone.utc),
        modified_time=datetime.now(tz=timezone.utc),
        kind=FileKind.file,
        file_type=".tmp",
    )

    store.upsert([item])

    loaded = store.get(item.stable_id)
    assert loaded is not None
    assert loaded.path == item.path
    assert loaded.size_bytes == item.size_bytes


def test_sqlite_policy_and_audit(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "state.db")
    policy_store = SQLitePolicyStore(database)
    audit = SQLiteAuditLogger(database)
    rule = PolicyRule(path_contains=("temp",), kinds=(SemanticKind.temp,), priority=1)
    policy_store.upsert([rule])
    audit.append("scan_start", "root", "test")

    assert policy_store.list_active()
    with database.connection() as connection:
        count = connection.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    assert count == 1
