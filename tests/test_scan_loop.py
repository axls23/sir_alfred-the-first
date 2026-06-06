from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from local_storage_steward.scan_loop import EventDrivenScanLoop, ScheduledScanLoop, ScanResult


def test_scheduled_scan_loop_runs_once_and_stops():
    calls = []

    def callback() -> ScanResult:
        calls.append(1)
        loop.stop()
        return ScanResult(items_discovered=1, recommendations=[], scanned_roots=[Path("C:/Temp")])

    loop = ScheduledScanLoop(scan_callback=callback, interval_seconds=0.01)
    loop.start()

    assert calls
    assert loop.last_result() is not None


def test_event_loop_triggers_on_notify():
    calls = []

    def callback() -> ScanResult:
        calls.append(1)
        loop.stop()
        return ScanResult(items_discovered=1, recommendations=[], scanned_roots=[Path("C:/Temp")])

    loop = EventDrivenScanLoop(scan_callback=callback, debounce_seconds=0.01)

    import threading

    thread = threading.Thread(target=loop.start)
    thread.start()
    loop.notify_change()
    thread.join(timeout=2)

    assert calls
