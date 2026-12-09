# DDXPlus Dataset Download and Validation Report

**Project:** MedAgents — Adult Acute Undifferentiated Fever CDSS  
**Destination Directory:** `data sets/ddxplus/`  
**Official Source:** Figshare — *DDXPlus Dataset (English)* (`DOI: 10.6084/m9.figshare.22687585`), linked from `https://github.com/mila-iqia/ddxplus`  
**License:** CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`)  
**Download & Verification Date:** 2026-12-02  
**Status:** **Completed & Verified (Ready for Development / Synthetic Benchmarking Only)**

---

## 1. Download Status, File Sizes, and Checksums

All five official files were downloaded directly from `https://ndownloader.figshare.com/` without modification. Original MedAgents datasets, `DDX-Prototype`, and `prototype of madd` were left completely untouched.

| File Name | Download Status | Size (Bytes) | MD5 (Matches Figshare?) | SHA-256 Checksum |
|---|---|---:|---|---|
| `release_train_patients.zip` | **Success** | 140,923,730 | `f75a78420ccb061951daa4db2d62139b` (**Yes**) | `174AE1D56F36A15B7144838ECD214E1E1748A5369FC90C559529B6DC6ECFB218` |
| `release_validate_patients.zip` | **Success** | 18,706,053 | `e4db88e9082f18410de6fd0cb7e74d18` (**Yes**) | `625A96855BECF0EFE5DA339FD3D440AA99597D48F784957A97DACC3FCEAA7E40` |
| `release_test_patients.zip` | **Success** | 18,986,243 | `6fd53d331cf19ed4439bf4f46b92ee94` (**Yes**) | `AD3BB981F3453FD7ABFFB35CC595A1C02197E409C581BFF97C1265C33EB00D23` |
| `release_evidences.json` | **Success** | 120,263 | `0660962abe0bbf99e1fb77188c253597` (**Yes**) | `281C78B044AE60514E28ECC9052D08A8225DD3E2DB3F00F8788B99C47B05E0C0` |
| `release_conditions.json` | **Success** | 20,889 | `a992eadcff3099dd72e1820fbd2115aa` (**Yes**) | `56EDF4682D8E86A4209FC3A33932E50CE03D1CC1FECC326C26D5EF8FA5C24890` |

---

## 2. Archive Integrity & Split Verification

Each ZIP archive was opened and checked with `zipfile.ZipFile.testzip()` and streamed row-by-row in Python. All three splits remain strictly separate files.

| Split | Internal CSV File | Uncompressed Size (Bytes) | ZIP Integrity (`testzip`) | Total Patient Records | Adult Records ($\text{AGE} \ge 18$) | Sex (`F` / `M`) |
|---|---|---:|---|---:|---:|---|
| **Train** | `release_train_patients` | 670,584,506 | **PASS** (`None` errors) | 1,025,602 | 837,465 (81.66%) | 527,798 / 497,804 |
| **Validate** | `release_validate_patients` | 87,371,169 | **PASS** (`None` errors) | 132,448 | 108,372 (81.82%) | 68,133 / 64,315 |
| **Test** | `release_test_patients` | 88,582,473 | **PASS** (`None` errors) | 134,529 | 109,938 (81.72%) | 69,342 / 65,187 |
| **TOTAL** | — | **846,538,148** | **PASS (3/3)** | **1,292,579** | **1,055,775 (81.68%)** | **665,273 / 627,306** |

---

## 3. Dataset Columns, Format, Missing Values & Duplicates

- **Format:** UTF-8 CSV inside each ZIP (internal filenames have no `.csv` extension).
- **Columns (identical across all 3 splits):**
  1. `AGE` (numeric)
  2. `DIFFERENTIAL_DIAGNOSIS` (Python-literal list of `[condition, score]` pairs — **ground-truth/model target only, never observed evidence**)
  3. `SEX` (`F` / `M`)
  4. `PATHOLOGY` (ground-truth condition string — **label only, never observed evidence**)
  5. `EVIDENCES` (Python-literal list of evidence codes / `code_@_value` pairs)
  6. `INITIAL_EVIDENCE` (presenting evidence code)

### Data Quality Checks

| Split | Missing Cells | Malformed Rows | Within-Split Exact Row Duplicates |
|---|---:|---:|---:|
| **Train** | 0 | 0 | 10,162 (0.99%) |
| **Validate** | 0 | 0 | 75 (0.06%) |
| **Test** | 0 | 0 | 101 (0.08%) |

- **Cross-Split Exact Row Overlap:** Because DDXPlus is synthetically sampled without unique patient IDs, exact identical rows occur across splits: **1,625** (`train` $\cap$ `validate`), **1,802** (`train` $\cap$ `test`), and **172** (`validate` $\cap$ `test`). Deduplication or overlap-aware filtering should be applied before formal benchmarking.

---

## 4. Metadata Verification (`release_evidences.json` & `release_conditions.json`)

- **Conditions (`release_conditions.json`):** **49** condition definitions verified. All **49/49** appear in `PATHOLOGY` across train, validate, and test (`0` unknown conditions).
- **Evidences (`release_evidences.json`):** **223** evidence definitions verified (`208` binary `B`, `10` categorical/continuous `C`, `5` multi-choice `M`). All **223/223** appear across train, validate, and test (`0` unknown evidences).
- **Separation of Labels vs. Findings:** `PATHOLOGY` and `DIFFERENTIAL_DIAGNOSIS` are strictly separated from `EVIDENCES` and `INITIAL_EVIDENCE` and must never be ingested as observed patient `Finding`s.

---

## 5. Limitations & Readiness Status

1. **Synthetic & Non-Indian Population:** DDXPlus is 100% synthetic (global/Canadian-style simulated epidemiology) and does **not** represent Indian outpatient/emergency acute fever prevalence or tropical disease priors.
2. **Differential Scores Not Clinical Priors/LRs:** `DIFFERENTIAL_DIAGNOSIS` values are simulator-generated rankings, not calibrated Bayesian probabilities or published likelihood ratios.
3. **Cross-Split Exact Duplicates:** 1,802 exact row overlaps exist between train and test due to synthetic sampling.
4. **Final Readiness Status:** **Ready for software pipeline testing, schema mapping, and synthetic Phase 1/2 ablation benchmarks only.** Not valid for clinical accuracy claims.
