from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import subprocess


@dataclass(slots=True)
class ScheduledTaskSpec:
    task_name: str
    executable: Path
    arguments: str = "serve"


def install_scheduled_task(spec: ScheduledTaskSpec) -> None:
    if os.name != "nt":
        raise NotImplementedError("Windows scheduled tasks are only available on Windows")
    command = [
        "schtasks",
        "/Create",
        "/F",
        "/SC",
        "DAILY",
        "/TN",
        spec.task_name,
        "/TR",
        f'"{spec.executable}" -m local_storage_steward {spec.arguments}',
        "/ST",
        "02:00",
    ]
    subprocess.run(command, check=True)


def uninstall_scheduled_task(task_name: str) -> None:
    if os.name != "nt":
        raise NotImplementedError("Windows scheduled tasks are only available on Windows")
    subprocess.run(["schtasks", "/Delete", "/F", "/TN", task_name], check=True)
