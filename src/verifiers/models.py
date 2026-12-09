"""Verification models and Verdict JSON Schema alignment for MedAgents (P1-4)."""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.common.models import Citation, Claim, Verdict
from src.common.types import (
    ClaimType,
    MappingStatus,
    ReviewStatus,
    TrustTier,
    UnverifiableReason,
    ValidationStatus,
    VerdictResult,
)

__all__ = [
    "Citation",
    "Claim",
    "ClaimType",
    "EvidenceVerificationOutcome",
    "EvidenceVerificationReport",
    "FindingVerificationRecord",
    "UnverifiableReason",
    "Verdict",
    "VerdictResult",
]


class EvidenceVerificationOutcome(str, Enum):
    """Explicit verification classification for Case Graph findings."""

    VERIFIED = "VERIFIED"
    VERIFIED_WITH_CAVEATS = "VERIFIED_WITH_CAVEATS"
    UNVERIFIED = "UNVERIFIED"
    CONTRADICTED = "CONTRADICTED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"


class FindingVerificationRecord(BaseModel):
    """Audit outcome for one Case Graph FindingNode."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str
    outcome: EvidenceVerificationOutcome
    trust_tier: TrustTier
    checkpoint1_status: ValidationStatus
    mapping_status: MappingStatus
    review_status: ReviewStatus
    clinically_approved: bool
    is_observed_finding: Literal[True] = True
    is_reference_label: Literal[False] = False
    provenance_valid: bool
    source_traceable: bool
    schema_valid: bool
    issues: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    uncertainty_flags: list[str] = Field(default_factory=list)
    verified_at: datetime


class EvidenceVerificationReport(BaseModel):
    """Structured case-level evidence verification report (never a final diagnostic verdict)."""

    model_config = ConfigDict(extra="forbid")

    encounter_id: str
    verifier_engine_version: str
    evaluated_at: datetime
    finding_audits: list[FindingVerificationRecord] = Field(default_factory=list)
    claim_verdicts: list[Verdict] = Field(default_factory=list)
    verified_finding_ids: list[str] = Field(default_factory=list)
    caveated_finding_ids: list[str] = Field(default_factory=list)
    unverified_finding_ids: list[str] = Field(default_factory=list)
    contradicted_finding_ids: list[str] = Field(default_factory=list)
    duplicate_finding_ids: list[str] = Field(default_factory=list)
    rejected_finding_ids: list[str] = Field(default_factory=list)
    missing_findings: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    bayesian_alignment_issues: list[str] = Field(default_factory=list)
    contains_unapproved_evidence: bool = False
    is_final_diagnostic_verdict: Literal[False] = False
