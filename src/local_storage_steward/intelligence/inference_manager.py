import subprocess
import os
import sys
import time
import urllib.request
from pathlib import Path

class LlamaServerManager:
    def __init__(self, model_path: str, port: int = 8080):
        self.model_path = Path(model_path)
        self.port = port
        self.process: subprocess.Popen | None = None
        
        # Assume llama.cpp-bin is in the same directory as inference/llama.cpp-bin
        current_dir = Path(__file__).parent
        self.llama_exe = current_dir / "inference" / "llama.cpp-bin" / "llama-server.exe"

    def start(self):
        if not self.llama_exe.exists():
            raise FileNotFoundError(f"llama-server.exe not found at {self.llama_exe}")
            
        if not self.model_path.exists():
            raise FileNotFoundError(f"Model file not found at {self.model_path}")
            
        print(f"[Inference] Starting local llama.cpp server on port {self.port}...")
        self.process = subprocess.Popen(
            [str(self.llama_exe), "-m", str(self.model_path), "--port", str(self.port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        
        import atexit
        atexit.register(self.stop)

        self._wait_for_health()

    def _wait_for_health(self, timeout=60):
        url = f"http://localhost:{self.port}/health"
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=2) as response:
                    if response.status == 200:
                        print("[Inference] Server is healthy and ready.")
                        return
            except Exception:
                pass
            time.sleep(2)
            
        # If we got here, it timed out
        self.stop()
        raise TimeoutError("Timed out waiting for llama.cpp server to become healthy.")

    def stop(self):
        if self.process:
            print("[Inference] Stopping local llama.cpp server...")
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
