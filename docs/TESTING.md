# Testing Strategy & Verification Log

> **Status:** PENDING — No test suites exist yet because no functional code has been written.

## Planned Testing Layers

1. **Unit Tests:** Per-module tests (`repository_analyzer/tests/`, `backend/tests/`, and `ml/` tests) covering diff parsing, AST extraction, graph construction, feature invariants, calibration calculations, leakage guards, and API validation.
2. **Integration Tests:** End-to-end interactions between `repository_analyzer/`, `ml/`, and `backend/` in `tests/`.
3. **End-to-End & CI Tests:** Local demo runner without a live PR and GitHub Actions workflow validation on a real Java sample repository.

## Planned Test Commands

- Python: `pytest` (configured in `pyproject.toml` once dependencies and virtual environment are established).
- Frontend: PENDING React + Vite/Vitest setup.

## Latest Verified Test Results

- **Date:** 2026-12-18
- **Status:** No tests run (no code modules implemented yet).
