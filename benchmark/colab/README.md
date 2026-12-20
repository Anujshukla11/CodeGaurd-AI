# `benchmark/colab/` — Google Colab Bridge (`D-001`)

**Status:** Initial Colab extractor template created (pending live Colab execution).

## Why Colab Exists in This Project
The local Windows host has `~5.2 GB` free disk space on `C:` and JDK `25.0.2` only, whereas **Defects4J `v3.0.1`** requires Linux/POSIX tooling (`Java 11`, `Perl`, `SVN`, `Git`) and substantial temporary build space.

## Fast Switching Workflow (Colab $\leftrightarrow$ Windows Laptop)

1. **Upload/Open Notebook:** Upload `defects4j_pilot_colab.ipynb` to Google Colab (`colab.research.google.com`).
2. **Mount Google Drive:** The notebook mounts `MyDrive/codeguard_data/` as persistent output storage so Colab timeouts never lose extracted tables.
3. **Run Pilot Extraction on Colab:** The notebook installs Java 11 + Defects4J `v3.0.1` inside Colab's temporary `/content/` disk, queries project metadata (`defects4j query`), checks out a pilot slice (e.g., `Lang`, `Time`, `Cli`), runs `defects4j export` / `defects4j test` / git diff extraction, and writes compact CSV/Parquet files to `MyDrive/codeguard_data/defects4j/`.
4. **Pull Compact Tables Locally:** Download only the compact exported CSV/Parquet files into your **non-OneDrive** `DATA_DIR` (`%LOCALAPPDATA%\codeguard-ai\data\`) on Windows—never download raw Defects4J repo checkouts or FlakeFlagger `.tgz` logs (`32.86 GB`).
5. **Iterate Locally:** Train, calibrate, and evaluate ML models on Windows in `%LOCALAPPDATA%\codeguard-ai\venv`.

> *(Optional accelerator: if you later approve creating a private GitHub repository for `codeguard-ai`, Colab can simply `git pull` your extraction scripts directly instead of re-uploading notebooks.)*

