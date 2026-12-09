# Fever Knowledge Base — Stage A Inspection & Gap Analysis

**Project:** MedAgents — Adult Acute Undifferentiated Fever CDSS  
**Analysis Date:** 2026-12-03  

---

## 1. Stage A Inspection Summary (Pre-Build Findings)

1. **Knowledge Base (`kb/`):** Did not exist prior to Task 3 (`Test-Path kb` = `False`).
2. **Existing Schemas (`schemas/`):** `likelihood-ratio.schema.json` enforces `additionalProperties: false`, requires `reviewed_by` (`minItems: 2`), and allows `{"required": ["sensitivity", "specificity"]}` in `anyOf` with `lr_positive: null` and `lr_negative: null`. We preserved `schemas/likelihood-ratio.schema.json` **100% unmodified** and added `kb/evidence/lr_study_details.csv` + `kb/evidence/missing_lr_gaps.yaml` for extended study metadata and explicit `null` gap tracking.
3. **Existing Terminology Mappings (`data sets/mappings/`):** Cover 90 synthetic codes (`78` verified, `10` provisional, `2` unmapped, **0 clinically approved**). **11 of 13** target fever/must-not-miss conditions (all except CAP and UTI) and tropical fever labs (NS1, Malaria RDT, Scrub typhus IgM, Leptospirosis IgM/MAT) remain absent from `data sets/mappings/`.
4. **Existing Reports & Golden Fixture:** `eval/golden/worked-example.json` and `docs/WORKED-EXAMPLE.md` contain illustrative placeholder priors/LRs (`"illustrative": true`) which were **excluded** from the real KB.

---

## 2. 13-Condition Knowledge Base Gap Matrix

| # | Condition | Clinical Information | Diagnostic Tests | LR / Accuracy Evidence | Emergency Criteria | Source Verification | Clinical Review |
|---:|---|---|---|---|---|---|---|
| 1 | **Dengue** | Populated (`dengue.yaml`) | Populated (NS1, IgM, CBC) | **Partial** (`lr-0001` NS1 sens/spec only; symptom/CBC LRs `null`) | Populated (WHO 2009 7 warning signs) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 2 | **Malaria** | Populated (`malaria.yaml`) | Populated (HRP2/pLDH RDT, smear) | **Partial** (`lr-0002`–`lr-0004` RDT sens/spec only; symptom LRs `null`) | Populated (WHO severe escalation link) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 3 | **Typhoid fever** | Populated (`typhoid.yaml`) | Populated (Blood culture, Typhidot, TUBEX, Widal caveat) | **Partial** (`lr-0005`–`lr-0006` RDT sens/spec only; clinical/Widal LRs `null`) | Populated (perforation, GI bleed, encephalopathy) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 4 | **Scrub typhus** | Populated (`scrub_typhus.yaml`) | Populated (IgM ELISA, PCR, Weil-Felix caveat) | **Missing (`null`)** (Indian associations present; pooled LRs pending) | Populated (MODS, ARDS, AKI, empiric doxycycline) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 5 | **Leptospirosis** | Populated (`leptospirosis.yaml`) | Populated (IgM ELISA, MAT, RFT/LFT) | **Partial** (`lr-0007` ELISA sens/spec; sign/MAT LRs `null`) | Populated (Weil syndrome, AKI, pulmonary hemorrhage) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 6 | **UTI** | Populated (`uti.yaml`) | Populated (Dipstick, urine culture) | **Partial** (`lr-0008`–`lr-0013` female cystitis LRs; febrile/male/dipstick LRs `null`) | Populated (urosepsis, obstructive pyelonephritis) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 7 | **Community-acquired pneumonia (CAP)** | Populated (`cap.yaml`) | Populated (CXR, SpO2, CBC/RFT) | **Partial** (`lr-0014` gestalt LR; Metlay per-sign table `null`) | Populated (hypoxemia, CRB-65, shock) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 8 | **Tuberculosis (TB)** | Populated (`tuberculosis.yaml`) | Populated (Xpert Ultra, smear microscopy) | **Partial** (`lr-0015`–`lr-0016` lab sens/spec; symptom LRs `null`) | Populated (massive hemoptysis, TB meningitis) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 9 | **Viral fever** | Populated (`viral_fever.yaml`) | Populated (exclusion / reassessment criteria) | **Missing (`null`)** (no published LRs; diagnosis of exclusion) | Populated (persistent fever >3–5d, MNM screening) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 10 | **Sepsis (MNM)** | Populated (`sepsis.yaml`) | Populated (Lactate, cultures, qSOFA/SIRS) | **Partial** (`lr-0017`–`lr-0018` qSOFA/SIRS sens/spec; lactate/NEWS2 `null`) | Populated (`mnm-sepsis`; `alert_threshold` `null`) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 11 | **Meningitis (MNM)** | Populated (`meningitis.yaml`) | Populated (LP/CSF analysis) | **Partial** (`lr-0019` jolt LR+ + caveat; neck stiffness/CSF LRs `null`) | Populated (`mnm-meningitis`; `alert_threshold` `null`) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 12 | **Severe malaria (MNM)** | Populated (`severe_malaria.yaml`) | Populated (STAT RDT/smear, WHO severe lab panel) | **Deterministic Criteria** (shares `lr-0002`–`lr-0004`; WHO thresholds not LRs) | Populated (`mnm-severe-malaria`; `alert_threshold` `null`) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |
| 13 | **Severe dengue (MNM)** | Populated (`severe_dengue.yaml`) | Populated (Serial CBC/HCT, LFT, NS1/IgM) | **Deterministic Criteria** (shares `lr-0001`; warning sign LRs `null`) | Populated (`mnm-severe-dengue`; `alert_threshold` `null`) | `SOURCE_VERIFIED` | `NEEDS_CLINICAL_REVIEW` |

---

## 3. Critical Remaining Gaps (Updated After Task 3.1)

1. **Season/Region Priors (`kb/priors.csv`):** Not yet populated — Task 3.1 compiled 6 Indian hospital studies in `kb/sources/indian_regional_epidemiology.csv` (including Karnataka `Panjabi 2026` & `Aslam 2025` and 6-state `Mørch 2017`), but hospitalized proportions cannot substitute for unselected OPD/ED pre-test priors (`docs/05-knowledge-base.md` §7).
2. **Missing Symptom & Lab LRs (`missing_lr_gaps.yaml`):** Task 3.1 resolved 6 specific sub-gaps (`lr-0020`–`lr-0030` covering CAP normal-vitals rule-out, older-adult/tertiary UTI dipstick, ED qSOFA/SOFA, leptospirosis clinical score & RDT, Indian InBios scrub typhus RDT, and RT-PCR-referenced Dengue NS1). **13 condition-level LR gap blocks** remain explicitly `null` (notably Indian adult Dengue CBC/warning signs, Scrub typhus eschar & IFA/PCR-referenced ELISA, Indian scrub typhus ICT kit divergence, Leptospirosis individual signs/MAT, Meningitis neck stiffness/Kernig/Brudzinski).
3. **Must-Not-Miss Calibration Thresholds:** All 4 `alert_threshold_p_calibrated` values in `kb/must_not_miss/acute_fever.yaml` are `null` until Clinical Lead review.
4. **Zero Clinician Sign-Off:** 0/13 conditions, 0/30 LR entries, and 0/4 MNM rules are `CLINICALLY_APPROVED` (22 items pending in `kb/review/clinical_review_queue.csv`).
