from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from local_storage_steward.domain import ActionType, FileKind, RiskTier, SemanticKind, SemanticLabel, StorageItem
from local_storage_steward.persistence import SQLiteDatabase
from local_storage_steward.repositories import SQLiteDirectoryCache
from local_storage_steward.intelligence.llm_harness import LLMHarness
from local_storage_steward.intelligence.directory_classifier import DirectoryClassifier
from local_storage_steward.intelligence.liveness import DecayLivenessEvaluator
from local_storage_steward.intelligence.risk_assessment import ContextualRiskPolicyEngine

class MockLLMHarness(LLMHarness):
    def __init__(self, response_dict: dict):
        super().__init__()
        self.response_dict = response_dict
        self.calls = 0

    def prompt_json(self, system_prompt: str, user_prompt: str) -> dict:
        self.calls += 1
        return self.response_dict

def test_sqlite_directory_cache(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "state.db")
    cache = SQLiteDirectoryCache(database)
    
    test_dir = tmp_path / "MyProject"
    label = SemanticLabel(
        kind=SemanticKind.project,
        confidence=0.95,
        reasoning="Contains source files",
        detection_path="llm_inference"
    )
    
    # Check cache miss
    assert cache.get(test_dir) is None
    
    # Set cache and verify hit
    cache.set(test_dir, label)
    hit = cache.get(test_dir)
    assert hit is not None
    assert hit.kind == SemanticKind.project
    assert hit.confidence == 0.95
    assert hit.reasoning == "Contains source files"
    
    # Test overwrite
    new_label = SemanticLabel(
        kind=SemanticKind.temp,
        confidence=0.8,
        reasoning="Cleaned up files",
        detection_path="heuristic"
    )
    cache.set(test_dir, new_label)
    hit2 = cache.get(test_dir)
    assert hit2.kind == SemanticKind.temp
    
    # Test clear
    cache.clear()
    assert cache.get(test_dir) is None

def test_decay_liveness_evaluator():
    evaluator = DecayLivenessEvaluator(half_life_days=10.0)
    
    now = datetime.now(tz=timezone.utc)
    
    # 1. High liveness for recently modified files (e.g. 1 hour ago)
    recent_item = StorageItem(
        stable_id=uuid4(),
        path=Path("dummy.txt"),
        size_bytes=100,
        modified_time=now - timedelta(hours=1),
        kind=FileKind.file
    )
    assert evaluator.evaluate(recent_item) > 0.9
    
    # 2. Mid liveness near the half life (10 days ago should be close to 0.5)
    mid_item = StorageItem(
        stable_id=uuid4(),
        path=Path("dummy.txt"),
        size_bytes=100,
        modified_time=now - timedelta(days=10),
        kind=FileKind.file
    )
    liveness_mid = evaluator.evaluate(mid_item)
    assert 0.45 < liveness_mid < 0.55
    
    # 3. Low liveness for old files (e.g. 50 days ago)
    old_item = StorageItem(
        stable_id=uuid4(),
        path=Path("dummy.txt"),
        size_bytes=100,
        modified_time=now - timedelta(days=50),
        kind=FileKind.file
    )
    assert evaluator.evaluate(old_item) < 0.05

def test_directory_classifier_cached(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "state.db")
    cache = SQLiteDirectoryCache(database)
    harness = MockLLMHarness({"kind": "project", "reasoning": "Inferred project"})
    classifier = DirectoryClassifier(cache, harness)
    
    test_file = StorageItem(
        stable_id=uuid4(),
        path=Path("C:/MyTestProject/src/main.py"),
        size_bytes=500,
        kind=FileKind.file
    )
    
    # First call: Cache miss, queries LLM
    label1 = classifier.classify(test_file)
    assert label1.kind == SemanticKind.project
    assert harness.calls == 1
    
    # Second call: Cache hit, does not query LLM
    label2 = classifier.classify(test_file)
    assert label2.kind == SemanticKind.project
    assert harness.calls == 1

def test_contextual_risk_policy_engine():
    harness = MockLLMHarness({"action": "quarantined", "risk_tier": "safe", "reasoning": "stale log"})
    engine = ContextualRiskPolicyEngine(harness=harness)
    
    now = datetime.now(tz=timezone.utc)
    
    # 1. Project folder files are automatically protected regardless of liveness
    project_label = SemanticLabel(SemanticKind.project, 1.0, "Project folder", "heuristic")
    project_item = StorageItem(
        stable_id=uuid4(),
        path=Path("C:/dev/proj/main.py"),
        size_bytes=100,
        modified_time=now - timedelta(days=60), # very old
        kind=FileKind.file
    )
    rec_project = engine.evaluate(project_item, project_label)
    assert rec_project.suggested_action == ActionType.protect
    
    # 2. Active files are ignored to prevent background GC from eating live buffers
    cache_label = SemanticLabel(SemanticKind.cache, 1.0, "Cache files", "heuristic")
    active_item = StorageItem(
        stable_id=uuid4(),
        path=Path("C:/AppData/cache/temp.tmp"),
        size_bytes=50 * 1024 * 1024,
        modified_time=now - timedelta(minutes=5), # active
        kind=FileKind.file
    )
    rec_active = engine.evaluate(active_item, cache_label)
    assert rec_active.suggested_action == ActionType.ignore
    
    # 3. Stale cache files (exceeding 10MB threshold) are quarantined
    stale_item = StorageItem(
        stable_id=uuid4(),
        path=Path("C:/AppData/cache/temp_old.tmp"),
        size_bytes=15 * 1024 * 1024, # > 10MB
        modified_time=now - timedelta(days=60), # stale
        kind=FileKind.file
    )
    rec_stale = engine.evaluate(stale_item, cache_label)
    assert rec_stale.suggested_action == ActionType.quarantined
