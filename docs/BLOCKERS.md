# Blockers Register

## Active Blockers

### BLK-001: Unresolved Architecture & Compute Environment Decisions (`D-001`, `D-002`, `D-003`)
- **What Is Blocked:** Development environment setup (`T-006`), dataset downloading/benchmark execution (`T-004`), and `repository_analyzer/` implementation (`T-007`).
- **Why It Is Blocked:**
  - Host disk has only `5.59 GB` free space, workspace is inside OneDrive, and JDK 8/11, Maven, Gradle, SVN, Docker, and a WSL distro are absent.
  - Parser selection (`tree-sitter-java` vs. `JavaParser`) and cross-dataset experimental methodology require explicit owner approval before implementation starts.
- **Needed to Resolve:** Project owner decision on `D-001`, `D-002`, and `D-003` (plus disk cleanup or external/cloud compute plan if local execution is chosen).
- **Dependent Tasks:** `T-004`, `T-005`, `T-006`, `T-007`.
- **User Input Required:** Yes.

---

## Resolved Blockers History

None yet.
