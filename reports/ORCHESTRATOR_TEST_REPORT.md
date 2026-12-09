# MedAgents Orchestrator State Machine Test Report (P1-5)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Orchestrator Test Suite:** [`tests/orchestrator/test_orchestrator_state_machine.py`](../tests/orchestrator/test_orchestrator_state_machine.py)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `pydantic`  
**Note:** Synthetic fixtures validate deterministic software orchestration and governance invariants; they do **not** establish clinical validation or clinical readiness.

---

## 1. Full Test Execution Summary

| Command | Passed | Failed | Skipped | Duration | Scope |
|---|---:|---:|---:|---:|---|
| `pytest tests/orchestrator/test_orchestrator_state_machine.py -v` | **9** | **0** | **0** | `3.55s` | All `9` orchestrator state machine tests |
| `pytest -v` | **53** | **0** | **1** | `12.42s` | `9` orchestrator + `7` safety + `5` verifier + `7` reasoning + `9` Case Graph + `16` passed / `1` skipped (live HAPI FHIR) ingestion tests |

---

## 2. Orchestrator Coverage Matrix

| Scenario Tested | Test Function | Outcome |
|---|---|---|
| End-to-end workflow + `CONFIRM_PAUSE` & `resume_after_checkpoint_1` | `test_successful_end_to_end_workflow_and_checkpoint1_pause_resume` | **PASS** |
| Rejected ingestion (Checkpoint 1 blocks graph write -> `REJECTED`) | `test_rejected_ingestion_blocks_graph_and_terminates_in_rejected` | **PASS** |
| Missing clinical evidence (`INTAKE` -> `FAILED`; 0 findings -> `INSUFFICIENT_EVIDENCE`) | `test_missing_clinical_evidence_at_intake_and_after_graph_update` | **PASS** |
| Verifier rejection & `T6` unverified evidence excluded from Bayesian scoring | `test_verifier_rejection_and_unverified_evidence_cannot_influence_reasoning` | **PASS** |
| Real unapproved KB & MNM rules -> `INSUFFICIENT_EVIDENCE` without invention | `test_real_unapproved_kb_returns_insufficient_evidence_without_invention` | **PASS** |
| Must-not-miss escalation & non-suppression despite high (>0.80) Dengue posterior | `test_must_not_miss_escalation_and_non_suppression_by_high_bayesian_posterior` | **PASS** |
| State transition validation & unauthorized bypass/terminal transition prevention | `test_state_transition_validation_and_unauthorized_transition_prevention` | **PASS** |
| Retry recovery (`SourceUnavailableError`) & `FAILED` on exhausted retries | `test_retry_recovery_and_failure_handling_on_exhausted_retries` | **PASS** |
| Audit trail, version stamps, and Case Graph provenance preservation | `test_audit_and_provenance_preservation_end_to_end` | **PASS** |
