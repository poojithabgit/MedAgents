# MedAgents Case Graph Implementation Report (P0-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Root Path:** `.`  
**Date:** 2026-12-06  
**Scope Boundary Compliance:** Only shared contract alignment (`src/common/`), Case Graph persistence (`src/graph/`), synthetic unit/integration tests (`tests/graph/`), and Case Graph documentation were implemented. No Bayesian scoring, LR multiplication, disease ranking, diagnostic verdicts, safety scoring engine, LLM logic, or patient UI were added.

---

## 1. Files Created and Modified

### Modified Shared Modules (`src/common/`)
- [`types.py`](../src/common/types.py) — Aligned `FindingKind` and `ConfirmationStatus` with [`schemas/finding.schema.json`](../schemas/finding.schema.json); added `FindingInterpretation`, `FindingTrend`, `ProvenanceSourceType`, `ExtractionMethod`, `NodeType`, `EdgeType`, `EventType`.
- [`errors.py`](../src/common/errors.py) — Added `CaseGraphError`, `DuplicateNodeError`, `DuplicateEdgeError`, `ReferentialIntegrityError`, `CaseNotFoundError`, `InvalidGraphInputError`.
- [`models.py`](../src/common/models.py) — Aligned `Finding`, `Provenance`, `ReferenceRange`, `FindingConfirmation`, `Concept`, and `Span` strictly with `schemas/finding.schema.json` (`additionalProperties: false`); added `PatientContext`, `IngestedTraceability`, `PatientCase`, `FindingNode`, `ConceptNode`, `SourceNode`, `EvidenceNode`, `Edge`, `GraphEvent`, and `CaseView`.
- [`__init__.py`](../src/common/__init__.py) — Exported all new shared types, errors, and Case Graph contracts cleanly.

### Created Case Graph Package (`src/graph/`)
- [`__init__.py`](../src/graph/__init__.py) — Public package exports.
- [`permissions.py`](../src/graph/permissions.py) — Component write permission enforcement (`docs/04-case-graph.md` §5).
- [`schema_validation.py`](../src/graph/schema_validation.py) — Runtime validation against `schemas/finding.schema.json`, span bounds (`char_end >= char_start`), and adult cohort age invariant (`age_years >= 18`).
- [`store.py`](../src/graph/store.py) — `SQLiteCaseGraphStore` implementing ACID relational tables (`cases`, `nodes`, `edges`, `events`), optimistic concurrency, foreign-key referential integrity, and deterministic event-log replay (`reconstruct_view()`).
- [`client.py`](../src/graph/client.py) — `GraphClient` scoped to component role + single `encounter_id` providing atomic creation, linkage, contradiction detection, Checkpoint 1 clinician confirmation (`original_value` preservation), and `verify_parity()`.
- [`adapter.py`](../src/graph/adapter.py) — `IngestionGraphAdapter` gating exclusively on `ACCEPTED` / `ACCEPTED_WITH_WARNINGS` records from `IngestionPipeline` + Checkpoint 1 while preserving `run_id`, `ingestion_record_id`, `validation_status`, `trust_tier`, `review_status`, `mapping_status`, and missing/`null` values.

### Created Test Suite (`tests/graph/`)
- [`test_case_graph_persistence.py`](../tests/graph/test_case_graph_persistence.py)
- [`test_case_graph_ingestion_adapter.py`](../tests/graph/test_case_graph_ingestion_adapter.py)

---

## 2. Key Implementation Properties & Trade-Offs

- **Schema-Exact `Finding` Wrapping:** Separating `Finding` (which adheres strictly to `schemas/finding.schema.json` with `additionalProperties: false`) from `IngestedTraceability` inside `FindingNode` enables strict JSON Schema validation without losing `run_id`, `ingestion_record_id`, `validation_status`, or unmapped/provisional terminology flags.
- **No Unapproved Fabrication:** When `duration_days` or `value` is `None` in validated ingestion records (e.g., symptoms or unknown exam findings), `IngestionGraphAdapter` preserves `None`, lists missing field names in `FindingNode.missing_fields`, and links an explicit `EvidenceNode(is_missing=True)`.
- **Contradiction Preservation:** If two findings in the same encounter assert opposite polarity (`present` vs `absent`) on the same concept code, `GraphClient` keeps both findings visible and creates a traceable `CONTRADICTS` edge (`requires_clinician_review=True`).
- **Existing Assets Untouched:** No files under `data sets/`, `schemas/`, `kb/`, `src/ingestion/`, `DDX-Prototype/`, or `prototype of madd/` were modified. All 17 prior ingestion tests remain unchanged and passing.

---

## 3. Known Limitations

1. **SQLite Local Persistence Backend:** Currently implemented on Python's built-in `sqlite3` (`SQLiteCaseGraphStore`) matching the 4-table PostgreSQL-compatible layout because `psycopg`/`psycopg2` are not installed and no dedicated application PostgreSQL server is provisioned yet (`docker-compose.yml` isolates HAPI FHIR R4 only). Swapping in a PostgreSQL store adapter later requires implementing the same `cases`/`nodes`/`edges`/`events` queries without changing `GraphClient` or `src/common/` contracts.
2. **Remaining Unimplemented Domain Contracts:** `schemas/claim.schema.json`, `Hypothesis`, `Claim`, and `Verdict` persistence methods belong to later Phase 1 reasoning/verifier tasks (`P0-2`/`P1-2` remainder) and were intentionally left out of scope.
3. **Structured Sources Only:** Free-text clinical NLP / OCR / ASR extractors (`P2-2`) remain unimplemented; ingestion adapter supports structured CSV, JSON, FHIR R4, and DDXPlus outputs validated by Checkpoint 1.
