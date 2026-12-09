# MedAgents P0-4 Clinical Knowledge Base & Terminology Audit Report

**Project Root:** `.`  
**Audit Date:** 2026-12-09  
**Governance Status:** All knowledge-base entries and terminology mappings remain **unapproved (`clinically_approved=False`, `0` approved)** pending human Clinical Lead sign-off.

---

## 1. Audited Assets Summary

| Asset | Location | Count | Current Approval Status |
|---|---|---:|---|
| Condition YAML records | [`kb/conditions/`](../kb/conditions) | 13 (9 core + 4 MNM) | `NEEDS_CLINICAL_REVIEW` (`0` approved) |
| Must-Not-Miss pathways | [`acute_fever.yaml`](../kb/must_not_miss/acute_fever.yaml) | 4 (`mnm-sepsis`, `mnm-meningitis`, `mnm-severe-malaria`, `mnm-severe-dengue`) | `NEEDS_CLINICAL_REVIEW`; all 4 `alert_threshold_p_calibrated = null` |
| Likelihood ratios | [`likelihood_ratios.yaml`](../kb/evidence/likelihood_ratios.yaml) | 30 (`lr-0001`–`lr-0030`) | `0` approved (`PENDING_CLINICAL_LEAD_REVIEW`, `PENDING_SECOND_CLINICIAN_REVIEW`) |
| LR study details | [`lr_study_details.csv`](../kb/evidence/lr_study_details.csv) | 30 | `SOURCE_VERIFIED` (`0` `CLINICALLY_APPROVED`) |
| Source registry | [`source_registry.csv`](../kb/sources/source_registry.csv) | 41 (`SRC-*`) | `SOURCE_VERIFIED` (`0` `CLINICALLY_APPROVED`) |
| Clinical review queue | [`clinical_review_queue.csv`](../kb/review/clinical_review_queue.csv) | 22 (`REV-001`–`REV-022`) | `22/22` `PENDING` |
| Terminology mappings | [`data sets/mappings/`](../data%20sets/mappings) | 90 (57 symptoms, 13 labs, 20 conditions) | `78` `pending_clinical_lead_signoff`, `12` `requires_manual_clinical_review`, `0` approved |
| Missing LR gaps | [`missing_lr_gaps.yaml`](../kb/evidence/missing_lr_gaps.yaml) | 13 condition gap blocks | Explicit `null` tracking |
| Indian epidemiology | [`indian_regional_epidemiology.csv`](../kb/sources/indian_regional_epidemiology.csv) | 6 studies (`IND-EPI-001`–`006`) | All 6 flagged `suitable_as_opd_bayesian_prior=NO` |

---

## 2. Review of All 30 Likelihood Ratios (`lr-0001` to `lr-0030`)

| LR ID | Condition & Finding | Values (`LR+` / `LR-` / `Sens` / `Spec`) | Source & Quality | Indian Adult OPD/ED Applicability & Caveats |
|---|---|---|---|---|
| `lr-0001` | Dengue: NS1 antigen | `null`/`null`/`0.66`/`0.979` | `SRC-ZHANG-2015` (high) | Asian meta-analysis; sensitivity drops in secondary dengue & after day 5 |
| `lr-0002` | Pf Malaria: HRP2 RDT | `null`/`null`/`0.963`/`0.861` | `SRC-LI-2017` (high, `malaria_rdt`) | Endemic ambulatory; HRP2 persists 2–4 weeks post-treatment; *pfhrp2* deletion risk |
| `lr-0003` | Pf Malaria: pLDH RDT | `null`/`null`/`0.826`/`0.959` | `SRC-LI-2017` (high, `malaria_rdt`) | Endemic ambulatory; lower sensitivity at low parasitemia |
| `lr-0004` | Pv Malaria: CareStart Pf/Pv | `null`/`null`/`0.99`/`0.99` | `SRC-AGARWAL-2020` (moderate, `malaria_rdt`) | Cochrane review (includes 2 Indian studies); brand-specific (Falcivax sens `0.77`) |
| `lr-0005` | Typhoid: Typhidot RDT | `null`/`null`/`0.84`/`0.79` | `SRC-WIJEDORU-2017` (low, `typhoid_rdt`) | Cochrane Asia/Africa; low GRADE certainty (`0.78`/`0.77` with indeterminates) |
| `lr-0006` | Typhoid: TUBEX RDT | `null`/`null`/`0.78`/`0.87` | `SRC-WIJEDORU-2017` (low, `typhoid_rdt`) | Cochrane mostly Asia; low GRADE certainty; *S. Typhi* only |
| `lr-0007` | Leptospirosis: IgM ELISA | `null`/`null`/`0.779`/`0.913` | `SRC-SIGNORINI-2013` (high) | Global meta-analysis; low early (<7d) sensitivity — cannot rule out acute disease |
| `lr-0008` | UTI: Dysuria | `1.5`/`0.5`/`null`/`null` | `SRC-BENT-2002` (high) | Non-Indian primary care **women**; requires review for male/febrile Indian adults |
| `lr-0009` | UTI: Urinary frequency | `1.8`/`null`/`null`/`null` | `SRC-BENT-2002` (high) | Non-Indian primary care women; `LR-` not significant (`null`) |
| `lr-0010` | UTI: Hematuria | `2.0`/`null`/`null`/`null` | `SRC-BENT-2002` (high) | Non-Indian primary care women; must distinguish malaria/leptospirosis/dengue hematuria |
| `lr-0011` | UTI: Back pain | `1.6`/`0.8`/`null`/`null` | `SRC-BENT-2002` (high) | Non-Indian primary care women; nonspecific in tropical myalgia |
| `lr-0012` | UTI: CVA tenderness | `1.7`/`null`/`null`/`null` | `SRC-BENT-2002` (high) | Non-Indian primary care women; upper UTI/pyelonephritis indicator |
| `lr-0013` | UTI: Dysuria+freq w/o vaginitis | `24.6`/`null`/`null`/`null` | `SRC-BENT-2002` (moderate) | Single study in uncomplicated female cystitis; extreme LR needs Indian fever review |
| `lr-0014` | CAP: Clinical gestalt | `7.7`/`0.54`/`null`/`null` | `SRC-EBELL-2019` (high) | Non-Indian primary care; clinician-dependent |
| `lr-0015` | TB: Xpert MTB/RIF Ultra | `null`/`null`/`0.909`/`0.956` | `SRC-ZIFODYA-2021` (high, `tb_naat`) | Global high-burden PTB; trace DNA reduces specificity in prior TB |
| `lr-0016` | TB: Sputum smear | `null`/`null`/`0.647`/`0.999` | `SRC-HORNE-2026` (moderate) | Cochrane high-burden; misses ~35% of culture-positive TB |
| `lr-0017` | Sepsis: qSOFA >= 2 (mortality) | `null`/`null`/`0.608`/`0.720` | `SRC-FERNANDO-2018` (high) | Global meta-analysis; non-ICU sensitivity `51.2%`; **not for rule-out** (SSC 2021) |
| `lr-0018` | Sepsis: SIRS >= 2 | `null`/`null`/`0.881`/`0.258` | `SRC-FERNANDO-2018` (high) | Very low specificity (`25.8%`) causes false positives in uncomplicated acute fever |
| `lr-0019` | Meningitis: Jolt accentuation | `2.2`/`null`/`1.0`/`0.54` | `SRC-ATTIA-1999` (moderate) | Non-India ED; subsequent ED studies show lower sensitivity (~40–70%) — never rule out on negative jolt |
| `lr-0020` | CAP: Normal vital signs | `null`/`0.24`/`0.89`/`null` | `SRC-MARCHELLO-2019` (high, `cap_ruleout_vitals`) | Non-Indian outpatients; rule-out aid only |
| `lr-0021` | CAP: Normal vitals + lung exam | `null`/`0.10`/`null`/`null` | `SRC-MARCHELLO-2019` (high, `cap_ruleout_vitals`) | Non-Indian outpatients; dependent with `lr-0020` (`cap_ruleout_vitals`) |
| `lr-0022` | UTI: Dipstick (>=1+ LE/nitrite) | `2.3`/`null`/`0.936`/`0.586` | `SRC-BAART-2026` (moderate, `uti_dipstick`) | European **older adults >=60y**; high asymptomatic bacteriuria |
| `lr-0023` | UTI: Dipstick (>=2+ threshold) | `3.4`/`null`/`0.822`/`0.757` | `SRC-BAART-2026` (moderate, `uti_dipstick`) | European older adults >=60y; dependent with `lr-0022`/`lr-0024` |
| `lr-0024` | UTI: Pathological UA | `null`/`null`/`0.928`/`0.515` | `SRC-COHEN-2026` (moderate, `uti_dipstick`) | Retrospective Israel hospital; 83.7% culture+ after normal UA were asymptomatic bacteriuria |
| `lr-0025` | Sepsis: ED qSOFA >= 2 | `null`/`null`/`0.41`/`0.88` | `SRC-POSPISIL-2026` (high) | Global ED overview; very low sensitivity (`0.41`) confirms unsafe for rule-out |
| `lr-0026` | Sepsis: SOFA (hospital mort.) | `null`/`null`/`0.89`/`0.69` | `SRC-POSPISIL-2026` (high) | Global ED/inpatient overview; requires lab components not at initial triage |
| `lr-0027` | Leptospirosis: 3-var score >= 2 | `null`/`null`/`0.688`/`0.824` | `SRC-GUPTA-LEPTO-2026` (moderate) | Tropical AUF 5–15d RCT; IgM ELISA reference (not paired MAT/PCR), unvalidated externally |
| `lr-0028` | Leptospirosis: Commercial RDT | `null`/`null`/`0.427`/`0.827` | `SRC-CLEMENTE-2026` (moderate) | Philippines vs MAT/qPCR; Kirabo 2026 Uganda found `1.1–2.2%` sens for Leptocheck-WB |
| `lr-0029` | Scrub typhus: InBios IgM RDT | `null`/`null`/`0.964`/`0.946` | `SRC-PUNEKAR-2024` (moderate) | Prospective Indian AUF; **severe conflict** with `SRC-JOSEPH-2025` (Delhi ICT `22.2%`) |
| `lr-0030` | Dengue: NS1 ELISA vs RT-PCR | `null`/`null`/`0.8974`/`0.8181` | `SRC-MASOOD-2026` (low) | Pakistan hospital (`n=50`, days 0–4); small sample size |

- **Dependency Groups Identified:** `malaria_rdt` (`lr-0002`, `lr-0003`, `lr-0004`), `typhoid_rdt` (`lr-0005`, `lr-0006`), `cap_ruleout_vitals` (`lr-0020`, `lr-0021`), `uti_dipstick` (`lr-0022`, `lr-0023`, `lr-0024`), `tb_naat` (`lr-0015`). Note that `BayesianReasoningEngine` prevents double-counting within the same `finding_group`.
- **Missing Gaps:** `missing_lr_gaps.yaml` explicitly tracks unextracted `null` gaps (Dengue CBC pattern/myalgia/rash, Malaria rigors/splenomegaly, Typhoid step-ladder fever/Widal, Scrub typhus eschar/ELISA vs IFA, Leptospirosis individual signs/MAT, Indian UTI/CAP signs, TB symptom screening, Viral fever, Indian tropical sepsis lactate/NEWS2, Meningitis neck stiffness/Kernig/Brudzinski, Severe dengue warning-sign LRs).
