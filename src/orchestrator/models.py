"""Pydantic models, states, and audit contracts for the MedAgents Orchestrator (P1-5)."""

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.common.errors import MedAgentsError
from src.common.models import Checkpoint1Report, IngestedRecord, PatientContext
from src.reasoning.models import BayesianCohortResult, NormalizationMode
from src.safety.models import SafetyEngineReport
from src.verifiers.models import Claim, EvidenceVerificationReport


class InvalidStateTransitionError(MedAgentsError):
    """Raised when an unauthorized or out-of-order orchestrator state transition is attempted."""


class OrchestratorState(str, Enum):
    """Deterministic states of the MedAgents clinical decision-support orchestrator."""

    INTAKE = "INTAKE"
    INGEST_AND_CHECKPOINT_1 = "INGEST_AND_CHECKPOINT_1"
    CONFIRM_PAUSE = "CONFIRM_PAUSE"
    UPDATE_GRAPH = "UPDATE_GRAPH"
    VERIFY = "VERIFY"
    SCORE = "SCORE"
    SAFETY_CHECK = "SAFETY_CHECK"
    ESCALATE = "ESCALATE"
    PREPARE_OUTPUT = "PREPARE_OUTPUT"
    AWAITING_CLINICIAN_REVIEW = "AWAITING_CLINICIAN_REVIEW"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


TERMINAL_STATES: frozenset[OrchestratorState] = frozenset(
    {
        OrchestratorState.AWAITING_CLINICIAN_REVIEW,
        OrchestratorState.INSUFFICIENT_EVIDENCE,
        OrchestratorState.REJECTED,
        OrchestratorState.FAILED,
    }
)


class PatientInputPayload(BaseModel):
    """Structured encounter input bundle submitted to the orchestrator."""

    model_config = ConfigDict(extra="forbid")

    encounter_id: str
    patient_id: str
    context: PatientContext = Field(default_factory=PatientContext)
    csv_files: list[Path] = Field(default_factory=list)
    json_files: list[Path] = Field(default_factory=list)
    fhir_bundle_dict: dict[str, Any] | None = None
    pre_ingested_records: list[IngestedRecord] | None = None
    pre_checkpoint_report: Checkpoint1Report | None = None
    claims: list[Claim] = Field(default_factory=list)
    condition_identifiers: list[str] | None = None
    illness_day: int | None = None
    normalization_mode: NormalizationMode = NormalizationMode.NONE
    pause_for_checkpoint_1_confirmation: bool = False
    persist_graph_artifacts: bool = False


class OrchestratorAuditEvent(BaseModel):
    """Immutable audit record emitted on every orchestrator transition or retry."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    run_id: str
    encounter_id: str
    at: datetime
    from_state: OrchestratorState
    to_state: OrchestratorState
    attempt: int = Field(default=1, ge=1)
    action: str
    status: Literal["OK", "RETRY", "PAUSED", "BLOCKED", "ESCALATED", "FAILED"]
    details: str
    versions: dict[str, str] = Field(default_factory=dict)


class ClinicianReviewBundle(BaseModel):
    """Clinician-facing decision-support summary (never an autonomous diagnosis or final verdict)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    encounter_id: str
    patient_id: str
    generated_at: datetime
    terminal_state: OrchestratorState
    clinician_review_required: Literal[True] = True
    is_autonomous_diagnosis: Literal[False] = False
    is_final_diagnostic_verdict: Literal[False] = False
    total_findings_in_graph: int = Field(default=0, ge=0)
    confirmed_findings_count: int = Field(default=0, ge=0)
    unconfirmed_or_missing_count: int = Field(default=0, ge=0)
    verification_report: EvidenceVerificationReport | None = None
    bayesian_results: BayesianCohortResult | None = None
    safety_report: SafetyEngineReport | None = None
    escalation_alerts: list[str] = Field(default_factory=list)
    insufficient_evidence_reasons: list[str] = Field(default_factory=list)
    uncertainty_and_limitations: list[str] = Field(default_factory=list)
    contains_unapproved_evidence: bool = False
    versions: dict[str, str] = Field(default_factory=dict)


class OrchestratorRun(BaseModel):
    """Persistent state snapshot of one orchestrated encounter run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    encounter_id: str
    patient_id: str
    state: OrchestratorState = OrchestratorState.INTAKE
    attempt_counts: dict[str, int] = Field(default_factory=dict)
    max_retries: int = Field(default=2, ge=0)
    paused_reason: str | None = None
    versions: dict[str, str] = Field(default_factory=dict)
    audit_trail: list[OrchestratorAuditEvent] = Field(default_factory=list)
    ingested_records: list[IngestedRecord] = Field(default_factory=list)
    passed_records: list[IngestedRecord] = Field(default_factory=list)
    checkpoint_report: Checkpoint1Report | None = None
    verification_report: EvidenceVerificationReport | None = None
    bayesian_results: BayesianCohortResult | None = None
    safety_report: SafetyEngineReport | None = None
    clinician_bundle: ClinicianReviewBundle | None = None
    error_message: str | None = None
    started_at: datetime
    updated_at: datetime
