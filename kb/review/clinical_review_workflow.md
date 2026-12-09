# MedAgents P0-4 Clinical Lead Approval Workflow & Governance SOP

**Scope:** All knowledge-base entries (`kb/`), terminology mappings (`data sets/mappings/`), regional priors (`kb/priors.csv`), test catalogue (`kb/tests.csv`), local lab ranges (`kb/local_lab_ranges.csv`), drug-effect notes (`kb/drug_effects.csv`), and Must-Not-Miss thresholds (`kb/must_not_miss/acute_fever.yaml`).

---

## 1. Mandatory Non-Promotion Rule
- No automated script, ingestion pipeline, or AI assistant may set `review_status = CLINICALLY_APPROVED`, `clinically_approved = true`, or populate `reviewed_by` with placeholder names.
- All unreviewed items remain explicitly flagged `NEEDS_CLINICAL_REVIEW` / `PENDING_CLINICAL_LEAD` / `NEEDS_LOCAL_LAB_CALIBRATION` (`clinically_approved=False`).

## 2. Step-by-Step Clinical Review Workflow

1. **Reviewer Assignment (`clinical_review_queue.csv` & Mapping CSVs):**
   - Primary reviewer: **Clinical Lead** (Indian internal medicine / emergency medicine / infectious diseases physician).
   - Second independent reviewer: **Second Clinician** (mandatory for all `kb/evidence/likelihood_ratios.yaml` entries per `schemas/likelihood-ratio.schema.json` and `src/reasoning/kb.py::_is_reviewed_approved()`, which requires `>= 2` named non-pending reviewers AND `lr_study_details.csv` `review_status == CLINICALLY_APPROVED`).
   - Lab Director / Clinical Pathologist co-sign-off required for `kb/local_lab_ranges.csv`.
2. **Evidence & Applicability Review:**
   - Verify source citation, study population (Indian adult OPD/ED vs inpatient/ICU/non-India), reference standard, confidence intervals, and kit-to-kit divergence (e.g., Scrub typhus ICT `SRC-PUNEKAR-2024` vs `SRC-JOSEPH-2025`; Leptospirosis RDT `SRC-CLEMENTE-2026` vs `SRC-KIRABO-2026`).
   - Confirm explicit `null` values where primary diagnostic accuracy data are absent.
   - Populate `kb/priors.csv` ONLY from validated local OPD/ED fever surveillance or explicitly justified regional studies (never blindly copying inpatient tertiary proportions into OPD priors).
   - Set calibrated `alert_threshold_p_calibrated` in `kb/must_not_miss/acute_fever.yaml` only after Clinical Lead review.
3. **Decision Recording (`APPROVED` / `REJECTED` / `NEEDS_REVISION`):**
   - Record `decision`, `reason_for_decision`, `reviewer_identity` (real clinician name/ID, never generic placeholder), `reviewed_on` (ISO date `YYYY-MM-DD`), and KB `version` (e.g. `kb-0.2`).
   - For terminology mappings (`data sets/mappings/*.csv`), update `reviewer_approval` from `pending_clinical_lead_signoff` / `requires_manual_clinical_review` only after signed clinical decision.
4. **Audit Trail & Regression Verification:**
   - Every KB edit updates `kb/review/clinical_review_queue.csv` and increments the KB version tag.
   - Run `python -m pytest -v` and `python -m ruff check .` after any KB update to confirm JSON Schema compliance and Must-Not-Miss recall invariants.
5. **Scheduled & Triggered Re-Review:**
   - Full KB re-review every **6 months** (`docs/05-knowledge-base.md` §6).
   - Immediate triggered re-review whenever: (a) a cited guideline (WHO, ICMR, NCDC, SSC, NTEP) is updated, (b) a commercial diagnostic kit changes (e.g. scrub typhus ICT / dengue NS1), or (c) local hospital surveillance shows seasonal/epidemiological drift.
