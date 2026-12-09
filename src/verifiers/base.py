"""Verifier protocol (docs/INTERFACES.md §8.2) and Verdict JSON Schema validator."""

import json
from pathlib import Path
from typing import Protocol

import jsonschema

from src.common.errors import SchemaValidationError
from src.common.models import CaseView
from src.reasoning.kb import KnowledgeBase
from src.verifiers.models import Claim, ClaimType, Verdict

_DEFAULT_VERDICT_SCHEMA = (
    Path(__file__).resolve().parents[2] / "schemas" / "verdict.schema.json"
)


class Verifier(Protocol):
    """Protocol implemented by all deterministic and optional LLM verifiers."""

    name: str
    version: str
    deterministic: bool
    handles: frozenset[ClaimType]

    def verify(self, claim: Claim, view: CaseView, kb: KnowledgeBase) -> Verdict:
        """Verify `claim` against `view` and `kb`, returning a schema-valid Verdict."""


class VerdictSchemaValidator:
    """Validates every Verdict against schemas/verdict.schema.json."""

    def __init__(self, schema_path: Path | str | None = None) -> None:
        path = Path(schema_path) if schema_path else _DEFAULT_VERDICT_SCHEMA
        if not path.exists():
            raise FileNotFoundError(f"Missing Verdict JSON Schema at: {path}")
        self._schema = json.loads(path.read_text(encoding="utf-8"))

    def validate(self, verdict: Verdict) -> None:
        """Validate a Verdict object against schemas/verdict.schema.json."""
        try:
            jsonschema.validate(instance=verdict.to_schema_dict(), schema=self._schema)
        except jsonschema.ValidationError as exc:
            loc = ".".join(str(p) for p in exc.path) or "<root>"
            raise SchemaValidationError(
                f"Verdict '{verdict.verdict_id}' failed schemas/verdict.schema.json at '{loc}': {exc.message}"
            ) from exc
