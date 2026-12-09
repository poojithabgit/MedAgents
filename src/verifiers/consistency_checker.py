"""Deterministic Provenance, Consistency, and Contradiction verifier."""

from src.common.clock import IdFactory, SequentialIdFactory
from src.common.models import CaseView
from src.common.types import Assertion, EdgeType, ValidationStatus
from src.graph.schema_validation import GraphSchemaValidator
from src.reasoning.kb import KnowledgeBase
from src.verifiers.models import Claim, ClaimType, UnverifiableReason, Verdict, VerdictResult


class ConsistencyAndProvenanceChecker:
    """Deterministic verifier validating FACT_CONSISTENCY, provenance, spans, and conflicts."""

    name: str = "consistency-provenance-checker"
    version: str = "0.1.0"
    deterministic: bool = True
    handles: frozenset[ClaimType] = frozenset({ClaimType.FACT_CONSISTENCY})

    def __init__(
        self,
        *,
        id_factory: IdFactory | None = None,
        schema_validator: GraphSchemaValidator | None = None,
    ) -> None:
        self._id_factory = id_factory or SequentialIdFactory()
        self._schema_validator = schema_validator or GraphSchemaValidator()

    @property
    def verifier_id(self) -> str:
        return f"{self.name}@{self.version}"

    def verify(self, claim: Claim, view: CaseView, kb: KnowledgeBase) -> Verdict:  # noqa: ARG002
        """Verify whether `claim.finding_id` has intact provenance, schema, and no conflicts."""
        if claim.type not in self.handles:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.NOT_APPLICABLE,
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"{self.name} does not handle claim type '{claim.type.value}'.",
            )

        if not claim.finding_id:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason="FACT_CONSISTENCY claim lacks finding_id.",
            )

        fnode = next((fn for fn in view.finding_nodes if fn.id == claim.finding_id), None)
        if fnode is None:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason=f"Finding '{claim.finding_id}' does not exist in CaseView '{view.encounter_id}'.",
            )

        # 1. Check Checkpoint 1 clearance & provenance fields
        if fnode.traceability.validation_status not in {
            ValidationStatus.ACCEPTED,
            ValidationStatus.ACCEPTED_WITH_WARNINGS,
        }:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-CHECKPOINT1-GATE",
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"Finding '{fnode.id}' has Checkpoint 1 status '{fnode.traceability.validation_status.value}'.",
            )

        if not fnode.finding.provenance.source_id.strip() or not fnode.traceability.original_source_id.strip():
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-PROVENANCE-REQUIRED",
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"Finding '{fnode.id}' lacks valid source_id provenance.",
            )

        # 2. Check Finding JSON Schema validity
        try:
            self._schema_validator.validate_finding(fnode.finding)
        except Exception as exc:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-SCHEMA-VALIDITY",
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"Finding '{fnode.id}' failed schema validation: {exc}",
            )

        # 3. Check explicit contradiction edges or opposing polarity on same concept
        has_conflict_edge = any(
            e.type in {EdgeType.CONTRADICTS, EdgeType.CONTRADICTED_BY}
            and (e.src == fnode.id or e.dst == fnode.id)
            for e in view.edges
        )
        opposing_node = next(
            (
                other
                for other in view.finding_nodes
                if other.id != fnode.id
                and other.finding.code.system == fnode.finding.code.system
                and other.finding.code.code == fnode.finding.code.code
                and {other.finding.assertion, fnode.finding.assertion} == {Assertion.PRESENT, Assertion.ABSENT}
            ),
            None,
        )
        if has_conflict_edge or opposing_node is not None:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-CONTRADICTION-DETECTED",
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"Finding '{fnode.id}' has contradictory evidence or opposing assertion in CaseView.",
            )

        return Verdict(
            verdict_id=self._id_factory.new_id("v"),
            claim_id=claim.claim_id,
            claim_type=claim.type,
            result=VerdictResult.SUPPORT,
            rule_id="RULE-CONSISTENCY-PASS",
            deterministic=True,
            verifier=self.verifier_id,
            reason=f"Finding '{fnode.id}' passes schema, provenance, Checkpoint 1, and consistency checks.",
        )
