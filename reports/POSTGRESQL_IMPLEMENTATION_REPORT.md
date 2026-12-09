# MedAgents PostgreSQL Production Storage Implementation Report (P0-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Date:** 2026-12-09

---

## 1. Driver Selection & Dependencies

- Selected **`psycopg2-binary>=2.9.9`** (`psycopg2-binary 2.9.13` installed and declared in [`pyproject.toml`](../pyproject.toml)), because `psycopg-binary` currently lacks `cp314` Windows wheels for Python `3.14`, whereas `psycopg2-binary` provides native wheels for both Windows Python `3.14` and Linux Python `3.12` CI.

---

## 2. Implemented Deliverables

1. **Environment Configuration ([`config.py`](../src/graph/config.py), [`.env.example`](../.env.example)):**
   - Added `PostgresConfig.from_env()` reading `MEDAGENTS_DATABASE_URL` or `MEDAGENTS_PG_*` variables (`HOST`, `PORT`, `DATABASE`, `USER`, `PASSWORD`, `SSLMODE`, `POOL_MIN`, `POOL_MAX`, `CONNECT_TIMEOUT`).
   - Enforces non-empty credentials (never hardcoding real passwords), raises `SourceUnavailableError` on invalid/missing configuration, and exposes `masked_dsn()` with password redaction.
2. **Versioned Migrations ([`0001_initial_case_graph.sql`](../src/graph/migrations/0001_initial_case_graph.sql), [`migrations/__init__.py`](../src/graph/migrations/__init__.py)):**
   - Created `PostgresMigrationRunner` executing `.sql` migrations atomically inside transactions and recording applied versions in `schema_migrations`.
3. **Backend-Agnostic `CaseGraphStore` Protocol & Shared Replay ([`store.py`](../src/graph/store.py)):**
   - Extracted `CaseGraphStore` protocol, `build_case_view()`, and `reconstruct_view_from_events()` without altering `SQLiteCaseGraphStore` semantics.
4. **PostgreSQL Store ([`postgres_store.py`](../src/graph/postgres_store.py)):**
   - Implemented `PostgresCaseGraphStore` using `psycopg2.pool.ThreadedConnectionPool`, `RealDictCursor`, `ContextVar`-scoped re-entrant `transaction()` with nested `SAVEPOINT` support, `SELECT ... FOR UPDATE` row locking in `_bump_case_version()`, UTC timestamp normalization, and domain error mapping (`DuplicateNodeError`, `DuplicateEdgeError`, `ReferentialIntegrityError`, `StaleVersion`, `SourceUnavailableError`).
5. **Client, Exports & Orchestrator Compatibility ([`client.py`](../src/graph/client.py), [`__init__.py`](../src/graph/__init__.py), [`engine.py`](../src/orchestrator/engine.py)):**
   - Widened store type annotations from `SQLiteCaseGraphStore` to `CaseGraphStore` so `GraphClient` and `MedAgentsOrchestrator` operate identically on SQLite and PostgreSQL.
6. **Isolated Service Definition ([`docker-compose.casegraph.yml`](../docker-compose.casegraph.yml)):**
   - Added a standalone `medagents-casegraph-postgres` compose definition bound to `127.0.0.1:${MEDAGENTS_PG_PORT:-5433}:5432` with dedicated volume `casegraph_pgdata`, completely separate from `docker-compose.yml` (`medagents-hapi-postgres` / `hapi_pgdata`).

---

## 3. Known Limitations & Remaining Scope

- **OrchestratorRunStore (`src/orchestrator/state_machine.py`):** Still uses SQLite (`OrchestratorRunStore`); `P0-3` covers the Case Graph persistence layer (`cases`, `nodes`, `edges`, `events`).
- **Clinical & Downstream Tasks (`P0-4`, `P1-5` planner, `P1-6` API/UI, `P2-*`):** Intentionally untouched per `P0-3` boundaries.
- **Protected Directories:** Zero modifications to `data sets/`, `kb/`, `schemas/`, `DDX-Prototype/`, `prototype of madd/`, or `docker-compose.yml` (HAPI FHIR DB & volumes untouched).
