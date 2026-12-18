# Code Conventions

## General Engineering Standards

1. **Modularity & Separation:** Keep offline benchmarking/training (`benchmark/`, `experiments/`), core inference (`repository_analyzer/`, `ml/`), and web delivery (`backend/`, `frontend/`) strictly separated.
2. **Type Safety:** Use Python type hints (`typing` / built-in generics for Python 3.10+) for public functions, data contracts, and schemas; use strict TypeScript in `frontend/`.
3. **Explicit Error Handling & Input Validation:** Fail loudly on malformed inputs, missing files, or invalid states; never silently swallow errors or invent fallback predictions.
4. **Configuration & Paths:** Avoid hardcoded machine-specific paths and never hardcode credentials or tokens. Use environment variables or structured config objects.
5. **Logging:** Use structured Python `logging` instead of ad-hoc `print()` in library/service modules.
6. **Documentation Integrity:** Add concise docstrings to modules, classes, and public functions; comment non-obvious *why*, not obvious *what*.
7. **Testing:** Every new functional component requires unit tests covering normal behavior and edge cases before marking its task `COMPLETED`.
8. **Training/Inference Parity:** Share preprocessing and feature extraction logic between training pipelines and inference services via `ml/common/` so features cannot drift.
