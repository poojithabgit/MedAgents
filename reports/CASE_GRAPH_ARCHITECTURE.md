# MedAgents Case Graph Architecture

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Packages:** [`src/common/`](../src/common), [`src/graph/`](../src/graph)  
**Aligned Specifications:** [`docs/04-case-graph.md`](../docs/04-case-graph.md), [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`schemas/finding.schema.json`](../schemas/finding.schema.json)

---

## 1. Architectural Purpose & Scope

The MedAgents Case Graph provides an isolated, event-sourced relational blackboard per adult patient encounter (`encounter_id`). In accordance with phase scope:
- **Included:** Patient case representation, schema-validated `Finding` nodes, coded `Concept` nodes, anchored `Source` provenance nodes, `Evidence` / missing-evidence nodes, traceable directed relationships, Checkpoint 1 confirmation transitions, component write permissions, and full event-log replay.
- **Excluded (Deferred to Phase 1):** Bayesian prior/posterior calculation, likelihood-ratio multiplication, disease ranking, diagnostic verdicts, verifier reasoning engines, and clinician UI.

---

## 2. Architecture Diagram

```mermaid
flowchart TD
    ING["Validated IngestedRecord (ACCEPTED / ACCEPTED_WITH_WARNINGS)"] --> ADP["IngestionGraphAdapter (blocks REJECTED / QUARANTINED)"]
    ADP --> GC["GraphClient (component-scoped permissions + encounter isolation)"]
    GC --> VAL["GraphSchemaValidator (schemas/finding.schema.json + span/age invariants)"]
    VAL --> STORE["SQLiteCaseGraphStore (ACID BEGIN IMMEDIATE + WAL + FK)"]
    STORE --> CASES["Table: cases (versioned root encounter)"]
    STORE --> NODES["Table: nodes (PatientCase, Finding, Concept, Source, Evidence)"]
    STORE --> EDGES["Table: edges (directed relationships + unique constraints)"]
    STORE --> EVENTS["Table: events (append-only ordered log)"]
    EVENTS --> REPLAY["reconstruct_view() deterministic replay"]
```

---

## 3. Infrastructure & Persistence Choice

Per [`docs/04-case-graph.md`](../docs/04-case-graph.md) Section 6 ("One encounter's graph is small, so a graph database is not needed at first") and environment checks showing `sqlite3 3.50.4` built in while `psycopg`/`psycopg2` are absent and [`docker-compose.yml`](../docker-compose.yml) runs only the dedicated HAPI FHIR store:
- **No external graph database** (e.g., Neo4j) or extra Docker containers were introduced.
- `SQLiteCaseGraphStore` implements the exact multi-table relational + `events` append-only architecture (`cases`, `nodes`, `edges`, `events`) with `PRAGMA foreign_keys = ON`, `WAL` durability for file databases, and atomic `BEGIN IMMEDIATE` transactions, preserving direct future portability to PostgreSQL (`P0-3` DB provisioning).

---

## 4. Node & Relationship Model

### 4.1 Node Types ([`NodeType`](../src/common/types.py))

| Node | Model (`src/common/models.py`) | Key Preserved Fields |
|---|---|---|
| `patient_case` | `PatientCase` | `encounter_id`, `patient_id`, `context: PatientContext` (`age_years >= 18`, `sex`, `setting`, `day_0_date`), `traceability`, `version`, `created_at` |
| `finding` | `FindingNode` | Strict `Finding` (`schemas/finding.schema.json`: `kind`, `code`, `value`, `unit`, `reference_range`, `assertion`, `onset_day`, `duration_days`, `trend`, `provenance`, `trust_tier`, `confirmation`) + `traceability` (`run_id`, `ingestion_record_id`, `validation_status`, `review_status`, `clinically_approved`) + `missing_fields` |
| `concept` | `ConceptNode` | `system` (`SNOMED-CT`, `LOINC`, `LOCAL`, `DDXPLUS`), `code`, `display`, `mapping_status` |
| `source` | `SourceNode` | `source_id`, `source_dataset`, `source_system`, `file_or_resource_id`, `original_record_id`, `ingestion_record_id`, `run_id`, `locator` |
| `evidence` | `EvidenceNode` | `evidence_kind`, `citation_or_ref`, `kb_entry_id`, `source_id`, `span: Span`, `quote`, `is_missing`, `uncertainty_note`, `review_status`, `clinically_approved` |

### 4.2 Supported Edge Types ([`EdgeType`](../src/common/types.py))

**Core Architecture Edges (`docs/04-case-graph.md` §2):**
- `derived_from` (`Finding` -> `Source`): anchors every clinical finding to its exact ingested source/FHIR resource/file locator.
- `contradicts` (`Finding` -> `Finding`): automatically links conflicting `present` vs `absent` assertions on the same concept inside the encounter without deleting either fact.
- *Reserved for later reasoning/verification phases:* `supports`, `refutes`, `verified_by`, `discriminates`, `rules_out`, `recommends`.

**Additive Case-Graph Structural & Traceability Extensions (this task):**
- `has_finding` (`PatientCase` -> `Finding`): explicitly connects an adult patient encounter case to its findings.
- `maps_to` (`Finding` -> `Concept`): records terminology linkage (`SNOMED-CT`/`LOINC`/`LOCAL`) alongside `mapping_status`.
- `supported_by` (`Finding` -> `Evidence`): attaches supporting source citations, spans, or records to a finding.
- `contradicted_by` (`Finding` -> `Evidence`): attaches contradicting source records/spans to a finding.
- `related_to` (`Finding` -> `Finding`): connects co-evaluated or temporally linked clinical findings within the same encounter.

---

## 5. Governance, Trust & Isolation Guarantees

1. **Component Write Matrix ([`permissions.py`](../src/graph/permissions.py)):** Enforces `docs/04-case-graph.md` §5 per `GraphClient` writer role (`ingestion`, `checkpoint_1`, `clinician`, `imaging`, `verifiers`, `kb_lookup`, `orchestrator`), raising `PermissionDenied` on unauthorized mutations (e.g., `proposer`/`scorer` cannot write or confirm findings).
2. **Duplicate Prevention:** Composite `PRIMARY KEY (encounter_id, id)` and partial unique index `uq_nodes_logical_key(encounter_id, node_type, logical_key)` prevent duplicate `Finding` nodes, duplicate `PatientCase` roots, and duplicate directed edges (`UNIQUE (encounter_id, edge_type, src, dst)`).
3. **Referential Integrity & Cross-Patient Isolation:** Composite foreign keys `(encounter_id, src)` / `(encounter_id, dst)` ensure edges can never link nodes across different patients or encounters (`ReferentialIntegrityError`).
4. **Optimistic Concurrency & Event Replay:** Every write increments `cases.version` (checking `expected_version` -> `StaleVersion`) and appends an immutable `GraphEvent`; `reconstruct_view(encounter_id)` rebuilds the full `CaseView` exclusively from ordered events.
