# Setup Guide

> **Status:** External Python M1–M2 environment configured and verified (`T-006`, 2026-12-18). Google Colab Defects4J pilot notebook prepared (`benchmark/colab/`).

## Approved Execution Model (`D-001`: Hybrid Local Windows + Google Colab)

- **Local Windows Host:** Runs `repository_analyzer/`, FlakeFlagger/IDoFT modeling, unit tests, FastAPI backend, and React dashboard using compact local files.
- **Google Colab (Linux Runtime):** Runs heavy Java 11 / **Defects4J `v3.0.1`** checkouts and compilation inside `/content/`, persisting compact CSV/Parquet feature exports to Google Drive (`MyDrive/codeguard_data/`).

## Local Python Virtual Environment (Outside OneDrive)

To avoid OneDrive sync locks (`D-004`), the virtual environment and local data folder live under `%LOCALAPPDATA%\codeguard-ai\`:

```powershell
# Paths configured and verified on 2026-12-18:
# Virtual environment: C:\Users\Jayendra\AppData\Local\codeguard-ai\venv
# Local data directory: C:\Users\Jayendra\AppData\Local\codeguard-ai\data

# Recreate / sync using uv:
uv venv "$env:LOCALAPPDATA\codeguard-ai\venv" --python 3.10
uv pip install --python "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -r requirements.txt

# Activate in PowerShell:
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\Activate.ps1"

# Run test suite:
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Google Colab $\leftrightarrow$ Windows Switching Workflow

1. **Colab Data Extraction:** Upload [defects4j_pilot_colab.ipynb](../benchmark/colab/defects4j_pilot_colab.ipynb) to Google Colab and run cells sequentially. Outputs write to `MyDrive/codeguard_data/defects4j/`.
2. **Pull Compact Artifacts Locally:** Download only the compact `.csv` / `.parquet` tables from Google Drive into `C:\Users\Jayendra\AppData\Local\codeguard-ai\data\` (set `DATA_DIR=C:/Users/Jayendra/AppData/Local/codeguard-ai/data` in `.env`, never committing `.env`).
3. **FlakeFlagger (No Colab Needed):** Download only the 3 summary CSVs (`9.91 MB`) from Zenodo `4450723`—never the `32.86 GB` `.tgz` logs.

## Verified Local Environment (2026-12-18)

| Tool / Resource | Verified Status | Notes |
|---|---|---|
| OS | Windows | Repo at `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai` |
| Disk Space (`C:`) | `5.20 GB` free (after venv install) | `~0.39 GB` used by external venv + wheels |
| Python (External Venv) | `3.10.5` | `tree-sitter 0.26.1`, `tree-sitter-java 0.23.5`, `scikit-learn 1.7.2`, `pandas 2.3.3`, `pytest 9.2.0` |
| Java (Local) | JDK `25.0.2` (`javac 25.0.2`) | Defects4J Java 11 builds run in Colab |
| Node.js / npm | `v22.17.0` / `10.9.2` | Ready for Week 9–10 React frontend |
