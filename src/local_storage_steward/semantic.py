from __future__ import annotations

from dataclasses import dataclass

from .domain import SemanticKind, SemanticLabel, StorageItem


@dataclass(slots=True)
class HeuristicSemanticClassifier:
    def classify(self, item: StorageItem) -> SemanticLabel:
        path_text = str(item.path).lower()
        suffix = (item.file_type or "").lower()

        checks: list[tuple[bool, SemanticKind, str, str]] = [
            ("cache" in path_text or suffix in {".cache", ".tmp"}, SemanticKind.cache, "path or suffix indicates cache", "path/suffix"),
            ("temp" in path_text or suffix == ".tmp", SemanticKind.temp, "path or suffix indicates temp data", "path/suffix"),
            ("installer" in path_text or suffix in {".msi", ".msix", ".exe"}, SemanticKind.installer, "path or file type indicates installer artifact", "path/type"),
            ("log" in path_text or suffix in {".log", ".trace"}, SemanticKind.log, "path or file type indicates log data", "path/type"),
            ("model" in path_text or suffix in {".gguf", ".onnx", ".bin"}, SemanticKind.model_weight, "path or file type indicates model artifact", "path/type"),
            ("archive" in path_text or suffix in {".zip", ".7z", ".rar", ".tar"}, SemanticKind.archive, "path or file type indicates archive", "path/type"),
            ("download" in path_text or suffix in {".iso", ".dmg"}, SemanticKind.archive, "download artifact looks disposable", "path/type"),
            ("document" in path_text or "project" in path_text or suffix in {".sln", ".csproj", ".py", ".ts"}, SemanticKind.project, "path or extension suggests active work", "path/type"),
            (suffix in {".jpg", ".jpeg", ".png", ".mp4", ".mov", ".webm"}, SemanticKind.media, "file type indicates media", "type"),
            ("appdata" in path_text or "documents" in path_text, SemanticKind.protected, "known user data location", "path"),
        ]

        for matched, kind, reasoning, detection_path in checks:
            if matched:
                return SemanticLabel(kind=kind, confidence=0.85, reasoning=reasoning, detection_path=detection_path)

        return SemanticLabel(
            kind=SemanticKind.unknown,
            confidence=0.35,
            reasoning="no heuristic matched",
            detection_path="fallback",
        )
