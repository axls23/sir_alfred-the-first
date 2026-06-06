from __future__ import annotations

from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class ScanTriggerEventHandler(FileSystemEventHandler):
    def __init__(self, callback: callable):
        super().__init__()
        self.callback = callback

    def on_any_event(self, event):
        # We only trigger on file changes to avoid duplicate folder events.
        if not event.is_directory:
            self.callback()


class DirectoryWatcher:
    def __init__(self, roots: list[Path], change_callback: callable):
        self.roots = roots
        self.change_callback = change_callback
        self.observer = None
        self._handler = None

    def start(self) -> None:
        self._handler = ScanTriggerEventHandler(self.change_callback)
        self.observer = Observer()
        for root in self.roots:
            if root.exists() and root.is_dir():
                try:
                    self.observer.schedule(self._handler, path=str(root), recursive=True)
                except Exception as exc:
                    print(f"Warning: Failed to schedule watching for {root}: {exc}")
        self.observer.start()
        print(f"Directory Watcher started for: {[str(r) for r in self.roots if r.exists()]}")

    def stop(self) -> None:
        if self.observer:
            self.observer.stop()
            self.observer.join()
            print("Directory Watcher stopped.")
