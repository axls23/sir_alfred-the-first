import os
import subprocess
import shutil
import time
import urllib.request
from abc import ABC, abstractmethod
from typing import List, Optional

class WSLCommandRunner:
    """
    Handles low-level execution of commands in the WSL environment.
    """
    def __init__(self, distro: Optional[str] = None):
        wsl_path = shutil.which("wsl")
        if not wsl_path:
            raise FileNotFoundError("wsl.exe was not found on the system path. Please ensure WSL is installed.")
        self._wsl_path = wsl_path
        self._distro = distro

    @property
    def distro(self) -> Optional[str]:
        """Returns the targeted WSL distribution name."""
        return self._distro

    def run(self, command: List[str], capture_output: bool = True) -> subprocess.CompletedProcess:
        """
        Runs a command inside WSL and returns the completed process.
        """
        full_command = [self._wsl_path]
        if self._distro:
            full_command.extend(["-d", self._distro])
        full_command.extend(command)
        return subprocess.run(full_command, capture_output=capture_output, text=True, check=False)

    def translate_path(self, windows_path: str) -> str:
        """
        Converts a Windows path to its corresponding WSL path using wslpath.
        """
        result = self.run(["wslpath", "-u", windows_path])
        if result.returncode == 0 and result.stdout:
            return result.stdout.strip()
        
        # Fallback manual translation if wslpath fails
        cleaned = windows_path.replace("\\", "/").replace(":", "")
        drive = cleaned[0].lower()
        return f"/mnt/{drive}{cleaned[1:]}"


class BaseInferenceServerManager(ABC):
    """
    Abstract interface for managing the lifecycle of local machine learning inference servers.
    """
    @abstractmethod
    def start_server(self, model: str, port: int, **kwargs) -> bool:
        """Starts the inference server and blocks until it is healthy or times out."""
        pass

    @abstractmethod
    def stop_server(self, port: int) -> bool:
        """Stops the inference server."""
        pass

    @abstractmethod
    def is_server_running(self, port: int) -> bool:
        """Checks if the server is healthy and responding to requests."""
        pass


class WSLvLLMManager(BaseInferenceServerManager):
    """
    Manages the lifecycle of a vLLM server running inside WSL.
    """
    def __init__(self, runner: WSLCommandRunner):
        self._runner = runner
        self._process: Optional[subprocess.Popen] = None

    def start_server(self, model: str = "google/gemma-4-E4B-it-qat-mobile-ct", port: int = 8000, **kwargs) -> bool:
        """
        Starts the vLLM server inside WSL and waits for it to become healthy.
        Accepts optional arguments:
          device: 'cuda' or 'cpu' (default: 'auto')
          max_model_len: int (default: 2048)
          gpu_mem_util: float (default: 0.80)
        """
        if self.is_server_running(port):
            return True

        device = kwargs.get("device", "auto")
        max_model_len = kwargs.get("max_model_len", 2048)
        gpu_mem_util = kwargs.get("gpu_mem_util", 0.80)

        # Locate run_vllm.sh path
        base_dir = os.path.dirname(os.path.abspath(__file__))
        run_script_win = os.path.join(base_dir, "run_vllm.sh")
        run_script_wsl = self._runner.translate_path(run_script_win)

        # Build WSL process command
        cmd = [
            "bash",
            run_script_wsl,
            "--model", model,
            "--port", str(port),
            "--device", device,
            "--max-model-len", str(max_model_len),
            "--gpu-memory-utilization", str(gpu_mem_util)
        ]

        wsl_cmd = ["wsl"]
        if self._runner.distro:
            wsl_cmd.extend(["-d", self._runner.distro])
        wsl_cmd.extend(cmd)

        self._process = subprocess.Popen(
            wsl_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        # Wait for the API endpoint to become responsive (timeout: 120s for model loading)
        for _ in range(120):
            if self.is_server_running(port):
                return True
            if self._process.poll() is not None:
                # Process terminated prematurely
                break
            time.sleep(1.0)

        return False

    def stop_server(self, port: int = 8000) -> bool:
        """
        Stops the vLLM server inside WSL.
        """
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except Exception:
                pass
            self._process = None

        # Clean up any residual server process bound to the target port in WSL
        kill_cmd = [
            "bash", "-c",
            f"kill -9 $(lsof -t -i:{port}) 2>/dev/null || fuser -k {port}/tcp 2>/dev/null || true"
        ]
        self._runner.run(kill_cmd)
        
        return not self.is_server_running(port)

    def is_server_running(self, port: int = 8000) -> bool:
        """
        Verifies if the vLLM server is responsive.
        """
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/v1/models", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            pass
        return False
