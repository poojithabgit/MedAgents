"""Shared enums and type definitions across MedAgents components."""

from enum import Enum


class TrustTier(str, Enum):
    """Evidence and observation trust tiers aligned with MedAgents architecture."""

    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    T6 = "T6"


class Assertion(str, Enum):
    """Clinical assertion states aligned with schemas/finding.schema.json."""

    PRESENT = "present"
    ABSENT = "absent"
    POSSIBLE = "possible"
    HISTORICAL = "historical"
    FAMILY = "family"
    UNKNOWN = "unknown"


class ConfirmationStatus(str, Enum):
    """Clinician confirmation states aligned with schemas/finding.schema.json."""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    EDITED = "edited"
    REJECTED = "rejected"


class FindingKind(str, Enum):
    """Clinical finding categories aligned with schemas/finding.schema.json."""

    SYMPTOM = "symptom"
    SIGN = "sign"
    VITAL = "vital"
    LAB = "lab"
    EXPOSURE = "exposure"
    HISTORY = "history"
    MEDICATION_EFFECT = "medication_effect"
    IMAGING = "imaging"


class FindingInterpretation(str, Enum):
    """Result interpretation categories aligned with schemas/finding.schema.json."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL_LOW = "critical_low"
    CRITICAL_HIGH = "critical_high"
    ABNORMAL = "abnormal"
    NOT_APPLICABLE = "not_applicable"


class FindingTrend(str, Enum):
    """Temporal trend categories aligned with schemas/finding.schema.json."""

    RISING = "rising"
    FALLING = "falling"
    STABLE = "stable"
    SINGLE_VALUE = "single_value"
    UNKNOWN = "unknown"


class ProvenanceSourceType(str, Enum):
    """Provenance source categories aligned with schemas/finding.schema.json."""

    VITALS_FORM = "vitals_form"
    EXAM_FORM = "exam_form"
    INTAKE_FORM = "intake_form"
    TRANSCRIPT = "transcript"
    CLINICAL_NOTE = "clinical_note"
    LAB_LIS = "lab_lis"
    LAB_PDF = "lab_pdf"
    LAB_PHOTO = "lab_photo"
    EHR_FEED = "ehr_feed"
    PHARMACY = "pharmacy"
    IMAGING_MODEL = "imaging_model"
    RADIOLOGY_REPORT = "radiology_report"


class ExtractionMethod(str, Enum):
    """Extraction methods aligned with schemas/finding.schema.json."""

    FIELD_MAPPING = "field_mapping"
    RULES = "rules"
    LLM = "llm"
    OCR = "ocr"
    ASR = "asr"
    MODEL = "model"


class SourceType(str, Enum):
    """Supported ingestion source and document types."""

    FORM = "form"
    LIS = "lis"
    FHIR = "fhir"
    NOTE = "note"
    TRANSCRIPT = "transcript"
    LAB_PDF = "lab_pdf"
    LAB_PHOTO = "lab_photo"
    CSV = "csv"
    JSON = "json"
    JSONL = "jsonl"
    DDXPLUS = "ddxplus"
    KB = "kb"
    SYNTHEA = "synthea"


class ValidationStatus(str, Enum):
    """Classification outcomes assigned by the ingestion validator and Checkpoint 1."""

    ACCEPTED = "ACCEPTED"
    ACCEPTED_WITH_WARNINGS = "ACCEPTED_WITH_WARNINGS"
    REJECTED = "REJECTED"
    QUARANTINED = "QUARANTINED"


class IssueSeverity(str, Enum):
    """Severity levels for validation diagnostics."""

    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class MappingStatus(str, Enum):
    """Terminology mapping verification status."""

    VERIFIED = "VERIFIED"
    PROVISIONAL = "PROVISIONAL"
    UNMAPPED = "UNMAPPED"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


class ReviewStatus(str, Enum):
    """Clinician governance and KB review states."""

    UNREVIEWED = "UNREVIEWED"
    PENDING_CLINICIAN_REVIEW = "PENDING_CLINICIAN_REVIEW"
    CLINICALLY_APPROVED = "CLINICALLY_APPROVED"
    REJECTED = "REJECTED"
    NEEDS_REVISION = "NEEDS_REVISION"


class Band(str, Enum):
    """Probability band aligned with schemas/hypothesis.schema.json."""

    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    VERY_LOW = "VERY_LOW"
    UNSCORED = "UNSCORED"


class HypothesisStatus(str, Enum):
    """Lifecycle status of a candidate Hypothesis aligned with schemas/hypothesis.schema.json."""

    ACTIVE = "active"
    RULED_OUT = "ruled_out"
    CONFIRMED_BY_CLINICIAN = "confirmed_by_clinician"
    REJECTED_BY_CLINICIAN = "rejected_by_clinician"


class ClaimType(str, Enum):
    """Claim categories from docs/INTERFACES.md §2 and schemas/verdict.schema.json."""

    FINDING_DISEASE_LINK = "FINDING_DISEASE_LINK"
    LAB_INTERPRETATION = "LAB_INTERPRETATION"
    DRUG_CAUSE = "DRUG_CAUSE"
    TEST_SAFETY = "TEST_SAFETY"
    FACT_CONSISTENCY = "FACT_CONSISTENCY"
    IMAGING_FINDING = "IMAGING_FINDING"
    MNM_STATUS = "MNM_STATUS"


class VerdictResult(str, Enum):
    """Deterministic or judge outcome values aligned with schemas/verdict.schema.json."""

    SUPPORT = "SUPPORT"
    REFUTE = "REFUTE"
    UNVERIFIABLE = "UNVERIFIABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class UnverifiableReason(str, Enum):
    """Standardized reasons aligned with schemas/verdict.schema.json."""

    NO_SOURCE_FOUND = "no_source_found"
    TOOL_UNAVAILABLE = "tool_unavailable"
    CONFLICTING_SOURCES = "conflicting_sources"
    JUDGES_DISAGREE = "judges_disagree"
    OUT_OF_SCOPE = "out_of_scope"


class NodeType(str, Enum):
    """Case Graph node types (Case Graph persistence phase)."""

    PATIENT_CASE = "patient_case"
    FINDING = "finding"
    CONCEPT = "concept"
    EVIDENCE = "evidence"
    SOURCE = "source"
    HYPOTHESIS = "hypothesis"
    CLAIM = "claim"
    VERDICT = "verdict"


class EdgeType(str, Enum):
    """Case Graph edge types aligned with docs/04-case-graph.md plus Case Graph links."""

    HAS_FINDING = "has_finding"
    MAPS_TO = "maps_to"
    SUPPORTED_BY = "supported_by"
    CONTRADICTED_BY = "contradicted_by"
    DERIVED_FROM = "derived_from"
    RELATED_TO = "related_to"
    CONTRADICTS = "contradicts"
    SUPPORTS = "supports"
    REFUTES = "refutes"
    VERIFIED_BY = "verified_by"
    DISCRIMINATES = "discriminates"
    RULES_OUT = "rules_out"
    RECOMMENDS = "recommends"


class EventType(str, Enum):
    """Append-only Case Graph event log entry types."""

    CASE_CREATED = "CASE_CREATED"
    FINDING_ADDED = "FINDING_ADDED"
    FINDING_CONFIRMED = "FINDING_CONFIRMED"
    CONCEPT_ADDED = "CONCEPT_ADDED"
    EVIDENCE_ADDED = "EVIDENCE_ADDED"
    SOURCE_ADDED = "SOURCE_ADDED"
    EDGE_ADDED = "EDGE_ADDED"
    HYPOTHESIS_ADDED = "HYPOTHESIS_ADDED"
    HYPOTHESIS_RESCORED = "HYPOTHESIS_RESCORED"
    HYPOTHESIS_STATUS_CHANGED = "HYPOTHESIS_STATUS_CHANGED"
    CLAIM_ADDED = "CLAIM_ADDED"
    VERDICT_ADDED = "VERDICT_ADDED"
