# MedAgents Must-Not-Miss Clinical Safety Test Report (P1-5)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Safety Test Suite:** [`tests/safety/test_must_not_miss_safety_engine.py`](../tests/safety/test_must_not_miss_safety_engine.py)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `pydantic 2.13.5`  
**Note:** Synthetic test fixtures (`SYNTHETIC_TEST_FIXTURE_APPROVED`) validate software determinism only; they do **not** establish clinical validation or clinical readiness.

---

## 1. Full Test Execution Summary

| Command | Passed | Failed | Skipped | Duration | Scope |
|---|---:|---:|---:|---:|---|
| `python -m pytest -c "Medagents/medagents/pyproject.toml" -v` | **45** | **0** | **0** | `27.17s` | `7` new safety tests (`tests/safety/`) + `5` verifier tests + `7` reasoning tests + `9` Case Graph tests + `17` ingestion tests |

---

## 2. Safety Engine Coverage Matrix

| Scenario Tested | Test Function | Outcome |
|---|---|---|
| Sepsis red flag (`SBP < 90`) | `test_all_four_must_not_miss_conditions_escalate_on_positive_red_flags[mnm-sepsis]` | **PASS** |
| Meningitis red flag (`Neck stiffness`) | `test_all_four_must_not_miss_conditions_escalate_on_positive_red_flags[mnm-meningitis]` | **PASS** |
| Severe malaria red flag (`glucose < 40`) | `test_all_four_must_not_miss_conditions_escalate_on_positive_red_flags[mnm-severe-malaria]` | **PASS** |
| Severe dengue red flag (derived `pulse_pressure <= 20`) | `test_all_four_must_not_miss_conditions_escalate_on_positive_red_flags[mnm-severe-dengue]` | **PASS** |
| Negative, `UNKNOWN`, missing, contradictory, `T6`, and Checkpoint 1 rejected findings | `test_negative_unknown_missing_contradictory_t6_and_unverified_handling` | **PASS** |
| Unapproved real `kb/must_not_miss/acute_fever.yaml` & `null` escalation thresholds | `test_real_unapproved_kb_never_marked_approved_and_missing_thresholds_never_invented` | **PASS** |
| Bayesian non-suppression & read-only Case Graph integration | `test_bayesian_high_probability_for_another_disease_cannot_suppress_mnm_escalation` | **PASS** |
