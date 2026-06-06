from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4


class FileKind(str, Enum):
    file = "file"
    directory = "directory"
    unknown = "unknown"


class SemanticKind(str, Enum):
    cache = "cache"
    temp = "temp"
    installer = "installer"
    log = "log"
    duplicate = "duplicate"
    model_weight = "model-weight"
    project = "project"
    archive = "archive"
    media = "media"
    protected = "protected"
    unknown = "unknown"
    npm_cache = "npm-cache"
    pip_cache = "pip-cache"


class RiskTier(str, Enum):
    safe = "safe"
    review = "review"
    protected = "protected"


class ActionType(str, Enum):
    recommended = "recommended"
    ignored = "ignored"
    quarantined = "quarantined"
    cleaned = "cleaned"
    compressed = "compressed"
    archived = "archived"
    restored = "restored"
    ask = "ask"
    ignore = "ignore"
    protect = "protect"
    custom_clean = "custom-clean"


@dataclass(slots=True)
class StorageItem:
    stable_id: UUID
    path: Path
    size_bytes: int
    created_time: datetime | None = None
    modified_time: datetime | None = None
    last_accessed_time: datetime | None = None
    owner_app: str | None = None
    file_type: str | None = None
    hash_value: str | None = None
    kind: FileKind = FileKind.unknown
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_path(cls, path: str | Path) -> "StorageItem":
        resolved = Path(path)
        stat = resolved.stat()
        is_dir = resolved.is_dir()
        return cls(
            stable_id=uuid4(),
            path=resolved,
            size_bytes=0 if is_dir else stat.st_size,
            created_time=datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc),
            modified_time=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            last_accessed_time=datetime.fromtimestamp(stat.st_atime, tz=timezone.utc),
            file_type=resolved.suffix.lower() or None,
            kind=FileKind.directory if is_dir else FileKind.file,
        )


@dataclass(slots=True)
class SemanticLabel:
    kind: SemanticKind
    confidence: float
    reasoning: str
    detection_path: str


@dataclass(slots=True)
class PolicyRule:
    rule_id: UUID = field(default_factory=uuid4)
    path_contains: tuple[str, ...] = ()
    kinds: tuple[SemanticKind, ...] = ()
    min_age_days: int | None = None
    min_size_bytes: int | None = None
    action: ActionType = ActionType.ask
    priority: int = 0
    created_by: str = "system"
    # --- Rich policy fields ---
    path_regex: str | None = None
    file_extensions: tuple[str, ...] = ()
    owner_apps: tuple[str, ...] = ()
    max_size_bytes: int | None = None
    description: str = ""
    schedule_window: str | None = None
    is_active: bool = True

    def matches(self, item: StorageItem, label: SemanticLabel) -> bool:
        if not self.is_active:
            return False

        path_text = str(item.path).lower()

        # Path substring matching
        if self.path_contains and not all(part.lower() in path_text for part in self.path_contains):
            return False

        # Regex path matching
        if self.path_regex is not None:
            import re
            if not re.search(self.path_regex, path_text, re.IGNORECASE):
                return False

        # Semantic kind matching
        if self.kinds and label.kind not in self.kinds:
            return False

        # File extension matching
        if self.file_extensions:
            item_ext = (item.file_type or "").lower()
            normalized_exts = tuple(ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in self.file_extensions)
            if item_ext not in normalized_exts:
                return False

        # Owner app matching
        if self.owner_apps:
            item_owner = (item.owner_app or "").lower()
            if not any(app.lower() in item_owner for app in self.owner_apps):
                return False

        # Size bounds
        if self.min_size_bytes is not None and item.size_bytes < self.min_size_bytes:
            return False
        if self.max_size_bytes is not None and item.size_bytes > self.max_size_bytes:
            return False

        # Age filter
        if self.min_age_days is not None and item.modified_time is not None:
            age_days = (datetime.now(tz=timezone.utc) - item.modified_time).days
            if age_days < self.min_age_days:
                return False

        return True


@dataclass(slots=True)
class CleanupRecommendation:
    item_id: UUID
    path: Path
    reason: str
    risk_tier: RiskTier
    confidence: float
    estimated_space: int
    suggested_action: ActionType
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))


@dataclass(slots=True)
class QuarantineEntry:
    item_id: UUID
    quarantine_id: UUID
    original_path: Path
    quarantined_path: Path
    quarantine_time: datetime
    retention_expiry: datetime
    restore_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
