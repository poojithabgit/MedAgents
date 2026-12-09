"""Schema and safety invariant checks prior to Case Graph persistence."""

import json
from pathlib import Path
from typing import Any

import jsonschema

from src.common.errors import InvalidGraphInputError, SchemaValidationError
from src.common.models import Claim, Finding, Hypothesis, PatientContext, Verdict
from src.common.types import HypothesisStatus

_SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"
_DEFAULT_FINDING_SCHEMA = _SCHEMAS_DIR / "finding.schema.json"
_DEFAULT_HYPOTHESIS_SCHEMA = _SCHEMAS_DIR / "hypothesis.schema.json"
_DEFAULT_CLAIM_SCHEMA = _SCHEMAS_DIR / "claim.schema.json"
_DEFAULT_VERDICT_SCHEMA = _SCHEMAS_DIR / "verdict.schema.json"

_TERMINAL_HYPOTHESIS_STATUSES = frozenset(
    {
        HypothesisStatus.RULED_OUT,
        HypothesisStatus.CONFIRMED_BY_CLINICIAN,
        HypothesisStatus.REJECTED_BY_CLINICIAN,
    }
)


class GraphSchemaValidator:
    """Validates Finding, Hypothesis, Claim, and Verdict nodes against JSON Schemas."""

    def __init__(
        self,
        finding_schema_path: Path | str | None = None,
        *,
        hypothesis_schema_path: Path | str | None = None,
        claim_schema_path: Path | str | None = None,
        verdict_schema_path: Path | str | None = None,
    ) -> None:
        self._finding_schema = self._load_schema(
            Path(finding_schema_path) if finding_schema_path else _DEFAULT_FINDING_SCHEMA,
            "Finding",
        )
        self._hypothesis_schema = self._load_schema(
            Path(hypothesis_schema_path) if hypothesis_schema_path else _DEFAULT_HYPOTHESIS_SCHEMA,
            "Hypothesis",
        )
        self._claim_schema = self._load_schema(
            Path(claim_schema_path) if claim_schema_path else _DEFAULT_CLAIM_SCHEMA,
            "Claim",
        )
        self._verdict_schema = self._load_schema(
            Path(verdict_schema_path) if verdict_schema_path else _DEFAULT_VERDICT_SCHEMA,
            "Verdict",
        )

    @staticmethod
    def _load_schema(path: Path, label: str) -> dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Missing {label} JSON Schema at: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _validate_instance(payload: dict[str, Any], schema: dict[str, Any], label: str) -> None:
        try:
            jsonschema.validate(instance=payload, schema=schema)
        except jsonschema.ValidationError as exc:
            loc = ".".join(str(p) for p in exc.path) or "<root>"
            raise SchemaValidationError(
                f"{label} failed schema validation at '{loc}': {exc.message}"
            ) from exc

    def validate_finding(self, finding: Finding) -> None:
        """Validate a Finding Pydantic model against schemas/finding.schema.json."""
        self._validate_instance(
            finding.to_schema_dict(),
            self._finding_schema,
            f"Finding '{finding.id}'",
        )

        if (
            finding.provenance.char_start is not None
            and finding.provenance.char_end is not None
            and finding.provenance.char_end < finding.provenance.char_start
        ):
            raise SchemaValidationError(
                f"Finding '{finding.id}' has invalid span: char_end < char_start."
            )

    def validate_hypothesis(self, hypothesis: Hypothesis) -> None:
        """Validate a Hypothesis Pydantic model against schemas/hypothesis.schema.json."""
        self._validate_instance(
            hypothesis.to_schema_dict(),
            self._hypothesis_schema,
            f"Hypothesis '{hypothesis.id}'",
        )

    def validate_claim(self, claim: Claim) -> None:
        """Validate a Claim Pydantic model against schemas/claim.schema.json."""
        self._validate_instance(
            claim.to_schema_dict(),
            self._claim_schema,
            f"Claim '{claim.claim_id}'",
        )

    def validate_verdict(self, verdict: Verdict) -> None:
        """Validate a Verdict Pydantic model against schemas/verdict.schema.json."""
        self._validate_instance(
            verdict.to_schema_dict(),
            self._verdict_schema,
            f"Verdict '{verdict.verdict_id}'",
        )

    @staticmethod
    def validate_hypothesis_status_transition(
        current_status: HypothesisStatus,
        new_status: HypothesisStatus,
        reason: str,
    ) -> None:
        """Enforce lifecycle transitions: only ACTIVE hypotheses may transition to terminal states."""
        if not reason or not reason.strip():
            raise InvalidGraphInputError("Hypothesis status change requires a non-empty reason.")
        if current_status in _TERMINAL_HYPOTHESIS_STATUSES:
            raise InvalidGraphInputError(
                f"Unauthorized hypothesis status transition from terminal '{current_status.value}' "
                f"to '{new_status.value}'."
            )
        if new_status == current_status:
            raise InvalidGraphInputError(
                f"Hypothesis is already in status '{current_status.value}'."
            )

    @staticmethod
    def validate_patient_context(context: PatientContext, *, enforce_adult: bool = True) -> None:
        """Validate patient context age bounds without inventing missing attributes."""
        if context.age_years is not None and enforce_adult and context.age_years < 18:
            raise SchemaValidationError(
                f"PatientContext age_years={context.age_years} violates adult-only scope (>= 18)."
            )
