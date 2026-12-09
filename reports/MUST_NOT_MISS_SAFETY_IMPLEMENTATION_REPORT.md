# MedAgents Must-Not-Miss Clinical Safety Implementation Report (P1-5)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Root Path:** `.`  
**Date:** 2026-12-06  
**Scope Boundary Compliance:** Only `src/safety/`, synthetic safety tests (`tests/safety/`), and safety documentation were added. Orchestrator state machine, final diagnostic verdicts, and UI were not implemented.

---

## 1. Files Created

- **Safety Package (`src/safety/`):**
  - [`__init__.py`](../src/safety/__init__.py)
  - [`models.py`](../src/safety/models.py)
  - [`kb_rules.py`](../src/safety/kb_rules.py)
  - [`engine.py`](../src/safety/engine.py)
- **Synthetic Safety Test Suite (`tests/safety/`):**
  - [`test_must_not_miss_safety_engine.py`](../tests/safety/test_must_not_miss_safety_engine.py)

---

## 2. Implemented Safety Rules & Clinical Governance

1. **Four Must-Not-Miss Pathways Covered ([`kb_rules.py`](../src/safety/kb_rules.py)):**
   - **Sepsis (`mnm-sepsis`):** `SBP < 90`, `RR >= 22`, `SpO2 < 92%`, altered mental status (`GCS < 15`), `lactate >= 2.0 mmol/L`, oliguria/AKI (`SRC-SSC-2021`, `SRC-FERNANDO-2018`).
   - **Meningitis (`mnm-meningitis`):** neck stiffness, altered mental status / `GCS < 15` / lethargy, new-onset seizures, severe headache with photophobia/petechial rash, focal neurological deficit (`SRC-ATTIA-1999`).
   - **Severe Malaria (`mnm-severe-malaria`):** `GCS < 11` / convulsions, prostration, `SpO2 < 92%`, `SBP < 80`, `Hb < 7`, `glucose < 40`, `creatinine > 3`, `bilirubin > 3` (`SRC-WHO-MAL-2023`, `SRC-LI-2017`, `SRC-AGARWAL-2020`).
   - **Severe Dengue (`mnm-severe-dengue`):** severe abdominal pain, persistent vomiting, ascites/pleural effusion, mucosal/severe bleeding, lethargy, `hepatomegaly > 2 cm`, derived narrow `pulse pressure (SBP - DBP) <= 20 mmHg`, `AST/ALT >= 1000 U/L` (`SRC-WHO-DEN-2009`, `SRC-ZHANG-2015`, `SRC-SASCH-2026`).
2. **Missingness & Contradiction Safety:**
   - `Assertion.UNKNOWN` and unassessed criteria emit `MissingSafetyItem` (`UNKNOWN_ASSERTION`, `NOT_ASSESSED`, `MISSING_PARTIAL_METRIC`) and are **never** treated as absent red flags.
   - Opposing assertions or `CONTRADICTS`/`CONTRADICTED_BY` links classify signals as `contradictory_signals` (`ACTIVE_MONITOR_MISSING_DATA`).
   - `T6` unconfirmed or Checkpoint 1 rejected findings are isolated in `unverified_or_t6_signals`.
3. **Unapproved KB Protection:**
   - Live [`kb/must_not_miss/acute_fever.yaml`](../kb/must_not_miss/acute_fever.yaml) remains `NEEDS_CLINICAL_REVIEW` with `alert_threshold_p_calibrated = null`. Under `require_clinically_approved_rules=True`, the engine returns `UNRESOLVED_UNAPPROVED_RULES` and `threshold_status="UNAVAILABLE"` without inventing thresholds or clinical sign-off.
4. **Independence from Bayesian Ranking:**
   - High Bayesian probabilities for non-MNM conditions never suppress MNM escalation (`suppressed_by_bayesian_ranking = False`).

---

## 3. Protected Files Confirmation

No original datasets (`data sets/`), JSON Schemas (`schemas/`), `kb/`, completed modules (`src/ingestion/`, `src/graph/`, `src/reasoning/`, `src/verifiers/`), `DDX-Prototype/`, or `prototype of madd/` were modified.
