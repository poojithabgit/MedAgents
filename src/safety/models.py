"""Pydantic models for the MedAgents Must-Not-Miss Clinical Safety Engine (P1-5)."""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.common.types import Assertion, TrustTier


class SafetyAssessmentStatus(str, Enum):
    """Explicit safety assessment status per must-not-miss condition."""

    ESCALATE_IMMEDIATELY = "ESCALATE_IMMEDIATELY"
    ACTIVE_MONITOR_MISSING_DATA = "ACTIVE_MONITOR_MISSING_DATA"
    NO_RED_FLAGS_NOT_RULED_OUT = "NO_RED_FLAGS_NOT_RULED_OUT"
    UNRESOLVED_UNAPPROVED_RULES = "UNRESOLVED_UNAPPROVED_RULES"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class RedFlagRule(BaseModel):
    """One documented deterministic warning-sign rule tied to kb/must_not_miss/acute_fever.yaml."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    description: str
    concept_codes: list[str] = Field(default_factory=list)
    numeric_op: Literal["lt", "lte", "gt", "gte"] | None = None
    numeric_threshold: float | None = None
    unit_hint: str | None = None
    derived_metric: Literal["pulse_pressure_lte_20"] | None = None
    source_ids: list[str] = Field(default_factory=list)


class MustNotMissConditionRule(BaseModel):
    """One must-not-miss condition specification loaded from KB or synthetic test fixture."""

    model_config = ConfigDict(extra="forbid")

    condition_id: str
    name: str
    snomed_code: str
    icd10_code: str | None = None
    why_dangerous: str
    red_flag_descriptions: list[str] = Field(default_factory=list)
    deterministic_rules: list[RedFlagRule] = Field(default_factory=list)
    rule_out_criteria: list[str] = Field(default_factory=list)
    immediate_workup: list[str] = Field(default_factory=list)
    alert_threshold_p_calibrated: float | None = Field(default=None, ge=0.0, le=1.0)
    alert_threshold_note: str | None = None
    escalation_action: str
    sources: list[str] = Field(default_factory=list)
    review_status: str = "NEEDS_CLINICAL_REVIEW"
    clinically_approved: bool = False


class TriggeredSignal(BaseModel):
    """Traceable finding match against a must-not-miss red-flag rule."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    description: str
    finding_ids: list[str]
    assertion: Assertion
    trust_tier: TrustTier
    observed_value: float | str | bool | None = None
    unit: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    provenance_refs: list[str] = Field(default_factory=list)
    clinically_approved_finding: bool = False


class MissingSafetyItem(BaseModel):
    """Explicitly missing or unknown safety assessment item (never treated as absent)."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    description: str
    reason: Literal["NOT_ASSESSED", "UNKNOWN_ASSERTION", "MISSING_VALUE", "MISSING_PARTIAL_METRIC"]


class MustNotMissAssessment(BaseModel):
    """Safety evaluation result for one must-not-miss condition."""

    model_config = ConfigDict(extra="forbid")

    condition_id: str
    name: str
    snomed_code: str
    status: SafetyAssessmentStatus
    escalation_required: bool
    escalation_action: str | None = None
    escalation_reasons: list[str] = Field(default_factory=list)
    positive_red_flags: list[TriggeredSignal] = Field(default_factory=list)
    absent_red_flags: list[TriggeredSignal] = Field(default_factory=list)
    unverified_or_t6_signals: list[TriggeredSignal] = Field(default_factory=list)
    contradictory_signals: list[TriggeredSignal] = Field(default_factory=list)
    missing_safety_items: list[MissingSafetyItem] = Field(default_factory=list)
    bayesian_posterior_observed: float | None = None
    threshold_status: Literal["AVAILABLE", "UNAVAILABLE"] = "UNAVAILABLE"
    alert_threshold_p_calibrated: float | None = None
    threshold_crossed: bool | None = None
    highest_other_bayesian_condition: str | None = None
    highest_other_bayesian_posterior: float | None = None
    suppressed_by_bayesian_ranking: Literal[False] = False
    immediate_workup: list[str] = Field(default_factory=list)
    rule_out_criteria: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    review_status: str
    clinically_approved_rule: bool
    limitations: list[str] = Field(default_factory=list)


class SafetyEngineReport(BaseModel):
    """Encounter-level Must-Not-Miss safety report (advisory only; never autonomous diagnosis)."""

    model_config = ConfigDict(extra="forbid")

    encounter_id: str
    engine_version: str
    kb_version: str
    evaluated_at: datetime
    any_escalation_required: bool
    escalated_conditions: list[str] = Field(default_factory=list)
    unresolved_unapproved_conditions: list[str] = Field(default_factory=list)
    assessments: dict[str, MustNotMissAssessment] = Field(default_factory=dict)
    clinician_decision_required: Literal[True] = True
    is_autonomous_diagnosis: Literal[False] = False
    is_final_diagnostic_verdict: Literal[False] = False
    advisory_notice: str = (
        "Clinician-supervised CDSS safety assessment only. Does not autonomously diagnose, "
        "rule out emergencies without clinician confirmation, or replace clinical judgement."
    )
