# MedAgents Case Graph Test Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Case Graph Test Suite:** [`tests/graph/`](../tests/graph)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `sqlite3 3.50.4`, `pydantic 2.13.5`, `jsonschema 4.26.0`  
**Fixture Policy:** All tests under `tests/graph/` use isolated synthetic fixtures only (`tmp_path` + in-memory fixtures).

---

## 1. Test Execution Summary

| Check | Result | Scope |
|---|---|---|
| `python -m pytest -c "Medagents/medagents/pyproject.toml" -v` | **`26 passed, 0 failed, 0 skipped` (`10.91s`)** | `9` new Case Graph tests (`tests/graph/`) + all `17` existing ingestion tests (`tests/ingestion/`) |
| `validate_kb.py` | **Exited 0** (`0 schema errors`) | Confirmed Fever KB (`13` conditions, `30` LRs, `41` sources, `4` MNM pathways) remains intact |

---

## 2. Case Graph Coverage Matrix

| Requirement Tested | Test Function(s) | Observed Outcome |
|---|---|---|
| Creating an isolated patient case | [`test_create_case_add_finding_concept_source_and_schema_compliance`](../tests/graph/test_case_graph_persistence.py) | **PASS** |
| Adding clinical findings & validating against `schemas/finding.schema.json` | `test_create_case_add_finding_concept_source_and_schema_compliance` | **PASS** |
| Connecting findings to concepts (`HAS_FINDING`, `MAPS_TO`, `RELATED_TO`) | `test_create_case_add_finding_concept_source_and_schema_compliance`, `test_evidence_missingness_contradictions_and_related_findings` | **PASS** |
| Connecting evidence, citations, spans & source provenance (`DERIVED_FROM`, `SUPPORTED_BY`) | `test_create_case_add_finding_concept_source_and_schema_compliance`, `test_evidence_missingness_contradictions_and_related_findings` | **PASS** |
| Handling missing / unknown findings & null preservation | `test_evidence_missingness_contradictions_and_related_findings`, [`test_ingestion_graph_adapter_preserves_provenance_nulls_and_rejects_unverified_records`](../tests/graph/test_case_graph_ingestion_adapter.py) | **PASS** |
| Handling contradictory evidence & opposing finding polarity (`CONTRADICTS`, `CONTRADICTED_BY`) | `test_evidence_missingness_contradictions_and_related_findings` | **PASS** |
| Preventing duplicate nodes & duplicate edges | [`test_duplicate_prevention_referential_integrity_and_cross_patient_isolation`](../tests/graph/test_case_graph_persistence.py) | **PASS** |
| Preventing cross-patient / cross-encounter data leakage & broken edges | `test_duplicate_prevention_referential_integrity_and_cross_patient_isolation` | **PASS** |
| Updating via clinician confirmation, optimistic concurrency & file DB persistence | [`test_update_reconstruction_concurrency_permissions_and_invalid_inputs`](../tests/graph/test_case_graph_persistence.py) | **PASS** |
| Reconstructing graph deterministically from `events` log (`verify_parity()`) | `test_update_reconstruction_concurrency_permissions_and_invalid_inputs` | **PASS** |
| Transaction atomicity & rollback on mid-transaction failure | [`test_transaction_rollback_prevents_partial_writes`](../tests/graph/test_case_graph_persistence.py) | **PASS** |
| Rejecting invalid inputs (pediatric `<18`, bad span, unauthorized writer, `REJECTED`/`QUARANTINED` ingestion records) | [`test_missing_case_raises_and_bad_span_fails_schema`](../tests/graph/test_case_graph_persistence.py), [`test_ingestion_adapter_rejects_quarantined_or_unapproved_record_status`](../tests/graph/test_case_graph_ingestion_adapter.py) | **PASS** |
| Synthetic CSV, FHIR R4 & isolated DDXPlus ingestion-to-graph integration | [`test_adapter_handles_synthetic_fhir_and_ddxplus_records`](../tests/graph/test_case_graph_ingestion_adapter.py) | **PASS** |
