"""Deterministic Must-Not-Miss Clinical Safety and Escalation Engine (P1-5)."""

from src.common.clock import Clock, SystemClock
from src.common.models import CaseView, FindingNode
from src.common.types import Assertion, ConfirmationStatus, EdgeType, TrustTier, ValidationStatus
from src.graph.client import GraphClient
from src.reasoning.models import BayesianCohortResult, BayesianConditionResult
from src.safety.kb_rules import MustNotMissRuleSet
from src.safety.models import (
    MissingSafetyItem,
    MustNotMissAssessment,
    MustNotMissConditionRule,
    RedFlagRule,
    SafetyAssessmentStatus,
    SafetyEngineReport,
    TriggeredSignal,
)
from src.verifiers.models import EvidenceVerificationOutcome, EvidenceVerificationReport

_TRUSTED_TIERS = frozenset({TrustTier.T1, TrustTier.T2, TrustTier.T3, TrustTier.T4, TrustTier.T5})


class MustNotMissSafetyEngine:
    """Evaluates Sepsis, Meningitis, Severe Malaria, and Severe Dengue safety rules deterministically.

    - Reads validated findings strictly from CaseView / GraphClient.view().
    - Never interprets missing/unknown data as absent.
    - Never invents alert thresholds or approves unapproved rules.
    - Keeps safety escalation independent of Bayesian disease rankings.
    """

    engine_version: str = "mnm-safety-engine@0.1.0"

    def __init__(
        self,
        rule_set: MustNotMissRuleSet,
        *,
        clock: Clock | None = None,
        require_clinically_approved_rules: bool = True,
    ) -> None:
        self.rule_set = rule_set
        self.clock = clock or SystemClock()
        self.require_approved_rules = require_clinically_approved_rules

    def evaluate_from_graph(
        self,
        graph_client: GraphClient,
        *,
        bayesian_results: BayesianCohortResult | list[BayesianConditionResult] | None = None,
        verification_report: EvidenceVerificationReport | None = None,
    ) -> SafetyEngineReport:
        """Read-only entrypoint taking a GraphClient (calls only `.view()`, never writes)."""
        return self.evaluate_case(
            graph_client.view(),
            bayesian_results=bayesian_results,
            verification_report=verification_report,
        )

    def evaluate_case(
        self,
        case_view: CaseView,
        *,
        bayesian_results: BayesianCohortResult | list[BayesianConditionResult] | None = None,
        verification_report: EvidenceVerificationReport | None = None,
    ) -> SafetyEngineReport:
        """Evaluate all documented must-not-miss pathways for `case_view`."""
        now = self.clock.now()
        conflict_ids = _collect_conflict_node_ids(case_view)
        audit_by_id = (
            {a.finding_id: a for a in verification_report.finding_audits}
            if verification_report is not None
            else {}
        )

        # Extract Bayesian posteriors solely to observe context; never suppresses escalation
        bayes_map = _index_bayesian_posteriors(bayesian_results)

        assessments: dict[str, MustNotMissAssessment] = {}
        escalated: list[str] = []
        unresolved_unapproved: list[str] = []

        for rule in self.rule_set.list_rules():
            assessment = self._evaluate_condition_rule(
                rule=rule,
                case_view=case_view,
                conflict_ids=conflict_ids,
                audit_by_id=audit_by_id,
                bayes_map=bayes_map,
            )
            assessments[rule.condition_id] = assessment
            if assessment.escalation_required:
                escalated.append(rule.condition_id)
            if assessment.status == SafetyAssessmentStatus.UNRESOLVED_UNAPPROVED_RULES:
                unresolved_unapproved.append(rule.condition_id)

        return SafetyEngineReport(
            encounter_id=case_view.encounter_id,
            engine_version=self.engine_version,
            kb_version=self.rule_set.version,
            evaluated_at=now,
            any_escalation_required=bool(escalated),
            escalated_conditions=escalated,
            unresolved_unapproved_conditions=unresolved_unapproved,
            assessments=assessments,
        )

    def _evaluate_condition_rule(
        self,
        *,
        rule: MustNotMissConditionRule,
        case_view: CaseView,
        conflict_ids: set[str],
        audit_by_id: dict,
        bayes_map: dict[str, tuple[str, float]],
    ) -> MustNotMissAssessment:
        positive_flags: list[TriggeredSignal] = []
        absent_flags: list[TriggeredSignal] = []
        unverified_flags: list[TriggeredSignal] = []
        contradictory_flags: list[TriggeredSignal] = []
        missing_items: list[MissingSafetyItem] = []
        limitations: list[str] = []

        if not rule.deterministic_rules:
            return MustNotMissAssessment(
                condition_id=rule.condition_id,
                name=rule.name,
                snomed_code=rule.snomed_code,
                status=SafetyAssessmentStatus.INSUFFICIENT_EVIDENCE,
                escalation_required=False,
                sources=rule.sources,
                review_status=rule.review_status,
                clinically_approved_rule=rule.clinically_approved,
                immediate_workup=rule.immediate_workup,
                rule_out_criteria=rule.rule_out_criteria,
                limitations=["No deterministic red-flag rules documented for this condition."],
            )

        for rf in rule.deterministic_rules:
            if rf.derived_metric == "pulse_pressure_lte_20":
                self._eval_pulse_pressure(
                    rf=rf,
                    case_view=case_view,
                    conflict_ids=conflict_ids,
                    positive_flags=positive_flags,
                    absent_flags=absent_flags,
                    unverified_flags=unverified_flags,
                    contradictory_flags=contradictory_flags,
                    missing_items=missing_items,
                )
                continue

            matching_nodes = [
                fn
                for fn in case_view.finding_nodes
                if fn.finding.code.code in rf.concept_codes
            ]
            if not matching_nodes:
                missing_items.append(
                    MissingSafetyItem(
                        rule_id=rf.rule_id,
                        description=rf.description,
                        reason="NOT_ASSESSED",
                    )
                )
                continue

            for fn in matching_nodes:
                sig = self._classify_finding_signal(
                    rf=rf,
                    fn=fn,
                    conflict_ids=conflict_ids,
                    audit=audit_by_id.get(fn.id),
                )
                if sig == "CONTRADICTORY":
                    contradictory_flags.append(_to_signal(rf, fn))
                elif sig == "UNVERIFIED":
                    unverified_flags.append(_to_signal(rf, fn))
                elif sig == "UNKNOWN":
                    missing_items.append(
                        MissingSafetyItem(
                            rule_id=rf.rule_id,
                            description=rf.description,
                            reason="UNKNOWN_ASSERTION",
                        )
                    )
                elif sig == "MISSING_VALUE":
                    missing_items.append(
                        MissingSafetyItem(
                            rule_id=rf.rule_id,
                            description=rf.description,
                            reason="MISSING_VALUE",
                        )
                    )
                elif sig == "POSITIVE":
                    positive_flags.append(_to_signal(rf, fn))
                elif sig == "ABSENT":
                    absent_flags.append(_to_signal(rf, fn))

        # Threshold evaluation (never invent threshold when None)
        own_bayes = bayes_map.get(rule.condition_id) or bayes_map.get(rule.snomed_code)
        own_p = own_bayes[1] if own_bayes else None
        threshold = rule.alert_threshold_p_calibrated
        threshold_status = "AVAILABLE" if threshold is not None else "UNAVAILABLE"
        threshold_crossed: bool | None = None

        if threshold is None:
            limitations.append(
                f"alert_threshold_p_calibrated is unavailable (null) for '{rule.condition_id}'; probability-threshold trigger disabled."
            )
        elif own_p is not None:
            threshold_crossed = own_p >= threshold

        # Highest other disease posterior (never suppresses MNM escalation!)
        highest_other_id: str | None = None
        highest_other_p: float | None = None
        for cid, (cname, p_val) in bayes_map.items():
            if cid in {rule.condition_id, rule.snomed_code}:
                continue
            if highest_other_p is None or p_val > highest_other_p:
                highest_other_p = p_val
                highest_other_id = cname

        # Determine final status & escalation without auto-approving unapproved KB rules
        escalation_reasons: list[str] = []
        if not rule.clinically_approved:
            limitations.append(
                f"Rule set for '{rule.condition_id}' has review_status='{rule.review_status}' (clinically_approved=False)."
            )

        if self.require_approved_rules and not rule.clinically_approved:
            if positive_flags:
                limitations.append(
                    f"{len(positive_flags)} confirmed red-flag finding(s) matched unapproved rule definitions; surfacing urgent clinician review warning without treating rule as clinically approved."
                )
            status = SafetyAssessmentStatus.UNRESOLVED_UNAPPROVED_RULES
            escalation_required = False
        else:
            if positive_flags:
                escalation_reasons.append(
                    f"Confirmed red-flag finding(s): {', '.join(s.rule_id for s in positive_flags)}"
                )
            if threshold_crossed is True:
                escalation_reasons.append(
                    f"Bayesian posterior {own_p:.3f} >= alert_threshold {threshold:.3f}"
                )

            if escalation_reasons:
                status = SafetyAssessmentStatus.ESCALATE_IMMEDIATELY
                escalation_required = True
            elif missing_items or contradictory_flags or unverified_flags:
                status = SafetyAssessmentStatus.ACTIVE_MONITOR_MISSING_DATA
                escalation_required = False
            else:
                status = SafetyAssessmentStatus.NO_RED_FLAGS_NOT_RULED_OUT
                escalation_required = False

        if highest_other_p is not None and escalation_required:
            limitations.append(
                f"Higher probability for '{highest_other_id}' ({highest_other_p:.3f}) does not suppress {rule.condition_id} safety escalation."
            )

        return MustNotMissAssessment(
            condition_id=rule.condition_id,
            name=rule.name,
            snomed_code=rule.snomed_code,
            status=status,
            escalation_required=escalation_required,
            escalation_action=rule.escalation_action if escalation_required else None,
            escalation_reasons=escalation_reasons,
            positive_red_flags=positive_flags,
            absent_red_flags=absent_flags,
            unverified_or_t6_signals=unverified_flags,
            contradictory_signals=contradictory_flags,
            missing_safety_items=missing_items,
            bayesian_posterior_observed=own_p,
            threshold_status=threshold_status,  # type: ignore[arg-type]
            alert_threshold_p_calibrated=threshold,
            threshold_crossed=threshold_crossed,
            highest_other_bayesian_condition=highest_other_id,
            highest_other_bayesian_posterior=highest_other_p,
            immediate_workup=rule.immediate_workup,
            rule_out_criteria=rule.rule_out_criteria,
            sources=rule.sources,
            review_status=rule.review_status,
            clinically_approved_rule=rule.clinically_approved,
            limitations=limitations,
        )

    @staticmethod
    def _classify_finding_signal(
        *,
        rf: RedFlagRule,
        fn: FindingNode,
        conflict_ids: set[str],
        audit: object | None,
    ) -> str:
        f = fn.finding
        if fn.id in conflict_ids:
            return "CONTRADICTORY"
        if audit is not None and getattr(audit, "outcome", None) in {
            EvidenceVerificationOutcome.CONTRADICTED,
        }:
            return "CONTRADICTORY"

        cp1_ok = fn.traceability.validation_status in {
            ValidationStatus.ACCEPTED,
            ValidationStatus.ACCEPTED_WITH_WARNINGS,
        }
        if (
            not cp1_ok
            or f.trust_tier not in _TRUSTED_TIERS
            or f.confirmation.status == ConfirmationStatus.REJECTED
            or (audit is not None and getattr(audit, "outcome", None) == EvidenceVerificationOutcome.REJECTED)
        ):
            return "UNVERIFIED"

        if f.assertion == Assertion.UNKNOWN:
            return "UNKNOWN"
        if audit is not None and getattr(audit, "outcome", None) == EvidenceVerificationOutcome.UNVERIFIED:
            return "UNVERIFIED"
        if f.assertion == Assertion.ABSENT:
            return "ABSENT"
        if f.assertion != Assertion.PRESENT:
            return "UNKNOWN"

        if rf.numeric_op is not None and rf.numeric_threshold is not None:
            if not isinstance(f.value, (int, float)) or isinstance(f.value, bool):
                return "MISSING_VALUE"
            val = float(f.value)
            thr = rf.numeric_threshold
            triggered = (
                (rf.numeric_op == "lt" and val < thr)
                or (rf.numeric_op == "lte" and val <= thr)
                or (rf.numeric_op == "gt" and val > thr)
                or (rf.numeric_op == "gte" and val >= thr)
            )
            return "POSITIVE" if triggered else "ABSENT"

        return "POSITIVE"

    @staticmethod
    def _eval_pulse_pressure(
        *,
        rf: RedFlagRule,
        case_view: CaseView,
        conflict_ids: set[str],
        positive_flags: list[TriggeredSignal],
        absent_flags: list[TriggeredSignal],
        unverified_flags: list[TriggeredSignal],
        contradictory_flags: list[TriggeredSignal],
        missing_items: list[MissingSafetyItem],
    ) -> None:
        sbp_nodes = [fn for fn in case_view.finding_nodes if fn.finding.code.code == "8480-6"]
        dbp_nodes = [fn for fn in case_view.finding_nodes if fn.finding.code.code == "8462-4"]
        if not sbp_nodes or not dbp_nodes:
            missing_items.append(
                MissingSafetyItem(
                    rule_id=rf.rule_id,
                    description=rf.description,
                    reason="MISSING_PARTIAL_METRIC",
                )
            )
            return

        sbp_fn, dbp_fn = sbp_nodes[0], dbp_nodes[0]
        if sbp_fn.id in conflict_ids or dbp_fn.id in conflict_ids:
            contradictory_flags.append(_to_signal(rf, sbp_fn))
            return
        if (
            sbp_fn.finding.trust_tier not in _TRUSTED_TIERS
            or dbp_fn.finding.trust_tier not in _TRUSTED_TIERS
        ):
            unverified_flags.append(_to_signal(rf, sbp_fn))
            return
        if not isinstance(sbp_fn.finding.value, (int, float)) or not isinstance(
            dbp_fn.finding.value, (int, float)
        ):
            missing_items.append(
                MissingSafetyItem(
                    rule_id=rf.rule_id,
                    description=rf.description,
                    reason="MISSING_VALUE",
                )
            )
            return

        pulse_pressure = float(sbp_fn.finding.value) - float(dbp_fn.finding.value)
        sig = TriggeredSignal(
            rule_id=rf.rule_id,
            description=rf.description,
            finding_ids=[sbp_fn.id, dbp_fn.id],
            assertion=Assertion.PRESENT if pulse_pressure <= 20.0 else Assertion.ABSENT,
            trust_tier=sbp_fn.finding.trust_tier,
            observed_value=round(pulse_pressure, 2),
            unit="mm[Hg]",
            source_ids=rf.source_ids,
            provenance_refs=[sbp_fn.finding.provenance.source_id, dbp_fn.finding.provenance.source_id],
            clinically_approved_finding=(
                sbp_fn.traceability.clinically_approved and dbp_fn.traceability.clinically_approved
            ),
        )
        if pulse_pressure <= 20.0:
            positive_flags.append(sig)
        else:
            absent_flags.append(sig)


def _to_signal(rf: RedFlagRule, fn: FindingNode) -> TriggeredSignal:
    return TriggeredSignal(
        rule_id=rf.rule_id,
        description=rf.description,
        finding_ids=[fn.id],
        assertion=fn.finding.assertion,
        trust_tier=fn.finding.trust_tier,
        observed_value=fn.finding.value,
        unit=fn.finding.unit,
        source_ids=rf.source_ids,
        provenance_refs=[fn.finding.provenance.source_id],
        clinically_approved_finding=fn.traceability.clinically_approved,
    )


def _collect_conflict_node_ids(case_view: CaseView) -> set[str]:
    conflict_ids: set[str] = set()
    for e in case_view.edges:
        if e.type in {EdgeType.CONTRADICTS, EdgeType.CONTRADICTED_BY}:
            conflict_ids.add(e.src)
            if e.type == EdgeType.CONTRADICTS:
                conflict_ids.add(e.dst)
    # Also detect opposing polarity on same concept directly
    by_code: dict[tuple[str, str], dict[Assertion, list[str]]] = {}
    for fn in case_view.finding_nodes:
        if fn.finding.assertion in {Assertion.PRESENT, Assertion.ABSENT}:
            key = (fn.finding.code.system, fn.finding.code.code)
            by_code.setdefault(key, {}).setdefault(fn.finding.assertion, []).append(fn.id)
    for pol_map in by_code.values():
        if Assertion.PRESENT in pol_map and Assertion.ABSENT in pol_map:
            conflict_ids.update(pol_map[Assertion.PRESENT])
            conflict_ids.update(pol_map[Assertion.ABSENT])
    return conflict_ids


def _index_bayesian_posteriors(
    bayesian_results: BayesianCohortResult | list[BayesianConditionResult] | None,
) -> dict[str, tuple[str, float]]:
    if bayesian_results is None:
        return {}
    cond_list = (
        list(bayesian_results.results.values())
        if isinstance(bayesian_results, BayesianCohortResult)
        else bayesian_results
    )
    out: dict[str, tuple[str, float]] = {}
    for cr in cond_list:
        if cr.posterior_probability is not None:
            out[cr.condition_id] = (cr.condition_name, cr.posterior_probability)
            out[cr.disease_code] = (cr.condition_name, cr.posterior_probability)
    return out
