from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .audit import AuditLogger
from .domain import CleanupRecommendation, SemanticLabel, StorageItem
from .inventory import InMemoryInventoryStore
from .quarantine import QuarantineManager
from .recommendation import RecommendationEngine


@runtime_checkable
class SemanticClassifierProtocol(Protocol):
    """Any classifier that can label a batch of StorageItems with SemanticLabels."""

    def classify_batch(self, items: list[StorageItem]) -> list[SemanticLabel]: ...


@runtime_checkable
class PolicyEvaluatorProtocol(Protocol):
    """Any policy evaluator that can produce a CleanupRecommendation."""

    def evaluate(self, item: StorageItem, label: SemanticLabel) -> CleanupRecommendation: ...


@dataclass(slots=True)
class StorageStewardEngine:
    inventory: InMemoryInventoryStore
    classifier: SemanticClassifierProtocol
    policy: PolicyEvaluatorProtocol
    recommender: RecommendationEngine
    quarantine: QuarantineManager
    audit: AuditLogger
    _last_recommendations: list[CleanupRecommendation] = field(default_factory=list)

    def ingest(self, items: list[StorageItem]) -> list[CleanupRecommendation]:
        self.inventory.upsert(items)
        recommendations: list[CleanupRecommendation] = []
        
        # Duplicate detection pass
        hashes: dict[str, list[StorageItem]] = {}
        for item in items:
            if item.hash_value is not None:
                hashes.setdefault(item.hash_value, []).append(item)
                
        labels = self.classifier.classify_batch(items)
        
        for item, label in zip(items, labels):
            # Duplicate handling
            if item.hash_value and len(hashes[item.hash_value]) > 1:
                # Keep the first one, recommend deleting the rest
                if item != hashes[item.hash_value][0]:
                    from .domain import RiskTier, ActionType
                    recommendation = CleanupRecommendation(
                        item_id=item.stable_id,
                        path=item.path,
                        reason=f"Exact bit-for-bit duplicate found. Matches: {hashes[item.hash_value][0].path}",
                        risk_tier=RiskTier.safe,
                        confidence=1.0,
                        estimated_space=item.size_bytes,
                        suggested_action=ActionType.quarantined
                    )
                    recommendations.append(recommendation)
                    self.audit.append("item_recommended", str(item.path), recommendation.reason)
                    continue

            recommendation = self.policy.evaluate(item, label)
            recommendations.append(recommendation)
            self.audit.append("item_recommended", str(item.path), recommendation.reason)
        ranked = self.recommender.select_threshold(recommendations)
        self._last_recommendations = ranked
        return ranked
