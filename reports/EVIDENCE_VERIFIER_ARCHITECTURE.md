# MedAgents Evidence Verification Engine Architecture (P1-4)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Package:** [`src/verifiers/`](../src/verifiers)  
**Aligned Specifications:** [`docs/08-verification.md`](../docs/08-verification.md), [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`schemas/verdict.schema.json`](../schemas/verdict.schema.json)

---

## 1. Architectural Purpose & Scope Boundaries

The Evidence Verification Engine (`EvidenceVerificationEngine`) provides deterministic verification over Case Graph findings, proposed claims, and Bayesian reasoning alignment before clinical presentation:
- **Included:** Provenance and source-traceability audits, `schemas/finding.schema.json` and `schemas/verdict.schema.json` validation, Checkpoint 1 status enforcement, `T1`–`T6` trust-tier checks, contradiction/duplicate/missingness detection, deterministic verifiers (`KBLinkChecker`, `ConsistencyAndProvenanceChecker`, `LabInterpreterVerifier`), and an isolated optional `OptionalCitationJudge` with exact-span checking.
- **Excluded (Deferred):** Must-not-miss safety escalation (`P1-5`), orchestrator state machine, final diagnostic verdicts, and clinician/patient UI (`P1-6`).

---

## 2. Verification Flow

```mermaid
flowchart LR
    CV["CaseView (via GraphClient.view())"] --> AUDIT["Finding Audits (Provenance, Source, Schema, CP1, T1-T6, Mapping, Conflicts)"]
    CLAIMS["Proposed Claims"] --> DISPATCH["Targeted Deterministic Verifiers"]
    DISPATCH --> KBL["KBLinkChecker (FINDING_DISEASE_LINK)"]
    DISPATCH --> CONS["ConsistencyAndProvenanceChecker (FACT_CONSISTENCY)"]
    DISPATCH --> LAB["LabInterpreterVerifier (LAB_INTERPRETATION)"]
    DISPATCH -. optional, non-deterministic .-> LLM["OptionalCitationJudge (Span Guard + Deterministic Wins)"]
    KBL --> VSCHEMA["VerdictSchemaValidator (schemas/verdict.schema.json)"]
    CONS --> VSCHEMA
    LAB --> VSCHEMA
    LLM --> VSCHEMA
    AUDIT --> ALIGN["Bayesian Alignment Cross-Check"]
    VSCHEMA --> REPORT["EvidenceVerificationReport (is_final_diagnostic_verdict=False)"]
    ALIGN --> REPORT
```

---

## 3. Module Architecture (`src/verifiers/`)

| File | Responsibility |
|---|---|
| [`models.py`](../src/verifiers/models.py) | `Claim`, `ClaimType`, `Citation`, `Verdict`, `VerdictResult`, `UnverifiableReason`, `EvidenceVerificationOutcome`, `FindingVerificationRecord`, `EvidenceVerificationReport` |
| [`base.py`](../src/verifiers/base.py) | `Verifier` Protocol (`docs/INTERFACES.md` §8.2) + `VerdictSchemaValidator` enforcing `schemas/verdict.schema.json` |
| [`kb_link_checker.py`](../src/verifiers/kb_link_checker.py) | Deterministic `FINDING_DISEASE_LINK` checker verifying Checkpoint 1, `T1`–`T5`, KB approval, non-null LRs, and LR direction agreement |
| [`consistency_checker.py`](../src/verifiers/consistency_checker.py) | Deterministic `FACT_CONSISTENCY` checker validating provenance, JSON Schema, Checkpoint 1, and contradiction detection |
| [`lab_interpreter.py`](../src/verifiers/lab_interpreter.py) | Deterministic `LAB_INTERPRETATION` checker validating numeric plausibility, reference intervals, and recorded interpretation consistency |
| [`optional_llm_judge.py`](../src/verifiers/optional_llm_judge.py) | Optional, isolated `OptionalCitationJudge` (`UNVERIFIABLE(tool_unavailable)` when disabled; enforces character-exact quote span check) |
| [`engine.py`](../src/verifiers/engine.py) | `EvidenceVerificationEngine` producing `EvidenceVerificationReport` and validating alignment with `BayesianConditionResult` / `BayesianCohortResult` |
| [`__init__.py`](../src/verifiers/__init__.py) | Public package exports |

---

## 4. Non-Escalation & Safety Guarantees

1. **No Silent Approval:** `clinically_approved=False` is never promoted to `True`. Unapproved KB entries return `UNVERIFIABLE` in `KBLinkChecker`.
2. **Deterministic Priority:** If deterministic verifiers and `OptionalCitationJudge` both run on a claim, deterministic verdicts always win (`docs/08-verification.md` §4).
3. **Observed vs Label Isolation:** Every `FindingVerificationRecord` enforces `is_observed_finding=True` and `is_reference_label=False`.
4. **Read-Only Graph Access:** `verify_from_graph()` calls only `graph_client.view()`, preserving `GraphClient("verifiers", ...)` write restrictions.
