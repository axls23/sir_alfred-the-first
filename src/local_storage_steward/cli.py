from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    # Allow `python cli.py` from inside the package directory.
    sys.path.append(str(Path(__file__).resolve().parents[1]))

    from local_storage_steward.audit import InMemoryAuditLogger
    from local_storage_steward.host_config import HostConfig
    from local_storage_steward.host_service import HostService
    from local_storage_steward.inventory import InMemoryInventoryStore
    from local_storage_steward.orchestrator import StorageStewardEngine
    from local_storage_steward.policy import RuleBasedPolicyEngine
    from local_storage_steward.quarantine import QuarantineManager
    from local_storage_steward.recommendation import RecommendationEngine
    from local_storage_steward.semantic import HeuristicSemanticClassifier
    from local_storage_steward.windows_adapter import WindowsKnownFolderResolver, WindowsScanCoordinator
else:
    from .audit import InMemoryAuditLogger
    from .host_config import HostConfig
    from .host_service import HostService
    from .inventory import InMemoryInventoryStore
    from .orchestrator import StorageStewardEngine
    from .policy import RuleBasedPolicyEngine
    from .quarantine import QuarantineManager
    from .recommendation import RecommendationEngine
    from .semantic import HeuristicSemanticClassifier
    from .ui import (
        UiRecommendation,
        load_recommendations_from_json,
        open_html_report,
        render_html_report,
        show_tk_summary,
    )
    from .windows_adapter import WindowsKnownFolderResolver, WindowsScanCoordinator


@dataclass(slots=True)
class CliResult:
    recommendations: list
    scanned_roots: list[Path]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="local-storage-steward")
    subparsers = parser.add_subparsers(dest="command")

    scan_parser = subparsers.add_parser("scan", help="Run a one-shot scan")
    scan_parser.add_argument("--root", action="append", default=[], help="Scan a specific root folder instead of Windows known folders.")
    scan_parser.add_argument("--quarantine-root", default=str(Path.cwd() / ".quarantine"), help="Folder used to quarantine files when applying actions.")
    scan_parser.add_argument("--min-bytes", type=int, default=5 * 1024 * 1024 * 1024, help="Minimum total reclaimable bytes before reporting a result.")
    scan_parser.add_argument("--apply", action="store_true", help="Quarantine recommended items after reporting them.")
    scan_parser.add_argument("--open-ui", action="store_true", help="Open the UI after scan completes.")
    scan_parser.add_argument("--ui-mode", choices=["html", "tk"], default="html", help="UI mode when --open-ui is set.")
    scan_parser.add_argument("--results-cache-path", default=str(Path.cwd() / "last_scan.json"), help="Path to store the latest scan snapshot.")
    scan_parser.add_argument("--database-path", default=None, help="SQLite database file. Enables intelligence layer with caching.")
    scan_parser.add_argument("--llama-endpoint", default="http://localhost:8080/v1/chat/completions", help="llama.cpp OpenAI-compatible endpoint.")
    scan_parser.add_argument("--llama-model-path", default=r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf", help="Path to the local GGUF model file.")

    serve_parser = subparsers.add_parser("serve", help="Run the long-lived host process")
    serve_parser.add_argument("--mode", choices=["scheduled", "event"], default="scheduled")
    serve_parser.add_argument("--root", action="append", default=[], help="Scan specific roots in service mode.")
    serve_parser.add_argument("--database-path", default=str(Path.cwd() / "storage_steward.sqlite3"), help="SQLite database file for persistent state.")
    serve_parser.add_argument("--results-cache-path", default=str(Path.cwd() / "last_scan.json"), help="Path for the latest scan snapshot.")
    serve_parser.add_argument("--quarantine-root", default=str(Path.cwd() / ".quarantine"), help="Folder used to quarantine files when applying actions.")
    serve_parser.add_argument("--scan-interval-seconds", type=float, default=3600.0, help="Delay between scheduled scans.")
    serve_parser.add_argument("--min-bytes", type=int, default=5 * 1024 * 1024 * 1024, help="Minimum total reclaimable bytes before reporting a result.")
    serve_parser.add_argument("--install-task", action="store_true", help="Create a Windows scheduled task and exit.")
    serve_parser.add_argument("--uninstall-task", action="store_true", help="Remove the Windows scheduled task and exit.")
    serve_parser.add_argument("--task-name", default="LocalStorageSteward", help="Windows scheduled task name.")
    serve_parser.add_argument("--no-notifications", action="store_true", help="Disable user-facing notifications.")
    serve_parser.add_argument("--llama-endpoint", default="http://localhost:8080/v1/chat/completions", help="llama.cpp OpenAI-compatible endpoint.")
    serve_parser.add_argument("--llama-model-path", default=r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf", help="Path to the local GGUF model file.")

    ui_parser = subparsers.add_parser("ui", help="Open UI from latest saved results")
    ui_parser.add_argument("--results-cache-path", default=str(Path.cwd() / "last_scan.json"), help="Path to a saved scan snapshot JSON file.")
    ui_parser.add_argument("--ui-mode", choices=["html", "tk"], default="html", help="UI mode to open.")

    return parser


def build_engine(minimum_reclaimable_bytes: int, quarantine_root: Path, database_path: str | None = None, llama_endpoint: str = "http://localhost:8080/v1/chat/completions", llama_model_path: str = r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf") -> StorageStewardEngine:
    """Build the engine with intelligence support when a database path is provided.

    Falls back to pure heuristics if the vLLM server is unreachable or no database is given.
    """
    if database_path is not None:
        try:
            from .persistence import SQLiteDatabase
            from .repositories import SQLiteDirectoryCache, SQLitePolicyStore, SQLiteInventoryStore, SQLiteAuditLogger, SQLiteQuarantineManager
            from .intelligence import LLMHarness, DirectoryClassifier, ContextualRiskPolicyEngine
            from .intelligence.inference_manager import LlamaServerManager

            # Start the inference server for scan mode
            server_manager = LlamaServerManager(model_path=llama_model_path)
            server_manager.start()

            db = SQLiteDatabase(Path(database_path))
            harness = LLMHarness(endpoint=llama_endpoint)
            dir_cache = SQLiteDirectoryCache(db)
            policy_store = SQLitePolicyStore(db)
            rules = policy_store.list_active()

            return StorageStewardEngine(
                inventory=SQLiteInventoryStore(db),
                classifier=DirectoryClassifier(cache=dir_cache, harness=harness),
                policy=ContextualRiskPolicyEngine(harness=harness, rules=rules),
                recommender=RecommendationEngine(minimum_reclaimable_bytes=minimum_reclaimable_bytes),
                quarantine=SQLiteQuarantineManager(db, root=quarantine_root),
                audit=SQLiteAuditLogger(db),
            )
        except Exception as exc:
            print(f"Warning: Intelligence layer init failed ({exc}), falling back to heuristics.")

    # Fallback: pure heuristic mode (no DB, no LLM)
    return StorageStewardEngine(
        inventory=InMemoryInventoryStore(),
        classifier=HeuristicSemanticClassifier(),
        policy=RuleBasedPolicyEngine(),
        recommender=RecommendationEngine(minimum_reclaimable_bytes=minimum_reclaimable_bytes),
        quarantine=QuarantineManager(root=quarantine_root),
        audit=InMemoryAuditLogger(),
    )


def run(args: argparse.Namespace | None = None) -> CliResult:
    parser = build_parser()
    parsed = parser.parse_args() if args is None else args
    if getattr(parsed, "command", None) in {"serve", "ui"}:
        return CliResult(recommendations=[], scanned_roots=[])

    min_bytes = getattr(parsed, "min_bytes", 5 * 1024 * 1024 * 1024)
    quarantine_root = getattr(parsed, "quarantine_root", str(Path.cwd() / ".quarantine"))
    root = getattr(parsed, "root", [])
    apply = getattr(parsed, "apply", False)
    results_cache_path = getattr(parsed, "results_cache_path", str(Path.cwd() / "last_scan.json"))
    open_ui = getattr(parsed, "open_ui", False)
    ui_mode = getattr(parsed, "ui_mode", "html")
    database_path = getattr(parsed, "database_path", None)
    llama_endpoint = getattr(parsed, "llama_endpoint", "http://localhost:8080/v1/chat/completions")
    llama_model_path = getattr(parsed, "llama_model_path", r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf")

    engine = build_engine(min_bytes, Path(quarantine_root), database_path=database_path, llama_endpoint=llama_endpoint, llama_model_path=llama_model_path)
    if root:
        roots = [Path(r) for r in root]
        recommendations = _scan_roots(engine, roots)
        scanned_roots = roots
    else:
        coordinator = WindowsScanCoordinator(engine=engine, audit=engine.audit, resolver=WindowsKnownFolderResolver())
        recommendations = coordinator.scan_known_folders()
        scanned_roots = coordinator.resolver.resolve()

    if apply and recommendations:
        for recommendation in recommendations:
            item = engine.inventory.get(recommendation.item_id)
            if item is not None:
                engine.quarantine.quarantine(item)
                engine.audit.append("item_quarantined", str(item.path), recommendation.reason)

    utc_now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    snapshot = {
        "scan_timestamp": utc_now.isoformat(),
        "scan_roots": [str(r) for r in scanned_roots],
        "recommendations": [
            {
                "path": str(item.path),
                "reason": item.reason,
                "risk_tier": item.risk_tier.value,
                "estimated_space": item.estimated_space,
                "suggested_action": item.suggested_action.value,
                "confidence": item.confidence,
            }
            for item in recommendations
        ],
    }
    results_path = Path(results_cache_path)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(__import__("json").dumps(snapshot, indent=2), encoding="utf-8")

    if open_ui:
        _open_ui_from_snapshot(results_path, ui_mode)

    _print_report(recommendations, scanned_roots)
    return CliResult(recommendations=recommendations, scanned_roots=scanned_roots)



def run_service(args: argparse.Namespace | None = None) -> int:
    parser = build_parser()
    parsed = parser.parse_args() if args is None else args

    if getattr(parsed, "install_task", False):
        from .host_task_launcher import install_scheduled_task

        install_scheduled_task()
        return 0

    if getattr(parsed, "uninstall_task", False):
        from .host_task_launcher import uninstall_scheduled_task

        uninstall_scheduled_task()
        return 0

    config = HostConfig(
        database_path=Path(parsed.database_path),
        quarantine_root=Path(parsed.quarantine_root),
        results_cache_path=Path(parsed.results_cache_path),
        scan_interval_seconds=parsed.scan_interval_seconds,
        min_reclaimable_bytes=parsed.min_bytes,
        scan_roots=[Path(root) for root in parsed.root],
        use_windows_known_folders=not parsed.root,
    )
    service = HostService(config=config, llama_endpoint=parsed.llama_endpoint, llama_model_path=parsed.llama_model_path)
    service.config.enable_notifications = not parsed.no_notifications
    service.run_forever(mode=parsed.mode)
    return 0


def run_ui(args: argparse.Namespace | None = None) -> int:
    parser = build_parser()
    parsed = parser.parse_args() if args is None else args
    _open_ui_from_snapshot(Path(parsed.results_cache_path), parsed.ui_mode)
    return 0


def _scan_roots(engine: StorageStewardEngine, roots: list[Path]):
    from .domain import StorageItem

    items: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        if root.is_file():
            items.append(root)
            continue
        if root.is_dir():
            for child in root.rglob("*"):
                try:
                    if child.is_file() or child.is_dir():
                        items.append(child)
                except OSError:
                    continue
    return engine.ingest([StorageItem.from_path(path) for path in items])


def _print_report(recommendations, scanned_roots: list[Path]) -> None:
    print(f"Scanned roots: {len(scanned_roots)}")
    for root in scanned_roots:
        print(f"- {root}")
    print(f"Recommendations: {len(recommendations)}")
    for recommendation in recommendations[:10]:
        print(f"- {recommendation.path} | {recommendation.suggested_action.value} | {recommendation.estimated_space} bytes | {recommendation.reason}")


def _open_ui_from_snapshot(results_path: Path, ui_mode: str) -> None:
    if not results_path.exists():
        print(f"No saved results found at: {results_path}")
        return
    scan_timestamp, scan_roots, recommendations = load_recommendations_from_json(results_path)
    if ui_mode == "tk":
        show_tk_summary(recommendations)
        return
    html_path = results_path.with_suffix(".html")
    render_html_report(html_path, scan_timestamp, scan_roots, recommendations)
    open_html_report(html_path)


def main() -> int:
    parser = build_parser()
    parsed = parser.parse_args()
    if getattr(parsed, "command", None) == "serve":
        return run_service(parsed)
    if getattr(parsed, "command", None) == "ui":
        return run_ui(parsed)
    run(parsed)
    return 0

if __name__ == "__main__":
    import sys
    sys.exit(main())
