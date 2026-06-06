from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
from pathlib import Path
from uuid import UUID
import urllib.parse

from .domain import PolicyRule, ActionType, SemanticKind


class UIRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress logging request noise to keep service output clean
        pass

    def _set_headers(self, content_type="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(status=204)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path

        if path == "/" or path == "/index.html":
            self._serve_file(Path(__file__).parent / "dashboard.html", "text/html")
        elif path == "/api/recommendations":
            self._get_recommendations()
        elif path == "/api/quarantine/list":
            self._get_quarantine_list()
        elif path == "/api/rules":
            self._get_rules()
        elif path == "/api/audit":
            self._get_audit()
        elif path == "/api/intelligence/stats":
            self._get_intelligence_stats()
        else:
            self.send_error(404, "File Not Found")

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path

        if path == "/api/quarantine/apply":
            self._post_quarantine_apply()
        elif path == "/api/quarantine/restore":
            self._post_quarantine_restore()
        elif path == "/api/rules/add":
            self._post_rules_add()
        elif path == "/api/rules/delete":
            self._post_rules_delete()
        else:
            self.send_error(404, "Endpoint Not Found")

    def _serve_file(self, filepath: Path, content_type: str):
        if not filepath.exists():
            self.send_error(404, "File Not Found")
            return
        content = filepath.read_bytes()
        self._set_headers(content_type)
        self.wfile.write(content)

    def _get_recommendations(self):
        cache_path = self.server.service.config.results_cache_path
        if not cache_path.exists():
            self._set_headers()
            self.wfile.write(json.dumps({"recommendations": []}).encode("utf-8"))
            return
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            self._set_headers()
            self.wfile.write(json.dumps(data).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _get_quarantine_list(self):
        try:
            entries = self.server.service.engine.quarantine.list_active()
            payload = [
                {
                    "quarantine_id": str(entry.quarantine_id),
                    "original_path": str(entry.original_path),
                    "quarantined_path": str(entry.quarantined_path),
                    "quarantine_time": entry.quarantine_time.isoformat(),
                    "retention_expiry": entry.retention_expiry.isoformat(),
                    "restore_count": entry.restore_count,
                    "size_bytes": entry.metadata.get("size_bytes", 0),
                }
                for entry in entries
            ]
            self._set_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _get_rules(self):
        try:
            from .repositories import SQLitePolicyStore
            rules = SQLitePolicyStore(self.server.service._database).list_active()
            payload = [
                {
                    "rule_id": str(rule.rule_id),
                    "path_contains": rule.path_contains,
                    "kinds": [k.value for k in rule.kinds],
                    "min_age_days": rule.min_age_days,
                    "min_size_bytes": rule.min_size_bytes,
                    "action": rule.action.value,
                    "priority": rule.priority,
                    "created_by": rule.created_by,
                    "path_regex": rule.path_regex,
                    "file_extensions": rule.file_extensions,
                    "owner_apps": rule.owner_apps,
                    "max_size_bytes": rule.max_size_bytes,
                    "description": rule.description,
                    "schedule_window": rule.schedule_window,
                }
                for rule in rules
            ]
            self._set_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _get_audit(self):
        try:
            with self.server.service._database.connection() as conn:
                rows = conn.execute("SELECT * FROM audit_log ORDER BY entry_id DESC LIMIT 100").fetchall()
            payload = [
                {
                    "entry_id": row["entry_id"],
                    "timestamp": row["timestamp"],
                    "action": row["action"],
                    "subject": row["subject"],
                    "details": row["details"],
                }
                for row in rows
            ]
            self._set_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _get_intelligence_stats(self):
        """Return intelligence layer statistics: cache hits, LLM calls, kind breakdown."""
        try:
            with self.server.service._database.connection() as conn:
                # Total cached classifications
                cache_total = conn.execute("SELECT COUNT(*) as cnt FROM directory_cache").fetchone()["cnt"]

                # Breakdown by semantic kind
                kind_rows = conn.execute(
                    "SELECT semantic_kind, COUNT(*) as cnt FROM directory_cache GROUP BY semantic_kind ORDER BY cnt DESC"
                ).fetchall()
                kind_breakdown = {row["semantic_kind"]: row["cnt"] for row in kind_rows}

                # Recommendations from latest scan
                cache_path = self.server.service.config.results_cache_path
                recs_data = []
                if cache_path.exists():
                    scan_data = json.loads(cache_path.read_text(encoding="utf-8"))
                    recs_data = scan_data.get("recommendations", [])

                # Count detection paths from reasons (heuristic vs LLM vs cache)
                detection_counts = {"heuristic": 0, "llm_inference": 0, "db_cache": 0, "other": 0}
                for rec in recs_data:
                    reason = rec.get("reason", "").lower()
                    if "heuristic" in reason:
                        detection_counts["heuristic"] += 1
                    elif "llm" in reason or "inference" in reason:
                        detection_counts["llm_inference"] += 1
                    elif "cache" in reason:
                        detection_counts["db_cache"] += 1
                    else:
                        detection_counts["other"] += 1

            payload = {
                "cache_total": cache_total,
                "kind_breakdown": kind_breakdown,
                "detection_counts": detection_counts,
                "total_recommendations": len(recs_data),
            }
            self._set_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _post_quarantine_apply(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            payload = json.loads(body) if body else {}
            item_ids = payload.get("item_ids", None)

            engine = self.server.service.engine
            cache_path = self.server.service.config.results_cache_path

            if not cache_path.exists():
                self._set_headers(status=400)
                self.wfile.write(json.dumps({"error": "No scan results cache exists"}).encode("utf-8"))
                return

            data = json.loads(cache_path.read_text(encoding="utf-8"))
            recs = data.get("recommendations", [])

            quarantined_ids = []
            remaining_recs = []

            for rec in recs:
                rec_id = rec.get("item_id")
                if item_ids is None or rec_id in item_ids:
                    item = engine.inventory.get(UUID(rec_id))
                    if item is not None:
                        action = rec.get("suggested_action")
                        if action == "custom-clean":
                            from .system_executors import execute_custom_cleanup_by_path
                            execute_custom_cleanup_by_path(item.path)
                            if hasattr(engine.quarantine, 'notify_item_cleaned'):
                                engine.quarantine.notify_item_cleaned(item)
                            engine.audit.append("item_cleaned", str(item.path), "Cleaned via custom package manager executor")
                        else:
                            engine.quarantine.quarantine(item)
                            engine.audit.append("item_quarantined", str(item.path), "Quarantined via dashboard API")
                        quarantined_ids.append(rec_id)
                else:
                    remaining_recs.append(rec)

            # Update cache file
            data["recommendations"] = remaining_recs
            data["recommendations_count"] = len(remaining_recs)
            data["total_reclaimable_bytes"] = sum(r.get("estimated_space", 0) for r in remaining_recs)
            cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

            self._set_headers()
            self.wfile.write(json.dumps({"success": True, "quarantined_count": len(quarantined_ids)}).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _post_quarantine_restore(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            payload = json.loads(body)
            quarantine_id = payload.get("quarantine_id")

            if not quarantine_id:
                self._set_headers(status=400)
                self.wfile.write(json.dumps({"error": "quarantine_id is required"}).encode("utf-8"))
                return

            engine = self.server.service.engine
            qid = UUID(quarantine_id)
            original_path = engine.quarantine.restore(qid)
            engine.audit.append("item_restored", str(original_path), "Restored via dashboard API")

            self._set_headers()
            self.wfile.write(json.dumps({"success": True, "restored_path": str(original_path)}).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _post_rules_add(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            payload = json.loads(body)

            path_contains = payload.get("path_contains")
            action = payload.get("action", "protect")
            kinds = payload.get("kinds", [])
            path_regex = payload.get("path_regex") or None
            file_extensions = payload.get("file_extensions", [])
            owner_apps = payload.get("owner_apps", [])
            min_size_bytes = payload.get("min_size_bytes")
            max_size_bytes = payload.get("max_size_bytes")
            min_age_days = payload.get("min_age_days")
            description = payload.get("description", "")

            # At least one filter criterion is required
            if not path_contains and not path_regex and not file_extensions and not owner_apps:
                self._set_headers(status=400)
                self.wfile.write(json.dumps({"error": "At least one filter (path_contains, path_regex, file_extensions, or owner_apps) is required"}).encode("utf-8"))
                return

            rule = PolicyRule(
                path_contains=tuple(path_contains) if path_contains else (),
                action=ActionType(action),
                kinds=tuple(SemanticKind(k) for k in kinds) if kinds else (),
                path_regex=path_regex,
                file_extensions=tuple(file_extensions) if file_extensions else (),
                owner_apps=tuple(owner_apps) if owner_apps else (),
                min_size_bytes=int(min_size_bytes) if min_size_bytes is not None else None,
                max_size_bytes=int(max_size_bytes) if max_size_bytes is not None else None,
                min_age_days=int(min_age_days) if min_age_days is not None else None,
                description=description,
                priority=150,
                created_by="user-ui"
            )

            from .repositories import SQLitePolicyStore
            policy_store = SQLitePolicyStore(self.server.service._database)
            policy_store.upsert([rule])

            # Reload rules in engine
            self.server.service.engine.policy.rules = policy_store.list_active()
            self.server.service.engine.audit.append("rule_added", str(path_contains or path_regex or file_extensions), f"Rule action: {action}")

            self._set_headers()
            self.wfile.write(json.dumps({"success": True, "rule_id": str(rule.rule_id)}).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def _post_rules_delete(self):
        """Soft-delete (deactivate) a policy rule."""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            payload = json.loads(body)
            rule_id = payload.get("rule_id")

            if not rule_id:
                self._set_headers(status=400)
                self.wfile.write(json.dumps({"error": "rule_id is required"}).encode("utf-8"))
                return

            from .repositories import SQLitePolicyStore
            policy_store = SQLitePolicyStore(self.server.service._database)
            success = policy_store.deactivate(rule_id)

            if success:
                # Reload rules in engine
                self.server.service.engine.policy.rules = policy_store.list_active()
                self.server.service.engine.audit.append("rule_deactivated", rule_id, "Deactivated via dashboard API")

            self._set_headers()
            self.wfile.write(json.dumps({"success": success}).encode("utf-8"))
        except Exception as e:
            self._set_headers(status=500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))


class StorageStewardHttpServer:
    def __init__(self, service, host: str = "127.0.0.1", port: int = 8080):
        self.service = service
        self.host = host
        self.port = port
        self.server = None
        self._thread = None

    def start(self) -> None:
        self.server = HTTPServer((self.host, self.port), UIRequestHandler)
        self.server.service = self.service
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        print(f"HTTP Server started at http://{self.host}:{self.port}/")

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            print("HTTP Server stopped.")
