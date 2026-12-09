# MedAgents Case Graph Schema & Persistence Extension Test Report (P0-2 / P1-2)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Extension Test Suite:** [`tests/graph/test_case_graph_extensions.py`](../tests/graph/test_case_graph_extensions.py)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `pydantic`  
**Note:** Synthetic tests verify schema, permission, transactional, event-replay, and integration contracts only; they do **not** establish clinical readiness.

---

## 1. Full Test Execution Summary

| Command | Passed | Failed | Skipped | Duration | Scope |
|---|---:|---:|---:|---:|---|
| `pytest tests/graph/test_case_graph_extensions.py -v` | **4** | **0** | **0** | `1.46s` | `4` Case Graph extension & orchestrator persistence tests |
| `pytest -v` | **63** | **0** | **1** | `23.41s` | Full suite (`13` graph + `16` passed / `1` skipped live HAPI FHIR ingestion + `15` orchestrator + `7` reasoning + `7` safety + `5` verifier) |

---

## 2. Coverage Matrix

| Requirement Tested | Test Function | Outcome |
|---|---|---|
| `schemas/claim.schema.json` valid/invalid validation | `test_claim_schema_validation_accepts_valid_and_rejects_invalid` | **PASS** |
| `add_hypothesis`, `add_claim`, `add_verdict`, `update_scores` (`StaleVersion` + `lr_trail` + `because`), `set_hypothesis_status`, terminal lock, `verify_parity()` | `test_hypothesis_claim_verdict_scores_status_and_event_reconstruction` | **PASS** |
| Component write permissions, `ReferentialIntegrityError`, and SQLite transaction rollback | `test_permission_restrictions_referential_integrity_and_rollback` | **PASS** |
| Orchestrator end-to-end integration (`persist_graph_artifacts=True`) | `test_orchestrator_integration_persists_hypotheses_claims_verdicts_and_scores` | **PASS** |
