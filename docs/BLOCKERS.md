# Blockers Register

## Active Blockers

None currently blocking `T-003` (Literature Review) or `T-004` (Dataset Inspection).

*(Note: Environmental constraints—`5.59 GB` free on `C:`, OneDrive workspace path, and lack of local Docker/JDK 8/11—remain tracked as mitigated operational risks in [RISKS.md](RISKS.md). BugSwarm's feasibility without Docker under Google Colab is evaluated in `T-004` / `DATASETS.md`.)*

---

## Resolved Blockers History

### BLK-001: Unresolved Architecture & Compute Environment Decisions (`D-001`, `D-002`, `D-003`)
- **Resolved Date:** 2026-12-18
- **Resolution:** Project owner approved `D-001` (Hybrid Local Windows + Google Colab), `D-002` (Two-Tier `tree-sitter-java` + optional JaCoCo/Surefire XML), `D-003` (Decoupled evaluation + labeled semi-synthetic joint benchmark), and `D-004` (Keep repo path with external venv/data + MIT License). Recorded in [DECISION_LOG.md](DECISION_LOG.md).
