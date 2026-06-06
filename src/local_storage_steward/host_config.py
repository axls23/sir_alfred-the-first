from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def _default_local_appdata() -> Path:
    return Path.home() / "AppData" / "Local" / "StorageSteward"


@dataclass(slots=True)
class HostConfig:
    database_path: Path = field(default_factory=lambda: _default_local_appdata() / "storage_steward.db")
    quarantine_root: Path = field(default_factory=lambda: _default_local_appdata() / "Quarantine")
    results_cache_path: Path = field(default_factory=lambda: _default_local_appdata() / "last_scan.json")
    scan_interval_seconds: float = 3600.0
    min_reclaimable_bytes: int = 5 * 1024 * 1024 * 1024
    scan_roots: list[Path] = field(default_factory=list)
    use_windows_known_folders: bool = True
    dashboard_port: int = 3000
    enable_notifications: bool = True

