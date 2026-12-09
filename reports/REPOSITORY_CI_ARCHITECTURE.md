# MedAgents Repository & Continuous Integration Architecture (P0-1)

**Project:** Agentic Differential Diagnosis System (`Medagents`)  
**Configuration Files:** [`pyproject.toml`](../pyproject.toml), [`.gitignore`](../.gitignore), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)

---

## 1. Scope & Design Principles

- **Included (`P0-1`):** Repository `.gitignore`, Ruff lint & exclusion configuration in `pyproject.toml`, local Ruff verification, and GitHub Actions CI workflow (`.github/workflows/ci.yml`) running Ruff + full `pytest` on pushes and pull requests.
- **Excluded:** Downstream modules (`src/planner/`, `src/api/`, `ui/`, `P2-1` proposer), database provisioning (`P0-3`), and clinical KB sign-off (`P0-4`).

---

## 2. CI Pipeline Flow

```mermaid
flowchart LR
    TRIG["Push / Pull Request (main, master)"] --> CHECKOUT["actions/checkout@v4"]
    CHECKOUT --> PY["actions/setup-python@v5 (Python 3.12 + pip cache)"]
    PY --> INSTALL["pip install -e '.[dev]'"]
    INSTALL --> RUFF["python -m ruff check ."]
    RUFF --> PYTEST["python -m pytest -v --junitxml=junit-report.xml"]
    PYTEST --> SUMMARY["GitHub Step Summary + JUnit XML Artifact Upload"]
```
