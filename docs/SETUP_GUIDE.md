# Setup Guide

> **Status:** Architecture and compute decisions approved (`D-001`–`D-004`, 2026-12-18). Python virtual environment creation and package pinning (`T-006`) will proceed once `T-005` locks initial protocol and analyzer dependencies.

## Approved Execution Model (`D-001`: Hybrid Local Windows + Google Colab)

- **Local Windows Host:** Develops `repository_analyzer/`, `ml/`, `backend/`, `frontend/`, unit tests, and experiments on compact extracted datasets.
- **Google Colab (Linux Runtime):** Runs heavy Linux / Java 11 benchmark extraction (e.g., **Defects4J v3.0.1**) and exports compact CSV/Parquet tables back to local gitignored `data/processed/`.

## Verified Local Environment (2026-12-18)

| Tool / Resource | Verified Status | Notes |
|---|---|---|
| OS | Windows | Repo kept at `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai` (`D-004`) |
| Disk Space (`C:`) | `5.59 GB` free (`231.98 GB` used) | Keep raw datasets and heavy caches off `C:` |
| Git | `2.49.0.windows.1` | Default branch `main` |
| Python | `3.10.5` | `pip 25.1.1`, `uv`, `pytest` detected |
| Java | JDK `25.0.2` (`javac 25.0.2`) | `JAVA_HOME` unset; no JDK 8/11, Maven, or Gradle locally |
| Node.js / npm | `v22.17.0` / `10.9.2` | Ready for future React + TypeScript frontend |
| Docker / WSL / SVN | Not configured | Not required locally under Hybrid `D-001` |

## OneDrive & Disk Mitigation Rules (`D-004`)

Because the repository resides inside OneDrive (`OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`):
1. **Place Python virtual environments outside OneDrive**, e.g. under `%LOCALAPPDATA%\venvs\codeguard-ai` or `C:\venvs\codeguard-ai`.
2. **Place downloaded/processed datasets outside OneDrive**, pointing `DATA_DIR` in `.env` to a non-OneDrive local directory (e.g., `C:\codeguard-data`) when needed, and only download compact summary CSVs (never the 32.86 GB FlakeFlagger `.tgz` logs).
3. Copy `.env.example` to `.env` for local runs (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```

## Dependency Setup (`PENDING T-006`)

Exact `pyproject.toml` dependencies and Google Colab setup notebook/script instructions will be added in `T-006`.
