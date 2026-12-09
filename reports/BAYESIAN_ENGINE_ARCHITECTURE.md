# MedAgents Bayesian Reasoning Engine Architecture (P1-3)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Package:** [`src/reasoning/`](../src/reasoning)  
**Aligned Specifications:** [`docs/07-reasoning-and-scoring.md`](../docs/07-reasoning-and-scoring.md), [`docs/05-knowledge-base.md`](../docs/05-knowledge-base.md), [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`schemas/likelihood-ratio.schema.json`](../schemas/likelihood-ratio.schema.json)

---

## 1. Design Principle & Scope Boundaries

The Bayesian Reasoning Engine implements deterministic **math over generative text**:
- **Included:** Read-only KB loading (`kb/` or synthetic fixtures), strict Checkpoint 1 and T1–T5 evidence gating, log-odds Bayes updates, correlated-finding group deduplication, null-LR/missing-prior `INSUFFICIENT_EVIDENCE` reporting, applicability caveats (Indian vs non-India, OPD/ED vs inpatient, illness-day window), and optional mutually-exclusive normalization.
- **Excluded (Deferred):** Must-not-miss safety escalation, deterministic/LLM verifiers (`P1-4`), candidate proposer (`A3`), probability calibration (`P2-3`), orchestrator (`P1-5`), autonomous diagnosis, and clinician/patient UI (`P1-6`).

---

## 2. Architecture Flow

```mermaid
flowchart LR
    CG["Case Graph (GraphClient.view() / CaseView)"] --> PART["partition_case_findings() (Checkpoint 1, T1-T5, Contradictions)"]
    KB["Read-Only KnowledgeBase (kb/conditions, LRs, sources, priors)"] --> MATCH["check_lr_eligibility() + assess_applicability()"]
    PART --> MATCH
    MATCH --> DEP["_resolve_dependencies() (Group Combined LR or Strongest Single LR)"]
    DEP --> MATH["Log-Odds Bayes Updater (_run_sequential_log_odds + Sigmoid)"]
    MATH --> OUT["BayesianConditionResult / BayesianCohortResult (Trace, Excluded, Limitations, is_diagnostic_verdict=False)"]
```

---

## 3. Module Architecture (`src/reasoning/`)

| File | Responsibility |
|---|---|
| [`models.py`](../src/reasoning/models.py) | Pydantic v2 KB tables (`ConditionDefinition`, `PriorEntry`, `KBLikelihoodRatio`, `SourceMetadata`) and structured outputs (`BayesianConditionResult`, `BayesianCohortResult`, `CalculationStep`, `UsedEvidenceItem`, `ExcludedEvidenceItem`, `SourceCitationSummary`, `ReasoningStatus`, `NormalizationMode`, `ExclusionReason`) |
| [`bayes.py`](../src/reasoning/bayes.py) | Numerically stable probability/odds math (`prob_to_odds`, `prob_to_log_odds`, branch-safe `log_odds_to_prob`, `log_odds_to_odds`, `clip_lr`, `normalize_posteriors`) |
| [`kb.py`](../src/reasoning/kb.py) | Read-only `KnowledgeBase` loader validating [`schemas/likelihood-ratio.schema.json`](../schemas/likelihood-ratio.schema.json), joining study metadata & source registry, and never inventing priors |
| [`matcher.py`](../src/reasoning/matcher.py) | Evidence eligibility filtering (`T1`–`T5` vs `T6`, Checkpoint 1, unresolved contradictions, duplicate concepts, null LRs, unapproved KB entries, illness-day windows, direction disagreement, and India/OPD applicability) |
| [`engine.py`](../src/reasoning/engine.py) | `BayesianReasoningEngine` (`evaluate_from_graph`, `evaluate_condition`, `evaluate_conditions`, sequential multi-round update continuation) |
| [`__init__.py`](../src/reasoning/__init__.py) | Public module exports |

---

## 4. Mathematical Formulation & Numerical Stability

For any condition $H$ with clinically eligible prior $p_0 \in (0, 1)$:

1. **Prior Log-Odds:**
   $$\ell_0 = \ln(p_0) - \ln(1 - p_0), \quad \text{prior\_odds} = \frac{p_0}{1 - p_0}$$
2. **Sequential Log-Odds Updating across $k$ dependency-resolved evidence units:**
   $$\ell_k = \ell_{k-1} + \ln(\text{LR}_{\text{eff}, k})$$
3. **Branch-Stable Posterior Probability (`log_odds_to_prob`):**
   - When $\ell \ge 0$: $p = \frac{1}{1 + e^{-\ell}}$ (bounded at $1.0$ cleanly if $\ell > 700$)
   - When $\ell < 0$: $p = \frac{e^{\ell}}{1 + e^{\ell}}$ (bounded at $0.0$ cleanly if $\ell < -700$)
4. **Probability Normalization:**
   - Default `NormalizationMode.NONE`: independent binary posteriors ($P(H_i \mid E)$ vs $\neg H_i$), allowing co-existing fever causes (`docs/07` §B7).
   - Optional `NormalizationMode.MUTUALLY_EXCLUSIVE`: normalizes scored posteriors $\tilde{p}_i = \frac{p_i}{\sum_j p_j}$ (`sum == 1.0`), preserving unscored `INSUFFICIENT_EVIDENCE` conditions outside the sum.
