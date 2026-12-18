# `benchmark/`

**Status:** NOT STARTED

Planned submodules (to be created after dataset inspection & Decision D-003):
- `defects4j/` — Adapter/metadata extraction for Defects4J
- `flakeflagger/` — Adapter for FlakeFlagger dataset
- `idoft/` — Adapter for IDoFT dataset
- `bugswarm/` — Inspection/adapter for BugSwarm (pending feasibility & disk check)
- `preprocessing/` — Leakage-safe temporal and project-held-out splitters
- `evaluation/` — APFD, NDCG@K, Recall@K, budget curves, PR-AUC, Brier score

Raw datasets must never be committed to this directory; keep them under gitignored paths.
