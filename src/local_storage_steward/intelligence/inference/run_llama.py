import subprocess
import os
import sys
import time
import urllib.request
import json

MODEL_PATH = r"C:\models\gemma-4-E2B-it-Q4_K_M.gguf"
LLAMA_EXE = os.path.join(os.path.dirname(__file__), "llama.cpp-bin", "llama-server.exe")

def start_server(port=8080):
    if not os.path.exists(LLAMA_EXE):
        print(f"Error: Could not find {LLAMA_EXE}")
        sys.exit(1)
        
    if not os.path.exists(MODEL_PATH):
        print(f"Error: Model not found at {MODEL_PATH}")
        sys.exit(1)

    print(f"Starting llama.cpp server on port {port}...")
    process = subprocess.Popen(
        [LLAMA_EXE, "-m", MODEL_PATH, "--port", str(port)],
        stdout=subprocess.DEVNULL, # Hide verbose server logs
        stderr=subprocess.DEVNULL
    )
    
    # Wait for server to start
    time.sleep(5)
    return process

def test_inference(port=8080):
    url = f"http://localhost:{port}/v1/chat/completions"
    headers = {"Content-Type": "application/json"}
    data = {
        "model": "gemma-4-e2b",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "What is 2+2?"}
        ],
        "max_tokens": 50
    }
    
    req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode())
            print("\nResponse from model:")
            print(result['choices'][0]['message']['content'])
    except Exception as e:
        print(f"Failed to connect to server: {e}")

if __name__ == "__main__":
    server_process = start_server()
    try:
        test_inference()
        print("\nServer is running at http://localhost:8080. Press Ctrl+C to stop.")
        server_process.wait()
    except KeyboardInterrupt:
        print("\nStopping server...")
        server_process.terminate()
        server_process.wait()
