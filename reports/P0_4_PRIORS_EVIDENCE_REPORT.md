# MedAgents P0-4 Evidence-Based Priors Report

**Project Root:** `.`  
**Output File:** [`kb/priors.csv`](../kb/priors.csv)  
**Target Setting:** Adult ($\ge 18$ years) acute undifferentiated fever in Indian **Outpatient (OPD)** and **Emergency Department (ED)** settings.

---

## 1. Epistemic & Clinical Governance Rules Applied

1. **Setting Separation:** Hospitalized/tertiary inpatient proportions (`SRC-PANJABI-2026`, `SRC-ASLAM-2025`, `SRC-MORCH-2017`, `SRC-CHRISPAL-2010`, `SRC-CAJ-2026`) are **never** silently promoted to unselected Indian OPD/ED pre-test priors.
2. **Non-Fabrication:** Where unselected adult Indian OPD/ED prevalence data are absent, `prior` is stored explicitly as **`null`** and `review_status = NEEDS_CLINICAL_REVIEW`.
3. **Non-Exhaustive Co-Infection Support:** Probabilities across the 13 conditions are **not** forced to sum to `1.0` (`NormalizationMode.NONE` remains default, because coinfections and unrepresented causes exist in Indian AUFI).

---

## 2. Condition-by-Condition Prior Evidence Audit (All 13 Conditions)

| Condition (`condition_id`) | SNOMED CT | Target Setting | `prior` in `kb/priors.csv` | Candidate Inpatient/ED References in KB | Why `null` / Pending Clinical Lead Review |
|---|---|---|---|---|---|
| Dengue (`cond-dengue`) | `38362002` | OPD | **`null`** | `SRC-PANJABI-2026` (`33.1%` Manipal inpatient AFI, `n=314`); `SRC-MORCH-2017` (`16.0%` 6-state inpatient >=5y, `n=1,564`); `SRC-CHRISPAL-2010` (`7.0%` Vellore inpatient, `n=398`) | Tertiary/secondary inpatient proportions only; strong monsoon seasonality; no unselected OPD prior in KB |
| Malaria (`cond-malaria`) | `61462000` | OPD | **`null`** | `SRC-MORCH-2017` (`17.0%` inpatient >=5y); `SRC-CHRISPAL-2010` (`17.1%` inpatient); `SRC-PANJABI-2026` (`5.1%` inpatient) | Regional endemicity varies sharply across Indian districts; inpatient cohorts only |
| Typhoid fever (`cond-typhoid`) | `4834000` | OPD | **`null`** | `SRC-CHRISPAL-2010` (`8.0%` inpatient 5–21d); `SRC-MORCH-2017` (`2.8%` inpatient >=5y, 35% of 8% bacteremia) | Inpatient referral bias; lacks blood-culture-adjusted unselected OPD prevalence |
| Scrub typhus (`cond-scrub-typhus`) | `77970007` | OPD | **`null`** | `SRC-CAJ-2026` (`14.60%` pooled hospitalized AUFI, `n=27,892`); `SRC-PANJABI-2026` (`10.2%`); `SRC-CHRISPAL-2010` (`47.5%`) | Extreme regional disparity (East/Central `22.7%` vs West `2.5%`) and inpatient referral inflation |
| Leptospirosis (`cond-leptospirosis`) | `77386006` | OPD | **`null`** | `SRC-PANJABI-2026` (`7.6%`); `SRC-MORCH-2017` (`7.0%`); `SRC-CHRISPAL-2010` (`3.0%`) | Strong monsoon/floodwater/coastal clustering; inpatient cohorts only |
| UTI (`cond-uti`) | `68566005` | OPD | **`null`** | None in KB | No Indian adult OPD/ED febrile UTI prevalence retrieved in `source_registry.csv` |
| CAP (`cond-cap`) | `385093006` | OPD | **`null`** | None in KB | No Indian adult OPD/ED febrile CAP prevalence retrieved in `source_registry.csv` |
| Tuberculosis (`cond-tuberculosis`) | `56717001` | OPD | **`null`** | None in KB | Requires NTEP / local fever-clinic prevalence stratified by acute vs >14-day fever |
| Viral fever (`cond-viral-fever`) | `386661006` | OPD | **`null`** | `SRC-SUBRAMANYAM-2020` (`78.1%` day 1–2 ED AUFI improved w/o workup, `n=212`); `SRC-PANJABI-2026` (`38.5%` undifferentiated) | Diagnosis of exclusion; Subramanyam 2020 gives clinical course, not pathogen-confirmed etiology |
| Sepsis (`cond-sepsis`) | `91302008` | ED | **`null`** | None in KB | Requires local ED triage sepsis prevalence + Clinical Lead threshold (`alert_threshold_p_calibrated`) |
| Meningitis (`cond-meningitis`) | `7180009` | ED | **`null`** | None in KB | Requires local ED acute febrile CNS infection prevalence + Clinical Lead threshold |
| Severe malaria (`cond-severe-malaria`) | `16532000` | ED | **`null`** | None in KB | Requires NVBDCP / local ED severe malaria subgroup proportion among febrile adults |
| Severe dengue (`cond-severe-dengue`) | `20927009` | ED | **`null`** | None in KB | Requires local ED/hospital severe dengue progression rate among febrile adults |

---

## 3. Conclusion

All 13 rows in [`kb/priors.csv`](../kb/priors.csv) explicitly preserve `prior=null` and `review_status=NEEDS_CLINICAL_REVIEW`. Consequently, `BayesianReasoningEngine` safely returns `INSUFFICIENT_EVIDENCE` until the Clinical Lead supplies and signs off on local OPD/ED surveillance priors (`Task 5` / `P0-4`).
