from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable

from .domain import CleanupRecommendation


@dataclass(slots=True)
class RecommendationEngine:
    minimum_reclaimable_bytes: int = 5 * 1024 * 1024 * 1024

    def rank(self, recommendations: Iterable[CleanupRecommendation]) -> list[CleanupRecommendation]:
        ranked = sorted(
            recommendations,
            key=lambda recommendation: (
                recommendation.estimated_space,
                recommendation.confidence,
                recommendation.risk_tier.value,
            ),
            reverse=True,
        )
        return [item for item in ranked if item.estimated_space > 0]

    def select_threshold(self, recommendations: Iterable[CleanupRecommendation]) -> list[CleanupRecommendation]:
        ranked = self.rank(recommendations)
        selected: list[CleanupRecommendation] = []
        total = 0
        for recommendation in ranked:
            selected.append(recommendation)
            total += recommendation.estimated_space
            if total >= self.minimum_reclaimable_bytes:
                break
        return selected
