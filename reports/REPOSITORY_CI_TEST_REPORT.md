# MedAgents Repository & Continuous Integration Test Report (P0-1)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Environment:** Windows, Python `3.14.7`, `ruff 0.17.6`, `pytest 8.4.2`

---

## 1. Ruff Lint Audit & Verification

| Stage | Command | Errors Found | Breakdown / Outcome |
|---|---|---:|---|
| Baseline (pre-config) | `python -m ruff check . --statistics` | `380` | `308` `E501` (line-too-long), `33` `F401` (unused import / missing `__all__`), `28` `UP042` (`str, Enum`), `10` `I001` (unsorted imports), `1` `UP012` (`encode("utf-8")`) |
| After `pyproject.toml` + `__all__` | `python -m ruff check .` | `34` | `23` unused imports (`F401`), `10` unsorted imports (`I001`), `1` `UP012` — all safe auto-fixable |
| Final verification | `python -m ruff check .` | **0** | **All checks passed! (exit code 0)** |

---

## 2. Full Pytest Regression Verification

| Command | Passed | Failed | Skipped | Warnings | Duration | Comparison vs Baseline |
|---|---:|---:|---:|---:|---:|---|
| `python -m pytest -v` | **63** | **0** | **1** (`test_live_local_hapi_fhir_r4_non_destructive_ingestion`) | **1** (`pytest_asyncio` `get_event_loop_policy` DeprecationWarning) | `67.55s` | Exact match with pre-P0-1 baseline (`63 passed, 0 failed, 1 skipped, 1 warning`) |
