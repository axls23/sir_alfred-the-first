from __future__ import annotations

from ..quarantine import QuarantineListener, QuarantineEntry
from ..domain import PolicyRule, ActionType, SemanticKind, StorageItem
from ..repositories import SQLitePolicyStore
from ..persistence import SQLiteDatabase
from .llm_harness import LLMHarness

class IntelligentFeedbackLearner(QuarantineListener):
    def __init__(self, database: SQLiteDatabase, engine, harness: LLMHarness):
        self.database = database
        self.engine = engine
        self.harness = harness

    def on_item_restored(self, entry: QuarantineEntry) -> None:
        original_path = entry.original_path
        
        system_prompt = (
            "You are an AI assistant helping a smart storage manager adapt to user behavior. "
            "The user just restored a file from quarantine. Infer why they restored it and generate "
            "a generalized rule (a path substring to protect). "
            "You MUST output valid JSON with two fields:\n"
            '1. "protect_substring": a string representing a path segment that should be protected from future quarantine. (e.g., "my_project_folder")\n'
            '2. "reasoning": a short explanation of the inference.\n'
            "Respond ONLY with JSON."
        )

        user_prompt = f"The user just restored the file: {original_path}\nWhat path substring should we protect?"

        response = self.harness.prompt_json(system_prompt, user_prompt)
        
        folder_name = original_path.parent.name
        reasoning = f"Generated protection rule for folder '{folder_name}' due to restore of '{original_path.name}' (Fallback)"
        protect_substring = folder_name

        if "error" not in response:
            inferred_substring = response.get("protect_substring", folder_name)
            if inferred_substring and isinstance(inferred_substring, str):
                protect_substring = inferred_substring
            inferred_reasoning = response.get("reasoning", reasoning)
            if inferred_reasoning:
                reasoning = inferred_reasoning

        # Skip common generic system/user directories to avoid overly broad rules.
        ignored_names = {
            "", "c:", "users", "documents", "downloads", "desktop",
            "temp", "appdata", "local", "roaming", "system32", "windows", "\\"
        }

        if protect_substring and protect_substring.lower() not in ignored_names:
            rule = PolicyRule(
                path_contains=(protect_substring,),
                action=ActionType.protect,
                priority=250,  # High priority override for intelligent learning
                created_by="intelligent-feedback-learner",
            )

            policy_store = SQLitePolicyStore(self.database)
            policy_store.upsert([rule])

            # Reload engine policy rules
            if hasattr(self.engine, 'policy'):
                self.engine.policy.rules = policy_store.list_active()

            # Log to audit trail
            if hasattr(self.engine, 'audit'):
                self.engine.audit.append(
                    "intelligent_rule_created",
                    protect_substring,
                    f"Inference: {reasoning}"
                )

    def on_item_cleaned(self, item: StorageItem) -> None:
        """Learn from positive custom-clean approval."""
        original_path = item.path
        
        system_prompt = (
            "You are an AI assistant helping a smart storage manager adapt to user behavior. "
            "The user just approved a custom native cleanup of a directory. "
            "Infer why they cleaned it and generate a generalized rule (a path substring to target). "
            "You MUST output valid JSON with two fields:\n"
            '1. "target_substring": a string representing a path segment that should be flagged for custom-clean. (e.g., ".npm/_cacache")\n'
            '2. "reasoning": a short explanation of the inference.\n'
            "Respond ONLY with JSON."
        )

        user_prompt = f"The user just natively cleaned the folder: {original_path}\nWhat path substring should we target for future custom cleans?"

        response = self.harness.prompt_json(system_prompt, user_prompt)
        
        folder_name = original_path.name
        reasoning = f"Generated custom-clean rule for folder '{folder_name}' due to user approval."
        target_substring = folder_name

        if "error" not in response:
            inferred_substring = response.get("target_substring", folder_name)
            if inferred_substring and isinstance(inferred_substring, str):
                target_substring = inferred_substring
            inferred_reasoning = response.get("reasoning", reasoning)
            if inferred_reasoning:
                reasoning = inferred_reasoning

        if target_substring and len(target_substring) > 2:
            rule = PolicyRule(
                path_contains=(target_substring,),
                action=ActionType.custom_clean,
                priority=250,
                created_by="intelligent-feedback-learner",
            )

            policy_store = SQLitePolicyStore(self.database)
            policy_store.upsert([rule])

            if hasattr(self.engine, 'policy'):
                self.engine.policy.rules = policy_store.list_active()

            if hasattr(self.engine, 'audit'):
                self.engine.audit.append(
                    "intelligent_rule_created",
                    target_substring,
                    f"Inference: {reasoning} (Action: custom-clean)"
                )
