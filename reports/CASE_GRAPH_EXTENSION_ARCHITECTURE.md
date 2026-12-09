# MedAgents Case Graph Schema & Persistence Extension Architecture (P0-2 / P1-2)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Packages:** [`schemas/claim.schema.json`](../schemas/claim.schema.json), [`src/common/`](../src/common), [`src/graph/`](../src/graph)  
**Aligned Specifications:** [`docs/INTERFACES.md`](../docs/INTERFACES.md), [`docs/04-case-graph.md`](../docs/04-case-graph.md), [`schemas/hypothesis.schema.json`](../schemas/hypothesis.schema.json), [`schemas/verdict.schema.json`](../schemas/verdict.schema.json)

---

## 1. Scope & Design Boundaries

- **Included:** `schemas/claim.schema.json`, canonical `Hypothesis` / `Claim` / `Verdict` / `Band` / `HypothesisStatus` domain models in `src/common/`, schema-validated Case Graph persistence for `Hypothesis`, `Claim`, and `Verdict`, component-scoped write permission enforcement, encounter-level referential integrity, optimistic concurrency (`update_scores`), lifecycle transition enforcement (`set_hypothesis_status`), event-log replay (`reconstruct_view()`), and opt-in orchestrator persistence (`persist_graph_artifacts`).
- **Excluded (Deferred):** `src/planner/`, `src/api/`, `ui/`, candidate proposer (`P2-1`), and dedicated PostgreSQL server provisioning (`P0-3`).

---

## 2. Extended Case Graph Persistence Flow

```mermaid
flowchart LR
    KB["kb_lookup / proposer"] -->|"add_hypothesis (hypothesis.schema.json)"| STORE["SQLiteCaseGraphStore (nodes + events)"]
    PROP["proposer"] -->|"add_claim (claim.schema.json + finding/hyp FK check)"| STORE
    VER["verifiers"] -->|"add_verdict (verdict.schema.json + claim FK check)"| STORE
    SCORER["scorer"] -->|"update_scores (expected_version + verdict FK check)"| STORE
    CLIN["clinician"] -->|"set_hypothesis_status (active -> terminal only)"| STORE
    STORE -->|"load_view() / reconstruct_view()"| VIEW["CaseView (hypotheses, claims, verdicts, verdict_for, top_hypotheses)"]
```
