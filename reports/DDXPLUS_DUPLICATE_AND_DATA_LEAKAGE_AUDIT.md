# DDXPlus Duplicate and Data Leakage Audit

**Project:** MedAgents — Adult Acute Undifferentiated Fever CDSS  
**Dataset Inspected (Read-Only):** `data sets/ddxplus/`  
**Audit Date:** 2026-12-02  
**Status:** **Completed (Read-Only Analysis; Original Archives Unmodified)**

---

## 1. Executive Summary

A read-only duplicate, data-leakage, and adult-cohort distribution audit was conducted across all **1,292,579** synthetic patient records in `release_train_patients.zip` (`1,025,602`), `release_validate_patients.zip` (`132,448`), and `release_test_patients.zip` (`134,529`).

- **No Patient Identifiers Exist:** DDXPlus has only 6 columns (`AGE`, `DIFFERENTIAL_DIAGNOSIS`, `SEX`, `PATHOLOGY`, `EVIDENCES`, `INITIAL_EVIDENCE`). Patient-level longitudinal tracking is not possible.
- **Exact Duplicates & Cross-Split Overlap Exist:** There are **10,162** within-split exact duplicates in `train` (`0.99%`), **75** in `validate` (`0.06%`), and **101** in `test` (`0.08%`). Across splits, **1,802** unique exact rows appear in both `train` and `test` (`1.34%` of `test`).
- **Root Cause (Simulator Design):** Repeated rows are expected simulator collisions (independent sampling from conditional symptom distributions over finite discrete symptom combinations), not accidental file corruption.
- **Adult Cohort ($\text{AGE} \ge 18$):** **1,055,775** adult records (`81.68%` of total) spanning **47 of 49** conditions (`Bronchiolitis` and `Croup` are 100% pediatric-only), with a **91.6 : 1** class imbalance (`Viral pharyngitis` 50,376 vs. `Ebola` 550 in `train`).

---

## 2. Exact Duplicate & Feature-Collision Counts (Within Splits)

| Split | Total Rows | Exact 6-Col Duplicates | Unique Exact Rows | Feature-Tuple Duplicates (`AGE, SEX, EVIDENCES, INITIAL_EVIDENCE`) | `EVIDENCES`-Only Duplicates |
|---|---:|---:|---:|---:|---:|
| **Train** | 1,025,602 | 10,162 (0.99%) | 1,015,440 | 13,255 (1.29%) | 206,102 (20.10%) |
| **Validate** | 132,448 | 75 (0.06%) | 132,373 | 75 (0.06%) | 15,704 (11.86%) |
| **Test** | 134,529 | 101 (0.08%) | 134,428 | 101 (0.08%) | 16,722 (12.43%) |

### Identical Evidence vs. Label Ambiguity (Across All 1,292,579 Rows)
- **Identical `(AGE, SEX, EVIDENCES, INITIAL_EVIDENCE)` (`1,275,255` unique tuples):** **0** tuples map to multiple `PATHOLOGY` labels (100% deterministic `PATHOLOGY` given the 4 input features).
- **Identical `EVIDENCES` Only (`1,034,507` unique evidence sets):**
  - **7** unique `EVIDENCES` sets map to multiple `PATHOLOGY` labels (when `AGE`/`SEX`/`INITIAL_EVIDENCE` differ).
  - **14,623** unique `EVIDENCES` sets map to multiple `DIFFERENTIAL_DIAGNOSIS` outputs (because `AGE`, `SEX`, or `INITIAL_EVIDENCE` shifts the simulator's posterior differential).

---

## 3. Cross-Split Overlap & Data Leakage Analysis

| Overlap Type | `train` $\cap$ `validate` | `train` $\cap$ `test` | `validate` $\cap$ `test` |
|---|---:|---:|---:|
| **Exact 6-Column Match (unique rows)** | 1,625 (1.23% of val) | 1,802 (1.34% of test) | 172 (0.13% of test) |
| **Feature-Tuple Match (`AGE, SEX, EVIDENCES, INITIAL_EVIDENCE`)** | 1,788 (1.35% of val) | 1,965 (1.46% of test) | 172 (0.13% of test) |
| **Near-Duplicate (`EVIDENCES`-only match)** | 9,529 (7.19% of val) | 9,750 (7.25% of test) | 5,803 (4.31% of test) |

### Leakage Risk Assessment
1. **Why Overlap Occurs:** DDXPlus generates synthetic encounters by sampling from a fixed probabilistic graphical model and splitting the generated pool into train/validate/test. Common, low-complexity presentations (e.g., 2–5 binary symptoms) naturally recur across splits.
2. **Risk Level for MedAgents:**
   - **For ML/LLM fine-tuning:** **Low-to-Moderate memorization risk** (`1.46%` exact feature-tuple overlap in `test`; `7.25%` `EVIDENCES`-only overlap).
   - **For KB/Bayesian rule-based evaluation (Phase 1–2):** **Minimal leakage risk**, because the KB uses published clinical priors/LRs rather than fitting parameters on DDXPlus `train`. However, reporting **both** full-test and overlap-excluded test metrics is required for scientific rigour.

---

## 4. Adult Cohort ($\text{AGE} \ge 18$) Distribution Analysis

### 4.1 Volume, Age & Sex Breakdown

| Metric | Train (Adults) | Validate (Adults) | Test (Adults) |
|---|---:|---:|---:|
| **Adult Rows ($\text{AGE} \ge 18$)** | 837,465 (81.66%) | 108,372 (81.82%) | 109,938 (81.72%) |
| **Excluded Pediatric ($\text{AGE} < 18$)** | 188,137 (18.34%) | 24,076 (18.18%) | 24,591 (18.28%) |
| **Sex (`F` / `M`)** | 430,056 / 407,409 | 55,710 / 52,662 | 56,613 / 53,325 |
| **Age Min / Median / Mean / Max** | 18 / 45 / 46.71 / 109 | 18 / 45 / 46.74 / 109 | 18 / 45 / 46.75 / 109 |
| **Age 18–30 / 31–45 / 46–60** | 204,673 / 217,387 / 215,656 | 26,594 / 28,083 / 27,863 | 26,938 / 28,455 / 28,210 |
| **Age 61–75 / 76+** | 137,926 / 61,823 | 17,637 / 8,195 | 18,097 / 8,238 |
| **Evidences / Patient (Mean, Min–Max)** | 19.81 (2–46) | 20.24 (2–45) | 20.19 (2–44) |

### 4.2 Adult Condition Distribution & Class Imbalance
- **47 of 49** conditions appear in adults across all 3 splits; **2 conditions (`Bronchiolitis`, `Croup`) have 0 adult records** (100% pediatric).
- **Top 5 Adult Conditions (`train`):** `Viral pharyngitis` (`50,376`), `URTI` (`49,918`), `Anemia` (`39,454`), `HIV (initial infection)` (`22,465`), `Panic attack` (`21,713`).
- **Bottom 5 Adult Conditions (`train`):** `Ebola` (`550`), `Whooping cough` (`4,730`), `Spontaneous rib fracture` (`5,092`), `Chagas` (`7,490`), `Spontaneous pneumothorax` (`8,531`).
- **Imbalance Ratio:** **91.6 : 1** (`50,376` vs. `550` in `train`).
- **MedAgents Fever Scope Overlap:** Only `Pneumonia` (`19,700` train), `Tuberculosis` (`12,592` train), `Influenza` (`19,760` train), `URTI` (`49,918` train), and `Viral pharyngitis` (`50,376` train) appear. **Dengue, Malaria, Typhoid, Scrub typhus, Leptospirosis, UTI, Sepsis, Meningitis, Severe malaria, and Severe dengue are absent from DDXPlus.**

### 4.3 Top Adult Initial & Overall Evidences (`train`)
- **Most frequent `EVIDENCES`:** `E_55` (pain location/char, `2,638,683` occurrences across multi-choice), `E_54` (`1,365,868`), `E_57` (`1,167,389`), `E_204` (`837,465`, 100% of adult rows), `E_56`/`E_58`/`E_59` (`657,648` each), `E_53` (pain present, `648,625`), `E_91` (fever, `165,013` adult rows).
- **Top `INITIAL_EVIDENCE`:** `E_53` (`155,830`), `E_66` (`72,115`), `E_201` (`61,842`), `E_181` (`39,059`), `E_91` (fever, `32,634`).

---

## 5. Recommended Handling Strategy & Limitations

1. **Preserve Official Splits Unmodified:** Keep `release_train_patients.zip`, `release_validate_patients.zip`, and `release_test_patients.zip` unchanged on disk.
2. **Dual-Reporting Evaluation Protocol:** When benchmarking on DDXPlus `test`, report metrics on:
   - **(a) Official Adult Test Split (`109,938` rows)** for external comparability, and
   - **(b) Strict Leakage-Free Adult Test Subset** (excluding the `~1,965` feature-tuple overlaps with `train` and within-test duplicates) at runtime via a read-only evaluation filter.
3. **Never Use DDXPlus for Clinical Priors or Fever Validation:** DDXPlus lacks tropical Indian fever diseases and has synthetic class priors (`Ebola` vs `Viral pharyngitis`). Use it strictly for Phase 1–2 software/pipeline benchmarking.
4. **Unresolved Question:** Because DDXPlus omits patient IDs, it is impossible to verify whether any distinct synthetic rows represent repeated visits by the same simulated individual; however, independent per-case sampling makes longitudinal patient linkage unnecessary for single-encounter benchmarking.
