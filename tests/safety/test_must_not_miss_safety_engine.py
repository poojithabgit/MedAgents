"""Synthetic unit & integration tests for the Must-Not-Miss Clinical Safety Engine (P1-5)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.models import (
    Concept,
    Finding,
    FindingConfirmation,
    PatientContext,
    Provenance,
)
from src.common.types import (
    Assertion,
    ConfirmationStatus,
    ExtractionMethod,
    FindingKind,
    ProvenanceSourceType,
    TrustTier,
    ValidationStatus,
)
from src.graph import GraphClient, SQLiteCaseGraphStore
from src.reasoning import BayesianReasoningEngine
from src.safety import (
    MustNotMissRuleSet,
    MustNotMissSafetyEngine,
    SafetyAssessmentStatus,
)
from src.verifiers import EvidenceVerificationEngine
from tests.reasoning.test_bayesian_engine import _build_synthetic_fixture_kb, _syn_trace


def _make_approved_synthetic_mnm_ruleset(project_root: Path) -> MustNotMissRuleSet:
    """Clone documented rule definitions into a clearly labelled synthetic approved fixture."""
    real_rules = MustNotMissRuleSet.load(project_root / "kb" / "must_not_miss" / "acute_fever.yaml")
    approved_rules = [
        r.model_copy(
            update={
                "review_status": "SYNTHETIC_TEST_FIXTURE_APPROVED",
                "clinically_approved": True,
            }
        )
        for r in real_rules.list_rules()
    ]
    return MustNotMissRuleSet.from_fixtures(
        version="synthetic-safety-fixture-0.1",
        rules=approved_rules,
    )


def _sf(
    fid: str,
    enc_id: str,
    *,
    system: str,
    code: str,
    display: str,
    kind: FindingKind = FindingKind.SIGN,
    value: float | str | None = None,
    unit: str | None = None,
    assertion: Assertion = Assertion.PRESENT,
    trust_tier: TrustTier = TrustTier.T1,
) -> Finding:
    return Finding(
        id=fid,
        encounter_id=enc_id,
        kind=kind,
        code=Concept(system=system, code=code, display=display),  # type: ignore[arg-type]
        value=value,
        unit=unit,
        assertion=assertion,
        provenance=Provenance(
            source_id="SRC-SYN-SAFETY",
            source_type=ProvenanceSourceType.VITALS_FORM
            if kind == FindingKind.VITAL
            else ProvenanceSourceType.EXAM_FORM,
            extractor="synthetic_safety_test@0.1",
            method=ExtractionMethod.FIELD_MAPPING,
        ),
        trust_tier=trust_tier,
        confirmation=FindingConfirmation(
            status=(
                ConfirmationStatus.CONFIRMED
                if trust_tier != TrustTier.T6
                else ConfirmationStatus.PENDING
            )
        ),
    )


@pytest.mark.parametrize(
    ("mnm_id", "findings_spec", "expected_rule_id"),
    [
        (
            "mnm-sepsis",
            [("f-sbp", "LOINC", "8480-6", "SBP", FindingKind.VITAL, 82.0, "mm[Hg]")],
            "MNM-SEPSIS-SBP",
        ),
        (
            "mnm-meningitis",
            [("f-neck", "SNOMED-CT", "161882006", "Neck stiffness", FindingKind.SIGN, None, None)],
            "MNM-MEN-NECK-STIFF",
        ),
        (
            "mnm-severe-malaria",
            [("f-gluc", "LOINC", "2345-7", "Blood glucose", FindingKind.LAB, 35.0, "mg/dL")],
            "MNM-MAL-GLUCOSE",
        ),
        (
            "mnm-severe-dengue",
            [
                ("f-sbp-d", "LOINC", "8480-6", "SBP", FindingKind.VITAL, 95.0, "mm[Hg]"),
                ("f-dbp-d", "LOINC", "8462-4", "DBP", FindingKind.VITAL, 78.0, "mm[Hg]"),
            ],
            "MNM-DEN-PULSE-PRESSURE",
        ),
    ],
)
def test_all_four_must_not_miss_conditions_escalate_on_positive_red_flags(
    project_root: Path,
    mnm_id: str,
    findings_spec: list[tuple],
    expected_rule_id: str,
) -> None:
    rules = _make_approved_synthetic_mnm_ruleset(project_root)
    clock = FixedClock(datetime(2026, 12, 6, 17, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")
    ing = GraphClient("ingestion", "0.1.0", "enc-mnm", store, clock=clock, id_factory=ids)
    ing.create_case("pat-mnm", context=PatientContext(age_years=36, sex="M", setting="ED"))

    for fid, sys_name, code, disp, kind, val, unit in findings_spec:
        ing.add_finding(
            _sf(fid, "enc-mnm", system=sys_name, code=code, display=disp, kind=kind, value=val, unit=unit),
            _syn_trace(ing_id=f"ing-{fid}", clinically_approved=True),
        )

    engine = MustNotMissSafetyEngine(rules, clock=clock, require_clinically_approved_rules=True)
    report = engine.evaluate_from_graph(ing)

    assert report.clinician_decision_required is True
    assert report.is_autonomous_diagnosis is False
    assert report.is_final_diagnostic_verdict is False
    assert report.any_escalation_required is True
    assert mnm_id in report.escalated_conditions

    assessment = report.assessments[mnm_id]
    assert assessment.status == SafetyAssessmentStatus.ESCALATE_IMMEDIATELY
    assert assessment.escalation_required is True
    assert assessment.threshold_status == "UNAVAILABLE"
    assert assessment.alert_threshold_p_calibrated is None
    assert any(sig.rule_id == expected_rule_id for sig in assessment.positive_red_flags)
    assert len(assessment.sources) > 0
    store.close()


def test_negative_unknown_missing_contradictory_t6_and_unverified_handling(
    project_root: Path,
) -> None:
    rules = _make_approved_synthetic_mnm_ruleset(project_root)
    clock = FixedClock()
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")
    ing = GraphClient("ingestion", "0.1.0", "enc-edge", store, clock=clock, id_factory=ids)
    ing.create_case("pat-edge", context=PatientContext(age_years=42, sex="F", setting="OPD"))

    # 1. Verified negative SBP (120 mmHg >= 90) -> absent_red_flags for Sepsis & Malaria shock
    ing.add_finding(
        _sf("f-sbp-ok", "enc-edge", system="LOINC", code="8480-6", display="SBP", kind=FindingKind.VITAL, value=120.0, unit="mm[Hg]"),
        _syn_trace(ing_id="ing-1", clinically_approved=True),
    )
    # 2. Unknown assertion for Neck stiffness -> missing_safety_items (NEVER absent!)
    ing.add_finding(
        _sf("f-neck-unk", "enc-edge", system="SNOMED-CT", code="161882006", display="Neck stiffness", assertion=Assertion.UNKNOWN),
        _syn_trace(ing_id="ing-2", clinically_approved=True),
    )
    # 3. Contradictory findings on Abdominal pain (present vs absent) -> contradictory_signals
    ing.add_finding(
        _sf("f-abd-1", "enc-edge", system="SNOMED-CT", code="21522001", display="Abdominal pain", assertion=Assertion.PRESENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-3", clinically_approved=True),
    )
    ing.add_finding(
        _sf("f-abd-2", "enc-edge", system="SNOMED-CT", code="21522001", display="Abdominal pain", assertion=Assertion.ABSENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-4", clinically_approved=True),
    )
    # 4. Unconfirmed T6 finding & Checkpoint 1 rejected finding -> unverified_or_t6_signals (no escalation!)
    ing.add_finding(
        _sf("f-t6-seiz", "enc-edge", system="SNOMED-CT", code="91175000", display="Seizure", trust_tier=TrustTier.T6),
        _syn_trace(ing_id="ing-5", clinically_approved=False),
    )
    ing.add_finding(
        _sf("f-cp1-rej", "enc-edge", system="LOINC", code="9279-1", display="RR", kind=FindingKind.VITAL, value=30.0, trust_tier=TrustTier.T2),
        _syn_trace(ing_id="ing-6", validation_status=ValidationStatus.REJECTED, clinically_approved=False),
    )

    verifier = EvidenceVerificationEngine(_build_synthetic_fixture_kb(), clock=clock, id_factory=ids)
    ver_report = verifier.verify_from_graph(ing)
    safety = MustNotMissSafetyEngine(rules, clock=clock).evaluate_from_graph(
        ing, verification_report=ver_report
    )

    assert safety.any_escalation_required is False
    sepsis = safety.assessments["mnm-sepsis"]
    assert any(sig.rule_id == "MNM-SEPSIS-SBP" for sig in sepsis.absent_red_flags)
    assert any(sig.rule_id == "MNM-SEPSIS-RR" for sig in sepsis.unverified_or_t6_signals)
    assert any(m.rule_id == "MNM-SEPSIS-SPO2" and m.reason == "NOT_ASSESSED" for m in sepsis.missing_safety_items)

    men = safety.assessments["mnm-meningitis"]
    assert any(m.rule_id == "MNM-MEN-NECK-STIFF" and m.reason == "UNKNOWN_ASSERTION" for m in men.missing_safety_items)
    assert any(sig.rule_id == "MNM-MEN-SEIZURE" for sig in men.unverified_or_t6_signals)

    dengue = safety.assessments["mnm-severe-dengue"]
    assert len(dengue.contradictory_signals) == 2
    assert dengue.status == SafetyAssessmentStatus.ACTIVE_MONITOR_MISSING_DATA
    store.close()


def test_real_unapproved_kb_never_marked_approved_and_missing_thresholds_never_invented(
    project_root: Path,
) -> None:
    real_rules = MustNotMissRuleSet.load(project_root / "kb" / "must_not_miss" / "acute_fever.yaml")
    assert len(real_rules.list_rules()) == 4
    assert all(not r.clinically_approved for r in real_rules.list_rules())
    assert all(r.alert_threshold_p_calibrated is None for r in real_rules.list_rules())

    clock = FixedClock()
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")
    ing = GraphClient("ingestion", "0.1.0", "enc-real-mnm", store, clock=clock, id_factory=ids)
    ing.create_case("pat-real-mnm", context=PatientContext(age_years=50, sex="M", setting="ED"))
    ing.add_finding(
        _sf("f-hypo", "enc-real-mnm", system="LOINC", code="8480-6", display="SBP", kind=FindingKind.VITAL, value=78.0, unit="mm[Hg]"),
        _syn_trace(ing_id="ing-hypo", clinically_approved=False),
    )

    safety = MustNotMissSafetyEngine(
        real_rules, clock=clock, require_clinically_approved_rules=True
    ).evaluate_from_graph(ing)

    assert len(safety.unresolved_unapproved_conditions) == 4
    sepsis = safety.assessments["mnm-sepsis"]
    assert sepsis.status == SafetyAssessmentStatus.UNRESOLVED_UNAPPROVED_RULES
    assert sepsis.clinically_approved_rule is False
    assert sepsis.threshold_status == "UNAVAILABLE"
    assert sepsis.alert_threshold_p_calibrated is None
    assert any("unapproved" in lim.lower() for lim in sepsis.limitations)
    store.close()


def test_bayesian_high_probability_for_another_disease_cannot_suppress_mnm_escalation(
    project_root: Path,
) -> None:
    rules = _make_approved_synthetic_mnm_ruleset(project_root)
    bayes_kb = _build_synthetic_fixture_kb()
    clock = FixedClock()
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")

    ing = GraphClient("ingestion", "0.1.0", "enc-indep", store, clock=clock, id_factory=ids)
    scorer = GraphClient("scorer", "0.1.0", "enc-indep", store, clock=clock, id_factory=ids)
    ing.create_case("pat-indep", context=PatientContext(age_years=32, sex="M", setting="OPD"))

    # Add strong Dengue Bayesian evidence (CBC + Retro-orbital + NS1 -> p ~ 0.968)
    ing.add_finding(_sf("f-plt", "enc-indep", system="LOINC", code="777-3", display="Platelets", kind=FindingKind.LAB, trust_tier=TrustTier.T4), _syn_trace(ing_id="i1"))
    ing.add_finding(_sf("f-wbc", "enc-indep", system="LOINC", code="6690-2", display="WBC", kind=FindingKind.LAB, trust_tier=TrustTier.T4), _syn_trace(ing_id="i2"))
    ing.add_finding(_sf("f-ret", "enc-indep", system="SNOMED-CT", code="404684003", display="Retro-orbital", trust_tier=TrustTier.T1), _syn_trace(ing_id="i3"))
    ing.add_finding(_sf("f-ns1", "enc-indep", system="LOCAL", code="LAB-NS1", display="NS1", kind=FindingKind.LAB, trust_tier=TrustTier.T2), _syn_trace(ing_id="i4"))
    # Simultaneously add Meningitis red flag (Neck stiffness)
    ing.add_finding(_sf("f-neck", "enc-indep", system="SNOMED-CT", code="161882006", display="Neck stiffness", trust_tier=TrustTier.T1), _syn_trace(ing_id="i5"))

    events_before = len(scorer.events())
    ver_before = scorer.view().version

    bayes_cohort = BayesianReasoningEngine(bayes_kb, clock=clock).evaluate_conditions(scorer.view())
    assert bayes_cohort.results["cond-syn-dengue"].posterior_probability > 0.90

    safety = MustNotMissSafetyEngine(rules, clock=clock).evaluate_from_graph(
        scorer, bayesian_results=bayes_cohort
    )
    assert safety.any_escalation_required is True
    assert "mnm-meningitis" in safety.escalated_conditions
    men = safety.assessments["mnm-meningitis"]
    assert men.suppressed_by_bayesian_ranking is False
    assert men.highest_other_bayesian_condition == "Synthetic Test Dengue"
    assert men.highest_other_bayesian_posterior > 0.90

    # Read-only guarantee
    assert len(scorer.events()) == events_before
    assert scorer.view().version == ver_before
    store.close()
