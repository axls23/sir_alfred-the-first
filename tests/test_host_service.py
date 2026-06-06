from __future__ import annotations

from pathlib import Path

from local_storage_steward.host_config import HostConfig
from local_storage_steward.host_service import HostService


def test_host_service_scan_once_persists_results(tmp_path: Path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / "cache.tmp").write_text("hello", encoding="utf-8")

    config = HostConfig(
        database_path=tmp_path / "state.db",
        quarantine_root=tmp_path / "quarantine",
        results_cache_path=tmp_path / "last_scan.json",
        scan_roots=[root],
        use_windows_known_folders=False,
        min_reclaimable_bytes=1,
    )
    service = HostService(config=config)
    result = service.scan_once()

    assert result.items_discovered >= 1
    assert config.results_cache_path.exists()


def test_console_notification_presenter(capsys):
    from local_storage_steward.host_notification import ConsoleNotificationPresenter

    presenter = ConsoleNotificationPresenter()
    presenter.notify("Test Title", "Test Message", action_url="http://test.url")

    out = capsys.readouterr().out
    assert "[Test Title] Test Message (Action: http://test.url)" in out


def test_windows_toast_notification_presenter_non_windows(monkeypatch, capsys):
    from local_storage_steward.host_notification import WindowsToastNotificationPresenter

    monkeypatch.setattr("os.name", "posix")

    presenter = WindowsToastNotificationPresenter()
    presenter.notify("Unix Title", "Unix Msg", action_url="http://unix.url")

    out = capsys.readouterr().out
    assert "[Unix Title] Unix Msg (Action: http://unix.url)" in out


def test_windows_toast_notification_presenter_windows(monkeypatch):
    import subprocess
    from local_storage_steward.host_notification import WindowsToastNotificationPresenter

    monkeypatch.setattr("os.name", "nt")

    popen_called = []
    def mock_popen(args, **kwargs):
        popen_called.append(args)
        return object()

    monkeypatch.setattr(subprocess, "Popen", mock_popen)

    presenter = WindowsToastNotificationPresenter()
    presenter.notify("Win Title", "Win Msg", action_url="http://win.url")

    assert popen_called
    assert "powershell" in popen_called[0]
    assert "Win Title" in popen_called[0][-1]
    assert "http://win.url" in popen_called[0][-1]


def test_directory_watcher(tmp_path: Path):
    from local_storage_steward.watcher import DirectoryWatcher
    import time

    triggered = []
    def callback():
        triggered.append(True)

    watcher = DirectoryWatcher(roots=[tmp_path], change_callback=callback)
    watcher.start()
    try:
        # Write a file to trigger the watcher
        test_file = tmp_path / "trigger.txt"
        test_file.write_text("trigger", encoding="utf-8")
        # Give watchdog a brief moment to process the event
        time.sleep(0.5)
    finally:
        watcher.stop()

    assert triggered


def test_adaptive_rule_learning(tmp_path: Path, monkeypatch):
    from local_storage_steward.host_config import HostConfig
    from local_storage_steward.host_service import HostService
    from local_storage_steward.domain import StorageItem, FileKind
    from local_storage_steward.repositories import SQLitePolicyStore
    from local_storage_steward.intelligence.llm_harness import LLMHarness

    monkeypatch.setattr(LLMHarness, "prompt_json", lambda self, sys, user: {"protect_substring": "AwesomeProject", "reasoning": "mock"})

    project_dir = tmp_path / "AwesomeProject"
    project_dir.mkdir()
    target_file = project_dir / "temp_cache.tmp"
    target_file.write_text("cache content", encoding="utf-8")

    config = HostConfig(
        database_path=tmp_path / "state.db",
        quarantine_root=tmp_path / "quarantine",
        results_cache_path=tmp_path / "last_scan.json",
        scan_roots=[project_dir],
        use_windows_known_folders=False,
        min_reclaimable_bytes=1,
    )
    service = HostService(config=config)

    # Ingest file manually so it is present in the database inventory
    item = StorageItem.from_path(target_file)
    service.engine.inventory.upsert([item])

    # Quarantine the item
    entry = service.engine.quarantine.quarantine(item)
    assert not target_file.exists()

    # Restore the item
    service.engine.quarantine.restore(entry.quarantine_id)
    assert target_file.exists()

    # Verify that a rule was created for the parent folder
    rules = SQLitePolicyStore(service._database).list_active()
    adaptive_rules = [r for r in rules if r.created_by == "intelligent-feedback-learner"]
    assert adaptive_rules
    assert adaptive_rules[0].path_contains == ("AwesomeProject",)
    assert adaptive_rules[0].priority == 250



