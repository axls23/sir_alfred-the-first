from __future__ import annotations

from pathlib import Path

from local_storage_steward.audit import InMemoryAuditLogger
from local_storage_steward.domain import FileKind, StorageItem
from local_storage_steward.inventory import InMemoryInventoryStore
from local_storage_steward.orchestrator import StorageStewardEngine
from local_storage_steward.policy import RuleBasedPolicyEngine
from local_storage_steward.quarantine import QuarantineManager
from local_storage_steward.recommendation import RecommendationEngine
from local_storage_steward.semantic import HeuristicSemanticClassifier
from local_storage_steward.windows_adapter import WindowsKnownFolderResolver, WindowsScanCoordinator


def test_known_folder_resolver_returns_existing_dirs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Documents").mkdir()

    resolver = WindowsKnownFolderResolver()
    folders = resolver.resolve()

    assert tmp_path / "Downloads" in folders
    assert tmp_path / "Documents" in folders


def test_scan_coordinator_collects_files(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    cache_file = downloads / "cache.tmp"
    cache_file.write_text("x" * 10, encoding="utf-8")

    engine = StorageStewardEngine(
        inventory=InMemoryInventoryStore(),
        classifier=HeuristicSemanticClassifier(),
        policy=RuleBasedPolicyEngine(),
        recommender=RecommendationEngine(minimum_reclaimable_bytes=1),
        quarantine=QuarantineManager(root=tmp_path / "quarantine"),
        audit=InMemoryAuditLogger(),
    )
    coordinator = WindowsScanCoordinator(engine=engine, audit=InMemoryAuditLogger())

    recommendations = coordinator.scan_known_folders()

    assert recommendations
    assert engine.inventory.list_all()
