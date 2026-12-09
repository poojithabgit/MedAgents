# Task 6 — Medical Terminology Mapping Review & Discrepancy Report

**Audit Date:** 2026-12-02  
**Files Reviewed:**
- [symptoms_snomed_mapping.csv](../data%20sets/mappings/symptoms_snomed_mapping.csv)
- [labs_loinc_mapping.csv](../data%20sets/mappings/labs_loinc_mapping.csv)
- [conditions_icd10_snomed_mapping.csv](../data%20sets/mappings/conditions_icd10_snomed_mapping.csv)
- [terminology_mapping_status.md](../data%20sets/mappings/terminology_mapping_status.md)

---

## 1. Verified Mapping Counts (CSV Ground Truth)

| Mapping File | Total Rows | Verified | Provisional | Unmapped | `pending_clinical_lead_signoff` | `requires_manual_clinical_review` | Clinically Approved |
|---|---:|---:|---:|---:|---:|---:|---:|
| `symptoms_snomed_mapping.csv` | 57 | 50 | 5 | 2 | 50 | 7 | **0** |
| `labs_loinc_mapping.csv` | 13 | 13 | 0 | 0 | 13 | 0 | **0** |
| `conditions_icd10_snomed_mapping.csv` | 20 | 15 | 5 | 0 | 15 | 5 | **0** |
| **TOTAL** | **90** | **78 (86.7%)** | **10 (11.1%)** | **2 (2.2%)** | **78** | **12** | **0** |

---

## 2. Resolution of Reported Mapping-Count Discrepancy

A count discrepancy was identified inside [terminology_mapping_status.md](../data%20sets/mappings/terminology_mapping_status.md):
- **Section 2 (High-Level Mapping Statistics):** Reports **10 provisional** items (5 symptoms + 5 conditions) and **2 unmapped** items = **12 items** requiring manual clinical review. This **matches** the actual CSVs and [phase2_final_approval_check.md](phase2_final_approval_check.md).
- **Section 4.B (Provisional Concepts):** Erroneously states **`Provisional Concepts (11 items)`** and lists **6 conditions**, because it includes **`SYN-020` (`nonspecific_fatigue`)** under provisional conditions.
- **CSV Ground Truth Verification:** In `conditions_icd10_snomed_mapping.csv` (line 21), `SYN-020` has `mapping_status = verified` (`R53` / `R53.83` / SNOMED `84229001`) and `reviewer_approval = pending_clinical_lead_signoff`.
- **Conclusion:** The true count is **10 provisional + 2 unmapped = 12 items** requiring manual clinical review (78 verified pending sign-off).

---

## 3. Concepts Requiring Manual Clinical Review (12 Items)

### Unmapped Symptoms (2)
1. `SYM-0014` (`family_history_positive`) — Unspecified condition; needs decision on generic `57177007` vs condition-specific extraction.
2. `SYM-0056` (`weight_change`) — Gain vs. loss unspecified; clinically critical for TB/malignancy vs. fluid retention.

### Provisional Symptoms (5)
1. `SYM-0016` (`feeling_on_edge`) → `247926002` (*Feeling nervous*)
2. `SYM-0028` (`lower_abdominal_discomfort`) → `247355005` (*Lower abdominal pain*)
3. `SYM-0029` (`mild_wheeze`) → `56018004` (*Wheezing*, severity stripped)
4. `SYM-0036` (`neck_tension`) → `249940004` (*Muscle tension* vs. meningeal neck stiffness `271681002`)
5. `SYM-0052` (`upper_abdominal_discomfort`) → `247354009` (*Epigastric pain*)

### Provisional Conditions (5)
1. `SYN-013` (`iron_deficiency_pattern`) → `D50.9` / `87522002` (pattern, not confirmed anemia)
2. `SYN-014` (`type2_diabetes_followup`) → `E11.9` + encounter `Z09`
3. `SYN-015` (`hypertension_followup`) → `I10` + encounter `Z09`
4. `SYN-018` (`anxiety_symptom_episode`) → `F41.9` / `197480006`
5. `SYN-019` (`osteoarthritis_pattern`) → `M19.9` / `396275006` (site unspecified)

---

## 4. Target Acute Fever Terminology Gap

The 20 mapped conditions cover general OPD syndromes (`SYN-001` to `SYN-020`). **11 of the 13** target/must-not-miss Indian acute fever conditions (Dengue, Malaria, Typhoid, Scrub typhus, Leptospirosis, Tuberculosis, undifferentiated Viral fever, Sepsis, Meningitis, Severe malaria, Severe dengue) and tropical fever labs (NS1, Malaria RDT/smear, Scrub typhus IgM, Leptospirosis IgM/MAT, Bilirubin, ALT/AST) are **not yet in `data sets/mappings/`** and must be added before KB/engine implementation.
