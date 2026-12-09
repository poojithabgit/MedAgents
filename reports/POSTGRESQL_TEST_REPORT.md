# MedAgents PostgreSQL Production Storage Test Report (P0-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**PostgreSQL Test Suite:** [`tests/graph/test_postgres_case_graph.py`](../tests/graph/test_postgres_case_graph.py)  
**Environment:** Windows, Python `3.14.7`, `psycopg2-binary 2.9.13`, `ruff 0.17.6`, `pytest 8.4.2`, disposable `postgres:17-alpine` container (`127.0.0.1:5433`)

---

## 1. Execution Summary

| Command | Passed | Failed | Skipped | Warnings | Context |
|---|---:|---:|---:|---:|---|
| `python -m ruff check .` | — | **0** | — | — | `All checks passed!` (exit code `0`) |
| `python -m pytest -v` *(with disposable PostgreSQL 17 + HAPI FHIR reachable)* | **71** | **0** | **0** | **1** | All `7` PostgreSQL tests + `13` existing SQLite/Case Graph tests + `17` ingestion tests (incl. live HAPI FHIR) + `15` orchestrator + `7` reasoning + `7` safety + `5` verifier (`86.76s`) |

*(Note: When run offline/in standard sandbox without `MEDAGENTS_PG_*` configured or HAPI FHIR reachable, the 3 PostgreSQL unit tests pass and the 4 `@pytest.mark.integration` PostgreSQL tests plus 1 live HAPI FHIR test skip cleanly without false passes.)*

---

## 2. PostgreSQL Coverage Matrix (`7/7` Passed)

| Requirement Tested | Test Function | Outcome |
|---|---|---|
| Environment config validation (`PostgresConfig.from_env`, missing credentials, `masked_dsn`) | `test_postgres_config_from_env_and_safe_failure_without_credentials` | **PASS** |
| Safe connection failure (`SourceUnavailableError`, password never leaked) | `test_postgres_connection_failure_raises_source_unavailable_without_leaking_password` | **PASS** |
| Migration discovery (`0001_initial_case_graph.sql`) | `test_migration_runner_discovers_initial_migration_file` | **PASS** |
| Migration execution & idempotency, Case/Node/Edge/Hypothesis/Claim/Verdict CRUD, `StaleVersion`, `PermissionDenied`, FKs, duplicates, `reconstruct_view()` parity | `test_postgres_migrations_crud_fk_concurrency_permissions_and_replay` | **PASS** |
| Multi-operation atomic transaction commit & rollback on failure | `test_postgres_atomic_transaction_and_rollback` | **PASS** |
| Exact `CaseView` & `GraphEvent` parity between `SQLiteCaseGraphStore` and `PostgresCaseGraphStore` | `test_sqlite_and_postgres_behavioral_parity` | **PASS** |
| `MedAgentsOrchestrator` end-to-end execution persisted into `PostgresCaseGraphStore` | `test_orchestrator_end_to_end_on_postgres_store` | **PASS** |
