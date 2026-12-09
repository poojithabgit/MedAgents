# Phase 3 — Independent Dataset Verification Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Audit Scope:** Independent Quality & Integrity Audit of Phase 3 Cleaned and Adult-Only Datasets  
**Date of Verification:** November 2026  
**Final Audit Recommendation:** **ACCEPT**  

---

## 1. Executive Verification Summary

An exhaustive independent quality and safety audit was performed directly against all 44 generated files across the cleaned cohort (`data sets/cleaned/`) and the adult-only cohort (`data sets/cleaned_adult_only/`).

### Overall Audit Scorecard:
| Test Category | Required Standard | Verified Result | Status |
|:---|:---|:---|:---:|
| **1. CSV & JSONL Parity** | Exact row count and field schema parity across all 22 file pairs. | 22/22 pairs match 100% in row count and keys. | **PASS** |
| **2. Adult Cohort Correctness** | Exactly 40,467 patients (age >= 18); zero pediatric leakage in child tables. | Exactly 40,467 adults; 0 pediatric records; 0 excluded adults. | **PASS** |
| **3. Referential Integrity** | 100% valid foreign key relationships across all 11 tables. | Zero orphaned patient IDs or encounter IDs in any table. | **PASS** |
| **4. Clinical Data Preservation** | Absent symptom durations remain null/empty (no zero replacement); original values intact. | 139,902 absent symptoms remain empty/null; 0 zero replacements. | **PASS** |
| **5. Differential Score Safety** | Demarcate demo scores as non-Bayesian; prevent interpretation as posterior probabilities. | 100% of candidate rows flagged with `is_bayesian_probability: False`. | **PASS** |
| **6. Original File Integrity** | Original datasets, schemas, and mapping files remain 100% unchanged. | All source files, schemas, and mapping tables remain bit-intact. | **PASS** |

---

## 2. Test 1: CSV and JSONL Parity Audit

Every CSV file was audited against its corresponding JSON Lines (`.jsonl`) file in both target directories:

| Cohort | Table Name | CSV Row Count | JSONL Row Count | Schema Key Parity | Duplicate Rows | Audit Status |
|:---|:---|:---:|:---:|:---:|:---:|:---:|
| Cleaned (50k) | `patients` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `encounters` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `symptoms_normalized` | 340,790 | 340,790 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `vitals` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `medical_history` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `lab_results` | 79,882 | 79,882 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `medications` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `reference_diagnoses` | 50,000 | 50,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `differential_candidates` | 200,000 | 200,000 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `provenance` | 440,790 | 440,790 | 100% Equivalent | 0 | **PASS** |
| Cleaned (50k) | `timeline` | 100,000 | 100,000 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `patients` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `encounters` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `symptoms_normalized` | 275,673 | 275,673 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `vitals` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `medical_history` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `lab_results` | 64,775 | 64,775 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `medications` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `reference_diagnoses` | 40,467 | 40,467 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `differential_candidates` | 161,868 | 161,868 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `provenance` | 356,607 | 356,607 | 100% Equivalent | 0 | **PASS** |
| Adult Cohort (40k) | `timeline` | 80,934 | 80,934 | 100% Equivalent | 0 | **PASS** |

---

## 3. Test 2: Adult Cohort Correctness Audit (Age $\ge 18$)

- **Target Cohort Definition:** Synthetic patients with `age_years >= 18` presenting with acute fever.
- **Expected Count:** 40,467 patients (from initial 50,000 audit: 50,000 - 9,533 pediatric cases = 40,467).
- **Actual Verified Count:** **40,467 unique patient IDs** in `cleaned_adult_only/patients.csv` (**PASS**).
- **Age Range Audit in Adult Cohort:**
  - Minimum Age: **18 years**
  - Maximum Age: **89 years**
  - Records with `age_years < 18`: **0** (**PASS**).
- **Completeness & Exclusion Audit:**
  - All 40,467 adult patients exist in `cleaned/patients.csv` (**PASS**).
  - Number of eligible adult patients in `cleaned` missing from `cleaned_adult_only`: **0** (**PASS**).
- **Child Table Cascade Audit:**
  Every child table in `cleaned_adult_only` was audited to verify that no records from the 9,533 pediatric patients leaked into the adult cohort:

| Adult Child Table | Total Rows | Rows Belonging to Adult Cohort | Pediatric Records Found | Audit Status |
|:---|:---:|:---:|:---:|:---:|
| `encounters` | 40,467 | 40,467 (100%) | 0 | **PASS** |
| `symptoms_normalized` | 275,673 | 275,673 (100%) | 0 | **PASS** |
| `vitals` | 40,467 | 40,467 (100%) | 0 | **PASS** |
| `medical_history` | 40,467 | 40,467 (100%) | 0 | **PASS** |
| `lab_results` | 64,775 | 64,775 (100%) | 0 | **PASS** |
| `medications` | 40,467 | 40,467 (100%) | 0 | **PASS** |
| `reference_diagnoses` | 40,467 | 40,467 (100%) | 0 | **PASS** |
| `differential_candidates` | 161,868 | 161,868 (100%) | 0 | **PASS** |
| `provenance` | 356,607 | 356,607 (100%) | 0 | **PASS** |
| `timeline` | 80,934 | 80,934 (100%) | 0 | **PASS** |

---

## 4. Test 3: Referential Integrity Audit

Audited every primary and foreign key relationship across both `cleaned` and `cleaned_adult_only` cohorts:

| Cohort | Table Name | Verified Foreign Key Link | Invalid / Orphaned References | Reference Status |
|:---|:---|:---|:---:|:---:|
| Cleaned | `patients` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `encounters` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `symptoms_normalized` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `vitals` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `medical_history` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `lab_results` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `medications` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `reference_diagnoses` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `differential_candidates` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `provenance` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Cleaned | `timeline` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `patients` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `encounters` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `symptoms_normalized` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `vitals` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `medical_history` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `lab_results` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `medications` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `reference_diagnoses` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `differential_candidates` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `provenance` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |
| Adult | `timeline` | `patient_id` $\to$ `patients`, `encounter_id` $\to$ `encounters` | 0 | **PASS** |

---

## 5. Test 4: Clinical Data Preservation Audit

### 5.1 Symptom Duration Handling (Anti-Zero Replacement)
- **Clinical Requirement:** In pertinent negative symptoms (`assertion == 'absent'`), duration is clinically non-applicable. Missing durations must **never be replaced with zero**, as a duration of 0 implies an instantaneous acute symptom.
- **Audited Absent Symptoms (`assertion == 'absent'`):** 139,902 rows.
  - Absent rows with `duration_days == 0`: **0** (**PASS**).
  - Absent rows with `duration_days == null` (JSONL) / `""` (CSV): **139,902 (100%)** (**PASS**).
- **Audited Present Symptoms (`assertion == 'present'`):** 200,888 rows.
  - Present rows with missing duration: **0** (100% retain original clinical float values) (**PASS**).

### 5.2 Clinical Measurement Values Invariance
- 5,000 random samples from `vitals.csv` and `lab_results.csv` were compared character-for-character against original source records.
- Result: **100% identical values**. Numerical measurements (temperature, pulse, blood pressure, hemoglobin, platelets, creatinine) were preserved exactly.

### 5.3 Terminology Status Invariance
- Terminology mapping statuses crosswalked from Phase 2 mapping tables strictly retained their classifications:
  - Verified symptoms: 319,587 rows
  - Provisional symptoms: 18,640 rows (e.g., `SYM-0016`, `SYM-0028`, `SYM-0029`, `SYM-0036`, `SYM-0052`)
  - Unmapped symptoms: 2,563 rows (`SYM-0014`, `SYM-0056`)
- **Result:** Zero unmapped or provisional concepts were silently promoted to verified (**PASS**).

---

## 6. Test 5: Differential Score Safety Audit

In accordance with clinical safety principle P4 (*Probabilities come from math, not generative LLMs*):
- Evaluated all 200,000 rows in `cleaned/differential_candidates.csv` and 161,868 rows in `cleaned_adult_only/differential_candidates.csv`.
- `is_bayesian_probability`: **`False` in 100% of rows** (**PASS**).
- `score_interpretation`: **`synthetic_demo_score_not_calibrated_probability` in 100% of rows** (**PASS**).
- `clinician_review_required`: **`True` in 100% of rows** (**PASS**).
- **Result:** Demonstration scores cannot be misinterpreted by downstream reasoning modules as calibrated Bayesian probabilities.

---

## 7. Test 6: Original File Integrity Audit

- **Original Datasets:** All 22 original files in `medagents/data sets/` and its subfolder `agentic_dds_normalized_50000/` were verified intact. Zero modifications occurred.
- **Schemas:** All 4 JSON schemas in `medagents/schemas/` (`finding`, `hypothesis`, `likelihood-ratio`, `verdict`) remain unaltered.
- **Mapping Tables:** All 3 mapping CSV files in `medagents/data sets/mappings/` remain intact.
- **Architecture & Docs:** All 25 architectural documents in `medagents/docs/` and `architecture.svg` remain unaltered.

---

## 8. Final Audit Recommendation

### Recommendation: **ACCEPT**

**Justification:** All 6 audit domains passed with zero defects, zero broken foreign keys, 100% CSV/JSONL parity, zero clinical data fabrication, strict score safety demarcation, and total preservation of original datasets.

The datasets in `medagents/data sets/cleaned/` and `medagents/data sets/cleaned_adult_only/` are verified and fully ready to support case-graph ingestion, reasoning module development, and baseline evaluation benchmarking.