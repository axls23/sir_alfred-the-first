from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .audit import AuditLogger
from .domain import PolicyRule, SemanticKind, ActionType
from .host_config import HostConfig
from .host_notification import ConsoleNotificationPresenter, HostNotificationPresenter, WindowsToastNotificationPresenter
from .inventory import InMemoryInventoryStore
from .persistence import SQLiteDatabase
from .repositories import SQLiteAuditLogger, SQLiteInventoryStore, SQLitePolicyStore, SQLiteQuarantineManager, SQLiteDirectoryCache
from .orchestrator import StorageStewardEngine
from .policy import RuleBasedPolicyEngine
from .quarantine import QuarantineManager
from .recommendation import RecommendationEngine
from .scan_loop import EventDrivenScanLoop, ScheduledScanLoop, ScanResult
from .semantic import HeuristicSemanticClassifier
from .ui import UiRecommendation, render_html_report
from .windows_adapter import WindowsKnownFolderResolver, WindowsScanCoordinator
from .ui_server import StorageStewardHttpServer
from .tray_icon import StorageStewardTrayIcon
from .watcher import DirectoryWatcher
from .intelligence import LLMHarness, DirectoryClassifier, ContextualRiskPolicyEngine, IntelligentFeedbackLearner
from .intelligence.inference_manager import LlamaServerManager


def _default_rules() -> list[PolicyRule]:
    return [
        PolicyRule(path_contains=("windows", "system32", "program files"), kinds=(SemanticKind.protected,), action=ActionType.protect, priority=1000),
        PolicyRule(path_contains=("documents",), kinds=(SemanticKind.project, SemanticKind.protected), action=ActionType.protect, priority=100),
        PolicyRule(path_contains=("appdata",), kinds=(SemanticKind.protected,), action=ActionType.protect, priority=90),
        PolicyRule(kinds=(SemanticKind.npm_cache, SemanticKind.pip_cache), action=ActionType.custom_clean, priority=85),
        PolicyRule(path_contains=("temp",), kinds=(SemanticKind.temp, SemanticKind.cache, SemanticKind.log), action=ActionType.quarantined, priority=80),
    ]


@dataclass(slots=True)
class HostService:
    config: HostConfig
    llama_endpoint: str = "http://localhost:8080/v1/chat/completions"
    llama_model_path: str = r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf"
    notification: HostNotificationPresenter = field(default_factory=WindowsToastNotificationPresenter)
    _engine: StorageStewardEngine | None = field(init=False, default=None)
    _database: SQLiteDatabase | None = field(init=False, default=None)
    _scan_loop: ScheduledScanLoop | EventDrivenScanLoop | None = field(init=False, default=None)
    _http_server: StorageStewardHttpServer | None = field(init=False, default=None)
    _tray_icon: StorageStewardTrayIcon | None = field(init=False, default=None)
    _watcher: DirectoryWatcher | None = field(init=False, default=None)
    _server_manager: LlamaServerManager | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        if not self.config.enable_notifications:
            from .host_notification import NullNotificationPresenter
            self.notification = NullNotificationPresenter()
        self._database = SQLiteDatabase(self.config.database_path)
        inventory = SQLiteInventoryStore(self._database)
        policy_store = SQLitePolicyStore(self._database)
        if not policy_store.list_active():
            policy_store.upsert(_default_rules())

        dir_cache = SQLiteDirectoryCache(self._database)
        
        self._server_manager = LlamaServerManager(model_path=self.llama_model_path, port=8080)
        self._server_manager.start()

        harness = LLMHarness(endpoint=self.llama_endpoint)
        policy = ContextualRiskPolicyEngine(harness=harness, rules=policy_store.list_active())

        self._engine = StorageStewardEngine(
            inventory=inventory,
            classifier=DirectoryClassifier(cache=dir_cache, harness=harness),
            policy=policy,
            recommender=RecommendationEngine(minimum_reclaimable_bytes=self.config.min_reclaimable_bytes),
            quarantine=SQLiteQuarantineManager(self._database, root=self.config.quarantine_root),
            audit=SQLiteAuditLogger(self._database),
        )

        adaptive_listener = IntelligentFeedbackLearner(self._database, self._engine, harness=harness)
        self._engine.quarantine.listeners.append(adaptive_listener)

    @property
    def engine(self) -> StorageStewardEngine:
        if self._engine is None:
            raise RuntimeError("host service not initialized")
        return self._engine

    def scan_once(self) -> ScanResult:
        resolver = WindowsKnownFolderResolver() if self.config.use_windows_known_folders else None
        roots = self.config.scan_roots if self.config.scan_roots else (resolver.resolve() if resolver else [])
        coordinator = WindowsScanCoordinator(engine=self.engine, audit=self.engine.audit, resolver=resolver or WindowsKnownFolderResolver())
        items = coordinator.collect_items([Path(root) for root in roots])
        started = datetime.now(tz=timezone.utc)
        recommendations = self.engine.ingest(items)
        self._persist_results(recommendations, [Path(root) for root in roots], len(items), started)
        if recommendations:
            total = sum(item.estimated_space for item in recommendations)
            dashboard_url = f"http://localhost:{self.config.dashboard_port}/"
            self.notification.notify("Storage Steward", f"Found {total} bytes of cleanup candidates", action_url=dashboard_url)
        return ScanResult(items_discovered=len(items), recommendations=recommendations, scanned_roots=[Path(root) for root in roots])

    def run_forever(self, mode: str = "scheduled") -> None:
        # Start local HTTP server for dashboard UI
        self._http_server = StorageStewardHttpServer(service=self, port=self.config.dashboard_port)
        self._http_server.start()

        # Start tray icon dynamically
        try:
            self._tray_icon = StorageStewardTrayIcon(service=self)
            self._tray_icon.start()
        except Exception as exc:
            print(f"Warning: Could not launch system tray icon: {exc}")

        if mode == "event":
            loop = EventDrivenScanLoop(scan_callback=self.scan_once)
            self._scan_loop = loop

            # Resolve roots and start watcher
            resolver = WindowsKnownFolderResolver() if self.config.use_windows_known_folders else None
            roots = self.config.scan_roots if self.config.scan_roots else (resolver.resolve() if resolver else [])
            self._watcher = DirectoryWatcher(roots=[Path(r) for r in roots], change_callback=loop.notify_change)
            self._watcher.start()
        else:
            loop = ScheduledScanLoop(scan_callback=self.scan_once, interval_seconds=self.config.scan_interval_seconds)
            self._scan_loop = loop
        loop.start()

    def stop(self) -> None:
        if self._scan_loop is not None:
            self._scan_loop.stop()
        if self._watcher is not None:
            self._watcher.stop()
        if self._http_server is not None:
            self._http_server.stop()
        if self._tray_icon is not None:
            self._tray_icon.stop()
        if self._server_manager is not None:
            self._server_manager.stop()

    def _persist_results(self, recommendations, roots: list[Path], items_count: int, started: datetime) -> None:
        self.config.results_cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scan_timestamp": started.isoformat(),
            "scan_roots": [str(root) for root in roots],
            "items_discovered": items_count,
            "recommendations_count": len(recommendations),
            "total_reclaimable_bytes": sum(item.estimated_space for item in recommendations),
            "recommendations": [
                {
                    "item_id": str(item.item_id),
                    "path": str(item.path),
                    "reason": item.reason,
                    "risk_tier": item.risk_tier.value,
                    "confidence": item.confidence,
                    "estimated_space": item.estimated_space,
                    "suggested_action": item.suggested_action.value,
                }
                for item in recommendations
            ],
        }
        self.config.results_cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        html_path = self.config.results_cache_path.with_suffix(".html")
        render_html_report(
            output_path=html_path,
            scan_timestamp=payload["scan_timestamp"],
            scanned_roots=payload["scan_roots"],
            recommendations=[
                UiRecommendation(
                    path=item["path"],
                    reason=item["reason"],
                    risk_tier=item["risk_tier"],
                    estimated_space=item["estimated_space"],
                    suggested_action=item["suggested_action"],
                    confidence=item["confidence"],
                )
                for item in payload["recommendations"]
            ],
        )
