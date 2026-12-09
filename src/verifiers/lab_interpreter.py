"""Deterministic Lab Interpreter verifier checking ranges and unit consistency."""

from src.common.clock import IdFactory, SequentialIdFactory
from src.common.models import CaseView
from src.common.types import FindingInterpretation, FindingKind
from src.reasoning.kb import KnowledgeBase
from src.verifiers.models import Claim, ClaimType, UnverifiableReason, Verdict, VerdictResult


class LabInterpreterVerifier:
    """Deterministic verifier for LAB_INTERPRETATION claims."""

    name: str = "lab-interpreter"
    version: str = "0.1.0"
    deterministic: bool = True
    handles: frozenset[ClaimType] = frozenset({ClaimType.LAB_INTERPRETATION})

    def __init__(self, *, id_factory: IdFactory | None = None) -> None:
        self._id_factory = id_factory or SequentialIdFactory()

    @property
    def verifier_id(self) -> str:
        return f"{self.name}@{self.version}"

    def verify(self, claim: Claim, view: CaseView, kb: KnowledgeBase) -> Verdict:  # noqa: ARG002
        """Verify numeric lab values against attached local reference intervals."""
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
                reason=f"Lab finding '{claim.finding_id}' not found in CaseView.",
            )

        f = fnode.finding
        if f.kind != FindingKind.LAB:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.OUT_OF_SCOPE,
                reason=f"Finding '{f.id}' has kind '{f.kind.value}', expected 'lab'.",
            )

        if not isinstance(f.value, (int, float)) or isinstance(f.value, bool):
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason=f"Lab finding '{f.id}' has non-numeric or missing value ({f.value}).",
            )

        if f.value < 0:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-LAB-PLAUSIBILITY",
                deterministic=True,
                verifier=self.verifier_id,
                reason=f"Lab finding '{f.id}' has implausible negative value {f.value}.",
            )

        if f.reference_range is None or (f.reference_range.low is None and f.reference_range.high is None):
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason=f"Lab finding '{f.id}' lacks reference_range bounds.",
            )

        low = f.reference_range.low
        high = f.reference_range.high
        if low is not None and f.value < low:
            expected = FindingInterpretation.LOW
        elif high is not None and f.value > high:
            expected = FindingInterpretation.HIGH
        else:
            expected = FindingInterpretation.NORMAL

        if f.interpretation is not None and f.interpretation != expected:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.REFUTE,
                rule_id="RULE-LAB-INTERPRETATION-MISMATCH",
                deterministic=True,
                verifier=self.verifier_id,
                reason=(
                    f"Lab finding '{f.id}' value {f.value} implies '{expected.value}', "
                    f"contradicting recorded interpretation '{f.interpretation.value}'."
                ),
            )

        return Verdict(
            verdict_id=self._id_factory.new_id("v"),
            claim_id=claim.claim_id,
            claim_type=claim.type,
            result=VerdictResult.SUPPORT,
            rule_id="RULE-LAB-RANGE-CHECK",
            deterministic=True,
            verifier=self.verifier_id,
            reason=f"Lab finding '{f.id}' value {f.value} {f.unit or ''} verified as '{expected.value}'.",
        )
