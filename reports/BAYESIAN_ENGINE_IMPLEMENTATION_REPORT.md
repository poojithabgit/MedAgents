# MedAgents Bayesian Reasoning Engine Implementation Report (P1-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Root Path:** `.`  
**Date:** 2026-12-06  
**Scope Boundary Compliance:** Only `src/reasoning/`, synthetic unit/integration tests (`tests/reasoning/`), and Bayesian engine documentation were added. Clinical safety/must-not-miss escalation engines, final diagnostic verdicts, orchestrator, and UI remain outside scope and unimplemented.

---

## 1. Files Created and Modified

### Created Reasoning Package (`src/reasoning/`)
- [`__init__.py`](../src/reasoning/__init__.py) — Public package exports.
- [`models.py`](../src/reasoning/models.py) — Input KB models and structured output contracts including `is_diagnostic_verdict: Literal[False] = False`.
- [`bayes.py`](../src/reasoning/bayes.py) — Safe log-odds Bayes primitives, clipping (`expert-opinion` `[0.5, 2.0]`), and optional cohort normalization.
- [`kb.py`](../src/reasoning/kb.py) — Read-only `KnowledgeBase.load()` (reading real `kb/`) and `KnowledgeBase.from_fixtures()` (for synthetic tests).
- [`matcher.py`](../src/reasoning/matcher.py) — Strict eligibility screening (`Checkpoint 1`, `T1`–`T5`, conflicts, null LRs, approval, illness windows, non-India/inpatient caveats).
- [`engine.py`](../src/reasoning/engine.py) — `BayesianReasoningEngine` (`evaluate_from_graph()`, `evaluate_condition()`, `evaluate_conditions()`, sequential updating).

### Created Synthetic Test Suite (`tests/reasoning/`)
- [`test_bayesian_engine.py`](../tests/reasoning/test_bayesian_engine.py)
- [`test_kb_loader_and_case_graph_integration.py`](../tests/reasoning/test_kb_loader_and_case_graph_integration.py)

---

## 2. Evidence Eligibility, Restrictions & Dependency Handling

1. **Zero Invention of Priors or LRs:**
   - When `kb/priors.csv` is absent or a condition lacks an approved prior, `evaluate_condition()` halts cleanly and returns `ReasoningStatus.INSUFFICIENT_EVIDENCE` (`prior_status="UNAVAILABLE"`, `prior_probability=None`, `posterior_probability=None`).
   - When `lr_positive` (present) or `lr_negative` (absent) is `null`, the engine **never** imputes an LR from `sensitivity`/`specificity`; it preserves `None` and records `NULL_LR_NOT_ESTIMATED` in `excluded_evidence`.
2. **Governance & Approval Enforcement:**
   - Verified against the live [`kb/`](../kb) directory: `0` conditions/LRs/priors are clinically approved (`PENDING_CLINICAL_LEAD_REVIEW`), so live `KnowledgeBase.load()` cleanly yields `INSUFFICIENT_EVIDENCE` without promoting unapproved evidence.
3. **Checkpoint 1 & Tier Gating:**
   - Rejects any `FindingNode` whose `traceability.validation_status` did not clear Checkpoint 1 (`CHECKPOINT_1_NOT_CLEARED`).
   - Allows only tiers `T1`–`T5` (`UNCONFIRMED_T6_FINDING` excluded with `LR = 1.0`).
4. **Dependency & Contradiction Handling:**
   - Findings sharing a `finding_group` never multiply independently: if a combined group LR (`is_group_combined=True`) applies, it replaces member LRs (`DEDUPLICATED_INTO_GROUP_COMBINED`); otherwise only the single strongest `|log(LR)|` finding is retained (`CORRELATED_FINDING_GROUP_SUPPRESSED`).
   - Same-concept duplicates are deduplicated (`DUPLICATE_CONCEPT_EVIDENCE_SUPPRESSED`), and unresolved `CONTRADICTS` / `CONTRADICTED_BY` conflicts exclude contested facts (`CONTRADICTORY_EVIDENCE_UNRESOLVED`).
5. **Geographic & Setting Provenance Preservation:**
   - Joined `lr_study_details.csv` + `source_registry.csv` preserves `source_id`, `citation`, `doi`, `confidence_intervals`, `limitations`, and explicitly differentiates non-India studies (safely handling strings like `"Philippines (non-India)"`) and inpatient vs OPD spectrum caveats.

---

## 3. Existing Code & Dataset Preservation

- Zero edits were made to original datasets (`data sets/`), JSON Schemas (`schemas/`), `kb/`, `src/ingestion/`, `src/graph/`, `DDX-Prototype/`, or `prototype of madd/`.
- All `26` prior ingestion and Case Graph tests continue passing alongside the `7` new Bayesian reasoning tests (`33/33` total).

---

## 4. Known Limitations

1. **Pending Clinical KB Sign-Off & `kb/priors.csv`:** Live KB inference returns `INSUFFICIENT_EVIDENCE` across all 13 conditions until Clinical Lead review approves priors and LRs in [`kb/review/clinical_review_queue.csv`](../kb/review/clinical_review_queue.csv).
2. **Uncalibrated Raw Posteriors (`p_raw`):** Isotonic/Platt probability calibration (`docs/07` §B5) and deterministic/LLM claim verifiers (`P1-4`) remain future phases.
3. **Assumed Conditional Independence Across Ungrouped Clusters:** Sequential updates emit an explicit `dependency_assumption_note` stating that independence across ungrouped findings is an uncalibrated modeling assumption unless grouped in the KB.
