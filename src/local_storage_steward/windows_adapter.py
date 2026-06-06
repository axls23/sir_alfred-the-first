from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import os

from .audit import AuditLogger
from .domain import CleanupRecommendation, StorageItem
from .orchestrator import StorageStewardEngine


@dataclass(slots=True)
class WindowsKnownFolderResolver:
    def resolve(self) -> list[Path]:
        home = Path(os.environ.get("USERPROFILE", str(Path.home())))
        candidates = [
            home / "Downloads",
            home / "Desktop",
            home / "Documents",
            home / "AppData" / "Local" / "Temp",
        ]
        return [folder for folder in candidates if folder.exists()]


@dataclass(slots=True)
class ADODBSearchCoordinator:
    """Uses Windows Search SystemIndex for instantaneous system-level queries via OLE DB."""
    engine: StorageStewardEngine

    def search_indexed_roots(self, roots: list[Path]) -> list[StorageItem]:
        from .domain import FileKind
        from uuid import uuid4
        items: list[StorageItem] = []
        dir_extensions: dict[Path, dict[str, int]] = {}
        
        try:
            import win32com.client
            conn = win32com.client.Dispatch("ADODB.Connection")
            conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
            rs = win32com.client.Dispatch("ADODB.Recordset")
            
            where_clauses = []
            for root in roots:
                safe_path = str(root).replace("'", "''")
                where_clauses.append(f"System.ItemPathDisplay LIKE '{safe_path}\\%'")
                
            if not where_clauses:
                return []
                
            query = (
                "SELECT System.ItemPathDisplay, System.Size, System.ItemType "
                f"FROM SystemIndex WHERE {' OR '.join(where_clauses)}"
            )
            rs.Open(query, conn)
            
            while not rs.EOF:
                path_val = rs.Fields.Item("System.ItemPathDisplay").Value
                size_val = rs.Fields.Item("System.Size").Value
                type_val = rs.Fields.Item("System.ItemType").Value
                
                if path_val:
                    path = Path(path_val)
                    is_dir = (type_val == "File folder")
                    
                    item = StorageItem(
                        stable_id=uuid4(),
                        path=path,
                        size_bytes=int(size_val) if size_val else 0,
                        file_type=path.suffix.lower() if not is_dir else None,
                        kind=FileKind.directory if is_dir else FileKind.file,
                    )
                    items.append(item)
                    
                    if not is_dir and item.file_type:
                        ext_dict = dir_extensions.setdefault(path.parent, {})
                        ext_dict[item.file_type] = ext_dict.get(item.file_type, 0) + 1
                        
                rs.MoveNext()
                
            dir_map = {item.path: item for item in items if item.kind == FileKind.directory}
            for d_path, exts in dir_extensions.items():
                if d_path in dir_map:
                    top_exts = sorted(exts.items(), key=lambda x: x[1], reverse=True)[:3]
                    ext_str = ", ".join(f"{count}x {ext}" for ext, count in top_exts)
                    file_count = sum(exts.values())
                    dir_map[d_path].metadata["directory_summary"] = f"Contains {file_count} files ({ext_str})"
                    
        except Exception as e:
            print(f"ADO DB Query Exception: {e}")
            pass
        return items



@dataclass(slots=True)
class WindowsScanCoordinator:
    engine: StorageStewardEngine
    audit: AuditLogger
    resolver: WindowsKnownFolderResolver = field(default_factory=WindowsKnownFolderResolver)

    def scan_known_folders(self) -> list[CleanupRecommendation]:
        from .domain import FileKind
        roots = self.resolver.resolve()
        indexed_roots = [r for r in roots if "appdata" not in str(r).lower()]
        unindexed_roots = [r for r in roots if "appdata" in str(r).lower()]
        
        items = []
        if indexed_roots:
            ado_coordinator = ADODBSearchCoordinator(self.engine)
            ado_items = ado_coordinator.search_indexed_roots(indexed_roots)
            for item in ado_items:
                if item.kind == FileKind.file:
                    item.hash_value = self.hash_large_file(item.path)
            items.extend(ado_items)
            
        if unindexed_roots:
            items.extend(self.collect_items(unindexed_roots))
            
        self.audit.append("scan_start", "windows_known_folders", f"{len(items)} items discovered")
        recommendations = self.engine.ingest(items)
        self.audit.append("scan_end", "windows_known_folders", f"{len(recommendations)} recommendations")
        return recommendations

    def is_critical_path(self, path: Path) -> bool:
        critical_paths = [
            Path(os.environ.get("WINDIR", "C:\\Windows")).resolve(),
            Path(os.environ.get("ProgramFiles", "C:\\Program Files")).resolve(),
            Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")).resolve(),
            Path(os.environ.get("ProgramData", "C:\\ProgramData")).resolve(),
        ]
        try:
            resolved = path.resolve()
            for critical in critical_paths:
                if critical in resolved.parents or resolved == critical:
                    return True
        except Exception:
            pass
        return False

    def hash_large_file(self, path: Path, min_size: int = 50 * 1024 * 1024) -> str | None:
        try:
            size = path.stat().st_size
            if size >= min_size:
                import hashlib
                hasher = hashlib.sha256()
                # Fast sampling: hash the size, first 1MB, and last 1MB
                hasher.update(str(size).encode('utf-8'))
                
                with open(path, "rb") as f:
                    # First 1MB
                    chunk = f.read(1024 * 1024)
                    hasher.update(chunk)
                    
                    # Last 1MB
                    try:
                        f.seek(-1024 * 1024, os.SEEK_END)
                        chunk = f.read(1024 * 1024)
                        hasher.update(chunk)
                    except OSError:
                        pass # File smaller than 1MB or seek failed
                        
                return hasher.hexdigest()
        except Exception:
            pass
        return None

    def collect_items(self, roots: list[Path]) -> list[StorageItem]:
        items: list[StorageItem] = []
        for root in roots:
            if self.is_critical_path(root):
                continue
            if root.is_file():
                item = StorageItem.from_path(root)
                item.hash_value = self.hash_large_file(root)
                items.append(item)
                continue
            if not root.is_dir():
                continue
            root_item = StorageItem.from_path(root)
            items.append(root_item)
            items.extend(self._walk(root, root_item))
        return items

    def _walk(self, root: Path, parent_item: StorageItem | None = None) -> list[StorageItem]:
        items: list[StorageItem] = []
        extensions = {}
        file_count = 0
        try:
            for child in root.iterdir():
                if self.is_critical_path(child):
                    continue
                if child.is_dir():
                    dir_item = StorageItem.from_path(child)
                    items.append(dir_item)
                    items.extend(self._walk(child, dir_item))
                elif child.is_file():
                    file_item = StorageItem.from_path(child)
                    file_item.hash_value = self.hash_large_file(child)
                    items.append(file_item)
                    ext = (file_item.file_type or "none").lower()
                    extensions[ext] = extensions.get(ext, 0) + 1
                    file_count += 1
            
            if parent_item is not None and file_count > 0:
                top_exts = sorted(extensions.items(), key=lambda x: x[1], reverse=True)[:3]
                ext_str = ", ".join(f"{count}x {ext}" for ext, count in top_exts)
                parent_item.metadata["directory_summary"] = f"Contains {file_count} files ({ext_str})"
        except OSError:
            pass
        return items

