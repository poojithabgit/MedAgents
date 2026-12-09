# MedAgents Must-Not-Miss Clinical Safety Architecture (P1-5)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Package:** [`src/safety/`](../src/safety)  
**Aligned Specifications:** [`kb/must_not_miss/acute_fever.yaml`](../kb/must_not_miss/acute_fever.yaml), [`docs/07-reasoning-and-scoring.md`](../docs/07-reasoning-and-scoring.md), [`docs/08-verification.md`](../docs/08-verification.md), [`docs/09-orchestrator.md`](../docs/09-orchestrator.md)

---

## 1. Safety Principle & Scope Boundaries

In accordance with MedAgents Architecture Rule **P5** (*"Dangerous diagnoses are never dropped until explicitly ruled out"*):
- **Included:** Deterministic evaluation of all 4 acute fever Must-Not-Miss conditions (`mnm-sepsis`, `mnm-meningitis`, `mnm-severe-malaria`, `mnm-severe-dengue`), positive/negative/unknown/missing/contradictory/unverified signal separation, non-invention of thresholds, independent escalation from Bayesian ranking, and clinician advisory governance.
- **Excluded (Deferred):** Orchestrator loop (`P1-5`/`src/orchestrator/`), final diagnostic verdicts, and clinician/patient UI (`P1-6`).

---

## 2. Safety Evaluation Flow

```mermaid
flowchart LR
    CG["CaseView (GraphClient.view())"] --> ENGINE["MustNotMissSafetyEngine"]
    VER["Optional EvidenceVerificationReport"] --> ENGINE
    KB["MustNotMissRuleSet (kb/must_not_miss/acute_fever.yaml)"] --> ENGINE
    BAYES["Optional BayesianCohortResult (Context Only — Never Suppresses)"] --> ENGINE
    ENGINE --> POS["Confirmed Positive Red Flags -> ESCALATE_IMMEDIATELY"]
    ENGINE --> MISS["Unknown / Missing / Contradictory -> ACTIVE_MONITOR_MISSING_DATA"]
    ENGINE --> UNAPP["Unapproved KB Rules -> UNRESOLVED_UNAPPROVED_RULES"]
    POS --> REPORT["SafetyEngineReport (clinician_decision_required=True, is_autonomous_diagnosis=False)"]
    MISS --> REPORT
    UNAPP --> REPORT
```

---

## 3. Module Breakdown (`src/safety/`)

| File | Responsibility |
|---|---|
| [`models.py`](../src/safety/models.py) | `SafetyAssessmentStatus`, `RedFlagRule`, `MustNotMissConditionRule`, `TriggeredSignal`, `MissingSafetyItem`, `MustNotMissAssessment`, `SafetyEngineReport` (`clinician_decision_required=True`, `is_autonomous_diagnosis=False`, `is_final_diagnostic_verdict=False`) |
| [`kb_rules.py`](../src/safety/kb_rules.py) | Read-only `MustNotMissRuleSet.load()` reading `kb/must_not_miss/acute_fever.yaml` and mapping only documented thresholds (`SBP < 90`, `RR >= 22`, `SpO2 < 92%`, `lactate >= 2.0`, `GCS < 15 / < 11`, `SBP < 80`, `Hb < 7`, `glucose < 40`, `Cr > 3`, `bilirubin > 3`, `hepatomegaly > 2 cm`, `pulse pressure <= 20 mmHg`, `AST/ALT >= 1000 U/L`) |
| [`engine.py`](../src/safety/engine.py) | `MustNotMissSafetyEngine` (`evaluate_from_graph`, `evaluate_case`) separating positive, negative, unknown, missing, `T6`/unverified, and contradictory signals without modifying Case Graph or inventing thresholds |
| [`__init__.py`](../src/safety/__init__.py) | Public package exports |
