from __future__ import annotations

from dataclasses import dataclass, field

from .llm_harness import LLMHarness
from .liveness import DecayLivenessEvaluator
from ..domain import ActionType, CleanupRecommendation, PolicyRule, RiskTier, SemanticKind, SemanticLabel, StorageItem

@dataclass(slots=True)
class ContextualRiskPolicyEngine:
    harness: LLMHarness
    rules: list[PolicyRule] = field(default_factory=list)
    liveness_evaluator: DecayLivenessEvaluator = field(default_factory=DecayLivenessEvaluator)

    def evaluate(self, item: StorageItem, label: SemanticLabel) -> CleanupRecommendation:
        # First, respect user-defined static rules
        matched_rule = self._match_rule(item, label)
        if matched_rule is not None:
            action = matched_rule.action
            risk_tier = self._risk_tier(label.kind, action)
            return CleanupRecommendation(
                item_id=item.stable_id,
                path=item.path,
                reason=f"Matched user rule {matched_rule.rule_id}",
                risk_tier=risk_tier,
                confidence=1.0,
                estimated_space=item.size_bytes,
                suggested_action=action,
            )

        # Evaluate time-decay liveness
        liveness = self.liveness_evaluator.evaluate(item)

        # Safety: Protect active files or project environments
        if label.kind in {SemanticKind.protected, SemanticKind.project}:
            return CleanupRecommendation(
                item_id=item.stable_id,
                path=item.path,
                reason=f"Folder classified as protected/project environment ({label.reasoning}).",
                risk_tier=RiskTier.protected,
                confidence=label.confidence,
                estimated_space=item.size_bytes,
                suggested_action=ActionType.protect,
            )

        # If file is recently modified/accessed (high liveness), do not clean up automatically
        if liveness > 0.5:
            return CleanupRecommendation(
                item_id=item.stable_id,
                path=item.path,
                reason=f"Item is active (liveness: {liveness:.2f}). Skipping background GC.",
                risk_tier=RiskTier.protected,
                confidence=label.confidence,
                estimated_space=item.size_bytes,
                suggested_action=ActionType.ignore,
            )

        # For stale items lacking a user rule, consult the LLM for risk assessment
        system_prompt = (
            "You are an intelligent system risk assessor for a disk cleanup utility. "
            "Given a file's metadata, semantic label, and reasoning, determine the safest action "
            "and the associated risk of taking that action. "
            "You MUST output valid JSON with three fields:\n"
            '1. "action": one of ["quarantined", "ask", "ignore", "protect", "cleaned", "archived"]\n'
            '2. "risk_tier": one of ["safe", "review", "protected"]\n'
            '3. "reasoning": a clear explanation answering exactly whether we should keep or delete this item and why. (Max 15 words)\n'
            "Respond ONLY with JSON."
        )

        user_prompt = (
            f"Path: {item.path}\n"
            f"Size: {item.size_bytes} bytes\n"
            f"Semantic Kind: {label.kind.value}\n"
            f"Semantic Reasoning: {label.reasoning}\n"
            f"Liveness Score: {liveness:.2f}\n"
        )

        response = self.harness.prompt_json(system_prompt, user_prompt, max_tokens=120)
        if "error" not in response:
            try:
                action_str = response.get("action", "ask").lower()
                risk_str = response.get("risk_tier", "review").lower()
                reasoning = response.get("reasoning", "LLM risk assessment")

                action = ActionType(action_str) if action_str in ActionType.__members__ else ActionType.ask
                risk_tier = RiskTier(risk_str) if risk_str in RiskTier.__members__ else RiskTier.review

                return CleanupRecommendation(
                    item_id=item.stable_id,
                    path=item.path,
                    reason=reasoning,
                    risk_tier=risk_tier,
                    confidence=0.85,
                    estimated_space=item.size_bytes,
                    suggested_action=action,
                )
            except Exception:
                pass

        # Fallback handling for stale known kinds
        return self._fallback_evaluate(item, label, liveness)

    def _fallback_evaluate(self, item: StorageItem, label: SemanticLabel, liveness: float) -> CleanupRecommendation:
        # Fallback to basic heuristics for stale items
        if label.kind in {SemanticKind.cache, SemanticKind.temp, SemanticKind.log}:
            action = ActionType.quarantined if item.size_bytes >= 10 * 1024 * 1024 else ActionType.ask
        elif label.kind in {SemanticKind.installer, SemanticKind.archive}:
            action = ActionType.ask
        else:
            action = ActionType.ask

        risk_tier = self._risk_tier(label.kind, action)
        return CleanupRecommendation(
            item_id=item.stable_id,
            path=item.path,
            reason=f"Stale item (liveness: {liveness:.2f}). Heuristic action: {action.value}.",
            risk_tier=risk_tier,
            confidence=label.confidence,
            estimated_space=item.size_bytes,
            suggested_action=action,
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

