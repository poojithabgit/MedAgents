# MedAgents Case Graph PostgreSQL Storage Architecture (P0-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Packages & Files:** [`src/graph/`](../src/graph), [`0001_initial_case_graph.sql`](../src/graph/migrations/0001_initial_case_graph.sql), [`.env.example`](../.env.example), [`docker-compose.casegraph.yml`](../docker-compose.casegraph.yml)  
**Aligned Specifications:** [`docs/04-case-graph.md`](../docs/04-case-graph.md), [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`docs/SETUP.md`](../docs/SETUP.md)

---

## 1. Design Principles & SQLite Compatibility

- **Single Shared Store Contract (`CaseGraphStore`):** Both `SQLiteCaseGraphStore` ([`store.py`](../src/graph/store.py)) and `PostgresCaseGraphStore` ([`postgres_store.py`](../src/graph/postgres_store.py)) implement the `CaseGraphStore` protocol and share identical Pydantic deserialization and event-replay logic (`build_case_view()`, `reconstruct_view_from_events()`).
- **SQLite Preserved:** `SQLiteCaseGraphStore` remains intact for zero-dependency unit tests and offline local execution.
- **HAPI FHIR Isolation:** [`docker-compose.yml`](../docker-compose.yml) (`medagents-hapi-postgres`, DB `hapi`, volume `hapi_pgdata`) is untouched. The Case Graph PostgreSQL service uses a separate container (`medagents-casegraph-postgres`), separate database (`medagents_casegraph`), separate volume (`casegraph_pgdata`), and localhost-only port binding (`127.0.0.1:5433:5432`) via [`docker-compose.casegraph.yml`](../docker-compose.casegraph.yml).

---

## 2. Architecture & Schema Overview

```mermaid
flowchart LR
    GC["GraphClient (permission + JSON Schema checks)"] --> PROTO["CaseGraphStore Protocol"]
    ORCH["MedAgentsOrchestrator"] --> GC
    PROTO --> SQLITE["SQLiteCaseGraphStore (local / :memory:)"]
    PROTO --> PG["PostgresCaseGraphStore (ThreadedConnectionPool + ContextVar TX)"]
    CFG["PostgresConfig.from_env() (.env / env vars)"] --> PG
    MIG["PostgresMigrationRunner (0001_initial_case_graph.sql)"] --> PG
    PG --> TABLES["PostgreSQL 17: schema_migrations, cases, nodes, edges, events (JSONB + FKs + TIMESTAMPTZ)"]
```

### Schema Tables (`0001_initial_case_graph.sql`)
1. `schema_migrations`: Tracks applied migration `version`, `description`, and `applied_at`.
2. `cases`: `encounter_id` PK, `patient_id` (indexed `idx_cases_patient_id`), `data_json` (`JSONB`), `version` (`CHECK >= 1`), `created_at` / `updated_at` (`TIMESTAMPTZ`).
3. `nodes`: Composite PK `(encounter_id, id)`, `insertion_order` (`BIGSERIAL`), FK to `cases(encounter_id) ON DELETE RESTRICT`, partial unique index `uq_nodes_logical_key`, `data_json` (`JSONB`), `version`, `created_at`, `updated_at`.
4. `edges`: Composite PK `(encounter_id, id)`, `insertion_order` (`BIGSERIAL`), `UNIQUE (encounter_id, edge_type, src, dst)`, composite FKs `(encounter_id, src)` and `(encounter_id, dst)` referencing `nodes(encounter_id, id) ON DELETE RESTRICT`, `data_json` (`JSONB`), `version`, `created_at`.
5. `events`: `seq` (`BIGSERIAL PK`), `event_id` (`UNIQUE`), FK to `cases(encounter_id) ON DELETE RESTRICT`, `at` (`TIMESTAMPTZ`), `actor`, `event_type`, `target_id`, `expected_version`, `new_version`, `payload_json` (`JSONB`), indexed on `(encounter_id, seq)`.
