from __future__ import annotations

from dataclasses import dataclass, field

from .domain import ActionType, CleanupRecommendation, PolicyRule, RiskTier, SemanticKind, SemanticLabel, StorageItem


@dataclass(slots=True)
class RuleBasedPolicyEngine:
    rules: list[PolicyRule] = field(default_factory=list)

    def evaluate(self, item: StorageItem, label: SemanticLabel) -> CleanupRecommendation:
        matched_rule = self._match_rule(item, label)
        if matched_rule is not None:
            action = matched_rule.action
        elif label.kind in {SemanticKind.cache, SemanticKind.temp, SemanticKind.log}:
            action = ActionType.quarantined if item.size_bytes >= 100 * 1024 * 1024 else ActionType.ask
        elif label.kind in {SemanticKind.installer, SemanticKind.archive}:
            action = ActionType.ask
        elif label.kind in {SemanticKind.protected, SemanticKind.project}:
            action = ActionType.protect
        else:
            action = ActionType.ask

        risk_tier = self._risk_tier(label.kind, action)
        reason = matched_rule.action.value if matched_rule is not None else label.reasoning
        suggested_action = action if action in {ActionType.quarantined, ActionType.ask, ActionType.protect, ActionType.ignore} else ActionType.ask
        return CleanupRecommendation(
            item_id=item.stable_id,
            path=item.path,
            reason=reason,
            risk_tier=risk_tier,
            confidence=label.confidence,
            estimated_space=item.size_bytes,
            suggested_action=suggested_action,
        )

    def _match_rule(self, item: StorageItem, label: SemanticLabel) -> PolicyRule | None:
        matches = [rule for rule in self.rules if rule.matches(item, label)]
        if not matches:
            return None
        return sorted(matches, key=lambda rule: rule.priority, reverse=True)[0]

    @staticmethod
    def _risk_tier(kind: SemanticKind, action: ActionType) -> RiskTier:
        if kind in {SemanticKind.protected, SemanticKind.project} or action == ActionType.protect:
            return RiskTier.protected
        if kind in {SemanticKind.cache, SemanticKind.temp, SemanticKind.log} and action in {ActionType.quarantined, ActionType.ignore}:
            return RiskTier.safe
        return RiskTier.review
