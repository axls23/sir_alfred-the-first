from __future__ import annotations

from pathlib import Path
from .quarantine import QuarantineListener, QuarantineEntry
from .domain import PolicyRule, ActionType
from .repositories import SQLitePolicyStore
from .persistence import SQLiteDatabase


class AdaptivePolicyQuarantineListener(QuarantineListener):
    def __init__(self, database: SQLiteDatabase, engine):
        self.database = database
        self.engine = engine

    def on_item_restored(self, entry: QuarantineEntry) -> None:
        # User restored a quarantined item. Protect its parent folder.
        original_path = entry.original_path
        parent = original_path.parent
        folder_name = parent.name

        # Skip common generic system/user directories to avoid overly broad rules.
        ignored_names = {
            "",
            "c:",
            "users",
            "documents",
            "downloads",
            "desktop",
            "temp",
            "appdata",
            "local",
            "roaming",
            "system32",
            "windows",
        }

        if folder_name and folder_name.lower() not in ignored_names:
            rule = PolicyRule(
                path_contains=(folder_name,),
                action=ActionType.protect,
                priority=200,  # High priority override
                created_by="adaptive-learning",
            )

            policy_store = SQLitePolicyStore(self.database)
            policy_store.upsert([rule])

            # Reload engine policy rules
            self.engine.policy.rules = policy_store.list_active()

            # Log to audit trail
            self.engine.audit.append(
                "adaptive_rule_created",
                folder_name,
                f"Generated protection rule for folder '{folder_name}' due to restore of '{original_path.name}'",
            )
