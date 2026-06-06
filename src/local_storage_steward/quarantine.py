from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import move
from uuid import UUID, uuid4

from .domain import QuarantineEntry, StorageItem


class QuarantineListener:
    def on_item_quarantined(self, entry: QuarantineEntry) -> None:
        pass

    def on_item_restored(self, entry: QuarantineEntry) -> None:
        pass

    def on_item_cleaned(self, item: StorageItem) -> None:
        pass


@dataclass(slots=True)
class QuarantineManager:
    root: Path
    retention_days: int = 30
    entries: dict[UUID, QuarantineEntry] = field(default_factory=dict)
    listeners: list[QuarantineListener] = field(default_factory=list)

    def quarantine(self, item: StorageItem) -> QuarantineEntry:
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

        # Notify listeners
        for listener in self.listeners:
            listener.on_item_quarantined(entry)

        return entry

    def restore(self, quarantine_id: UUID) -> Path:
        entry = self.entries[quarantine_id]
        entry.original_path.parent.mkdir(parents=True, exist_ok=True)
        move(str(entry.quarantined_path), str(entry.original_path))
        entry.restore_count += 1

        # Notify listeners
        for listener in self.listeners:
            listener.on_item_restored(entry)

        return entry.original_path

    def notify_item_cleaned(self, item: StorageItem) -> None:
        for listener in self.listeners:
            listener.on_item_cleaned(item)

    def purge_expired(self) -> list[UUID]:
        now = datetime.now(tz=timezone.utc)
        expired: list[UUID] = []
        for quarantine_id, entry in list(self.entries.items()):
            if now >= entry.retention_expiry and entry.quarantined_path.exists():
                entry.quarantined_path.unlink()
                expired.append(quarantine_id)
                del self.entries[quarantine_id]
        return expired
