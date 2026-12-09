"""Deterministic KB Link Checker verifier (docs/08-verification.md §2)."""

from src.common.clock import IdFactory, SequentialIdFactory
from src.common.models import CaseView
from src.common.types import Assertion, ConfirmationStatus, TrustTier, ValidationStatus
from src.reasoning.kb import KnowledgeBase
from src.reasoning.matcher import check_lr_eligibility
from src.verifiers.models import Claim, ClaimType, UnverifiableReason, Verdict, VerdictResult

_TRUSTED_TIERS = frozenset({TrustTier.T1, TrustTier.T2, TrustTier.T3, TrustTier.T4, TrustTier.T5})


class KBLinkChecker:
    """Deterministic verifier checking FINDING_DISEASE_LINK claims against the read-only KB."""

    name: str = "kb-link-checker"
    version: str = "0.1.0"
    deterministic: bool = True
    handles: frozenset[ClaimType] = frozenset({ClaimType.FINDING_DISEASE_LINK})

    def __init__(
        self,
        *,
        id_factory: IdFactory | None = None,
        require_clinically_approved_kb: bool = True,
    ) -> None:
        self._id_factory = id_factory or SequentialIdFactory()
        self._require_approved = require_clinically_approved_kb

    @property
    def verifier_id(self) -> str:
        return f"{self.name}@{self.version}"

    def verify(self, claim: Claim, view: CaseView, kb: KnowledgeBase) -> Verdict:
        """Verify whether `claim` is supported or refuted by a reviewed KB LR entry."""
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

        if not claim.finding_id or not claim.hypothesis_id:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason="Claim lacks required finding_id or hypothesis_id.",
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
                reason=f"Finding '{claim.finding_id}' not found in CaseView '{view.encounter_id}'.",
            )

        if fnode.traceability.validation_status not in {
            ValidationStatus.ACCEPTED,
            ValidationStatus.ACCEPTED_WITH_WARNINGS,
        }:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.OUT_OF_SCOPE,
                reason=f"Finding '{fnode.id}' did not clear Checkpoint 1 ({fnode.traceability.validation_status.value}).",
            )

        if (
            fnode.finding.trust_tier not in _TRUSTED_TIERS
            or fnode.finding.confirmation.status == ConfirmationStatus.REJECTED
        ):
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.OUT_OF_SCOPE,
                reason=f"Finding '{fnode.id}' is unconfirmed ({fnode.finding.trust_tier.value}) or rejected.",
            )

        if fnode.finding.assertion not in {Assertion.PRESENT, Assertion.ABSENT}:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason=f"Finding '{fnode.id}' assertion is '{fnode.finding.assertion.value}' (non-binary).",
            )

        lr_candidates = kb.find_lrs(claim.hypothesis_id, fnode.finding.code)
        if not lr_candidates:
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.UNVERIFIABLE,
                deterministic=True,
                verifier=self.verifier_id,
                unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                reason=f"No KB LR entry links ({fnode.finding.code.system}:{fnode.finding.code.code}) to '{claim.hypothesis_id}'.",
            )

        last_reason = "No eligible KB LR entry matched."
        for lr_entry in lr_candidates:
            raw_lr, excl_item, _ = check_lr_eligibility(
                fnode,
                lr_entry,
                patient_context=view.context,
                illness_day=None,
                require_clinically_approved_kb=self._require_approved,
            )
            if excl_item is not None or raw_lr is None:
                last_reason = excl_item.detail if excl_item else last_reason
                continue

            # Compare KB LR direction (> 1 supports, < 1 refutes) against claim's proposed_relation
            kb_supports = raw_lr > 1.0
            kb_refutes = raw_lr < 1.0
            if not kb_supports and not kb_refutes:
                return Verdict(
                    verdict_id=self._id_factory.new_id("v"),
                    claim_id=claim.claim_id,
                    claim_type=claim.type,
                    result=VerdictResult.UNVERIFIABLE,
                    deterministic=True,
                    verifier=self.verifier_id,
                    unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
                    reason=f"KB entry '{lr_entry.id}' has neutral LR=1.0.",
                )

            proposed = claim.proposed_relation or "supports"
            agrees = (proposed == "supports" and kb_supports) or (proposed == "refutes" and kb_refutes)
            return Verdict(
                verdict_id=self._id_factory.new_id("v"),
                claim_id=claim.claim_id,
                claim_type=claim.type,
                result=VerdictResult.SUPPORT if agrees else VerdictResult.REFUTE,
                kb_entry=lr_entry.id,
                deterministic=True,
                verifier=self.verifier_id,
                reason=(
                    f"KB entry '{lr_entry.id}' (LR={raw_lr}, source={lr_entry.source_id or lr_entry.citation}) "
                    f"{'confirms' if agrees else 'contradicts'} proposed relation '{proposed}'."
                ),
            )

        return Verdict(
            verdict_id=self._id_factory.new_id("v"),
            claim_id=claim.claim_id,
            claim_type=claim.type,
            result=VerdictResult.UNVERIFIABLE,
            deterministic=True,
            verifier=self.verifier_id,
            unverifiable_reason=UnverifiableReason.NO_SOURCE_FOUND,
            reason=last_reason,
        )
