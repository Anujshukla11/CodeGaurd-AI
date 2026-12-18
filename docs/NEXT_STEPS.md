# Next Steps

## Immediate Priority Task

**Resolve Decisions D-001, D-002, and D-003 with the Project Owner (`T-002`)**

### Why This Is the Priority
1. **Environment reality (`D-001`):** `C:` has only `5.59 GB` free space, workspace is inside OneDrive, and only JDK 25 is installed (no Maven, Gradle, Docker, SVN, or WSL distro). We must decide where heavy benchmark datasets and Java test executions will run before downloading data or installing packages.
2. **Core tooling (`D-002`):** Repository analysis (`repository_analyzer/`) depends on choosing between `tree-sitter-java`, `JavaParser`, or a hybrid with JaCoCo.
3. **Experimental integrity (`D-003`):** Validating our research hypotheses depends on an explicit strategy for handling non-overlapping labels across Defects4J, FlakeFlagger, IDoFT, and BugSwarm without leakage or invalid merges.

### Prerequisites
- User review and decision on Options presented for `D-001`, `D-002`, and `D-003`.

### Expected Output
- Approved entries recorded in [DECISION_LOG.md](DECISION_LOG.md).
- Clear authorization to begin `T-003` (Literature Review) and `T-004` (Dataset Inspection).

### Verification Requirements
- Decisions recorded accurately in `DECISION_LOG.md`; any disk/OneDrive mitigation steps verified before creating virtual environments or downloading datasets.
