"""Typed exceptions shared across MedAgents modules (docs/INTERFACES.md Section 10)."""


class MedAgentsError(Exception):
    """Base exception for all MedAgents domain errors."""


class SchemaValidationError(MedAgentsError):
    """Raised when input or knowledge-base data fails schema validation."""


class PermissionDenied(MedAgentsError):
    """Raised when a component writes outside its permissions."""


class StaleVersion(MedAgentsError):
    """Raised on optimistic-concurrency mismatch against a graph snapshot."""


class ImplausibleValue(MedAgentsError):
    """Raised when a clinical value or unit falls outside physical/biological bounds."""


class LLMUnavailable(MedAgentsError):
    """Raised when the configured model endpoint is unavailable or times out."""


class LLMInvalidOutput(MedAgentsError):
    """Raised when model output remains invalid after retries."""


class BudgetExceeded(MedAgentsError):
    """Raised when run time or token budget is exhausted."""


class IngestionError(MedAgentsError):
    """Base exception for ingestion-layer operational failures."""


class SourceUnavailableError(IngestionError):
    """Raised when a configured file, archive, or FHIR server cannot be reached."""


class MalformedInputError(IngestionError):
    """Raised when source payload structure cannot be parsed safely."""


class CheckpointFailedError(IngestionError):
    """Raised when strict Checkpoint 1 verification blocks an ingestion batch."""


class CaseGraphError(MedAgentsError):
    """Base exception for Case Graph persistence and referential-integrity errors."""


class DuplicateNodeError(CaseGraphError):
    """Raised when attempting to create a node whose ID or logical key already exists."""


class DuplicateEdgeError(CaseGraphError):
    """Raised when attempting to insert a duplicate typed relationship between the same endpoints."""


class ReferentialIntegrityError(CaseGraphError):
    """Raised on broken links or cross-patient/cross-encounter reference violations."""


class CaseNotFoundError(CaseGraphError):
    """Raised when a requested encounter or patient case does not exist."""


class InvalidGraphInputError(CaseGraphError):
    """Raised when unvalidated/rejected ingestion data or missing provenance reaches the graph."""
