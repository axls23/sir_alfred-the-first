# Alfred — Local Storage Steward 🦇

Alfred is an AI-powered local storage intelligence and disk cleanup utility. Instead of relying purely on static, hard-coded rules like traditional disk cleaners, Alfred leverages local LLM inference to semantically analyze your filesystem, intelligently assess risk, and keep your hard drive pristine.

## 🚀 Key Features

* **Lightning-Fast Native Search:** Bypasses slow Python I/O by hooking directly into the Windows Search Index (`Provider=Search.CollatorDSO`) via OLE DB, instantly querying thousands of paths.
* **Fast Sampling Hashing:** Eradicates the 50MB file scanning bottleneck. Alfred uses size + 1MB edge hashing to generate deduplication signatures in less than 5 milliseconds, even for 50GB files.
* **AI Semantic Classification:** Uses local `llama.cpp` inference to dynamically classify ambiguous directories (`cache`, `model_weight`, `installer`, `project`, etc.) in optimized prompt batches.
* **Contextual Risk Assessor:** A second-pass LLM pipeline that analyzes file liveness, size, and semantic kind to explicitly reason about *why* a file should be kept or deleted.
* **Reactive Event Mode:** Hooked directly into the Windows Filesystem API, Alfred's `DirectoryWatcher` listens for live file changes and cleans reactively.
* **Premium Dashboard UI:** A stunning dark-mode, glassmorphic UI hosted locally that gives you full visibility into AI classifications, quarantine ledgers, and system audit logs.

## ⚙️ Architecture Pipeline

1. **Discovery:** Files are fetched using native Windows APIs. Obvious paths hit the SQLite Heuristic Cache.
2. **Semantic Classification:** Unseen, ambiguous paths are sent to a local LLM in batches of 20 to determine their semantic kind.
3. **Risk Evaluation:** If no user-defined static policy matches the file, the Contextual Risk Policy Engine passes the file's metadata and liveness score back to the LLM. The LLM acts as a risk assessor, deciding if the file is safe to delete and generating a short, explicit justification.
4. **Execution:** Items can be quarantined, ignored, or custom-cleaned. 

## 🛠️ Usage

### Start the Live Dashboard
To start the reactive background scanner and the dashboard UI:
```powershell
python -m src.local_storage_steward.cli serve --mode event
```
*The premium UI will be accessible at `http://127.0.0.1:3000/`.*

### Run a One-Shot Scan
To perform a single fast scan of your known folders and generate a report:
```powershell
python -m src.local_storage_steward.cli scan
```

## 🧠 Model Requirements
Alfred is designed to run locally for maximum privacy. It requires `llama.cpp` and a compatible GGUF model (default config targets `gemma-4-E2B-it-Q4_K_M.gguf`).

## 🛡️ Quarantine & Safety
Safety is a first-class citizen. Alfred never permanently deletes files immediately. Everything sent for cleanup is isolated in a `.quarantine` ledger where it can be securely restored with a single click in the dashboard.
