from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import threading
import time
from typing import Callable

from .domain import CleanupRecommendation


class ScanLoopState(str, Enum):
    idle = "idle"
    scanning = "scanning"
    stopped = "stopped"
    error = "error"


@dataclass(slots=True)
class ScanResult:
    items_discovered: int
    recommendations: list[CleanupRecommendation]
    scanned_roots: list[Path]
    duration_seconds: float = 0.0
    error: str | None = None


class ScanLoop(ABC):
    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def state(self) -> ScanLoopState: ...

    @abstractmethod
    def last_result(self) -> ScanResult | None: ...


@dataclass(slots=True)
class ScheduledScanLoop(ScanLoop):
    scan_callback: Callable[[], ScanResult]
    interval_seconds: float = 3600.0
    initial_delay_seconds: float = 0.0
    _stop_event: threading.Event = field(default_factory=threading.Event)
    _state: ScanLoopState = ScanLoopState.idle
    _last_result: ScanResult | None = None

    def start(self) -> None:
        self._state = ScanLoopState.idle
        if self.initial_delay_seconds:
            if self._stop_event.wait(self.initial_delay_seconds):
                self._state = ScanLoopState.stopped
                return
        while not self._stop_event.is_set():
            self._state = ScanLoopState.scanning
            try:
                self._last_result = self.scan_callback()
                self._state = ScanLoopState.idle
            except Exception as exc:  # pragma: no cover - guarded by tests
                self._last_result = ScanResult(0, [], [], error=str(exc))
                self._state = ScanLoopState.error
            if self._stop_event.wait(self.interval_seconds):
                break
        self._state = ScanLoopState.stopped

    def stop(self) -> None:
        self._stop_event.set()

    def state(self) -> ScanLoopState:
        return self._state

    def last_result(self) -> ScanResult | None:
        return self._last_result


@dataclass(slots=True)
class EventDrivenScanLoop(ScanLoop):
    scan_callback: Callable[[], ScanResult]
    debounce_seconds: float = 5.0
    _signal: threading.Event = field(default_factory=threading.Event)
    _stop_event: threading.Event = field(default_factory=threading.Event)
    _state: ScanLoopState = ScanLoopState.idle
    _last_result: ScanResult | None = None

    def notify_change(self) -> None:
        self._signal.set()

    def start(self) -> None:
        while not self._stop_event.is_set():
            if not self._signal.wait(timeout=0.25):
                continue
            self._signal.clear()
            if self._stop_event.wait(self.debounce_seconds):
                break
            self._state = ScanLoopState.scanning
            try:
                self._last_result = self.scan_callback()
                self._state = ScanLoopState.idle
            except Exception as exc:  # pragma: no cover - guarded by tests
                self._last_result = ScanResult(0, [], [], error=str(exc))
                self._state = ScanLoopState.error
        self._state = ScanLoopState.stopped

    def stop(self) -> None:
        self._stop_event.set()
        self._signal.set()

    def state(self) -> ScanLoopState:
        return self._state

    def last_result(self) -> ScanResult | None:
        return self._last_result
