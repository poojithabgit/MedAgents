# MedAgents Data Ingestion Layer & Checkpoint 1 Architecture

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Scope:** Structured Data Ingestion, Validation, Provenance Preservation, and Checkpoint 1 Gate  
**Status:** Implemented (`src/common/`, `src/ingestion/`)

---

## 1. Architectural Objectives & Design Principles

The MedAgents Data Ingestion Layer serves as the deterministic entry boundary between external clinical/research data sources and downstream MedAgents workflows. Aligned with `docs/ARCHITECTURE.md` (P1–P10), `docs/02-ingestion.md`, `docs/INTERFACES.md`, and `docs/CODING-STANDARDS.md`, the ingestion architecture enforces:

1. **Non-destructive preservation:** Every `IngestedRecord` retains the raw input payload verbatim in `raw_payload` alongside normalized structured data in `normalized_payload`.
2. **Never fabricate clinical data:** Missing fields (including empty `duration_days` for absent symptoms and `null` LR/prior thresholds in the Fever KB) remain explicit `None`.
3. **Explicit quality classification:** Validation assigns `ACCEPTED`, `ACCEPTED_WITH_WARNINGS`, `REJECTED`, or `QUARANTINED` without silently mutating or dropping rows.
4. **Deterministic injection:** Components receive injected `Clock` and `IdFactory` implementations (`SystemClock`/`UuidIdFactory` in production, `FixedClock`/`SequentialIdFactory` in tests).
5. **PII-free observability:** Structured audit logs emit only `run_id`, source identifiers, record IDs, statuses, counts, and error codes—never patient names or raw clinical narrative.
6. **Strict Checkpoint 1 gating:** Every batch is evaluated across 9 explicit Checkpoint 1 criteria (`CP1-01` to `CP1-09`) before records may proceed downstream.

---

## 2. End-to-End Ingestion & Checkpoint 1 Flow

```mermaid
flowchart LR
    CSV["CSV Tables (cleaned_adult_only)"] --> BASE["BaseIngester + IngestedRecord Envelope"]
    JSON["JSON / JSONL Files"] --> BASE
    FHIR["HAPI FHIR R4 Server & Synthea Bundles"] --> BASE
    DDX["DDXPlus ZIP Splits (isolated)"] --> BASE
    KB["Fever KB YAML/CSV + JSON Schema"] --> BASE
    BASE --> VAL["Reusable Validators (Schema, Plausibility, Age >= 18, Referential Integrity)"]
    VAL --> CP1["Checkpoint 1 Verifier (9 Criteria Gate)"]
    CP1 --> PASS["ACCEPTED / ACCEPTED_WITH_WARNINGS (with Uncertainty/Review Flags)"]
    CP1 --> BLOCK["REJECTED / QUARANTINED (Blocked from Inference)"]
    CP1 --> AUDIT["PII-Free Structured IngestionAuditLog"]
```

---

## 3. Package & Module Layout

### 3.1 Shared Domain Foundations ([src/common/](../src/common))

| File | Responsibility |
|---|---|
| [`__init__.py`](../src/common/__init__.py) | Public exports for shared types, models, errors, and clocks |
| [`types.py`](../src/common/types.py) | Canonical enums (`TrustTier`, `Assertion`, `ConfirmationStatus`, `FindingKind`, `SourceType`, `ValidationStatus`, `IssueSeverity`, `MappingStatus`, `ReviewStatus`) |
| [`errors.py`](../src/common/errors.py) | Shared domain errors (`SchemaValidationError`, `ImplausibleValue`, `PermissionDenied`, `StaleVersion`, `LLMUnavailable`, `LLMInvalidOutput`, `BudgetExceeded`) plus ingestion errors (`SourceUnavailableError`, `MalformedInputError`, `CheckpointFailedError`) |
| [`clock.py`](../src/common/clock.py) | `Clock` (`SystemClock`, `FixedClock`) and `IdFactory` (`UuidIdFactory`, `SequentialIdFactory`) |
| [`models.py`](../src/common/models.py) | Pydantic v2 boundary contracts (`Finding`, `Concept`, `Provenance`, `Span`, `IngestedRecord`, `TrustProvenance`, `ValidationIssue`, `Checkpoint1Report`, `CriterionResult`, `IngestionAuditLog`) |

### 3.2 Ingestion & Checkpoint 1 Package ([src/ingestion/](../src/ingestion))

| File | Responsibility |
|---|---|
| [`config.py`](../src/ingestion/config.py) | Dataset roots, HAPI FHIR endpoint config, pagination limits, and clinical `PlausibilityBounds` (`age >= 18`, temp `30–45 °C`, pulse `20–260`, SBP `40–300`, DBP `20–200`, RR `4–80`, SpO₂ `30–100%`) |
| [`base.py`](../src/ingestion/base.py) | `BaseIngester` shared envelope builder generating traceable `IngestedRecord` objects |
| [`validators.py`](../src/ingestion/validators.py) | Stateless + batch validators (required fields, adult age check, ISO dates, vitals/labs bounds, mapping status, duplicate ID detection, patient/encounter referential integrity) |
| [`checkpoint1.py`](../src/ingestion/checkpoint1.py) | `Checkpoint1Verifier` evaluating criteria `CP1-01` through `CP1-09` and producing `Checkpoint1Report` |
| [`audit.py`](../src/ingestion/audit.py) | Safe single-line JSON audit summary builder (`IngestionAuditLog`) excluding PII/patient text |
| [`csv_ingester.py`](../src/ingestion/csv_ingester.py) | Structured CSV ingester for `cleaned_adult_only` tables + schema rejection of non-clinical CSVs |
| [`json_ingester.py`](../src/ingestion/json_ingester.py) | JSON (object/array) and JSONL stream ingester with optional `jsonschema` checks |
| [`fhir_ingester.py`](../src/ingestion/fhir_ingester.py) | FHIR R4 client for HAPI FHIR REST pagination + local Synthea Bundle JSON reader |
| [`ddxplus_ingester.py`](../src/ingestion/ddxplus_ingester.py) | Split-isolated DDXPlus ZIP reader preserving CC BY 4.0 license, duplicates, and label separation |
| [`kb_ingester.py`](../src/ingestion/kb_ingester.py) | Fever KB ingester (`conditions/`, `likelihood_ratios.yaml`, `lr_study_details.csv`, `source_registry.csv`, `must_not_miss/`) with JSON Schema and source-link verification |
| [`pipeline.py`](../src/ingestion/pipeline.py) | High-level `IngestionPipeline` facade connecting source ingestion, Checkpoint 1, and audit logging |

---

## 4. Canonical Internal Record Contract (`IngestedRecord`)

Every source adapter outputs identical `IngestedRecord` Pydantic models (`extra="forbid"`):
- **Identity & Correlation:** `ingestion_record_id`, `run_id`, `file_or_resource_id`, `original_record_id`, `patient_id`, `encounter_id`.
- **Classification & Schema:** `source_dataset`, `source_system`, `source_type`, `data_type`, `schema_name`, `schema_version`.
- **Temporal Provenance:** `ingestion_timestamp` (injected UTC `Clock`), `source_timestamp`.
- **Validation & Governance:** `validation_status`, `issues: list[ValidationIssue]`, `provenance: TrustProvenance` (`review_status`, `clinically_approved`, `terminology_mapping_status`, `trust_tier`, `uncertainty_flags`, `license`, `attribution`).
- **Dual Payload:** `raw_payload` (exact original structure) and `normalized_payload` (standardized keys with explicit `None` for missing values).
- **Traceability Locator:** `original_source_reference` (`file_path`, `line_number`, `zip_member`, `row_index`, or `endpoint` / `page` / `fullUrl`).
