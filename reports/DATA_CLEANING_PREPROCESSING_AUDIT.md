# MedAgents — Read-Only Data Cleaning & Preprocessing Audit

**Project Root:** `.`  
**Audit Date:** 2026-12-09  
**Audit Mode:** Strictly read-only inspection of datasets, ingestion code, and existing verification reports (zero files modified or deleted; no cleaning re-executed).

---

## 1. Executive Summary & Unverifiable Items

1. **Duplicate Detection vs. Removal:** Across **all datasets inspected** (50k synthetic cohort, 40,467 adult-only cohort, DDXPlus `1,292,579` rows, and Synthea `31` FHIR R4 bundles), **0 duplicate rows were deleted during preprocessing**:
   - The 50k synthetic cohort (`agentic_dds_normalized_50000/` and `cleaned/`) and 40,467 adult cohort (`cleaned_adult_only/`) already have **0 exact duplicate rows** across all 11 tables.
   - DDXPlus contains **10,162** (`train`), **75** (`validate`), and **101** (`test`) exact 6-column duplicates, plus **1,802** exact cross-split overlaps (`train` $\cap$ `test`), **all preserved unmodified** inside the ZIP archives per split-isolation rules. (`EVIDENCES`-only overlaps — `206,102` train, `15,704` validate, `16,722` test — are evidence collisions across differing `AGE`/`SEX`/`INITIAL_EVIDENCE`, **not** exact duplicates.)
   - Synthea FHIR R4 bundles have **0 duplicate `(resourceType, id)` pairs**.
2. **Missing Values & Anti-Fabrication:** No missing clinical values were fabricated or zero-imputed. Absent symptom `duration_days` (`139,902` / `41.0523%` in 50k; `113,222` / `41.0711%` in adult) remain `""` (CSV) / `null` (JSONL). Unmapped `snomed_concept_id` / `snomed_display_name` values (`2,563` / `0.7521%` in cleaned 50k; `2,068` / `0.7502%` in adult) remain `""` in both CSV and JSONL.
3. **Report Discrepancy Identified:** [`phase3_cleaning_and_validation_report.md`](phase3_cleaning_and_validation_report.md) (§4.1) states `113,114` absent symptom rows in the adult cohort, whereas direct inspection of `cleaned_adult_only/symptoms_normalized.csv` and `.jsonl` measures **`113,222`** absent symptom rows (all `113,222` with `duration_days` empty/`null`, `0` zero-replacements).
4. **What Cannot Be Verified:**
   - **Exact Phase 3 cleaning script source:** No cleaning script (`*clean*.py`) is committed in `src/` or elsewhere in the repository (also noted in [`MEDAGENTS_ARCHITECTURE_STATUS.csv`](MEDAGENTS_ARCHITECTURE_STATUS.csv)); preprocessing transformations are therefore verified by direct input-vs-output inspection (`agentic_dds_normalized_50000/` vs `cleaned/` vs `cleaned_adult_only/`), not by reading a committed cleaning script.
   - **DDXPlus longitudinal patient deduplication:** DDXPlus provides no `patient_id` column, so whether distinct rows represent separate visits by the same simulated person cannot be verified.
   - **Full-dataset runtime ingestion of 100% of `cleaned_adult_only/`:** [`CHECKPOINT_1_VALIDATION_REPORT.md`](CHECKPOINT_1_VALIDATION_REPORT.md) verified `500` rows per file (`5,500` total records) through `IngestionPipeline`, not all `1,175,857` adult rows simultaneously.
   - **Clinical validity of mappings/data:** `0/90` terminology mappings and `0/22` KB review items are clinically approved.

---

## 2. Dataset-by-Dataset Preprocessing Audit

### 2.1 Synthetic 50,000-Record Dataset (`agentic_dds_normalized_50000/` $\to$ `cleaned/`)

- **Original Path:** [`data sets/agentic_dds_normalized_only_50000_csv_json/agentic_dds_normalized_50000/`](../data%20sets/agentic_dds_normalized_only_50000_csv_json/agentic_dds_normalized_50000) *(Note: the loose root [`data sets/`](../data%20sets) folder lacks `vitals.csv` and `encounters.jsonl`, whereas the `agentic_dds_normalized_50000/` directory contains all 11 CSV + JSONL pairs.)*
- **Cleaned Path:** [`data sets/cleaned/`](../data%20sets/cleaned)

| Table | Original Rows | Exact Duplicates Detected | Duplicates Removed | Final Cleaned Rows | Missing/Null Values Before Cleaning | Missing/Null Values After Cleaning |
|---|---:|---:|---:|---:|---|---|
| `patients` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 6 cols | `0` (`0.0%`) across all 6 cols |
| `encounters` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 6 cols | `0` (`0.0%`) across all 6 cols |
| `symptoms_normalized` | 340,790 | 0 | 0 | 340,790 | `duration_days`: `139,902` (`41.0523%`) | `duration_days`: `139,902` (`41.0523%`); `snomed_concept_id`: `2,563` (`0.7521%` empty); `snomed_display_name`: `2,563` (`0.7521%` empty) |
| `vitals` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 10 cols | `0` (`0.0%`) across all 10 cols |
| `medical_history` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 7 cols | `0` (`0.0%`) across all 7 cols |
| `lab_results` | 79,882 | 0 | 0 | 79,882 | `0` (`0.0%`) across all 9 cols | `0` (`0.0%`) across all 13 cols |
| `medications` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 5 cols | `0` (`0.0%`) across all 5 cols |
| `reference_diagnoses` | 50,000 | 0 | 0 | 50,000 | `0` (`0.0%`) across all 6 cols | `0` (`0.0%`) across all 11 cols |
| `differential_candidates` | 200,000 | 0 | 0 | 200,000 | `0` (`0.0%`) across all 10 cols | `0` (`0.0%`) across all 16 cols |
| `provenance` | 440,790 | 0 | 0 | 440,790 | `0` (`0.0%`) across all 8 cols | `0` (`0.0%`) across all 8 cols |
| `timeline` | 100,000 | 0 | 0 | 100,000 | `0` (`0.0%`) across all 6 cols | `0` (`0.0%`) across all 6 cols |

- **Missing-Value Handling Method:** `duration_days` for absent symptoms (`assertion == 'absent'`, `139,902` rows) is explicitly preserved as `""` in CSV and `null` in JSONL (`0` zero-replacements; `present` symptoms have `0` missing durations). Unmapped SNOMED fields (`SYM-0014`, `SYM-0056`, `2,563` rows) are preserved as `""` in CSV and `""` in JSONL (explicitly flagged `mapping_status=unmapped`).
- **Data Type Corrections Observed (Original JSONL $\to$ Cleaned JSONL):**
  - `patients.jsonl`: `dataset_version` changed from `str` (`'1.0'`) to `int` (`1`).
  - `symptoms_normalized.jsonl`: `duration_days` normalized to `float` when non-null (previously `int` in row 1); enriched with `snomed_concept_id`, `snomed_display_name`, `mapping_status`.
  - `lab_results.jsonl`: `reference_low` and `reference_high` normalized to `float` (previously `int` in row 1); enriched with `loinc_num`, `loinc_long_common_name`, `ucum_unit`, `mapping_status`.
  - `reference_diagnoses.jsonl`: enriched with `who_icd10_code`, `icd10cm_code`, `snomed_concept_id`, `snomed_display_name`, `mapping_status`.
  - `differential_candidates.jsonl`: enriched with `who_icd10_code`, `icd10cm_code`, `snomed_concept_id`, `snomed_display_name`, `mapping_status`, `is_bayesian_probability` (`False` on 100% of rows; `score_interpretation="synthetic_demo_score_not_calibrated_probability"`).
- **Retained / Rejected / Quarantined:** `100%` of original rows retained (`0` rejected, `0` quarantined during Phase 3 cleaning).

---

### 2.2 Adult-Only Filtered Dataset (`cleaned/` $\to$ `cleaned_adult_only/`)

- **Path:** [`data sets/cleaned_adult_only/`](../data%20sets/cleaned_adult_only)
- **Adult Patient Filtering:** From `50,000` patients (`age_years` min `1`, max `89`), **`9,533` pediatric patients (`age_years < 18`, `19.07%`) were excluded** and **`40,467` adult patients (`age_years >= 18`, `80.93%`; min `18`, max `89`) were retained**, cascading cleanly across all 10 child tables with `0` orphaned foreign keys ([`phase3_independent_verification.md`](phase3_independent_verification.md)).

| Table | Cleaned (50k) Rows | Pediatric Excluded (Cascaded) | Exact Duplicates Detected | Duplicates Removed | Final Adult Rows | Missing/Null Values (CSV & JSONL) |
|---|---:|---:|---:|---:|---:|---|
| `patients` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `encounters` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `symptoms_normalized` | 340,790 | 65,117 | 0 | 0 | 275,673 | `duration_days`: `113,222` (`41.0711%`); `snomed_concept_id` / `snomed_display_name`: `2,068` (`0.7502%` empty) |
| `vitals` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `medical_history` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `lab_results` | 79,882 | 15,107 | 0 | 0 | 64,775 | `0` (`0.0%`) |
| `medications` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `reference_diagnoses` | 50,000 | 9,533 | 0 | 0 | 40,467 | `0` (`0.0%`) |
| `differential_candidates` | 200,000 | 38,132 | 0 | 0 | 161,868 | `0` (`0.0%`) |
| `provenance` | 440,790 | 84,183 | 0 | 0 | 356,607 | `0` (`0.0%`) |
| `timeline` | 100,000 | 19,066 | 0 | 0 | 80,934 | `0` (`0.0%`) |

- **Runtime Checkpoint 1 Check ([`CHECKPOINT_1_VALIDATION_REPORT.md`](CHECKPOINT_1_VALIDATION_REPORT.md)):** Sampled `500` rows/file (`5,500` records total): `5,242` `ACCEPTED`, `258` `ACCEPTED_WITH_WARNINGS` (`256` `PROVISIONAL` + `2` `UNMAPPED`), `0` `REJECTED`, `0` `QUARANTINED` (`passed=True`).

---

### 2.3 DDXPlus Official Dataset (`data sets/ddxplus/`)

- **Paths:** [`release_train_patients.zip`](../data%20sets/ddxplus/release_train_patients.zip), [`release_validate_patients.zip`](../data%20sets/ddxplus/release_validate_patients.zip), [`release_test_patients.zip`](../data%20sets/ddxplus/release_test_patients.zip), [`release_conditions.json`](../data%20sets/ddxplus/release_conditions.json), [`release_evidences.json`](../data%20sets/ddxplus/release_evidences.json).

| Split | Original Rows | Exact 6-Col Duplicates | Duplicates Removed | `EVIDENCES`-Only Overlaps *(Not Exact Dups)* | Missing/Null Values | Adults ($\text{AGE} \ge 18$) | Pediatric ($\text{AGE} < 18$) | Final Archived Rows |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| `train` | 1,025,602 | 10,162 (`0.99%`) | 0 | 206,102 (`20.10%`) | `0` (`0.0%` across all 6 cols) | 837,465 (`81.66%`) | 188,137 (`18.34%`) | 1,025,602 |
| `validate` | 132,448 | 75 (`0.06%`) | 0 | 15,704 (`11.86%`) | `0` (`0.0%` across all 6 cols) | 108,372 (`81.82%`) | 24,076 (`18.18%`) | 132,448 |
| `test` | 134,529 | 101 (`0.08%`) | 0 | 16,722 (`12.43%`) | `0` (`0.0%` across all 6 cols) | 109,938 (`81.72%`) | 24,591 (`18.28%`) | 134,529 |
| **Total** | **1,292,579** | **10,338** | **0** | **238,528** | **`0`** | **1,055,775 (`81.68%`)** | **236,804 (`18.32%`)** | **1,292,579** |

- **Preprocessing & Runtime Behavior ([`ddxplus_ingester.py`](../src/ingestion/ddxplus_ingester.py)):**
  - Archives are **never merged or deduplicated on disk**.
  - Cross-split overlaps documented in [`DDXPLUS_DUPLICATE_AND_DATA_LEAKAGE_AUDIT.md`](DDXPLUS_DUPLICATE_AND_DATA_LEAKAGE_AUDIT.md): `1,802` exact 6-column matches in `train` $\cap$ `test`, `1,625` in `train` $\cap$ `validate`, `172` in `validate` $\cap$ `test`.
  - At ingestion runtime: `AGE` is parsed via `safe_float`; `EVIDENCES` and `DIFFERENTIAL_DIAGNOSIS` are parsed via `ast.literal_eval`; `PATHOLOGY` and `DIFFERENTIAL_DIAGNOSIS` are isolated under `reference_labels` (never `observed_findings`); exact duplicates emit `INFO` (`DUPLICATE_CLINICAL_PROFILE`) + `duplicate_clinical_profile_in_split` flag; records `< 18` receive `ADULT_COHORT_VIOLATION` (`REJECTED`) when `enforce_adult_cohort=True` (in 200-row sample checks: `167`/`164`/`158` `ACCEPTED_WITH_WARNINGS` and `33`/`36`/`42` `REJECTED` across `train`/`validate`/`test`).

---

### 2.4 Synthea FHIR R4 Dataset (`data sets/synthea/fhir/`)

- **Path:** [`data sets/synthea/fhir/`](../data%20sets/synthea/fhir) (`31` JSON bundles: `29` patient `transaction` bundles + `2` infrastructure `batch` bundles).
- **Counts Verified:** `Patient=29` (`25` living + `4` deceased; `0` pediatric `< 18`), `Encounter=1,845`, `Observation=17,390`, `Condition=1,123`, `MedicationRequest=1,508`, `Procedure=4,875`, `Organization=97`, `Practitioner=97`.
- **Duplicates:** `0` duplicate `(resourceType, id)` pairs across all 31 bundles (`0` removed).
- **Missing/Null Fields:** `Patient.deceasedDateTime` is absent on the `25` living patients (`86.21%`) and present on the `4` deceased patients (`13.79%`) — clinically expected. `0` of `17,390` `Observation` resources lack a value (`valueQuantity`, `valueCodeableConcept`, `valueString`, or `component`).
- **Warnings / Retained / Rejected:** `0` rejected; `4` expected timestamp warnings (`Death Certification`, SNOMED `308646001`, encounter start 3–14 days after `deceasedDateTime`). All `29/29` patients and `150/150` sampled resources across 6 types passed Checkpoint 1 (`ACCEPTED`, `0` errors); [`SYNTHEA_FHIR_GENERATION_AND_VALIDATION_REPORT.md`](SYNTHEA_FHIR_GENERATION_AND_VALIDATION_REPORT.md) & [`HAPI_FHIR_IMPORT_VERIFICATION_REPORT.md`](HAPI_FHIR_IMPORT_VERIFICATION_REPORT.md) verify 100% HAPI FHIR `8.12.0` import parity.

---

## 3. Terminology Mapping, Runtime Quarantine/Rejection & Provenance Audit

### 3.1 Terminology Mapping (`data sets/mappings/`)
- Audited in [`TERMINOLOGY_MAPPING_REVIEW_AND_DISCREPANCY_REPORT.md`](TERMINOLOGY_MAPPING_REVIEW_AND_DISCREPANCY_REPORT.md) & [`phase2_final_approval_check.md`](phase2_final_approval_check.md):
  - **Total mappings:** `90` (`57` symptoms, `13` labs, `20` conditions) — **0 duplicates**.
  - **Statuses:** `78` `verified` (`86.7%`, `pending_clinical_lead_signoff`), `10` `provisional` (`11.1%`, `requires_manual_clinical_review`), `2` `unmapped` (`2.2%`, `SYM-0014`, `SYM-0056`), **`0` clinically approved**.
  - **Zero silent promotion:** Provisional and unmapped flags propagate verbatim into `cleaned/`, `cleaned_adult_only/`, and runtime `Checkpoint1Verifier` (`ACCEPTED_WITH_WARNINGS`).

### 3.2 Runtime Rejected, Quarantined & Warning Records (`src/ingestion/`)
- **Validator & Checkpoint 1 rules ([`validators.py`](../src/ingestion/validators.py), [`checkpoint1.py`](../src/ingestion/checkpoint1.py), [`csv_ingester.py`](../src/ingestion/csv_ingester.py)):**
  - **Rejected (`ValidationStatus.REJECTED`):** `ADULT_COHORT_VIOLATION` (`age < 18`), `IMPLAUSIBLE_VITAL_VALUE`, `IMPLAUSIBLE_BP_RELATION` (`DBP >= SBP`), `IMPLAUSIBLE_NEGATIVE_LAB`, `MISSING_REQUIRED_FIELD`, `MISSING_LAB_VALUE`, `MALFORMED_CSV_ROW`, `BROKEN_ENCOUNTER_REFERENCE` / `BROKEN_PATIENT_REFERENCE`, and `UNRECOGNIZED_CLINICAL_CSV_SCHEMA` (`data sets/Student_Performance_100_Notclean.csv`: `105/105` rows rejected).
  - **Quarantined (`ValidationStatus.QUARANTINED`):** `QUARANTINE_DUPLICATE_ID` when `reject_on_duplicate_id=True` in `apply_batch_integrity_checks()`.
  - **Accepted with Warnings (`ValidationStatus.ACCEPTED_WITH_WARNINGS`):** `PROVISIONAL_TERMINOLOGY_MAPPING`, `UNMAPPED_OR_PENDING_TERMINOLOGY`, `FUTURE_TIMESTAMP` (> 1 day skew), `SUSPECT_UNIT_OR_DECIMAL` (platelets > `2000`), and `DUPLICATE_RECORD_ID` when `reject_on_duplicate_id=False`.
- **Auxiliary / Uncleaned Files in `data sets/`:**
  - [`Student_Performance_100_Notclean.csv`](../data%20sets/Student_Performance_100_Notclean.csv): `105` non-clinical rows; retained untouched on disk and blocked (`105/105` `REJECTED`) by `CSVIngester` / `Checkpoint1Verifier`.
  - [`real_hospital_fever_collection_template.csv`](../data%20sets/real_hospital_fever_collection_template.csv): Header-only (`1` header line, `0` data rows).
  - [`kb/sources/source_registry.csv`](../kb/sources/source_registry.csv) had unquoted-comma CSV alignment repaired during the earlier ingestion phase (`118/118` KB records `ACCEPTED`); [`kb/sources/indian_regional_epidemiology.csv`](../kb/sources/indian_regional_epidemiology.csv) still has 1 documented unquoted-comma row (`IND-EPI-005`, line 6), untouched per scope.

### 3.3 Data Integrity & Provenance
- Every record in `cleaned/` (`440,790` provenance rows) and `cleaned_adult_only/` (`356,607` provenance rows) links `patient_id` and `encounter_id` with `0` orphan FKs.
- Runtime ingestion preserves `IngestedTraceability`, `source_dataset`, `source_system`, `original_source_id`, `original_record_id`, `trust_tier`, `clinically_approved=False`, and `IngestionGraphAdapter` blocks any `REJECTED` or `QUARANTINED` record from entering `SQLiteCaseGraphStore`.
