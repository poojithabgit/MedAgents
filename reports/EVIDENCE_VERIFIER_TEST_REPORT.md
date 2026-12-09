# MedAgents Evidence Verification Engine Test Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Verifier Test Suite:** [`tests/verifiers/`](../tests/verifiers)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `pydantic 2.13.5`, `jsonschema 4.26.0`  
**Fixture Policy:** All verifier tests use synthetic fixtures and read-only real KB governance checks (`clinically_approved=False`).

---

## 1. Full Test Execution Summary

| Command | Passed | Failed | Skipped | Duration | Scope |
|---|---:|---:|---:|---:|---|
| `python -m pytest -c "Medagents/medagents/pyproject.toml" -v` | **38** | **0** | **0** | `24.15s` | `5` new verifier tests (`tests/verifiers/`) + `7` reasoning tests (`tests/reasoning/`) + `9` Case Graph tests (`tests/graph/`) + `17` ingestion tests (`tests/ingestion/`) |
| `validate_kb.py` | **PASS** | `0` | `0` | `<1s` | Real Fever KB (`13` conditions, `30` LRs, `41` sources, `4` MNM pathways) |

---

## 2. Verifier Coverage Matrix

| Required Verification Scenario | Test Function(s) | Outcome |
|---|---|---|
| Valid & invalid provenance + missing source references | [`test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers`](../tests/verifiers/test_evidence_verifier.py) | **PASS** |
| Unapproved clinical evidence & non-promotion (`clinically_approved=False`) | `test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers`, [`test_verifier_preserves_real_kb_unapproved_status`](../tests/verifiers/test_verifier_integration.py) | **PASS** |
| `T1`–`T6` trust-tier handling (`T6 -> UNVERIFIED / UNVERIFIABLE`) | `test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers`, [`test_verifier_integrates_with_case_graph_and_bayesian_engine_read_only`](../tests/verifiers/test_verifier_integration.py) | **PASS** |
| Contradictory findings (`CONTRADICTS`, `REFUTE`) & duplicate findings (`DUPLICATE`) | `test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers`, [`test_contradictions_unsupported_claims_lab_interpreter_and_verdict_schema`](../tests/verifiers/test_evidence_verifier.py) | **PASS** |
| Unsupported claims, Checkpoint 1 rejection & `schemas/verdict.schema.json` validation | `test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers`, `test_contradictions_unsupported_claims_lab_interpreter_and_verdict_schema` | **PASS** |
| Optional LLM judge isolation, exact-span guard & deterministic-wins priority | [`test_optional_llm_judge_span_guard_and_deterministic_wins`](../tests/verifiers/test_evidence_verifier.py) | **PASS** |
| Read-only Case Graph permissions (`PermissionDenied`) & Bayesian integration | `test_contradictions_unsupported_claims_lab_interpreter_and_verdict_schema`, `test_verifier_integrates_with_case_graph_and_bayesian_engine_read_only` | **PASS** |
