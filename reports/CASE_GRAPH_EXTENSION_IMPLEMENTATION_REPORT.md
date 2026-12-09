# MedAgents Case Graph Schema & Persistence Extension Implementation Report (P0-2 / P1-2)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Test Suite:** [`tests/graph/test_case_graph_extensions.py`](../tests/graph/test_case_graph_extensions.py)  
**Date:** 2026-12-08

---

## 1. Implemented Changes

1. **Missing Claim JSON Schema ([`schemas/claim.schema.json`](../schemas/claim.schema.json)):**
   - Authored strict JSON Schema Draft 2020-12 (`additionalProperties: false`) matching `docs/INTERFACES.md` §2 and `ClaimType` enum from `schemas/verdict.schema.json`.
2. **Canonical Shared Models & Types ([`src/common/types.py`](../src/common/types.py), [`src/common/models.py`](../src/common/models.py), [`src/verifiers/models.py`](../src/verifiers/models.py)):**
   - Added `Band`, `HypothesisStatus`, `HypothesisCode`, `LRTrailEntry`, `Hypothesis` (matching `schemas/hypothesis.schema.json`).
   - Consolidated `ClaimType`, `VerdictResult`, `UnverifiableReason`, `Claim`, `Citation`, and `Verdict` in `src/common/` per `docs/INTERFACES.md` §1 (re-exported in `src/verifiers/models.py` for full backward compatibility, avoiding circular imports).
   - Extended `NodeType` (`HYPOTHESIS`, `CLAIM`, `VERDICT`), `EventType` (`HYPOTHESIS_ADDED`, `HYPOTHESIS_RESCORED`, `HYPOTHESIS_STATUS_CHANGED`, `CLAIM_ADDED`, `VERDICT_ADDED`), and `CaseView` (`hypotheses`, `claims`, `verdicts`, `verdict_for()`, `top_hypotheses()`).
3. **GraphClient, Permissions, Schema Validation & Store Replay ([`src/graph/`](../src/graph)):**
   - Updated [`permissions.py`](../src/graph/permissions.py) per `docs/04-case-graph.md` §5 (`kb_lookup`, `proposer`, `verifiers`, `scorer`, `clinician`, `planner`, `orchestrator`).
   - Updated [`schema_validation.py`](../src/graph/schema_validation.py) with `validate_hypothesis()`, `validate_claim()`, `validate_verdict()`, and `validate_hypothesis_status_transition()`.
   - Updated [`store.py`](../src/graph/store.py) (`load_view()`, `reconstruct_view()`, `update_node(..., extra_payload=...)`).
   - Added `add_hypothesis()`, `add_claim()`, `add_verdict()`, `update_scores()`, and `set_hypothesis_status()` to [`client.py`](../src/graph/client.py).
4. **Orchestrator Integration ([`src/orchestrator/models.py`](../src/orchestrator/models.py), [`src/orchestrator/engine.py`](../src/orchestrator/engine.py)):**
   - Added opt-in `persist_graph_artifacts: bool = False` on `PatientInputPayload` so `MedAgentsOrchestrator` can persist `Hypothesis`, `Claim`, `Verdict`, and scored `Hypothesis` updates via documented `GraphClient` roles (`kb_lookup`, `proposer`, `verifiers`, `scorer`) while preserving read-only behavior when `False`.

---

## 2. Protected-File Integrity

- No original datasets (`data sets/`), knowledge base entries (`kb/`), `DDX-Prototype/`, or `prototype of madd/` were modified.
- `kb/` remains unapproved (`clinically_approved=False`); no priors, likelihood ratios, or clinical rules were invented.
