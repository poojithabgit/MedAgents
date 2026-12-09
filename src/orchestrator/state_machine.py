"""Deterministic state transition table and run-snapshot persistence."""

import json
import sqlite3
from pathlib import Path

from src.orchestrator.models import (
    TERMINAL_STATES,
    InvalidStateTransitionError,
    OrchestratorRun,
    OrchestratorState,
)

# Strict permitted transitions enforcing Checkpoint 1, verification, Bayesian, and safety gates.
ALLOWED_TRANSITIONS: dict[OrchestratorState, frozenset[OrchestratorState]] = {
    OrchestratorState.INTAKE: frozenset(
        {
            OrchestratorState.INGEST_AND_CHECKPOINT_1,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.INGEST_AND_CHECKPOINT_1: frozenset(
        {
            OrchestratorState.CONFIRM_PAUSE,
            OrchestratorState.UPDATE_GRAPH,
            OrchestratorState.REJECTED,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.CONFIRM_PAUSE: frozenset(
        {
            OrchestratorState.UPDATE_GRAPH,
            OrchestratorState.REJECTED,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.UPDATE_GRAPH: frozenset(
        {
            OrchestratorState.VERIFY,
            OrchestratorState.INSUFFICIENT_EVIDENCE,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.VERIFY: frozenset(
        {
            OrchestratorState.SCORE,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.SCORE: frozenset(
        {
            OrchestratorState.SAFETY_CHECK,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.SAFETY_CHECK: frozenset(
        {
            OrchestratorState.ESCALATE,
            OrchestratorState.PREPARE_OUTPUT,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.ESCALATE: frozenset(
        {
            OrchestratorState.PREPARE_OUTPUT,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.PREPARE_OUTPUT: frozenset(
        {
            OrchestratorState.AWAITING_CLINICIAN_REVIEW,
            OrchestratorState.INSUFFICIENT_EVIDENCE,
            OrchestratorState.FAILED,
        }
    ),
    OrchestratorState.AWAITING_CLINICIAN_REVIEW: frozenset(),
    OrchestratorState.INSUFFICIENT_EVIDENCE: frozenset(),
    OrchestratorState.REJECTED: frozenset(),
    OrchestratorState.FAILED: frozenset(),
}


def validate_transition(from_state: OrchestratorState, to_state: OrchestratorState) -> None:
    """Enforce permitted deterministic state transitions, raising InvalidStateTransitionError."""
    if from_state in TERMINAL_STATES:
        raise InvalidStateTransitionError(
            f"Cannot transition out of terminal state '{from_state.value}' to '{to_state.value}'."
        )
    allowed = ALLOWED_TRANSITIONS.get(from_state, frozenset())
    if to_state not in allowed:
        raise InvalidStateTransitionError(
            f"Unauthorized orchestrator state transition: '{from_state.value}' -> '{to_state.value}'."
        )


class OrchestratorRunStore:
    """SQLite-backed state store persisting OrchestratorRun snapshots after every transition."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orchestrator_runs (
                run_id TEXT PRIMARY KEY,
                encounter_id TEXT NOT NULL,
                state TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                data_json TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def save(self, run: OrchestratorRun) -> None:
        """Persist or update the latest run snapshot atomically."""
        payload = run.model_dump(mode="json")
        self._conn.execute(
            """
            INSERT INTO orchestrator_runs (run_id, encounter_id, state, updated_at, data_json)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                state = excluded.state,
                updated_at = excluded.updated_at,
                data_json = excluded.data_json;
            """,
            (
                run.run_id,
                run.encounter_id,
                run.state.value,
                run.updated_at.isoformat(),
                json.dumps(payload, sort_keys=True),
            ),
        )
        self._conn.commit()

    def load(self, run_id: str) -> OrchestratorRun | None:
        """Reload a persisted run snapshot for audit or pause/resume."""
        row = self._conn.execute(
            "SELECT data_json FROM orchestrator_runs WHERE run_id = ?;",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        return OrchestratorRun.model_validate(json.loads(str(row[0])))

    def close(self) -> None:
        self._conn.close()
