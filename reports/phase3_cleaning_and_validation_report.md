# Phase 3 Data Cleaning and Validation Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Phase:** Phase 3 — Cleaned Dataset Generation & Cohort Separation  
**Date:** November 2026  
**Status:** **100% Validated — Processing Complete**  

---

## 1. Executive Summary

Phase 3 has successfully generated both the full cleaned cohort (50,000 synthetic patient encounters) and the dedicated adult-only cohort (age >= 18, 40,467 synthetic patient encounters) across all 11 clinical tables in both `.csv` and `.jsonl` formats.

### Strict Governance Standards Enforced:
1. **Zero Original Modification:** 100% of original datasets in `medagents/data sets/` and its subfolders remain untouched and bit-identical.
2. **No Data Fabrication:** Missing values were never imputed with fabricated clinical numbers. In particular, symptom duration for absent symptoms (`assertion == 'absent'`, 139,902 rows) was **never replaced with zero**; it is preserved as an empty string in CSV and explicit `null` in JSONL, reflecting clinical non-applicability.
3. **Demarcation of Scores:** Illustrative differential scores are strictly flagged with `is_bayesian_probability: false` and `score_interpretation: "synthetic_demo_score_not_calibrated_probability"` to prevent treating them as mathematical probabilities.
4. **Terminology Enrichment:** Official SNOMED CT concept IDs, LOINC test codes, UCUM units, and WHO ICD-10 / ICD-10-CM codes were crosswalked alongside local codes while strictly preserving provisional and unmapped statuses.
5. **Cascading Referential Integrity:** 100% of records in all child tables maintain valid `patient_id` and `encounter_id` links. Adult cohort filtering cascaded flawlessly with zero orphaned records.

---

## 2. Dataset Row Counts & Integrity Audit

| Table Name | Cleaned CSV | Cleaned JSONL | Adult CSV (Age >= 18) | Adult JSONL | Cleaned Orphan FKs | Adult Orphan FKs | Verification Status |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `patients` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `encounters` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `symptoms_normalized` | 340,790 | 340,790 | 275,673 | 275,673 | 0 | 0 | **PASS (100%)** |
| `vitals` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `medical_history` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `lab_results` | 79,882 | 79,882 | 64,775 | 64,775 | 0 | 0 | **PASS (100%)** |
| `medications` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `reference_diagnoses` | 50,000 | 50,000 | 40,467 | 40,467 | 0 | 0 | **PASS (100%)** |
| `differential_candidates` | 200,000 | 200,000 | 161,868 | 161,868 | 0 | 0 | **PASS (100%)** |
| `provenance` | 440,790 | 440,790 | 356,607 | 356,607 | 0 | 0 | **PASS (100%)** |
| `timeline` | 100,000 | 100,000 | 80,934 | 80,934 | 0 | 0 | **PASS (100%)** |

---

## 3. Adult Cohort Filtering (Age >= 18)

- **Total Patient Population:** 50,000 synthetic patients
- **Adult Cohort (Age >= 18):** **40,467 patients** (80.93%)
- **Pediatric Cohort (Age < 18):** **9,533 patients** (19.07%) — excluded from adult-only datasets to match the clinical scope in `docs/ARCHITECTURE.md`.
- **Audit Verification:** All 40,467 records in `cleaned_adult_only/patients.csv` have `age_years >= 18` (min age = 18, max age = 89, exactly 0 pediatric records).
- **Cascading Impact Across Child Tables:**
  - Encounters: 40,467 rows (1:1 with patients)
  - Symptoms: 275,673 rows (down from 340,790)
  - Vitals: 40,467 rows (down from 50,000)
  - Medical History: 40,467 rows (down from 50,000)
  - Lab Results: 64,775 rows (down from 79,882)
  - Medications: 40,467 rows (down from 50,000)
  - Reference Diagnoses: 40,467 rows (down from 50,000)
  - Differential Candidates: 161,868 rows (down from 200,000; exactly 4 candidates per encounter)
  - Provenance: 356,607 rows (down from 440,790)
  - Timeline: 80,934 rows (down from 100,000; exactly 2 events per encounter)

---

## 4. Specific Data Quality & Governance Audits

### 4.1 Symptom Duration Audit (Anti-Zero Replacement)
- **Pertinent Negative Symptoms (`assertion == 'absent'`):** 139,902 rows in cleaned cohort (113,114 in adult cohort).
- **Audit Check:**
  - Number of absent symptom rows with `duration_days == 0`: **0**
  - Number of absent symptom rows with `duration_days == null` (JSONL) / `""` (CSV): **139,902 (100%)**
- **Conclusion:** Duration was strictly not fabricated. Pertinent negatives accurately convey clinical non-applicability.

### 4.2 Score Demarcation Audit
- **Differential Candidates Evaluated:** 200,000 in cleaned, 161,868 in adult.
- **Audit Check:**
  - `is_bayesian_probability == False`: **100% of rows**
  - `score_interpretation == "synthetic_demo_score_not_calibrated_probability"`: **100% of rows**
- **Conclusion:** Demonstration scores are explicitly demarcated and cannot be confused with Bayes' rule posterior odds.

### 4.3 Terminology Mapping Preservation
- **Symptoms (`symptoms_normalized`):** Enriched with `snomed_concept_id`, `snomed_display_name`, and `mapping_status`. Unmapped (`SYM-0014`, `SYM-0056`) and provisional concepts retain their explicit statuses.
- **Laboratory Tests (`lab_results`):** Enriched with LOINC numbers (`loinc_num`), official displays (`loinc_long_common_name`), and UCUM units (`ucum_unit`). Qualitative dipstick tests (`urine_leukocyte_esterase`, `urine_nitrite`) use dimensionless unit `1`.
- **Conditions (`reference_diagnoses` & `differential_candidates`):** Enriched with WHO ICD-10, CDC ICD-10-CM, and SNOMED CT codes. Provisional syndromic patterns and follow-up encounter codes remain strictly flagged as `provisional`.

---

## 5. Generated File Inventory

### In `medagents/data sets/cleaned/` (Full 50,000 Cohort):
1. `patients.csv` & `patients.jsonl` (50,000 rows)
2. `encounters.csv` & `encounters.jsonl` (50,000 rows)
3. `symptoms_normalized.csv` & `symptoms_normalized.jsonl` (340,790 rows)
4. `vitals.csv` & `vitals.jsonl` (50,000 rows)
5. `medical_history.csv` & `medical_history.jsonl` (50,000 rows)
6. `lab_results.csv` & `lab_results.jsonl` (79,882 rows)
7. `medications.csv` & `medications.jsonl` (50,000 rows)
8. `reference_diagnoses.csv` & `reference_diagnoses.jsonl` (50,000 rows)
9. `differential_candidates.csv` & `differential_candidates.jsonl` (200,000 rows)
10. `provenance.csv` & `provenance.jsonl` (440,790 rows)
11. `timeline.csv` & `timeline.jsonl` (100,000 rows)

### In `medagents/data sets/cleaned_adult_only/` (Adult-Only Cohort, Age >= 18):
1. `patients.csv` & `patients.jsonl` (40,467 rows)
2. `encounters.csv` & `encounters.jsonl` (40,467 rows)
3. `symptoms_normalized.csv` & `symptoms_normalized.jsonl` (275,673 rows)
4. `vitals.csv` & `vitals.jsonl` (40,467 rows)
5. `medical_history.csv` & `medical_history.jsonl` (40,467 rows)
6. `lab_results.csv` & `lab_results.jsonl` (64,775 rows)
7. `medications.csv` & `medications.jsonl` (40,467 rows)
8. `reference_diagnoses.csv` & `reference_diagnoses.jsonl` (40,467 rows)
9. `differential_candidates.csv` & `differential_candidates.jsonl` (161,868 rows)
10. `provenance.csv` & `provenance.jsonl` (356,607 rows)
11. `timeline.csv` & `timeline.jsonl` (80,934 rows)

---

## 6. Conclusion

Phase 3 data cleaning and cohort normalisation is **100% complete**. All foreign key relationships are valid, original datasets are untouched, and clinical semantics have been rigorously preserved without any medical fabrication.