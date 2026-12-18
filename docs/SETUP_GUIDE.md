# Setup Guide

> **Status:** Initial environment verification recorded (2026-12-18). Dependency installation is **PENDING** approval of Decisions `D-001` and `D-002`.

## Verified Local Environment (2026-12-18)

| Tool / Resource | Verified Status | Notes |
|---|---|---|
| OS | Windows | Workspace at `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai` |
| Disk Space (`C:`) | `5.59 GB` free (`231.98 GB` used) | Tight constraint for datasets, WSL, or Docker |
| Git | `2.49.0.windows.1` | Default branch `main` |
| Python | `3.10.5` | `pip 25.1.1`, `uv`, `pytest` detected |
| Java | JDK `25.0.2` (`javac 25.0.2`) | `JAVA_HOME` unset; no JDK 8/11, Maven, or Gradle installed |
| Node.js / npm | `v22.17.0` / `10.9.2` | Ready for future React + TypeScript frontend |
| Docker / WSL / SVN | Not configured | `docker` and `svn` missing; WSL has zero installed distros |

## Configuration Template

1. Copy `.env.example` to `.env` when running local services (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Virtual environment creation and Python package installation instructions will be added here once `D-001` and `D-002` are approved (`T-006`).

## Environment Warnings

- Avoid storing Python virtual environments (`.venv/`), `node_modules/`, or large raw datasets inside OneDrive-synced folders if sync locks or quota issues occur.
- Do not attempt to install heavy datasets or Docker images onto `C:` until disk strategy (`D-001`) is decided.
