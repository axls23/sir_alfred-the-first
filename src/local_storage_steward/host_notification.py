from __future__ import annotations

from dataclasses import dataclass
import os
import subprocess


@dataclass(slots=True)
class HostNotificationPresenter:
    def notify(self, title: str, message: str, action_url: str | None = None) -> None:
        raise NotImplementedError


@dataclass(slots=True)
class ConsoleNotificationPresenter(HostNotificationPresenter):
    def notify(self, title: str, message: str, action_url: str | None = None) -> None:
        url_suffix = f" (Action: {action_url})" if action_url else ""
        print(f"[{title}] {message}{url_suffix}")


@dataclass(slots=True)
class WindowsToastNotificationPresenter(HostNotificationPresenter):
    def notify(self, title: str, message: str, action_url: str | None = None) -> None:
        if os.name != "nt":
            # Fallback to console presenter behavior
            url_suffix = f" (Action: {action_url})" if action_url else ""
            print(f"[{title}] {message}{url_suffix}")
            return

        safe_title = title.replace("'", "''")
        safe_message = message.replace("'", "''")

        if action_url:
            safe_url = action_url.replace("'", "''")
            xml = (
                f"<toast><visual><binding template='ToastGeneric'>"
                f"<text>{safe_title}</text><text>{safe_message}</text>"
                f"</binding></visual><actions>"
                f"<action content='Open Dashboard' arguments='{safe_url}' activationType='protocol'/>"
                f"</actions></toast>"
            )
        else:
            xml = (
                f"<toast><visual><binding template='ToastGeneric'>"
                f"<text>{safe_title}</text><text>{safe_message}</text>"
                f"</binding></visual></toast>"
            )

        ps_command = (
            "[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]; "
            "[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime]; "
            f"$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
            f"$xml.LoadXml('{xml}'); "
            f"$toast = New-Object Windows.UI.Notifications.ToastNotification $xml; "
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Microsoft.Windows.Explorer').Show($toast)"
        )

        try:
            # Execute power shell in background asynchronously to prevent blocking the host scanner.
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", ps_command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            # Fallback to print on unexpected failure
            url_suffix = f" (Action: {action_url})" if action_url else ""
            print(f"[{title}] {message}{url_suffix}")


@dataclass(slots=True)
class NullNotificationPresenter(HostNotificationPresenter):
    def notify(self, title: str, message: str, action_url: str | None = None) -> None:
        pass

