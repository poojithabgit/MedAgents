# DDX-Prototype Repository Inspection & Comparison Report

**Inspected Repository:** `https://github.com/poojithabgit/DDX-Prototype/tree/master`  
**Comparison Target:** `.`  
**Inspection Date:** 2026-12-02  
**Mode:** Strictly read-only inspection via GitHub API / raw endpoints. Zero files copied, overwritten, or modified.

---

## 1. Repository Overview (`DDX-Prototype`, `master` branch)

`DDX-Prototype` contains a working prototype implementation (Stage 1–5 reports, Streamlit `app.py`, `src/` modules, `tests/`), **plus** two data-preparation folders (`data_sources/ddxplus/` and `phase0_fhir/`) and a 15-patient `sample_data/` subset.

---

## 2. Task 1 — DDXPlus Inspection (`data_sources/ddxplus/`)

| File in `DDX-Prototype` | Size (bytes) | Present in `Medagents`? | Verified Status |
|---|---:|---:|---|
| `data_sources/ddxplus/release_evidences.json` | 120,263 | No | Verified SHA-256 (`281C78B0...`); **223** evidence entries (`208` binary, `10` categorical/continuous, `5` multi-choice). |
| `data_sources/ddxplus/release_conditions.json` | 21,029 | No | Verified SHA-256 (`61E16706...`); **49** condition entries. |
| `data_sources/ddxplus/inspect_ddxplus.py` | 4,131 | No | Inspection script present. |
| `data_sources/ddxplus/inspect_ddxplus_v2.py` | 2,715 | No | Revised inspection script present. |
| `data_sources/ddxplus/DDXPLUS_AUDIT_FINAL.md` | 6,279 | No | Confirms `release_train_patients.zip`, `release_validate_patients.zip`, and `release_test_patients.zip` are **absent**. |

**Status:** Metadata JSONs and inspection scripts verified in `DDX-Prototype`. **Patient ZIP acquisition and CSV verification remain Pending** (not downloaded yet).

---

## 3. Task 2 — Synthea Inspection (`phase0_fhir/`)

| Component in `DDX-Prototype` | Present in `DDX-Prototype`? | Present in `Medagents`? | Notes |
|---|---|---|---|
| `phase0_fhir/reports/SYNTHEA_FHIR_AUDIT.md` | Yes (4,585 B) | No | Historical audit records **13** JSON bundles (`11` patient Bundles + `hospitalInformation` + `practitionerInformation`), `8,741` Observations, `565` Conditions, `635` Encounters, `9,060` other resources. |
| `phase0_fhir/reports/FIRST_PATIENT_IMPORT_REPORT.md` & `PATIENT_IMPORT_LOG.md` | Yes | No | Historical HAPI FHIR import logs. |
| `phase0_fhir/*.py` & `*.ps1` scripts | Yes (10 scripts) | No | Audit, extraction, and HAPI FHIR import scripts. |
| **Actual Synthea FHIR `.json` Bundles (13 files)** | **No (0 tracked)** | **No (0 files)** | **Not tracked in GitHub.** Historical audit counts are **not** treated as current file availability. |

**Status:** Actual bundle verification, Docker/HAPI FHIR connectivity, and resource import remain **Pending**.

---

## 4. Comparison: `DDX-Prototype` (`sample_data/`, `mappings/`, `schemas/`) vs. `Medagents`

### 4.1 `sample_data/` vs. `Medagents/data sets/cleaned_adult_only/`
- `DDX-Prototype/sample_data/sample_metadata.json` explicitly states its source is `data sets/cleaned_adult_only` (`cohort: adult_only`).
- **Subset Relationship (Not a full duplicate):** `DDX-Prototype/sample_data/` contains **15** adult patients/encounters (11 CSV + 11 JSONL + `sample_metadata.json`), whereas `Medagents/data sets/cleaned_adult_only/` contains the full **40,467** adult patients/encounters.

### 4.2 `sample_data/mappings/` vs. `Medagents/data sets/mappings/`
| File | `DDX-Prototype` Size | `Medagents` Size | Difference |
|---|---:|---:|---|
| `conditions_icd10_snomed_mapping.csv` | 7,064 B | 7,085 B | 21 B (21 lines: LF vs CRLF line endings) |
| `labs_loinc_mapping.csv` | 2,774 B | 2,788 B | 14 B (14 lines: LF vs CRLF line endings) |
| `symptoms_snomed_mapping.csv` | 10,363 B | 10,421 B | 58 B (58 lines: LF vs CRLF line endings) |
| `terminology_mapping_status.md` | 7,730 B | 7,828 B | 98 B (98 lines: LF vs CRLF line endings) |

**Conclusion:** The mapping files are **content-equivalent** (Git LF vs Windows CRLF line-ending difference only). No version divergence detected.

### 4.3 `schemas/` & `eval/golden/` Comparison
| File | `DDX-Prototype` | `Medagents` | Status |
|---|---:|---:|---|
| `finding.schema.json` | 3,891 B | 3,891 B | Identical |
| `hypothesis.schema.json` | 2,545 B | 2,545 B | Identical |
| `likelihood-ratio.schema.json` | 2,637 B | 2,637 B | Identical |
| `verdict.schema.json` | 2,224 B | 2,224 B | Identical |
| `claim.schema.json` | **1,854 B** | **Missing** | Present in `DDX-Prototype`; missing in `Medagents/schemas/` |
| `eval/golden/worked-example.json` | 8,891 B | Present | Same golden fixture |
