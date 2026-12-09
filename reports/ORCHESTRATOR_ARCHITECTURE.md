# MedAgents Orchestrator State Machine Architecture (P1-5)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Package:** [`src/orchestrator/`](../src/orchestrator)  
**Aligned Specifications:** [`docs/09-orchestrator.md`](../docs/09-orchestrator.md), [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md)

---

## 1. Scope & Governance Principles

- **Included:** Deterministic explicit state machine coordinating patient input reception (`INTAKE`), ingestion & Checkpoint 1 gating (`INGEST_AND_CHECKPOINT_1`, `CONFIRM_PAUSE`), Case Graph persistence (`UPDATE_GRAPH`), evidence verification (`VERIFY`), Bayesian reasoning (`SCORE`), Must-Not-Miss safety evaluation (`SAFETY_CHECK`, `ESCALATE`), clinician-facing bundle preparation (`PREPARE_OUTPUT`), and terminal governance states (`AWAITING_CLINICIAN_REVIEW`, `INSUFFICIENT_EVIDENCE`, `REJECTED`, `FAILED`).
- **Excluded (Deferred):** Final diagnostic verdict schema/UI (`P1-6`), information-gain test planner (`src/planner/`), LLM proposer/judges (`P2-1`), and production PostgreSQL provisioning (`P0-3`).
- **Clinical Governance:**
  - Checkpoint 1 cannot be bypassed (`INTAKE -> SCORE` or `INGEST_AND_CHECKPOINT_1 -> SCORE` raises `InvalidStateTransitionError`).
  - Safety escalation (`ESCALATE`) is evaluated independently and can never be suppressed by Bayesian ranking or Bayesian `INSUFFICIENT_EVIDENCE`.
  - Unverified (`T6`) or unapproved evidence is never silently promoted into Bayesian scoring.
  - `ClinicianReviewBundle` enforces `clinician_review_required=True`, `is_autonomous_diagnosis=False`, and `is_final_diagnostic_verdict=False`.

---

## 2. State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> INTAKE
    INTAKE --> INGEST_AND_CHECKPOINT_1 : validate_intake
    INTAKE --> FAILED : invalid_payload

    INGEST_AND_CHECKPOINT_1 --> CONFIRM_PAUSE : pause_requested
    INGEST_AND_CHECKPOINT_1 --> UPDATE_GRAPH : checkpoint_1_passed
    INGEST_AND_CHECKPOINT_1 --> REJECTED : checkpoint_1_blocked
    INGEST_AND_CHECKPOINT_1 --> FAILED : retries_exhausted

    CONFIRM_PAUSE --> UPDATE_GRAPH : clinician_resumed
    CONFIRM_PAUSE --> REJECTED : clinician_rejected
    CONFIRM_PAUSE --> FAILED : error

    UPDATE_GRAPH --> VERIFY : findings_persisted
    UPDATE_GRAPH --> INSUFFICIENT_EVIDENCE : zero_findings
    UPDATE_GRAPH --> FAILED : graph_error

    VERIFY --> SCORE : verification_complete
    VERIFY --> FAILED : verifier_error

    SCORE --> SAFETY_CHECK : scoring_complete
    SCORE --> FAILED : scoring_error

    SAFETY_CHECK --> ESCALATE : red_flag_triggered
    SAFETY_CHECK --> PREPARE_OUTPUT : no_escalation
    SAFETY_CHECK --> FAILED : safety_error

    ESCALATE --> PREPARE_OUTPUT : alert_recorded
    ESCALATE --> FAILED : error

    PREPARE_OUTPUT --> AWAITING_CLINICIAN_REVIEW : bundle_ready_or_escalated
    PREPARE_OUTPUT --> INSUFFICIENT_EVIDENCE : all_bayes_insufficient_and_no_escalation
    PREPARE_OUTPUT --> FAILED : error
```

---

## 3. Module Breakdown (`src/orchestrator/`)

| File | Responsibility |
|---|---|
| [`models.py`](../src/orchestrator/models.py) | `OrchestratorState`, `TERMINAL_STATES`, `InvalidStateTransitionError`, `PatientInputPayload`, `OrchestratorAuditEvent`, `ClinicianReviewBundle`, `OrchestratorRun` |
| [`state_machine.py`](../src/orchestrator/state_machine.py) | `ALLOWED_TRANSITIONS` transition table, `validate_transition()`, and `OrchestratorRunStore` (SQLite run-snapshot persistence) |
| [`engine.py`](../src/orchestrator/engine.py) | `MedAgentsOrchestrator` (`start_run`, `step`, `run_to_completion`, `resume_after_checkpoint_1`, `transition`, `_run_with_retry`) |
| [`__init__.py`](../src/orchestrator/__init__.py) | Public package exports |
