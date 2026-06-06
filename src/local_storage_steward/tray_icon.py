from __future__ import annotations

import threading
import webbrowser
from PIL import Image, ImageDraw
import pystray


class StorageStewardTrayIcon:
    def __init__(self, service):
        self.service = service
        self.icon = None
        self._thread = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self.icon:
            self.icon.stop()

    def _create_icon_image(self):
        width, height = 64, 64
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        dc = ImageDraw.Draw(image)
        # Draw gradient-colored rounded square
        dc.rounded_rectangle([4, 4, width - 4, height - 4], radius=16, fill="#14b8a6", outline="#6366f1", width=3)
        # Inner shape
        dc.ellipse([width // 3, height // 3, 2 * width // 3, 2 * height // 3], fill="#090d16")
        return image

    def _run(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("Open Dashboard", self._on_open_dashboard),
            pystray.MenuItem("Scan Now", self._on_scan_now),
            pystray.MenuItem("Clean Now", self._on_clean_now),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", self._on_exit),
        )
        self.icon = pystray.Icon(
            name="local_storage_steward",
            icon=self._create_icon_image(),
            title="Local Storage Steward",
            menu=menu,
        )
        self.icon.run()

    def _on_open_dashboard(self) -> None:
        url = f"http://localhost:{self.service.config.dashboard_port}/"
        webbrowser.open(url)

    def _on_scan_now(self) -> None:
        # Trigger an asynchronous scan in a separate thread so the tray icon UI remains responsive
        threading.Thread(target=self.service.scan_once, daemon=True).start()

    def _on_clean_now(self) -> None:
        def do_clean():
            result = self.service.scan_once()
            if result.recommendations:
                # Clean up / quarantine all recommendations
                engine = self.service.engine
                quar_count = 0
                for rec in result.recommendations:
                    item = engine.inventory.get(rec.item_id)
                    if item is not None:
                        engine.quarantine.quarantine(item)
                        engine.audit.append("item_quarantined", str(item.path), "Quarantined via system tray")
                        quar_count += 1
                self.service.notification.notify("Storage Steward", f"Cleaned {quar_count} items from system tray")
            else:
                self.service.notification.notify("Storage Steward", "No cleanup candidates found")

        threading.Thread(target=do_clean, daemon=True).start()

    def _on_exit(self) -> None:
        self.icon.stop()
        # Trigger stopping the main service
        self.service.stop()
