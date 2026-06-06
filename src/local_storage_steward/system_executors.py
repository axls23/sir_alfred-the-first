from __future__ import annotations

import subprocess
from pathlib import Path


def execute_custom_cleanup_by_path(path: Path) -> bool:
    """Executes a custom package manager cleanup based on path heuristics.
    Returns True if handled, False otherwise.
    """
    path_text = str(path).lower()
    
    try:
        if "npm" in path_text and "_cacache" in path_text:
            print(f"[Executor] Running native npm cache clean for {path}")
            subprocess.run(["npm", "cache", "clean", "--force"], check=False, shell=True)
            return True
            
        if "pip" in path_text and "cache" in path_text:
            print(f"[Executor] Running native pip cache purge for {path}")
            subprocess.run(["pip", "cache", "purge"], check=False, shell=True)
            return True
            
    except Exception as exc:
        print(f"[Executor] Custom cleanup failed for {path}: {exc}")
        
    return False
