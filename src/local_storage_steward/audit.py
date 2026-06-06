from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass(slots=True)
class AuditLogEntry:
    timestamp: datetime
    action: str
    subject: str
    details: str = ""


@dataclass(slots=True)
class AuditLogger:
    def append(self, action: str, subject: str, details: str = "") -> None:
        raise NotImplementedError


@dataclass(slots=True)
class InMemoryAuditLogger(AuditLogger):
    entries: list[AuditLogEntry] = field(default_factory=list)

    def append(self, action: str, subject: str, details: str = "") -> None:
        self.entries.append(
            AuditLogEntry(
                timestamp=datetime.now(tz=timezone.utc),
                action=action,
                subject=subject,
                details=details,
            )
        )


@dataclass(slots=True)
class JsonlAuditLogger(AuditLogger):
    path: Path

    def append(self, action: str, subject: str, details: str = "") -> None:
        entry = AuditLogEntry(
            timestamp=datetime.now(tz=timezone.utc),
            action=action,
            subject=subject,
            details=details,
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(
                f'{entry.timestamp.isoformat()}\t{entry.action}\t{entry.subject}\t{entry.details}\n'
            )
