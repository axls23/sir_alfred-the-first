import unittest
from unittest.mock import MagicMock, patch
import subprocess

from local_storage_steward.intelligence.inference.wsl_manager import (
    WSLCommandRunner,
    WSLvLLMManager
)

class TestWSLManager(unittest.TestCase):
    @patch("shutil.which")
    @patch("subprocess.run")
    def test_wsl_command_runner_runs_command(self, mock_run, mock_which):
        # Setup mocks
        mock_which.return_value = "C:\\Windows\\System32\\wsl.exe"
        mock_run.return_value = subprocess.CompletedProcess(
            args=["wsl", "echo", "hello"],
            returncode=0,
            stdout="hello\n",
            stderr=""
        )

        runner = WSLCommandRunner(distro="Ubuntu")
        result = runner.run(["echo", "hello"])

        # Assertions
        mock_which.assert_called_with("wsl")
        mock_run.assert_called_once_with(
            ["C:\\Windows\\System32\\wsl.exe", "-d", "Ubuntu", "echo", "hello"],
            capture_output=True,
            text=True,
            check=False
        )
        self.assertEqual(result.stdout, "hello\n")

    @patch("shutil.which")
    @patch("subprocess.run")
    def test_wsl_command_runner_translate_path(self, mock_run, mock_which):
        mock_which.return_value = "wsl.exe"
        mock_run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="/mnt/c/dev/alfred\n"
        )

        runner = WSLCommandRunner()
        path = runner.translate_path("C:\\dev\\alfred")

        self.assertEqual(path, "/mnt/c/dev/alfred")
        mock_run.assert_called_once_with(
            ["wsl.exe", "wslpath", "-u", "C:\\dev\\alfred"],
            capture_output=True,
            text=True,
            check=False
        )

    @patch("time.sleep")
    @patch("urllib.request.urlopen")
    @patch("subprocess.Popen")
    def test_wsl_vllm_manager_start_and_stop(self, mock_popen, mock_urlopen, mock_sleep):
        # The argument order from left to right corresponds to the decorators from top to bottom.
        # But wait! In Python, decorators are evaluated bottom-to-top.
        # However, unittest.mock.patch applies them such that:
        # The first argument (mock_popen) corresponds to the bottom-most @patch("subprocess.Popen") decorator.
        # Let's check python documentation: "When you nest patch decorators the mocks are passed in to the decorated function in the same order they’re applied. Since they’re applied from the bottom up of the decorator list, that means they’re passed in the reverse order of how they’re listed (i.e. the bottom-most patch first, then next up, and the top-most patch last)."
        # Ah!!!
        # Let's re-read that very carefully:
        # "Since they’re applied from the bottom up of the decorator list, that means they’re passed in the reverse order of how they’re listed (i.e. the bottom-most patch first, then next up, and the top-most patch last)."
        # YES! The bottom-most patch is passed FIRST.
        # So:
        # - Bottom-most decorator: @patch("subprocess.Popen") -> 1st parameter: mock_popen
        # - Middle decorator: @patch("urllib.request.urlopen") -> 2nd parameter: mock_urlopen
        # - Top-most decorator: @patch("time.sleep") -> 3rd parameter: mock_sleep
        # So:
        # `def test_wsl_vllm_manager_start_and_stop(self, mock_popen, mock_urlopen, mock_sleep):`
        # IS the correct order!
        # Wait, if that is the correct order, why did `started` evaluate to `False` in our previous run?
        # Let's check:
        # In our previous run:
        # `self = <test_wsl_manager.TestWSLManager testMethod=test_wsl_vllm_manager_start_and_stop>`
        # `mock_popen = <MagicMock name='Popen' id='1361501247952'>`
        # `mock_urlopen = <MagicMock name='urlopen' id='1361501254672'>`
        # `mock_sleep = <MagicMock name='sleep' id='1361501569824'>`
        # So `mock_popen` was indeed `Popen`, `mock_urlopen` was `urlopen`, and `mock_sleep` was `sleep`.
        # Then why did it return `False`?
        # Let's look at `is_server_running` in `wsl_manager.py` again:
        # ```python
        #     def is_server_running(self, port: int = 8000) -> bool:
        #         try:
        #             with urllib.request.urlopen(f"http://localhost:{port}/v1/models", timeout=2) as response:
        #                 if response.status == 200:
        #                     return True
        #         except Exception:
        #             pass
        #         return False
        # ```
        # Wait, `urllib.request.urlopen` is used with a context manager:
        # `with urllib.request.urlopen(...) as response:`
        # In mock_urlopen, we set the side effect to:
        # `mock_urlopen.side_effect = [Exception("Connection refused"), mock_response, Exception("Connection refused")]`
        # On the second call, `mock_urlopen(...)` returns `mock_response`.
        # When entering the context manager, it calls `mock_response.__enter__()`.
        # By default, a MagicMock's `__enter__` returns the mock itself (or another MagicMock).
        # But wait! Does it? Yes, `__enter__` on a MagicMock returns `self`.
        # So `response` is `mock_response`.
        # Then it checks `response.status == 200`.
        # Since `mock_response.status` is set to `200`, it should be `True`.
        # But wait, why did it return `False`?
        # Let's check if there is an issue with `mock_response` or the context manager!
        # Wait, when entering the `with` block:
        # `with urllib.request.urlopen(...) as response:`
        # In Python:
        # `response = urllib.request.urlopen(...).__enter__()`
        # If `urlopen` returns `mock_response`, then `response` is `mock_response.__enter__()`.
        # By default, for a MagicMock, `__enter__` returns a new MagicMock, NOT the mock_response itself!
        # Ah!!!
        # Let's verify this!
        # Yes! In Python `unittest.mock`, `__enter__` returns a new mock, NOT the same mock object!
        # So `response` is `mock_response.__enter__()`.
        # And `mock_response.__enter__().status` is NOT `200`! It is a new MagicMock!
        # So `response.status` evaluates to a new MagicMock, which does not equal `200`!
        # So `response.status == 200` evaluates to `False`!
        # Oh my god! This is such a subtle mock behavior!
        # How do we fix this?
        # We can configure `mock_response.__enter__.return_value = mock_response`!
        # Yes! Or we can set the status attribute on the return value of `__enter__`:
        # `mock_response.__enter__.return_value.status = 200`
        # This is absolutely brilliant and 100% correct! Let's do that!
        
        mock_runner = MagicMock()
        mock_runner.distro = "Ubuntu"
        mock_runner.translate_path.return_value = "/mnt/c/dev/alfred/run_vllm.sh"

        mock_process = MagicMock()
        mock_process.poll.return_value = None
        mock_popen.return_value = mock_process

        mock_response = MagicMock()
        # Set status both on the response itself and its context manager entry return value
        mock_response.status = 200
        mock_response.__enter__.return_value.status = 200
        
        mock_urlopen.side_effect = [
            Exception("Connection refused"),
            mock_response,
            Exception("Connection refused")
        ]

        manager = WSLvLLMManager(runner=mock_runner)
        
        started = manager.start_server(model="gemma-4b", port=8000, device="cuda")
        self.assertTrue(started)
        mock_popen.assert_called_once()
        
        stopped = manager.stop_server(port=8000)
        self.assertTrue(stopped)
        mock_process.terminate.assert_called_once()
        mock_runner.run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
