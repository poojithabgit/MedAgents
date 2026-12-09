# Europe PMC Follow-Up (`task-391`) — Evidence Extraction & Verification Report

**Project:** MedAgents — Agentic Differential Diagnosis System (`.`)  
**Task:** Task 3.1 (Resume `task-391` & Update Fever Knowledge Base)  
**Date:** 2026-12-04  
**Status:** **Completed (Stages A–E Verified; Clinical Lead Sign-Off Pending)**

---

## 1. Status of `task-391` & Retrieval Summary

- **Initial `task-391` Status:** Failed (`Command exited with code 1`, `TimeoutError: The read operation timed out` during `fetch_epmc2.py`). Prior completed outputs `epmc_evidence.json` (`task-370`) and `ncbi_exact_studies.json` (`task-405`) were reused without duplication.
- **Resumed Retrieval Strategy (Task 3.1):**
  1. `fetch_epmc_task391.py` (Europe PMC REST API, 13 targeted queries): 6 queries returned `18` hits (`dengue_warning_signs`, `dengue_tourniquet`, `leptospirosis_mat_elisa`, `leptospirosis_clinical_signs`, `uti_dipstick_meta`, `sepsis_news2_meta`); 7 timed out or hit HTTP 503.
  2. `retry_7_queries.py` + `fetch_remaining4.py` (NCBI PubMed E-utilities fallback mapping to Europe PMC `MED/<pmid>` URLs): recovered `16` hits across `scrub_typhus_elisa_rdt`, `scrub_typhus_eschar_dx`, `cap_signs_meta`, `india_morch_2017`, `india_karnataka_auf`, and `dengue_cbc_india` (`meningitis_brouwer` returned 0 hits).
- **Total Studies Retrieved in Task 3.1:** **34** hits across **13** gap queries.
- **Accepted as Relevant to `kb/`:** **18** newly catalogued studies (`SRC-MARCHELLO-2019` through `SRC-BLACKSELL-2026`), bringing `kb/sources/source_registry.csv` from **23** to **41** verified sources.
- **Excluded Studies (16 hits) with Reasons:**
  - *Pediatric-only cohorts (excluded from adult scope):* `Arokiadas et al. 2026` (Tamil Nadu pediatric UTI, PMID `42205638`), `Iramain et al. 2026` (pediatric dengue ferritin, PMID `42255894`), `Mali et al. 2025` (West Bengal pediatric scrub typhus RGA score, PMID `40160078`).
  - *Out of scope / non-diagnostic / surrogate / erratum:* `Nicolcescu et al. 2026` (Fournier's gangrene, PMID `43090919`), `Da Silva Santiago & Wu 2026` (empty abstract review, PMID `41970186`), `Gonsalves et al. 2026` (dengue viraemia Phase III trial surrogate), `Sornsurin et al. 2026` (EMR notification ML, PMID `43083682`), `Madewell et al. 2025` (Puerto Rico ML models, PMID `40955038`), `Batista et al. 2026` (occupational leptospirosis seroprevalence only, PMID `42985153`), `Kirabo et al. 2026` preprint duplicate (`10.64898/2026.08.16.26360530`), `Haanshuus et al. 2018` (erratum notice, PMID `29474478`), `Cabanillas-Lazo et al. 2026` (Dengue NLR vs COVID-19 comparator only, PMID `42719002`), `Kuttykandathil et al. 2025` (Mangalore dengue-HLH complication screening, PMID `40261481`, noted but not general AUF LR).
  - *Retained as contextual/association or negative-evidence warnings (not LRs):* `Shahsavand Davoudi et al. 2025` (GBWT OR 2.35), `Kirabo et al. 2026` (Leptocheck-WB RDT 1.1–2.2% sensitivity failure), `Mørch et al. 2023` (India AUF mortality predictors).

---

## 2. New Diagnostic Accuracy & LR Entries Added (`lr-0020` to `lr-0030`)

**11 new entries** were added to [likelihood_ratios.yaml](../kb/evidence/likelihood_ratios.yaml) (total now **30** entries) and [lr_study_details.csv](../kb/evidence/lr_study_details.csv). All unreported values remain `null`.

| LR ID | Condition | Finding / Test | Sens | Spec | LR+ | LR− | Source ID & Setting |
|---|---|---|---:|---:|---:|---:|---|
| `lr-0020` | CAP | Normal vital signs (temp, RR, HR) | 0.89 | `null` | `null` | **0.24** | `SRC-MARCHELLO-2019` (4 outpatient studies, non-India) |
| `lr-0021` | CAP | Normal vital signs + normal lung exam | `null` | `null` | `null` | **0.10** | `SRC-MARCHELLO-2019` (3 outpatient studies, AUROC 0.92) |
| `lr-0022` | UTI | Urine dipstick (`nitrite+` or `LE >= 1+`) | 0.936 | 0.586 | **2.3** | `null` | `SRC-BAART-2026` (Europe, adults $\ge 60$y, 368 episodes) |
| `lr-0023` | UTI | Urine dipstick `>= 2+` threshold | 0.822 | 0.757 | **3.4** | `null` | `SRC-BAART-2026` (Europe, adults $\ge 60$y) |
| `lr-0024` | UTI | Pathological UA (`LE+` or `nitrite+`) | 0.928 | 0.515 | `null` | `null` | `SRC-COHEN-2026` (Israel tertiary, 3,969 episodes) |
| `lr-0025` | Sepsis | ED qSOFA $\ge 2$ (28/30d mortality) | 0.41 | 0.88 | `null` | `null` | `SRC-POSPISIL-2026` (Global ED overview, 343 studies) |
| `lr-0026` | Sepsis | SOFA score (in-hospital mortality) | 0.89 | 0.69 | `null` | `null` | `SRC-POSPISIL-2026` (Global ED/acute overview) |
| `lr-0027` | Leptospirosis | Clinical score $\ge 2$ (`conj. suffusion + icterus + AKI`) | 0.688 | 0.824 | `null` | `null` | `SRC-GUPTA-LEPTO-2026` (190 adults AUF 5–15d, AUC 0.801) |
| `lr-0028` | Leptospirosis | Commercial rapid test kit (vs MAT/qPCR) | 0.427 | 0.827 | `null` | `null` | `SRC-CLEMENTE-2026` (Philippines, 127 cases; see Kirabo 2026 warning) |
| `lr-0029` | Scrub typhus | InBios Scrub Typhus Detect IgM Rapid Test (prospective) | 0.964 | 0.946 | `null` | `null` | `SRC-PUNEKAR-2024` (**India** — Manipal & East India; kit divergence noted) |
| `lr-0030` | Dengue | Dengue NS1 ELISA (vs RT-PCR) | 0.8974 | 0.8181 | `null` | `null` | `SRC-MASOOD-2026` (Pakistan, n=50, days 0–4) |

---

## 3. Indian Evidence Availability & Regional Prior Assessment (Stage D)

- **Indian Studies Identified (Task 3 + Task 3.1):** **8** Indian studies (`SRC-CHRISPAL-2010`, `SRC-SUBRAMANYAM-2020`, `SRC-CAJ-2026`, `SRC-PUNEKAR-2024`, `SRC-JOSEPH-2025`, `SRC-DEHANKAR-2026`, `SRC-PANJABI-2026`, `SRC-ASLAM-2025`, `SRC-MORCH-2017`, `SRC-MORCH-2023` — **10** India-specific peer-reviewed entries plus **2** Indian guidelines `SRC-ICMR-RICK-2015`, `SRC-NCDC-LEPTO-2015`).
- **Critical Finding on Scrub Typhus ICT Kits in India:** Three Indian evaluations showed massive kit-to-kit divergence vs. IgM ELISA: `Punekar 2024` (InBios prospective: `96.4%` sens / `94.6%` spec; archived: `53.92%`), `Dehankar 2026` (Central India SD Bioline: `98%` / `95.7%`), and `Joseph 2025` (Delhi ICT: **`22.2%` sens / `100%` spec**). Generic ICT pooling is unsafe; kit-specific calibration is required.
- **Regional Priors (`kb/priors.csv`):** Does **not** exist (`False`). While [indian_regional_epidemiology.csv](../kb/sources/indian_regional_epidemiology.csv) captures **Karnataka** (`Panjabi 2026` Manipal: dengue `33.1%`, scrub typhus `10.2%`, leptospirosis `7.6%`, malaria `5.1%`, monsoon Jun–Oct; `Aslam 2025`: AFI+thrombocytopenia) and **6-state India** (`Mørch 2017`: malaria `17%`, dengue `16%`, scrub typhus `10%`, bacteraemia `8%`, leptospirosis `7%`), all measure **hospitalized inpatient proportions** with tertiary referral or inclusion biases—**not** unselected Indian adult OPD pre-test probabilities, and none include UTI/CAP/TB/meningitis simultaneously. Therefore, `kb/priors.csv` remains unpopulated (`null`) pending Clinical Lead decision and Task 5 hospital OPD/ED collection.

---

## 4. Remaining LR Gaps (`kb/evidence/missing_lr_gaps.yaml`)

**13** condition-level LR gap blocks remain explicitly documented as `null` (including Dengue CBC leukopenia+thrombocytopenia Indian LRs, Dengue warning-sign adult LRs, Scrub typhus eschar LR+/LR− and pooled IgM ELISA vs IFA/PCR, Leptospirosis individual sign & MAT LRs, Typhoid clinical/Widal LRs, Meningitis neck stiffness/Kernig/Brudzinski LRs, Sepsis lactate/NEWS2 LRs, and Viral fever LRs).

---

## 5. Validation Results (`validate_kb.py`)

Ran `validate_kb.py` after final KB edits:
- **`VALIDATION PASS: 13 conditions, 30 schema-validated LR entries, 41 sources, 4 MNM pathways, 0 duplicates, 0 schema errors.`**
- All 4 must-not-miss `alert_threshold_p_calibrated` remain `null`.
- `0` items marked `CLINICALLY_APPROVED` (`22` items in `kb/review/clinical_review_queue.csv`).
- Original `data sets/`, `schemas/`, `docs/`, `DDX-Prototype`, and `prototype of madd` remain **100% untouched**.
