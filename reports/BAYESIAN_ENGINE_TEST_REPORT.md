# MedAgents Bayesian Reasoning Engine Test Report

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Reasoning Test Suite:** [`tests/reasoning/`](../tests/reasoning)  
**Environment:** Windows, Python `3.14.7`, `pytest 8.4.2`, `pydantic 2.13.5`, `jsonschema 4.26.0`  
**Fixture Policy:** All Bayesian parameter fixtures in `tests/reasoning/` are explicitly labelled as synthetic test fixtures (`SYNTHETIC_TEST_FIXTURE_NOT_CLINICAL_DATA`), never real clinical values.

---

## 1. Test Execution Summary

| Command | Result | Scope |
|---|---|---|
| `python -m pytest -c "Medagents/medagents/pyproject.toml" -v` | **`33 passed, 0 failed, 0 skipped` (`23.73s`)** | `7` comprehensive Bayesian engine & KB-integration tests (`tests/reasoning/`) + `9` Case Graph tests (`tests/graph/`) + `17` ingestion tests (`tests/ingestion/`) |
| `validate_kb.py` | **Exited 0** (`0 schema errors`) | Confirmed real Fever KB (`13` conditions, `30` LRs, `41` sources, `4` MNM pathways) untouched |

---

## 2. Bayesian Test Coverage Matrix (All 12 Required Areas)

| Test Requirement | Test Function(s) | Observed Outcome |
|---|---|---|
| Correct Bayesian math & synthetic worked-example parity | [`test_bayesian_worked_example_dependent_group_and_sequential_updating`](../tests/reasoning/test_bayesian_engine.py) | **PASS** (Dengue `0.600`, Scrub typhus `0.054` within `< 0.001`) |
| Prior odds conversion & bounds validation | [`test_prior_odds_conversion_and_extreme_bounds`](../tests/reasoning/test_bayesian_engine.py) | **PASS** |
| Sequential evidence updating & illness-day window check | `test_bayesian_worked_example_dependent_group_and_sequential_updating` | **PASS** (Round 2 NS1 `0.968`; out-of-window day 10 excluded) |
| Null likelihood ratios never estimated | [`test_missing_prior_null_lr_unapproved_t6_and_direction_disagreement`](../tests/reasoning/test_bayesian_engine.py) | **PASS** (`NULL_LR_NOT_ESTIMATED`) |
| Missing priors -> `INSUFFICIENT_EVIDENCE` | `test_missing_prior_null_lr_unapproved_t6_and_direction_disagreement`, [`test_real_fever_kb_returns_insufficient_evidence_without_inventing_priors_or_lrs`](../tests/reasoning/test_kb_loader_and_case_graph_integration.py) | **PASS** |
| Contradictory evidence (`CONTRADICTS`) | [`test_dependent_group_without_combined_lr_expert_clip_and_contradictions`](../tests/reasoning/test_bayesian_engine.py) | **PASS** (`CONTRADICTORY_EVIDENCE_UNRESOLVED`) |
| Dependent findings (combined group LR & max single LR) + expert-opinion clipping | `test_bayesian_worked_example_dependent_group_and_sequential_updating`, `test_dependent_group_without_combined_lr_expert_clip_and_contradictions` | **PASS** (`4.0` vs `6.0`, strongest single `4.0` vs `8.0`, clip `5.0 -> 2.0`) |
| Extreme probabilities (`1e-6`, `150` extreme LR updates) & normalization (`sum = 1.0`) | `test_prior_odds_conversion_and_extreme_bounds`, [`test_normalization_modes_extreme_stability_and_reproducibility`](../tests/reasoning/test_bayesian_engine.py) | **PASS** |
| Evidence provenance, Indian vs non-India & OPD vs inpatient caveats | `test_bayesian_worked_example_dependent_group_and_sequential_updating` | **PASS** (caught & fixed `"non-india"` substring match) |
| Unapproved clinical evidence & T6/Checkpoint 1 exclusion | `test_missing_prior_null_lr_unapproved_t6_and_direction_disagreement`, `test_real_fever_kb_returns_insufficient_evidence_without_inventing_priors_or_lrs`, [`test_reasoning_blocks_non_checkpoint1_finding_node_even_if_forced_into_store`](../tests/reasoning/test_kb_loader_and_case_graph_integration.py) | **PASS** |
| Deterministic reproducibility across finding permutation | `test_normalization_modes_extreme_stability_and_reproducibility` | **PASS** |
| Case Graph non-mutation guarantee (`GraphClient("scorer", ...)`) | `test_real_fever_kb_returns_insufficient_evidence_without_inventing_priors_or_lrs` | **PASS** |
