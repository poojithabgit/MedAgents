# MedAgents Data Ingestion Layer Implementation Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Root Path:** `.`  
**Date:** 2026-12-04  
**Scope Boundary Compliance:** Only `pyproject.toml`, `src/common/`, `src/ingestion/`, `tests/`, and ingestion reports were added. Case Graph DB persistence, Bayesian diagnostic scoring, verifiers, orchestrator, LLM calls, and clinician UI were **not** implemented in this task.

---

## 1. Summary of Implemented Artifacts

- **Project Packaging & Tool Config:** [`pyproject.toml`](../pyproject.toml) (Python `>=3.12`, `pytest` config with `pythonpath = ["."]`, `ruff` configuration).
- **Shared Core Contracts (`src/common/`):** 5 Python modules implementing domain enums, `docs/INTERFACES.md` Section 10 exception hierarchy, injectable `Clock`/`IdFactory`, `Finding` schema alignment, and canonical `IngestedRecord`/`Checkpoint1Report`/`IngestionAuditLog` Pydantic models.
- **Modular Ingestion Package (`src/ingestion/`):** 11 Python modules implementing CSV, JSON/JSONL, FHIR R4 (HAPI FHIR + Synthea bundles), DDXPlus (isolated ZIP splits), and Fever KB ingestion behind a unified `IngestionPipeline` facade and 9-criterion `Checkpoint1Verifier`.
- **Automated Tests (`tests/`):** [`fixed_clock.py`](../tests/fakes/fixed_clock.py), [`conftest.py`](../tests/conftest.py), and 4 ingestion test modules under [`tests/ingestion/`](../tests/ingestion).

---

## 2. Source-by-Source Implementation Details & Edge-Case Solutions

### A. CSV Ingestion ([`csv_ingester.py`](../src/ingestion/csv_ingester.py))
- Automatically identifies clinical table schemas in `data sets/cleaned_adult_only/` (`patient`, `encounter`, `symptom`, `vital`, `lab_result`, `timeline_event`, `medication`, `medical_history`, `provenance_record`, `reference_diagnosis`, `differential_candidate`).
- Detects ragged CSV lines (extra or missing columns via `restkey="__extra_columns__"`) as `MALFORMED_CSV_ROW` (`REJECTED`) without crashing valid rows.
- Explicitly rejects unrelated tabular files (verified against `Student_Performance_100_Notclean.csv` -> `105/105` rows rejected with `UNRECOGNIZED_CLINICAL_CSV_SCHEMA`).
- Preserves empty `duration_days` as `None` when `assertion == "absent"` in `symptoms_normalized.csv`, preventing artificial imputation of `0`.
- Runs cross-table referential integrity checks in `ingest_directory()` so `patients.csv` and `encounters.csv` anchor downstream tables (`vitals`, `lab_results`, `symptoms_normalized`, `timeline`).

### B. JSON / JSONL Ingestion ([`json_ingester.py`](../src/ingestion/json_ingester.py))
- Parses JSON objects, JSON arrays, and streaming `.jsonl` lines cleanly with source line/index traceability.
- Captures per-line `JSONDecodeError` in JSONL streams (`MALFORMED_JSON_LINE`, `REJECTED`) while keeping valid lines in the same file unaffected.
- Supports optional `jsonschema` validation, adult `age >= 18` checks, and ISO timestamp checks.

### C. FHIR R4 Ingestion ([`fhir_ingester.py`](../src/ingestion/fhir_ingester.py))
- Retrieves all 6 required clinical resource types (`Patient`, `Encounter`, `Observation`, `Condition`, `MedicationRequest`, `Procedure`) from local HAPI FHIR R4 (`http://127.0.0.1:8080/fhir`) or an injected `httpx.Client` (used for deterministic mock transport tests).
- Follows FHIR R4 `Bundle.link` (`relation == "next"`) pagination with infinite-loop cycle detection and `max_fhir_pages` boundary guards; raises typed `SourceUnavailableError` on HTTP failures/timeouts and `MalformedInputError` on corrupt JSON or non-Bundle responses.
- Supports offline Synthea R4 transaction bundles via `ingest_bundle_file()`, normalizing `urn:uuid:<uuid>` and `ResourceType/<id>` references identically so internal `Patient`/`Encounter` links verify cleanly (`713/713 ACCEPTED` on a full Synthea patient bundle).

### D. DDXPlus Ingestion ([`ddxplus_ingester.py`](../src/ingestion/ddxplus_ingester.py))
- Handles official Figshare ZIPs (`release_train_patients.zip`, `release_validate_patients.zip`, `release_test_patients.zip`) whose internal data files omit the `.csv` filename extension.
- Strictly enforces **split separation** (`train`, `validate`, `test` never merged) and **never silently drops duplicate profiles** (records deterministic `clinical_profile_hash` and batch occurrence counters instead).
- Isolates `observed_findings` (`age`, `sex`, `initial_evidence`, `evidences`) from `reference_labels` (`pathology`, `differential_diagnosis`).
- Attaches `CC BY 4.0` license and Tchango et al. (NeurIPS 2022) attribution to every record.
- Classifies pediatric benchmark rows (`AGE < 18`) as `REJECTED` (`ADULT_COHORT_VIOLATION`) without altering original archive files.

### E. Knowledge-Base Ingestion ([`kb_ingester.py`](../src/ingestion/kb_ingester.py))
- Ingests `kb/sources/source_registry.csv`, `kb/conditions/*.yaml`, `kb/evidence/likelihood_ratios.yaml`, `kb/evidence/lr_study_details.csv`, and `kb/must_not_miss/acute_fever.yaml`.
- Validates all 30 LR entries against [`schemas/likelihood-ratio.schema.json`](../schemas/likelihood-ratio.schema.json).
- Cross-checks all cited `source_ids` / `sources` against `source_registry.csv`.
- Explicitly preserves unapproved governance states (`clinically_approved=False`) and explicit `null` values (`lr_positive=None`, `lr_negative=None`, `alert_threshold_p_calibrated=None`).

---

## 3. Data Quality Issue Identified & Resolved (`source_registry.csv`)

While testing `KBIngester` against [`kb/sources/source_registry.csv`](../kb/sources/source_registry.csv), strict RFC-4180 CSV verification detected unquoted commas inside `organization_or_authors` on **lines 5–42 (38 rows)** (`SRC-NCDC-LEPTO-2015` through `SRC-BLACKSELL-2026`):
- **Before Fix:** `KBIngester` safely caught `restkey="__extra_columns__"` without crashing and classified those 38 rows as `REJECTED` (`MALFORMED_CSV_ROW`), blocking strict KB Checkpoint 1 (`80 ACCEPTED`, `38 REJECTED`).
- **Resolution Applied:** Re-serialized `kb/sources/source_registry.csv` using Python's standard `csv.writer(..., quoting=csv.QUOTE_MINIMAL)` preserving every record, field, source ID, citation, URL, author string, and `SOURCE_VERIFIED` status verbatim (`0` clinical edits).
- **After Fix:** All **118/118** Fever KB records ingest cleanly (`118 ACCEPTED`, `0 REJECTED`, `checkpoint_passed=True`), and `validate_kb.py` continues to pass with `0` schema errors.
- **Note:** Non-ingested [`kb/sources/indian_regional_epidemiology.csv`](../kb/sources/indian_regional_epidemiology.csv) still has 1 unquoted comma on line 6 (`IND-EPI-005`) and was left untouched per task scope.
