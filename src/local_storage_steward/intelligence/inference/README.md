# Local vLLM Inference on WSL

This directory contains utility scripts and a Python manager to run **vLLM** (an ultra-fast, high-throughput LLM serving engine) inside **Windows Subsystem for Linux (WSL)**, serving models like `gemma-4b` to the Windows-native Local Storage Steward.

---

## Architecture

```mermaid
flowchart LR
    A[Alfred Windows App] -- HTTP /v1/chat/completions --> B[WSL Localhost Forwarding]
    B --> C[vLLM Server in WSL]
    C --> D[GPU (CUDA) / CPU Inference]
```

By running the vLLM server inside WSL, we gain:
1. Native Linux performance for vLLM (which does not natively support Windows).
2. Direct access to NVIDIA GPU acceleration via Windows CUDA drivers.
3. Clean process isolation between the Windows client and the Python machine learning stack.

---

## Prerequisites

1. **WSL2** installed on your Windows machine (Ubuntu 22.04+ recommended).
   - Check via PowerShell: `wsl --list --verbose`
2. **NVIDIA GPU** (optional but highly recommended for fast inference).
   - Ensure the latest NVIDIA Windows Drivers are installed.
   - WSL automatically exposes the GPU via NVIDIA CUDA on WSL.

---

## Setup Guide

There are two ways to set up the vLLM server: **Virtual Environment (Script-based)** or **Docker**.

### Option A: Virtual Environment Setup (Recommended)

To set up a Python virtual environment on the WSL native filesystem (ext4) for maximum performance:

1. Open WSL terminal (Ubuntu).
2. Run the setup script:
   ```bash
   bash /mnt/c/dev/alfred/src/local_storage_steward/intelligence/inference/setup_wsl_vllm.sh
   ```
   *This script installs Python dependencies, sets up a virtual environment in `~/.vllm_wsl_venv`, and installs `vllm` using `uv` for speed.*

### Option B: Docker Setup

If you prefer using Docker inside WSL:

1. Ensure Docker Desktop is installed on Windows with WSL2 integration enabled, or Docker Engine is running in your WSL distro.
2. Run the following command in WSL to start vLLM with GPU access:
   ```bash
   docker run --gpus all \
     -v ~/.cache/huggingface:/root/.cache/huggingface \
     -p 8000:8000 \
     --ipc=host \
     vllm/vllm-openai:latest \
     --model google/gemma-4-E4B-it-qat-mobile-ct \
     --port 8000
   ```

---

## Running the Server

### Starting the Server Manually

Run the start script inside WSL:
```bash
bash /mnt/c/dev/alfred/src/local_storage_steward/intelligence/inference/run_vllm.sh --model google/gemma-4-E4B-it-qat-mobile-ct
```

### Parameters Supported
- `--model`: Model identifier (default: `google/gemma-4-E4B-it-qat-mobile-ct`, corresponding to the efficient `gemma-4b` configuration).
- `--port`: Port to run the server on (default: `8000`).
- `--device`: Target device, `cuda` or `cpu` (default: auto-detected).
- `--max-model-len`: Max sequence length context (default: `2048` to limit VRAM usage).

---

## Python WSL Manager

You can manage the WSL vLLM server directly from Windows using Python.

```python
from local_storage_steward.intelligence.inference.wsl_manager import WSLvLLMManager

manager = WSLvLLMManager()

if manager.is_wsl_available():
    print("WSL is available. Starting vLLM server...")
    success = manager.start_server(model="google/gemma-4-E4B-it-qat-mobile-ct", port=8000)
    if success:
        print("Server is running!")
    else:
        print("Failed to start server.")
```
