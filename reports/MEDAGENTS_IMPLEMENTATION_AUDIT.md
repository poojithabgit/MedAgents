# MedAgents — Complete Real Project Implementation Audit

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Domain:** Healthcare AI / Clinical Decision Support System  
**Clinical Scope:** Adult acute undifferentiated fever in Indian outpatient and emergency settings  
**Project Root:** `.`  
**Audit Date:** 2026-12-02  
**Audit Scope:** Real MedAgents project only (prototype and demonstration projects completely excluded; zero existing files modified).

---

## Executive Summary

**Overall Implementation Completion: 11.25%** (weighted across all 8 engineering domains; **0.00% executable application code**).

The MedAgents project currently consists of **comprehensive architecture & design documentation** (`docs/`), **JSON Schemas** (`schemas/`), **one golden test fixture** (`eval/golden/worked-example.json`), **a template model registry** (`registry/models.yaml`), and **a cleaned, adult-filtered synthetic dataset** (`data sets/cleaned_adult_only/` with 40,467 encounters across 11 tables) enriched with unapproved terminology mappings (`data sets/mappings/`).

As explicitly stated in [README.md](../README.md):
> **Status:** design documents only. No code yet.

There is currently **no** `src/` directory, **no** backend API, **no** frontend UI, **no** database, **no** clinical knowledge base (`kb/`), **no** diagnostic/Bayesian engine, and **no** automated test suite (`tests/`). Furthermore, the synthetic dataset covers only **2 of the 9** target fever conditions (`community_acquired_pneumonia` and `urinary_tract_infection`) and **0 of the 4** must-not-miss conditions (`Sepsis`, `Meningitis`, `Severe malaria`, `Severe dengue`).

---

## 1. Actual Project Structure & Inventory

A complete recursive scan of `.` found **139 files**:
- **48** `.csv` files
- **43** `.jsonl` files
- **40** `.md` files
- **5** `.json` files
- **1** `.yaml` file
- **1** `.svg` file
- **1** `.zip` archive
- **0** `.py`, `.js`, `.ts`, `.sql`, `.sqlite`, `.db`, or `.html` executable source files.

### Directory Status Matrix

| Directory / File | Exists? | File Count | Role & Actual Status |
|---|---:|---:|---|
| `src/` (`common/`, `ingestion/`, `graph/`, `reasoning/`, `verifiers/`, `imaging/`, `orchestrator/`, `planner/`, `api/`) | **No** | 0 | Planned executable Python backend & diagnostic engine. Not started. |
| `ui/` | **No** | 0 | Planned clinician frontend screen. Not started. |
| `kb/` | **No** | 0 | Planned clinical knowledge base (`priors.csv`, `likelihood_ratios.yaml`, `must_not_miss/`, `tests.csv`). Not started. |
| `prompts/` | **No** | 0 | Planned versioned LLM prompt templates. Not started. |
| `tests/` | **No** | 0 | Planned unit, integration, API, and safety test suite. Not started. |
| `schemas/` | **Yes** | 4 | JSON Schemas (`finding`, `hypothesis`, `likelihood-ratio`, `verdict`). `claim.schema.json` (planned in `docs/INTERFACES.md`) is missing. |
| `registry/` | **Yes** | 1 | [models.yaml](../registry/models.yaml) — template with `<placeholder>` values; all 5 entries have `status: candidate`, `deployed_on: null`. |
| `eval/golden/` | **Yes** | 1 | [worked-example.json](../eval/golden/worked-example.json) — illustrative fixture (`golden-we-001`, `golden-07c-001`, 8 `rule_checks`). Not executed by any test runner. |
| `data sets/` | **Yes** | 91 | Original synthetic package (50,000 encounters), duplicate top-level subset, `cleaned/` (50,000), `cleaned_adult_only/` (40,467), `mappings/` (3 CSVs + status doc), 1 `.zip`, and 1 unrelated file (`Student_Performance_100_Notclean.csv`). |
| `docs/` | **Yes** | 36 | 35 design/team/decision markdown documents + 1 out-of-place duplicate `docs/medical_history.csv` (50,000 rows). |
| `reports/` | **Yes** | 4 (+4 new) | Phase 2 & Phase 3 data audit reports (`phase2_final_approval_check.md`, `phase3_cleaning_and_validation_report.md`, `phase3_independent_verification.md`, `terminology_mapping_quality_audit.md`). |
| Root files | **Yes** | 2 | [README.md](../README.md), [architecture.svg](../architecture.svg). |

---

## 2. Dataset Analysis (De-duplicated)

Full file-by-file metrics for all 91 `.csv` and `.jsonl` files are recorded in [MEDAGENTS_DATA_INVENTORY.csv](MEDAGENTS_DATA_INVENTORY.csv).

### Canonical Dataset Summary (Excluding Duplicate Copies)

1. **Original Synthetic Dataset (`agentic_dds_normalized_50000/` & `.zip`):**
   - **Source:** Synthetic patient generator (`raw_intake` deliberately excluded per [data sets/README.md](../data%20sets/README.md)).
   - **Unique Patients / Encounters:** **50,000** unique patients, **50,000** unique encounters (1:1 mapping).
   - **Real Clinical Encounters:** **0**.
   - **Top-level `data sets/` copy:** Duplicate subset (19 data files; missing `vitals.csv` and `encounters.jsonl`).
   - **`docs/medical_history.csv`:** Exact duplicate of `data sets/medical_history.csv` (50,000 rows, 4,689,660 bytes).

2. **Cleaned Full Cohort (`data sets/cleaned/`):**
   - 11 tables in both `.csv` and `.jsonl` (22 files): **50,000** unique encounters, **0** duplicate rows, **0** orphan foreign keys.

3. **Cleaned Adult-Only Cohort (`data sets/cleaned_adult_only/`, Age $\ge 18$):**
   - 11 tables in both `.csv` and `.jsonl` (22 files): **40,467** unique adult encounters (80.93% of 50,000; 9,533 pediatric encounters excluded), **0** duplicate rows, **0** orphan foreign keys.

   | Table | Rows (Cleaned 50k) | Rows (Adult-Only) | Unique Encounters (Adult) | Missing Cells (Adult CSV) | Duplicate Rows |
   |---|---:|---:|---:|---:|---:|
   | `patients` | 50,000 | 40,467 | N/A (40,467 patients) | 0 | 0 |
   | `encounters` | 50,000 | 40,467 | 40,467 | 0 | 0 |
   | `symptoms_normalized` | 340,790 | 275,673 | 40,467 | 117,358* | 0 |
   | `vitals` | 50,000 | 40,467 | 40,467 | 0 | 0 |
   | `medical_history` | 50,000 | 40,467 | 40,467 | 0 | 0 |
   | `lab_results` | 79,882 | 64,775 | 22,312 | 0 | 0 |
   | `medications` | 50,000 | 40,467 | 40,467 | 0 | 0 |
   | `reference_diagnoses` | 50,000 | 40,467 | 40,467 | 0 | 0 |
   | `differential_candidates` | 200,000 | 161,868 | 40,467 | 0 | 0 |
   | `provenance` | 440,790 | 356,607 | N/A (40,467 patients) | 0 | 0 |
   | `timeline` | 100,000 | 80,934 | 40,467 | 0 | 0 |

   *\*In `cleaned_adult_only/symptoms_normalized.csv`, the 117,358 empty cells consist of **113,222** absent-symptom `duration_days` (intentionally preserved as empty/null) + **2,068** unmapped `snomed_concept_id` + **2,068** unmapped `snomed_display_name` (`SYM-0014`, `SYM-0056`).*

4. **Unrelated / Non-Clinical Data Detected:**
   - [Student_Performance_100_Notclean.csv](../data%20sets/Student_Performance_100_Notclean.csv): **105 rows**, 11 columns (`StudentID`, `StudentName`, `Department`, `Gender`, `StudyHours`, `Attendance`, `Python`, `Mathematics`, `DBMS`, `AI`, `DataStructures`), 2 missing cells, 5 duplicate rows. Unrelated to MedAgents.

---

## 3. Data Utilisation Across Pipeline Stages

| # | Pipeline Stage | Status | Verified Encounter Count | Utilisation % (vs 50,000) | Utilisation % (vs 40,467 Adult) | Evidence |
|---|---|---|---:|---:|---:|---|
| 1 | **Collected** | Synthetic only | 50,000 (0 real) | 100.00% (synthetic) | — | `data sets/agentic_dds_normalized_50000/` |
| 2 | **Cleaned** | Completed | 50,000 | 100.00% | — | `data sets/cleaned/` |
| 3 | **Filtered for Adults** | Completed | 40,467 | 80.93% | 100.00% | `data sets/cleaned_adult_only/` |
| 4 | **Normalised** | Completed (data) | 40,467 adult (50,000 total) | 100.00% | 100.00% | Pre-normalised + Phase 3 crosswalk |
| 5 | **Terminology-Mapped** | Pending approval | 90/90 codes (0 approved) | — | 93.78% verified rows* | `data sets/mappings/*.csv` |
| 6 | **Validated** | Offline audit only | 40,467 adult (50,000 total) | 100.00% | 100.00% | `reports/phase3_independent_verification.md` |
| 7 | **Stored in Actual Database** | **Not started** | **0** | **0.00%** | **0.00%** | No DB / DDL / SQL files exist |
| 8 | **Loaded by Backend** | **Not started** | **0** | **0.00%** | **0.00%** | No `src/api/` or backend exists |
| 9 | **Used by Diagnostic Engine** | **Not started** | **0** | **0.00%** | **0.00%** | No `src/reasoning/` or engine exists |

*\*Row-level mapping status in `cleaned_adult_only/symptoms_normalized.csv`: 258,520 verified (93.78%), 15,085 provisional (5.47%), 2,068 unmapped (0.75%). In `cleaned_adult_only/reference_diagnoses.csv`: 30,420 verified (75.17%), 10,047 provisional (24.83%).*

---

## 4. Architecture Implementation Status

Full 18-module breakdown is saved in [MEDAGENTS_ARCHITECTURE_STATUS.csv](MEDAGENTS_ARCHITECTURE_STATUS.csv).

```mermaid
flowchart LR
    DATA["Synthetic Data & Mappings<br/>(data sets/cleaned_adult_only/)<br/>PARTIAL (Data Only)"] -. "Not Connected" .-> ING["Ingestion & Normalisation<br/>(src/ingestion/)<br/>NOT STARTED"]
    ING -. "Not Connected" .-> DB["PostgreSQL / HAPI FHIR<br/>(Case Graph DB)<br/>NOT STARTED"]
    DB -. "Not Connected" .-> ENG["Diagnostic Engine & Scorer<br/>(src/reasoning/, src/verifiers/)<br/>NOT STARTED"]
    KB["Clinical Knowledge Base<br/>(kb/)<br/>NOT STARTED"] -. "Not Connected" .-> ENG
    ENG -. "Not Connected" .-> API["Backend API<br/>(src/api/)<br/>NOT STARTED"]
    API -. "Not Connected" .-> UI["Clinician Frontend<br/>(ui/)<br/>NOT STARTED"]
```

- **Completed (1/18):** Data cleaning (static dataset artifacts).
- **Partially completed (5/18):** Data collection (synthetic only), Data normalisation (static dataset), Terminology mapping (0/90 clinician-approved), Data validation (offline reports + 4 JSON schemas), Patient case representation (schemas only), Evidence provenance (synthetic table + schema only).
- **Not started (12/18):** Data ingestion, Database, Backend APIs, Case graph, Clinical knowledge base, Differential diagnosis engine, Bayesian probability calculations, Trust verification, Frontend, System integration, Testing.

---

## 5. Clinical Functionality Inspection (Target Fever Scope)

The target clinical scope is **adult acute undifferentiated fever in Indian outpatient and emergency settings**. Note: in `cleaned_adult_only/symptoms_normalized.csv`, `fever` (`SYM-0017`, `assertion == 'present'`) appears in **6,104** of 40,467 adult encounters (15.08%).

### Core Differential Conditions (9)

| Condition | In Dataset (`cleaned_adult_only`)? | Adult Encounters | In `mappings/`? | In `kb/` (Priors/LRs)? | Diagnostic Logic? | Actual Support Status |
|---|---:|---:|---:|---:|---:|---|
| **Dengue** | No | 0 | No | No | No | **Not supported** (docs & `worked-example.json` only) |
| **Malaria** | No | 0 | No | No | No | **Not supported** (docs only) |
| **Typhoid (Enteric fever)** | No | 0 | No | No | No | **Not supported** (docs only) |
| **Scrub typhus** | No | 0 | No | No | No | **Not supported** (docs & `worked-example.json` only) |
| **Leptospirosis** | No | 0 | No | No | No | **Not supported** (docs & `worked-example.json` only) |
| **UTI** | Yes (`SYN-011`) | 2,123 | Yes (`N39.0`) | No | No | **Data-only partial** (no KB priors/LRs or engine) |
| **Community-acquired pneumonia** | Yes (`SYN-003`) | 2,063 | Yes (`J18.9`) | No | No | **Data-only partial** (no KB priors/LRs or engine) |
| **Tuberculosis** | No | 0 | No | No | No | **Not supported** (docs only) |
| **Viral fever** | Indirect (`SYN-001`, `SYN-002`) | 1,982 / 1,978 | Yes (`J06.9`, `J11.1`) | No | No | **Not supported** (URI/ILI only; no undifferentiated viral fever KB/logic) |

### Must-Not-Miss Conditions (4)

| Must-Not-Miss Condition | In Dataset? | In `mappings/`? | In `kb/` (Red Flags / Rule-Out)? | Diagnostic Logic? | Actual Support Status |
|---|---:|---:|---:|---:|---|
| **Sepsis** | No | No | No | No | **Not supported** |
| **Meningitis** | No | No | No | No | **Not supported** |
| **Severe malaria** | No | No | No | No | **Not supported** |
| **Severe dengue** | No | No | No | No | **Not supported** |

---

## 6. Diagnostic Engine Inspection

- **Differential diagnosis generation:** Not implemented (no KB lookup, no LLM proposer, no must-not-miss injection).
- **Disease ranking:** Not implemented (synthetic `differential_candidates.csv` contains pre-generated demo ranks explicitly marked `is_bayesian_probability: False` and `score_interpretation: synthetic_demo_score_not_calibrated_probability`).
- **Prior probabilities & Likelihood ratios:** Not implemented (no `kb/priors.csv` or `kb/likelihood_ratios.yaml`).
- **Bayesian calculations & Posterior probabilities:** Not implemented (log-odds Bayes, finding-group deduplication, and expert-opinion LR clipping exist only as specifications in `docs/07-reasoning-and-scoring.md` and `eval/golden/worked-example.json`).
- **Evidence accumulation, Uncertainty handling, Safety warnings:** Not implemented (no verifiers, no T1–T6 gating, no red-flag escalation).

---

## 7. Project Completion Calculation

### Methodology
Completion is scored strictly on **executable code, verified data artifacts, and functional integration** (documentation alone receives 0%). Weights reflect architectural criticality for a working clinical decision-support system:

| Domain | Weight | Completion | Weighted Score | Justification (Observed Evidence) |
|---|---:|---:|---:|---|
| **Data preparation** | 15% | 70.0% | 10.50% | Synthetic 50k cleaned & 40,467 adult-only datasets validated; 90 codes mapped (0 clinically approved); 0 real clinical encounters; `raw_intake` excluded. |
| **Backend** | 15% | 0.0% | 0.00% | No `src/api/` or executable backend code exists. |
| **Database** | 10% | 0.0% | 0.00% | No PostgreSQL/SQLite/HAPI FHIR instance or migrations exist; 0 rows stored. |
| **Clinical knowledge base** | 15% | 5.0% | 0.75% | Only `schemas/likelihood-ratio.schema.json` and unapproved terminology crosswalks exist; no `kb/` directory or cited priors/LRs. |
| **Diagnostic engine** | 20% | 0.0% | 0.00% | No `src/reasoning/`, `src/verifiers/`, or `src/orchestrator/` code exists. |
| **Frontend** | 10% | 0.0% | 0.00% | No `ui/` directory or clinician screen exists. |
| **System integration** | 10% | 0.0% | 0.00% | Zero modules connected end-to-end. |
| **Testing** | 5% | 0.0% | 0.00% | No `tests/` directory or automated `pytest` suite exists (only `eval/golden/worked-example.json` fixture). |
| **TOTAL** | **100%** | — | **11.25%** | **11.25% overall** (**88.75% remaining**; **0.00% executable software**). |

---

## 8. Remaining Work Summary

A full prioritised roadmap (P0–P3) with dependencies, file targets, and verification criteria is provided in [MEDAGENTS_REMAINING_WORK.md](MEDAGENTS_REMAINING_WORK.md).

**Immediate Next Steps (P0):**
1. Initialize `src/`, `kb/`, `ui/`, `tests/`, `pyproject.toml`, and CI (`pytest` + linter).
2. Create `schemas/claim.schema.json` and implement Pydantic v2 models in `src/common/models.py`.
3. Provision PostgreSQL case graph schema + HAPI FHIR container.
4. Obtain Clinical Lead sign-off on `data sets/mappings/` and author `kb/` priors, LRs, and must-not-miss rules for the 9 target fever + 4 must-not-miss conditions.
