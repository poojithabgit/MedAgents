"""Case Graph evidence eligibility, contradiction, illness-window, and applicability checks."""

from dataclasses import dataclass

from src.common.models import CaseView, FindingNode, PatientContext
from src.common.types import (
    Assertion,
    ConfirmationStatus,
    EdgeType,
    TrustTier,
    ValidationStatus,
)
from src.reasoning.models import (
    EvidenceDirection,
    ExcludedEvidenceItem,
    ExclusionReason,
    KBLikelihoodRatio,
    SourceCitationSummary,
)

_TRUSTED_TIERS = frozenset(
    {TrustTier.T1, TrustTier.T2, TrustTier.T3, TrustTier.T4, TrustTier.T5}
)
_TIER_RANK = {
    TrustTier.T1: 1,
    TrustTier.T2: 2,
    TrustTier.T3: 3,
    TrustTier.T4: 4,
    TrustTier.T5: 5,
    TrustTier.T6: 6,
}


@dataclass(frozen=True)
class ApplicabilityAssessment:
    """Clinical applicability metadata comparing study context vs Indian adult OPD/ED scope."""

    is_indian_evidence: bool | None
    setting_matches_patient: bool | None
    warnings: list[str]


def partition_case_findings(
    case_view: CaseView,
) -> tuple[list[FindingNode], list[ExcludedEvidenceItem], list[str]]:
    """Filter Case Graph findings strictly by Checkpoint 1, tier, confirmation, polarity, and conflicts.

    Never drops conflicting evidence silently: unresolved contradictions are excluded from Bayes
    math (`CONTRADICTORY_EVIDENCE_UNRESOLVED`) and explicitly surfaced in limitations.
    """
    excluded: list[ExcludedEvidenceItem] = []
    warnings: list[str] = []

    # 1. Identify nodes linked by explicit `CONTRADICTED_BY` evidence or same-tier `CONTRADICTS`
    nodes_with_contradicted_by: set[str] = {
        e.src for e in case_view.edges if e.type == EdgeType.CONTRADICTED_BY
    }
    contradict_pairs: list[tuple[str, str]] = [
        (e.src, e.dst) for e in case_view.edges if e.type == EdgeType.CONTRADICTS
    ]

    nodes_by_id: dict[str, FindingNode] = {fn.id: fn for fn in case_view.finding_nodes}

    # Check unresolved conflicts between pairs linked by CONTRADICTS
    unresolved_conflict_ids: set[str] = set(nodes_with_contradicted_by)
    for src_id, dst_id in contradict_pairs:
        a = nodes_by_id.get(src_id)
        b = nodes_by_id.get(dst_id)
        if a is None or b is None:
            continue
        if (
            a.finding.confirmation.status == ConfirmationStatus.REJECTED
            or b.finding.confirmation.status == ConfirmationStatus.REJECTED
        ):
            continue
        rank_a = _TIER_RANK[a.finding.trust_tier]
        rank_b = _TIER_RANK[b.finding.trust_tier]
        if rank_a == rank_b or (rank_a < 6 and rank_b < 6):
            # Equal or both confirmed trusted tiers conflicting -> do not guess a winner!
            unresolved_conflict_ids.add(src_id)
            unresolved_conflict_ids.add(dst_id)
            warnings.append(
                f"Unresolved clinical contradiction between findings '{src_id}' ({a.finding.assertion.value}) "
                f"and '{dst_id}' ({b.finding.assertion.value}) on concept {a.finding.code.code}; excluded pending clinician review."
            )
        else:
            higher = src_id if rank_a < rank_b else dst_id
            lower = dst_id if rank_a < rank_b else src_id
            unresolved_conflict_ids.add(lower)
            warnings.append(
                f"Finding '{higher}' ({nodes_by_id[higher].finding.trust_tier.value}) overrides unconfirmed "
                f"conflicting finding '{lower}' ({nodes_by_id[lower].finding.trust_tier.value}); conflict preserved for review."
            )

    for nid in sorted(nodes_with_contradicted_by):
        warnings.append(
            f"Finding '{nid}' is contradicted by external evidence (`CONTRADICTED_BY`); excluded pending resolution."
        )

    # 2. Classify each finding strictly without altering values
    candidates: list[FindingNode] = []
    for fnode in case_view.finding_nodes:
        f = fnode.finding
        if fnode.traceability.validation_status not in {
            ValidationStatus.ACCEPTED,
            ValidationStatus.ACCEPTED_WITH_WARNINGS,
        }:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.CHECKPOINT_1_NOT_CLEARED,
                    detail=f"Validation status '{fnode.traceability.validation_status.value}' did not pass Checkpoint 1.",
                )
            )
            continue

        if f.confirmation.status == ConfirmationStatus.REJECTED:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.REJECTED_FINDING,
                    detail="Clinician rejected finding at review.",
                )
            )
            continue

        if f.id in unresolved_conflict_ids:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.CONTRADICTORY_EVIDENCE_UNRESOLVED,
                    detail="Contradictory clinical evidence/finding unresolved; cannot move probability.",
                )
            )
            continue

        if f.trust_tier not in _TRUSTED_TIERS:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.UNCONFIRMED_T6_FINDING,
                    detail="Unconfirmed T6 extraction cannot modify probability (`LR = 1`).",
                )
            )
            continue

        if f.assertion == Assertion.UNKNOWN:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.UNKNOWN_ASSERTION,
                    detail="Finding assertion is 'unknown' (not asked / not tested); `LR = 1`.",
                )
            )
            continue

        if f.assertion not in {Assertion.PRESENT, Assertion.ABSENT}:
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    reason=ExclusionReason.UNSUPPORTED_ASSERTION_POLARITY,
                    detail=f"Assertion '{f.assertion.value}' cannot be mapped deterministically to LR+/LR-.",
                )
            )
            continue

        candidates.append(fnode)

    # 3. Deduplicate repeated same-concept findings inside eligible candidates
    best_by_concept: dict[tuple[str, str, str], FindingNode] = {}
    deduped: list[FindingNode] = []
    for fn in sorted(
        candidates,
        key=lambda x: (_TIER_RANK[x.finding.trust_tier], x.finding.id),
    ):
        key = (fn.finding.code.system, fn.finding.code.code, fn.finding.assertion.value)
        if key in best_by_concept:
            kept = best_by_concept[key]
            excluded.append(
                ExcludedEvidenceItem(
                    finding_id=fn.id,
                    concept=fn.finding.code,
                    reason=ExclusionReason.DUPLICATE_CONCEPT_EVIDENCE_SUPPRESSED,
                    detail=f"Suppressed duplicate finding on same concept already represented by '{kept.id}'.",
                )
            )
            continue
        best_by_concept[key] = fn
        deduped.append(fn)

    return deduped, excluded, warnings


def check_lr_eligibility(
    fnode: FindingNode,
    lr_entry: KBLikelihoodRatio,
    *,
    patient_context: PatientContext,
    illness_day: int | None,
    require_clinically_approved_kb: bool,
) -> tuple[float | None, ExcludedEvidenceItem | None, ApplicabilityAssessment]:
    """Validate whether a KB LR entry may update scores for `fnode`, preserving nulls."""
    f = fnode.finding

    if require_clinically_approved_kb and not lr_entry.clinically_approved:
        return (
            None,
            ExcludedEvidenceItem(
                finding_id=f.id,
                concept=f.code,
                lr_entry_id=lr_entry.id,
                reason=ExclusionReason.UNAPPROVED_KB_EVIDENCE,
                detail=(
                    f"KB entry '{lr_entry.id}' is not clinically approved "
                    f"(reviewers={lr_entry.reviewed_by}); cannot promote unapproved evidence."
                ),
            ),
            assess_applicability(lr_entry, patient_context),
        )

    # Illness day window verification if defined
    day_val = illness_day if illness_day is not None else _derive_day(fnode)
    if lr_entry.valid_illness_days is not None and day_val is not None:
        win = lr_entry.valid_illness_days
        if day_val < win.from_day or day_val > win.to_day:
            return (
                None,
                ExcludedEvidenceItem(
                    finding_id=f.id,
                    concept=f.code,
                    lr_entry_id=lr_entry.id,
                    reason=ExclusionReason.OUTSIDE_VALID_ILLNESS_WINDOW,
                    detail=(
                        f"Patient illness day {day_val} outside KB entry '{lr_entry.id}' valid window "
                        f"[{win.from_day}, {win.to_day}]."
                    ),
                ),
                assess_applicability(lr_entry, patient_context),
            )

    raw_lr = lr_entry.lr_positive if f.assertion == Assertion.PRESENT else lr_entry.lr_negative
    if raw_lr is None:
        return (
            None,
            ExcludedEvidenceItem(
                finding_id=f.id,
                concept=f.code,
                lr_entry_id=lr_entry.id,
                reason=ExclusionReason.NULL_LR_NOT_ESTIMATED,
                detail=(
                    f"KB entry '{lr_entry.id}' has null "
                    f"{'lr_positive' if f.assertion == Assertion.PRESENT else 'lr_negative'}; "
                    f"null LR is preserved and never replaced with an estimate."
                ),
            ),
            assess_applicability(lr_entry, patient_context),
        )

    # Direction disagreement check (docs/07 §B2 & rule-06)
    if lr_entry.expected_direction == EvidenceDirection.SUPPORT and raw_lr < 1.0:
        return (
            None,
            ExcludedEvidenceItem(
                finding_id=f.id,
                concept=f.code,
                lr_entry_id=lr_entry.id,
                reason=ExclusionReason.DIRECTION_DISAGREEMENT,
                detail=f"KB entry '{lr_entry.id}' direction disagreement: expected SUPPORT with LR={raw_lr} < 1.0.",
            ),
            assess_applicability(lr_entry, patient_context),
        )
    if lr_entry.expected_direction == EvidenceDirection.REFUTE and raw_lr > 1.0:
        return (
            None,
            ExcludedEvidenceItem(
                finding_id=f.id,
                concept=f.code,
                lr_entry_id=lr_entry.id,
                reason=ExclusionReason.DIRECTION_DISAGREEMENT,
                detail=f"KB entry '{lr_entry.id}' direction disagreement: expected REFUTE with LR={raw_lr} > 1.0.",
            ),
            assess_applicability(lr_entry, patient_context),
        )

    return raw_lr, None, assess_applicability(lr_entry, patient_context)


def _is_indian_setting(geo_text: str) -> bool:
    lowered = geo_text.lower()
    if any(neg in lowered for neg in ("non-india", "non india", "outside india")):
        cleaned = (
            lowered.replace("non-india", "")
            .replace("non india", "")
            .replace("outside india", "")
        )
        return "india" in cleaned
    return "india" in lowered


def assess_applicability(
    lr_entry: KBLikelihoodRatio,
    patient_context: PatientContext,
) -> ApplicabilityAssessment:
    """Distinguish Indian vs international and outpatient/ED vs inpatient evidence explicitly."""
    warnings: list[str] = []
    geo = (lr_entry.geographic_setting or lr_entry.population or "").strip()
    is_indian: bool | None = None
    if geo:
        is_indian = _is_indian_setting(geo)
        if not is_indian:
            warnings.append(
                f"Entry '{lr_entry.id}' comes from international/non-India cohort ({lr_entry.geographic_setting or lr_entry.population}); local Indian validation caveat applies."
            )

    clin_setting = (lr_entry.clinical_setting or lr_entry.population or "").lower()
    patient_setting = (patient_context.setting or "").lower()
    setting_match: bool | None = None
    if clin_setting and patient_setting:
        patient_is_opd = any(tok in patient_setting for tok in ("opd", "outpatient", "ambulatory"))
        study_is_inpatient_only = (
            any(tok in clin_setting for tok in ("inpatient", "hospitalized", "icu", "ward"))
            and not any(tok in clin_setting for tok in ("outpatient", "ambulatory", "opd", "ed"))
        )
        setting_match = not (patient_is_opd and study_is_inpatient_only)
        if not setting_match:
            warnings.append(
                f"Entry '{lr_entry.id}' studied inpatient/hospitalized cohort ({lr_entry.clinical_setting}) while patient setting is '{patient_context.setting}'; spectrum bias caution applies."
            )

    if not lr_entry.clinically_approved:
        warnings.append(
            f"KB entry '{lr_entry.id}' is not clinically approved (reviewers={lr_entry.reviewed_by})."
        )
    if lr_entry.limitations:
        warnings.append(f"Study limitation ({lr_entry.id}): {lr_entry.limitations}")

    return ApplicabilityAssessment(
        is_indian_evidence=is_indian,
        setting_matches_patient=setting_match,
        warnings=warnings,
    )


def build_source_summary(
    lr_entry: KBLikelihoodRatio,
    assessment: ApplicabilityAssessment,
) -> SourceCitationSummary:
    """Create a structured provenance/limitation summary for outputs."""
    return SourceCitationSummary(
        lr_entry_id=lr_entry.id,
        source_id=lr_entry.source_id,
        citation=lr_entry.citation,
        doi=lr_entry.doi,
        population=lr_entry.population,
        geographic_setting=lr_entry.geographic_setting,
        clinical_setting=lr_entry.clinical_setting,
        is_indian_evidence=assessment.is_indian_evidence,
        setting_matches_patient=assessment.setting_matches_patient,
        confidence_intervals=lr_entry.confidence_intervals,
        limitations=lr_entry.limitations,
        quality=lr_entry.quality,
        clinically_approved=lr_entry.clinically_approved,
    )


def _derive_day(fnode: FindingNode) -> int | None:
    if fnode.finding.duration_days is not None:
        return int(round(fnode.finding.duration_days))
    if fnode.finding.onset_day is not None and fnode.finding.onset_day <= 0:
        return abs(fnode.finding.onset_day) + 1
    return None
