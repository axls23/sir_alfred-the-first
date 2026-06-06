from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from local_storage_steward.audit import InMemoryAuditLogger
from local_storage_steward.domain import ActionType, FileKind, SemanticKind, StorageItem
from local_storage_steward.inventory import InMemoryInventoryStore
from local_storage_steward.orchestrator import StorageStewardEngine
from local_storage_steward.policy import RuleBasedPolicyEngine
from local_storage_steward.quarantine import QuarantineManager
from local_storage_steward.recommendation import RecommendationEngine
from local_storage_steward.semantic import HeuristicSemanticClassifier


def test_classifier_marks_cache_paths():
    item = StorageItem(
        stable_id=__import__("uuid").uuid4(),
        path=Path(r"C:\Users\me\AppData\Local\Temp\cache.bin"),
        size_bytes=1024,
        modified_time=datetime.now(tz=timezone.utc) - timedelta(days=10),
        kind=FileKind.file,
        file_type=".bin",
    )
    label = HeuristicSemanticClassifier().classify(item)
    assert label.kind == SemanticKind.cache


def test_policy_evaluates_temp_as_quarantine_or_ask():
    item = StorageItem(
        stable_id=__import__("uuid").uuid4(),
        path=Path(r"C:\Temp\old.log"),
        size_bytes=150 * 1024 * 1024,
        modified_time=datetime.now(tz=timezone.utc) - timedelta(days=30),
        kind=FileKind.file,
        file_type=".log",
    )
    label = HeuristicSemanticClassifier().classify(item)
    recommendation = RuleBasedPolicyEngine().evaluate(item, label)
    assert recommendation.suggested_action in {ActionType.quarantined, ActionType.ask}


def test_engine_produces_ranked_recommendations(tmp_path: Path):
    item = StorageItem(
        stable_id=__import__("uuid").uuid4(),
        path=Path(r"C:\Temp\old-cache.dat"),
        size_bytes=6 * 1024 * 1024 * 1024,
        modified_time=datetime.now(tz=timezone.utc) - timedelta(days=30),
        kind=FileKind.file,
        file_type=".dat",
    )
    engine = StorageStewardEngine(
        inventory=InMemoryInventoryStore(),
        classifier=HeuristicSemanticClassifier(),
        policy=RuleBasedPolicyEngine(),
        recommender=RecommendationEngine(minimum_reclaimable_bytes=1),
        quarantine=QuarantineManager(root=tmp_path / "quarantine"),
        audit=InMemoryAuditLogger(),
    )
    recommendations = engine.ingest([item])
    assert recommendations
    assert recommendations[0].estimated_space == item.size_bytes
