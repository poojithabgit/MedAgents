"""Optional, strictly isolated LLM Citation Judge with span grounding and non-approval guards."""

from typing import Protocol

from src.common.clock import IdFactory, SequentialIdFactory
from src.common.models import CaseView
from src.reasoning.kb import KnowledgeBase
from src.verifiers.models import (
    Citation,
    Claim,
    ClaimType,
    UnverifiableReason,
    Verdict,
    VerdictResult,
)


class CitationJudgeBackend(Protocol):
    """Abstract pluggable backend for optional LLM-judged citation verification."""

    model_name: str

    def judge_citation(self, claim: Claim, corpus_text: str) -> tuple[VerdictResult, Citation | None, str]:
        """Return proposed verdict, exact quote citation, and rationale."""


class OptionalCitationJudge:
    """Optional non-deterministic Citation Entailment Judge (docs/08-verification.md §2).

    Guardrails:
    - Disabled safely (`UNVERIFIABLE(tool_unavailable)`) when no backend is configured.
    - Quotes must match `corpus_text` character-for-character (span check).
    - Never upgrades `clinically_approved=False` to True or overrides deterministic verifiers.
    """

    name: str = "citation-entailment-judge"
    version: str = "0.1.0"
    deterministic: bool = False
    handles: frozenset[ClaimType] = frozenset({ClaimType.FINDING_DISEASE_LINK})

    def __init__(
        self,
        *,
        backend: CitationJudgeBackend | None = None,
        corpus_lookup: dict[str, str] | None = None,
        id_factory: IdFactory | None = None,
    ) -> None:
        self._backend = backend
        self._corpus_lookup = dict(corpus_lookup or {})
        self._id_factory = id_factory or SequentialIdFactory()

    @property
    def verifier_id(self) -> str:
        return f"{self.name}@{self.version}"

    def verify(self, claim: Claim, view: CaseView, kb: KnowledgeBase) -> Verdict:  # noqa: ARG002
        """Run optional LLM citation judgment with strict exact-quote span verification."""
        if claim.type not in self.handles:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.NOT_APPLICABLE,
                deterministic=False,
                verifier=self.verifier_id,
                reason=f"{self.name} does not handle claim type '{claim.type.value}'.",
            )

        if self._backend is None:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=False,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.TOOL_UNAVAILABLE,
                reason="Optional LLM citation judge backend is not configured.",
            )

        corpus_text = self._corpus_lookup.get(claim.hypothesis_id or "", "")
        if not corpus_text:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=False,
                verifier=self.verifier_id,
                model=self._backend.model_name,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason="No indexed corpus passage available for span verification.",
            )

        proposed_result, citation, reason = self._backend.judge_citation(claim, corpus_text)
        if proposed_result in {VerdictResult.SUPPORT, VerdictResult.REFUTE}:
            # Exact character-for-character span grounding check
            if citation is None or not citation.quote or citation.quote not in corpus_text:
                return Verdict(
                    verdict_id=self._id_factory.new_id("v"),
                    claim_id=claim.claim_id,
                    claim_type=claim.type,
                    result=VerdictResult.UNVERIFIABLE,
                    deterministic=False,
                    verifier=self.verifier_id,
                    model=self._backend.model_name,
                    unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                    reason="LLM citation quote failed exact-span verification against corpus passage.",
                )

        return Verdict(
            verdict_id=self._id_factory.new_id("v"),
            claim_id=claim.claim_id,
            claim_type=claim.type,
            result=proposed_result,
            citation=citation,
            deterministic=False,
            verifier=self.verifier_id,
            model=self._backend.model_name,
            reason=reason,
            unverifiable_reason=(
                UnverifiableReason.NO_SOURCE_FOUND
                if proposed_result == VerdictResult.UNVERIFIABLE
                else None
            ),
        )
