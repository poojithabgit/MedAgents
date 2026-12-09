# MedAgents — Remaining Development Work & Prioritised Roadmap

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Scope:** Adult acute undifferentiated fever in Indian outpatient and emergency settings  
**Baseline:** Design documentation (`docs/`), 4 JSON Schemas (`schemas/`), golden test fixture (`eval/golden/worked-example.json`), model registry template (`registry/models.yaml`), cleaned/adult-filtered synthetic datasets (`data sets/cleaned_adult_only/`), verified official DDXPlus dataset (`data sets/ddxplus/`, `1,292,579` records, duplicate/leakage audit completed), validated Synthea FHIR R4 adult cohort (`data sets/synthea/fhir/`, `31` bundles, `29` adult patients, `0` errors, imported and verified in local HAPI FHIR `8.12.0`), the expanded source-verified Fever Knowledge Base (`kb/`, 13 conditions, 41 sources, 30 schema-validated LR entries, Indian regional epidemiology table, pending clinical sign-off and `kb/priors.csv`), the implemented & verified Data Ingestion Layer (`src/ingestion/`, Checkpoint 1 verifier), the event-sourced Case Graph Persistence Layer (`src/graph/`), the deterministic Bayesian Reasoning Engine (`src/reasoning/`), the Evidence Verification Engine (`src/verifiers/`), **and the Must-Not-Miss Clinical Safety Engine (`src/safety/`: Sepsis, Meningitis, Severe Malaria, Severe Dengue, `45/45` passing tests across `tests/`)** are present. **Remaining code modules (`src/orchestrator/`, `src/planner/`, `src/api/`, `ui/`, candidate generator / LLM proposer, and dedicated production PostgreSQL server provisioning) have not yet been implemented.**

---

## Priority Classification

| Priority | Meaning |
|---|---|
| **Critical (P0)** | Foundational blockers required before any diagnostic workflow, database, or API can run |
| **High-Priority (P1)** | Core Phase 1 deterministic clinical engine, verifiers, backend API, minimal UI, and automated tests |
| **Medium-Priority (P2)** | Phase 2–3 LLM proposer/judges, real-world unstructured ingestion (NLP/OCR/ASR), and calibration |
| **Low-Priority (P3)** | Phase 5–7 imaging, silent-mode deployment, regulatory packaging, and repository housekeeping |

---

## Ordered Execution Sequence & Dependencies

```mermaid
flowchart TD
    P0_1["P0-1: Repository & CI Setup (src/, tests/, pyproject.toml)"] --> P0_2["P0-2: Shared Pydantic Models & Missing Claim Schema"]
    P0_1 --> P0_3["P0-3: PostgreSQL Case Graph & HAPI FHIR Setup"]
    P0_4["P0-4: Clinical Lead Sign-Off & Target Fever KB (kb/)"] --> P1_1["P1-1: KB Loader & Terminology Integration"]
    P0_2 --> P1_2["P1-2: Case GraphClient & Event Log"]
    P0_3 --> P1_2
    P1_1 --> P1_3["P1-3: Bayesian Log-Odds Scorer & Grouping"]
    P1_1 --> P1_4["P1-4: Deterministic Verifiers (KB, Lab, MNM)"]
    P1_2 --> P1_5["P1-5: Deterministic Orchestrator & Test Planner"]
    P1_3 --> P1_5
    P1_4 --> P1_5
    P1_5 --> P1_6["P1-6: Backend API (src/api/) & Minimal Clinician UI (ui/)"]
    P1_5 --> P1_7["P1-7: Golden Worked-Example & Safety Test Suite (tests/)"]
    P1_7 --> P2_1["P2-1: Model Registry Pinning & Dual-LLM Proposer/Judge"]
    P1_7 --> P2_2["P2-2: Unstructured Ingestion (Span Check, ConText, OCR/ASR)"]
    P2_1 --> P2_3["P2-3: Offline Evaluation & Calibration on Real Fever Cases"]
    P2_3 --> P3_1["P3-1: Chest X-Ray Imaging Pipeline & OOD Gate"]
    P3_1 --> P3_2["P3-2: Silent Mode, Regulatory & Repo Housekeeping"]
```

---

## 1. Critical Tasks (P0)

### P0-1: Initialize Executable Project Structure & CI *(Completed)*
- **Completed:** [`pyproject.toml`](../pyproject.toml) (packaging, `pytest`, and `ruff` configuration), [`.gitignore`](../.gitignore), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (`MedAgents CI` running `ruff check .` and `pytest -v` with JUnit reporting on Python `3.12`), implemented package directories (`common/`, `ingestion/`, `graph/`, `reasoning/`, `verifiers/`, `safety/`, `orchestrator/`), `ruff 0.17.6` installed, `python -m ruff check .` exits `0`, and `python -m pytest -v` passes (`63` passed, `1` skipped live HAPI FHIR).
- **Remaining (Downstream Feature Directories):** `planner/` (`P1-5`), `api/` and `ui/` (`P1-6`), and `prompts/` (`P2-1`) are tracked under their respective downstream tasks.
- **Dependencies:** None.
- **Expected outcome:** Full importable Python package with green lint and full module suite.
- **Verification:** `pytest` and linter exit with code 0.

### P0-2: Shared Domain Models (`src/common/`) & `schemas/claim.schema.json` *(Completed)*
- **Completed:** `Clock`, `IdFactory`, shared exception classes (`src/common/errors.py`), enums (`src/common/types.py` including `Band`, `HypothesisStatus`, `ClaimType`, `VerdictResult`, `UnverifiableReason`), `Finding` / `Concept` / `Provenance` / `Span` (`schemas/finding.schema.json`), `Hypothesis` / `HypothesisCode` / `LRTrailEntry` (`schemas/hypothesis.schema.json`), `Claim` (`schemas/claim.schema.json`), `Verdict` / `Citation` (`schemas/verdict.schema.json`), `CaseView` (`verdict_for`, `top_hypotheses`), `IngestedRecord`, `Checkpoint1Report`, and `IngestionAuditLog`.
- **Remaining:** Add `LREntry` wrapper if distinct from `src/reasoning/models.py::KBLikelihoodRatio` (optional).
- **Existing files involved:** [schemas/finding.schema.json](../schemas/finding.schema.json), [schemas/hypothesis.schema.json](../schemas/hypothesis.schema.json), [schemas/claim.schema.json](../schemas/claim.schema.json), [schemas/likelihood-ratio.schema.json](../schemas/likelihood-ratio.schema.json), [schemas/verdict.schema.json](../schemas/verdict.schema.json), [docs/INTERFACES.md](../docs/INTERFACES.md).
- **Dependencies:** P0-1.
- **Expected outcome:** Strict schema validation across all core domain objects.
- **Verification:** Unit tests validating valid/invalid JSON payloads against both Pydantic models and JSON Schemas.

### P0-3: Case Graph Storage & Production PostgreSQL Adapter *(Completed — SQLite & PostgreSQL 17 Parity Verified)*
- **Completed:** 4-table event-sourced Case Graph store (`cases`, `nodes`, `edges`, `events`) implemented across both [`SQLiteCaseGraphStore`](../src/graph/store.py) and [`PostgresCaseGraphStore`](../src/graph/postgres_store.py) via shared `CaseGraphStore` protocol, `PostgresConfig.from_env()`, `.env.example`, `PostgresMigrationRunner` (`0001_initial_case_graph.sql`), `psycopg2-binary 2.9.13` `ThreadedConnectionPool`, isolated [`docker-compose.casegraph.yml`](../docker-compose.casegraph.yml), and `7` PostgreSQL unit/integration/parity tests (`71` passed, `0` failed against disposable `postgres:17-alpine` + live HAPI FHIR).
- **Remaining:** Optional migration of `OrchestratorRunStore` (`src/orchestrator/state_machine.py`) from SQLite to PostgreSQL if multi-instance orchestrator deployment is required later.
- **Existing files involved:** [docs/04-case-graph.md](../docs/04-case-graph.md), [docs/SETUP.md](../docs/SETUP.md), [docker-compose.yml](../docker-compose.yml).
- **Dependencies:** P0-1.
- **Verification:** Migration applies cleanly on PostgreSQL and passes existing [`tests/graph/`](../tests/graph) parity suite.

### P0-4: Clinical Lead Sign-Off, Missing Fever LRs & Regional Priors (`kb/`) — **PARTIAL (Scaffolding Prepared; Clinical Sign-Off Pending)**
- **Completed in P0-4 software/governance preparation:**
  - Created schema-compatible `kb/priors.csv` (`13` target conditions; all `prior=null`, `review_status=NEEDS_CLINICAL_REVIEW`, documenting why the 6 inpatient/non-OPD cohorts in `indian_regional_epidemiology.csv` cannot serve as unselected OPD priors), `kb/tests.csv` (`21` rows; local `cost_inr`/`turnaround_hours`/`available_here` set to `null`), `kb/local_lab_ranges.csv` (`17` analytes; all `ref_low`/`ref_high`/`critical_low`/`critical_high` set to `null`, `NEEDS_LOCAL_LAB_CALIBRATION`), `kb/drug_effects.csv` (`6` source-cited entries), and [`kb/review/clinical_review_workflow.md`](../kb/review/clinical_review_workflow.md).
  - Generated consolidated review package [`reports/P0_4_CLINICAL_REVIEW_PACKAGE.md`](P0_4_CLINICAL_REVIEW_PACKAGE.md) (all `22` queue items + `90` terminology mappings) and reports (`P0_4_CLINICAL_AUDIT_REPORT.md`, `P0_4_PRIORS_EVIDENCE_REPORT.md`, `P0_4_IMPLEMENTATION_REPORT.md`, `P0_4_TEST_REPORT.md`), plus `tests/reasoning/test_p0_4_kb_governance.py`.
- **What remains blocked / pending human clinical sign-off:**
  1. Clinical Lead + second reviewer sign-off of the `90` terminology mappings in `data sets/mappings/` (**0/90 clinically approved**; `12` provisional/unmapped require manual adjudication) plus adding mappings for the `11` missing fever conditions and tropical lab panels.
  2. Dual clinician review of `kb/review/clinical_review_queue.csv` (`22` pending items: `13` condition records in `kb/conditions/`, `30` entries in `kb/evidence/likelihood_ratios.yaml`, scrub typhus ICT kit divergence, Indian hospital proportion caveats, and `4` MNM `alert_threshold_p_calibrated` values in `kb/must_not_miss/acute_fever.yaml`).
  3. Supply evidence-backed adult Indian OPD/ED regional/seasonal priors into `kb/priors.csv`, local facility ranges/costs/turnaround into `kb/local_lab_ranges.csv` and `kb/tests.csv`, and literature-extracted values for gaps in `kb/evidence/missing_lr_gaps.yaml` (Scrub typhus IgM ELISA/eschar LRs, Dengue CBC/warning sign LRs, Leptospirosis clinical/MAT LRs).
- **Why it is required:** Software KB tables and governance workflows are prepared and enforce `INSUFFICIENT_EVIDENCE` when approved priors are absent, but **0** items are clinically approved and approved OPD priors + missing LRs are required before clinical scoring activation.
- **Existing files involved:** [docs/05-knowledge-base.md](../docs/05-knowledge-base.md), [data sets/mappings/terminology_mapping_status.md](../data%20sets/mappings/terminology_mapping_status.md), [kb/review/clinical_review_workflow.md](../kb/review/clinical_review_workflow.md).
- **Dependencies:** Authorized Clinical Lead and second clinical reviewer availability; unselected Indian adult OPD/ED fever surveillance data; site lab calibration sheet.
- **Expected outcome:** Versioned `kb/` tables passing `likelihood-ratio.schema.json` with cited sources and dual clinician sign-off (`CLINICALLY_APPROVED`).
- **Verification:** Governance tests (`tests/reasoning/test_p0_4_kb_governance.py`) pass on 100% of `kb/` entries; awaiting clinical sign-off so all 13 target/must-not-miss diseases have approved priors and LRs.

---

## 2. High-Priority Tasks (P1)

### P1-1: Runtime KB Query Loader & Case Graph Persistence Wiring (`src/reasoning/kb.py`, `src/graph/`) *(Core Loaders Completed; Postgres & Approved `priors.csv` Pending)*
- **Completed:** `src/ingestion/` (`CSVIngester`..`IngestionPipeline`), `src/graph/` (`IngestionGraphAdapter`), and read-only `KnowledgeBase` loader (`src/reasoning/kb.py`).
- **Remaining:** Obtain clinically approved `kb/priors.csv`, `kb/tests.csv`, and `kb/local_lab_ranges.csv` (`P0-4`) and load adult cohorts into PostgreSQL when `P0-3` DB server is provisioned.
- **Dependencies:** P0-2, P0-3, P0-4.
- **Verification:** Unit tests query `KB` indexes and persist sample adult encounters with 0 orphan FKs (`33/33` tests pass on synthetic/local store).

### P1-2: Case Graph Client, Append-Only Event Log & Reasoning Extensions (`src/graph/`) *(Completed — SQLite & PostgreSQL)*
- **Completed:** `GraphClient`, permission enforcement (`docs/04-case-graph.md` §5), JSON Schema validation (`finding`, `hypothesis`, `claim`, `verdict`), duplicate prevention, cross-patient isolation, event-log replay (`verify_parity()`), Checkpoint 1 finding confirmation (`T1`–`T6`), `IngestionGraphAdapter`, `add_hypothesis`, `add_claim`, `add_verdict`, `update_scores`, `set_hypothesis_status`, and full `PostgresCaseGraphStore` parity (`20/20` Case Graph tests pass with live PostgreSQL).
- **Remaining:** None for Phase 1 Case Graph contracts.
- **Existing files involved:** [docs/04-case-graph.md](../docs/04-case-graph.md), [docs/INTERFACES.md](../docs/INTERFACES.md).
- **Dependencies:** P0-2, P0-3.
- **Verification:** Unit tests confirm Hypothesis/Claim/Verdict permission checks and event-log replay across reasoning rounds.

### P1-3: Bayesian Log-Odds Diagnostic Scorer & Candidate Generation (`src/reasoning/`) *(Deterministic Bayesian Core Completed)*
- **Completed:** Deterministic log-odds Bayesian engine ([`bayes.py`](../src/reasoning/bayes.py), [`matcher.py`](../src/reasoning/matcher.py), [`engine.py`](../src/reasoning/engine.py), [`models.py`](../src/reasoning/models.py)) with `finding_group` deduplication, `expert-opinion` LR clipping (`0.5–2.0`), `T1`–`T5` + Checkpoint 1 gating, null LR & missing prior `INSUFFICIENT_EVIDENCE` protection, contradiction exclusion, and `eval/golden/worked-example.json` synthetic math verification.
- **Remaining:** Implement candidate generation / LLM proposer (`A1`–`A4`), probability calibration (`B5` / `P2-3`), and verdict-gated integration with deterministic verifiers (`P1-4`) and orchestrator (`P1-5`).
- **Existing files involved:** [docs/07-reasoning-and-scoring.md](../docs/07-reasoning-and-scoring.md), [eval/golden/worked-example.json](../eval/golden/worked-example.json).
- **Dependencies:** P1-1, P1-2.
- **Verification:** `tests/reasoning/` reproduces synthetic worked-example math (`golden-we-001` / `golden-07c-001` within `0.001`) and passes all `33/33` tests.

### P1-4: Deterministic Evidence Verifiers (`src/verifiers/`) *(Evidence Verification Core Completed; MNM & Drug/Safety Deferred)*
- **Completed:** `KBLinkChecker`, `ConsistencyAndProvenanceChecker`, `LabInterpreterVerifier`, `OptionalCitationJudge` (with exact-span guard), `VerdictSchemaValidator` (`schemas/verdict.schema.json`), and `EvidenceVerificationEngine` (`38/38` `pytest` tests passing).
- **Remaining:** Must-Not-Miss Rule Checker (`P1-5`), Medication/ADR & Test Safety Checker (`DRUG_CAUSE`, `TEST_SAFETY`), and Imaging Reconciler (`P3-1`).
- **Existing files involved:** [docs/08-verification.md](../docs/08-verification.md), [schemas/verdict.schema.json](../schemas/verdict.schema.json).
- **Dependencies:** P1-1, P1-2.
- **Verification:** Synthetic unit and integration tests verify every `VerdictResult` (`SUPPORT`, `REFUTE`, `UNVERIFIABLE`, `NOT_APPLICABLE`) and schema compliance.

### P1-5: Deterministic Orchestrator, Test Planner & Safety Integration (`src/orchestrator/`, `src/planner/`) *(Must-Not-Miss Safety & Orchestrator State Machine Completed)*
- **Completed:** `MustNotMissRuleSet` and `MustNotMissSafetyEngine` ([`src/safety/`](../src/safety)) evaluating Sepsis, Meningitis, Severe Malaria, and Severe Dengue independently of Bayesian ranking, plus `MedAgentsOrchestrator`, `ALLOWED_TRANSITIONS`, `validate_transition()`, `OrchestratorRunStore`, and `ClinicianReviewBundle` ([`src/orchestrator/`](../src/orchestrator)) verified via `53` passing `pytest` tests (`1` skipped live HAPI FHIR).
- **Remaining:** Multi-round stop-rule loop (top-5 unchanged for 2 rounds) once candidate proposer is added (`P2-1`), and information-gain test recommender (`src/planner/`).
- **Dependencies:** P1-2, P1-3, P1-4.
- **Verification:** End-to-end deterministic run on `golden-we-001` produces expected round-1/outer-2 rankings and top tests.

### P1-6: Backend API (`src/api/`) & Minimal Clinician UI (`ui/`)
- **What needs to be developed:** FastAPI (or equivalent) backend with input validation, encounter creation, Checkpoint 1 confirmation endpoint, differential results endpoint, and error handling; minimal clinician UI showing Must-Not-Miss panel, ranked differential with probabilities, "Why?" LR trail panel, and Checkpoint 1 confirmation.
- **Existing files involved:** [docs/10-output-and-clinician.md](../docs/10-output-and-clinician.md).
- **Dependencies:** P1-5.
- **Verification:** API integration tests (`TestClient` / HTTP checks) and UI smoke test against `golden-we-001`.

### P1-7: Automated Regression & Safety Test Suite (`tests/`)
- **What needs to be developed:** Unit, integration, API, DB, and clinical safety tests (must-not-miss non-dropping, T6 non-scoring, span-check enforcement).
- **Dependencies:** P1-1 through P1-6.
- **Verification:** 100% pass rate in CI with coverage reporting.

---

## 3. Medium-Priority Tasks (P2)

- **P2-1: Model Registry Pinning & Dual-LLM Proposer/Judge (`registry/models.yaml`, `prompts/`):** Select and pin two distinct on-premise/private-cloud model families (`proposer`, `judge`) with SHA256 checksums, licence reviews, structured-output proposer, devil's-advocate unexplained-findings loop, and Citation Entailment Judge with exact-quote verification.
- **P2-2: Unstructured Clinical Ingestion (`src/ingestion/`):** Implement character-for-character span grounding (`char_start`, `char_end`, `quote`), `medspaCy` ConText assertion/negation detection, lab PDF OCR + plausibility checks, and optional consented ASR.
- **P2-3: Real-World Fever Cohort & Offline Calibration (`eval/`):** After ethics committee approval, collect de-identified local adult acute fever encounters, run Presidio de-identification with measured recall, fit probability calibration on tuning split, and run ablations (LLM-only vs KB-only vs full system) on locked test set.

---

## 4. Low-Priority Tasks (P3)

- **P3-1: Chest X-Ray Imaging Pipeline (`src/imaging/`):** View classifier router, `torchxrayvision` research wrapper, local calibration, OOD gate, and DICOM pixel/header de-identification.
- **P3-2: Silent Mode, Regulatory Dossier & Repository Housekeeping:**
  - Clean up unrelated `data sets/Student_Performance_100_Notclean.csv` and duplicate `docs/medical_history.csv`.
  - Complete silent-mode prospective evaluation (Phase 6) and CDSCO/SaMD regulatory documentation (`docs/12-regulatory.md`).
