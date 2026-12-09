"""Synthetic unit tests for MedAgents Bayesian math, eligibility rules, stability, and reproducibility."""

import math
from datetime import UTC, datetime

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import SchemaValidationError
from src.common.models import (
    CaseView,
    Concept,
    Finding,
    FindingConfirmation,
    FindingNode,
    IngestedTraceability,
    PatientContext,
    Provenance,
)
from src.common.types import (
    Assertion,
    ConfirmationStatus,
    ExtractionMethod,
    FindingKind,
    MappingStatus,
    ProvenanceSourceType,
    ReviewStatus,
    TrustTier,
    ValidationStatus,
)
from src.graph import GraphClient, SQLiteCaseGraphStore
from src.reasoning import (
    BayesianReasoningEngine,
    ConditionDefinition,
    EvidenceDirection,
    ExclusionReason,
    IllnessDayWindow,
    KBLikelihoodRatio,
    KnowledgeBase,
    NormalizationMode,
    PriorEntry,
    ReasoningStatus,
    clip_lr,
    log_odds_to_prob,
    prob_to_log_odds,
    prob_to_odds,
    validate_probability,
)


def _syn_trace(
    *,
    ing_id: str,
    validation_status: ValidationStatus = ValidationStatus.ACCEPTED,
    clinically_approved: bool = True,
) -> IngestedTraceability:
    return IngestedTraceability(
        source_dataset="SYNTHETIC_TEST_FIXTURE_NOT_CLINICAL_DATA",
        source_system="synthetic_fixture",
        original_source_id="SRC-TEST-1",
        original_record_id=ing_id,
        ingestion_record_id=ing_id,
        run_id="run-test-1",
        validation_status=validation_status,
        review_status=(
            ReviewStatus.CLINICALLY_APPROVED
            if clinically_approved
            else ReviewStatus.PENDING_CLINICIAN_REVIEW
        ),
        clinically_approved=clinically_approved,
        mapping_status=MappingStatus.VERIFIED,
    )


def _syn_finding(
    *,
    fid: str,
    enc_id: str,
    system: str,
    code: str,
    display: str,
    assertion: Assertion = Assertion.PRESENT,
    trust_tier: TrustTier = TrustTier.T1,
    kind: FindingKind = FindingKind.SYMPTOM,
    duration_days: float | None = 4.0,
) -> Finding:
    return Finding(
        id=fid,
        encounter_id=enc_id,
        kind=kind,
        code=Concept(system=system, code=code, display=display),  # type: ignore[arg-type]
        assertion=assertion,
        duration_days=duration_days,
        provenance=Provenance(
            source_id="SRC-TEST-1",
            source_type=ProvenanceSourceType.EXAM_FORM,
            extractor="synthetic_test@0.1",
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


def _build_synthetic_fixture_kb() -> KnowledgeBase:
    """Synthetic fixture KB matching docs/WORKED-EXAMPLE math (NOT real clinical parameters)."""
    dengue = ConditionDefinition(
        condition_id="cond-syn-dengue",
        name="Synthetic Test Dengue",
        snomed_ct="38362002",
        clinically_approved=True,
    )
    scrub = ConditionDefinition(
        condition_id="cond-syn-scrub",
        name="Synthetic Test Scrub Typhus",
        snomed_ct="77970007",
        clinically_approved=True,
    )
    lepto = ConditionDefinition(
        condition_id="cond-syn-lepto",
        name="Synthetic Test Leptospirosis",
        snomed_ct="77386006",
        clinically_approved=True,
    )
    chik = ConditionDefinition(
        condition_id="cond-syn-chik",
        name="Synthetic Test Chikungunya (No Prior)",
        snomed_ct="111864006",
        clinically_approved=True,
    )

    priors = [
        PriorEntry(
            condition_id="cond-syn-dengue",
            disease_code="38362002",
            prior=0.20,
            clinical_setting="OPD",
            region="south_india",
            season="monsoon",
            source_id="SRC-FIXTURE-PRIOR-1",
            citation="Synthetic Test Fixture Only (eval/golden/worked-example.json)",
            clinically_approved=True,
        ),
        PriorEntry(
            condition_id="cond-syn-scrub",
            disease_code="77970007",
            prior=0.06,
            clinical_setting="OPD",
            region="south_india",
            season="monsoon",
            source_id="SRC-FIXTURE-PRIOR-1",
            citation="Synthetic Test Fixture Only",
            clinically_approved=True,
        ),
        PriorEntry(
            condition_id="cond-syn-lepto",
            disease_code="77386006",
            prior=0.04,
            clinical_setting="OPD",
            region="south_india",
            season="monsoon",
            source_id="SRC-FIXTURE-PRIOR-1",
            citation="Synthetic Test Fixture Only",
            clinically_approved=True,
        ),
    ]

    lrs = [
        KBLikelihoodRatio(
            id="lr-syn-plt",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOINC", code="777-3", display="Platelets low"),
            finding_group="cbc_dengue_pattern",
            is_group_combined=False,
            lr_positive=3.0,
            lr_negative=0.7,
            population="Synthetic India OPD adult fever",
            geographic_setting="India",
            clinical_setting="Outpatient / OPD",
            confidence_intervals="Synthetic 95% CI 2.1-4.2",
            source_id="SRC-FIX-IND",
            source_type="study",
            citation="Synthetic Fixture Study 1",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-wbc",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOINC", code="6690-2", display="WBC low"),
            finding_group="cbc_dengue_pattern",
            is_group_combined=False,
            lr_positive=2.0,
            lr_negative=0.8,
            population="Synthetic India OPD adult fever",
            geographic_setting="India",
            clinical_setting="Outpatient / OPD",
            source_id="SRC-FIX-IND",
            source_type="study",
            citation="Synthetic Fixture Study 1",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-cbc-combined",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOCAL", code="CBC_PATTERN", display="CBC Dengue Pattern"),
            finding_group="cbc_dengue_pattern",
            is_group_combined=True,
            lr_positive=4.0,
            lr_negative=0.6,
            population="Synthetic India OPD adult fever",
            geographic_setting="India",
            clinical_setting="Outpatient / OPD",
            source_id="SRC-FIX-CBC",
            source_type="study",
            citation="Synthetic Combined CBC Pattern Study",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-retro",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="SNOMED-CT", code="404684003", display="Retro-orbital pain"),
            lr_positive=1.5,
            lr_negative=0.9,
            population="Synthetic non-India inpatient dengue cohort",
            geographic_setting="Philippines (non-India)",
            clinical_setting="Inpatient hospital ward",
            limitations="Small non-India inpatient cohort",
            source_id="SRC-FIX-EXT",
            source_type="study",
            citation="Synthetic External Study",
            quality="moderate",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-ns1",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOCAL", code="LAB-NS1", display="Dengue NS1"),
            lr_positive=20.0,
            lr_negative=0.3,
            valid_illness_days=IllnessDayWindow(**{"from": 1, "to": 6}),
            population="Synthetic India OPD acute phase",
            geographic_setting="India",
            clinical_setting="Outpatient / OPD",
            source_id="SRC-FIX-NS1",
            source_type="systematic_review",
            citation="Synthetic NS1 Meta-analysis",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        # Scrub typhus LRs
        KBLikelihoodRatio(
            id="lr-syn-eschar-scrub",
            disease=Concept(system="SNOMED-CT", code="77970007", display="Synthetic Scrub Typhus"),
            finding=Concept(system="SNOMED-CT", code="48055004", display="Eschar"),
            lr_positive=10.0,
            lr_negative=0.6,
            population="Synthetic India adult AFI",
            geographic_setting="India",
            clinical_setting="Outpatient / ED",
            source_id="SRC-FIX-SCRUB",
            source_type="study",
            citation="Synthetic Scrub Study",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-plt-scrub",
            disease=Concept(system="SNOMED-CT", code="77970007", display="Synthetic Scrub Typhus"),
            finding=Concept(system="LOINC", code="777-3", display="Platelets low"),
            lr_positive=1.5,
            lr_negative=0.8,
            population="Synthetic India adult AFI",
            geographic_setting="India",
            clinical_setting="Outpatient / ED",
            source_id="SRC-FIX-SCRUB",
            source_type="study",
            citation="Synthetic Scrub Study",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        # Group WITHOUT combined LR + expert-opinion LR + null LR + unapproved LR
        KBLikelihoodRatio(
            id="lr-syn-grp-a",
            disease=Concept(system="SNOMED-CT", code="77386006", display="Synthetic Leptospirosis"),
            finding=Concept(system="LOCAL", code="LEPTO_A", display="Lepto exposure A"),
            finding_group="lepto_exposure_cluster",
            lr_positive=2.0,
            population="Synthetic India",
            source_id="SRC-FIX-L",
            source_type="study",
            citation="Synthetic Lepto A",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-grp-b",
            disease=Concept(system="SNOMED-CT", code="77386006", display="Synthetic Leptospirosis"),
            finding=Concept(system="LOCAL", code="LEPTO_B", display="Lepto exposure B"),
            finding_group="lepto_exposure_cluster",
            lr_positive=4.0,
            population="Synthetic India",
            source_id="SRC-FIX-L",
            source_type="study",
            citation="Synthetic Lepto B",
            quality="high",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-expert",
            disease=Concept(system="SNOMED-CT", code="77386006", display="Synthetic Leptospirosis"),
            finding=Concept(system="LOCAL", code="EXPERT_SIGN", display="Expert sign"),
            lr_positive=5.0,
            population="Synthetic Expert",
            source_id="SRC-FIX-EXP",
            source_type="expert_opinion",
            citation="Synthetic Expert Panel",
            quality="expert-opinion",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-null-lr",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOCAL", code="NULL_LR_TEST", display="Null LR Assay"),
            lr_positive=None,
            lr_negative=None,
            sensitivity=0.80,
            specificity=0.95,
            population="Synthetic Study",
            source_id="SRC-FIX-NULL",
            source_type="study",
            citation="Synthetic Null LR Paper",
            quality="moderate",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
        KBLikelihoodRatio(
            id="lr-syn-unapproved",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOCAL", code="UNAPPROVED_SIGN", display="Unapproved Sign"),
            lr_positive=3.5,
            population="Synthetic Study",
            source_id="SRC-FIX-UNAPP",
            source_type="study",
            citation="Synthetic Unreviewed Paper",
            quality="low",
            reviewed_by=["PENDING_CLINICAL_LEAD_REVIEW", "PENDING_SECOND_CLINICIAN_REVIEW"],
            clinically_approved=False,
        ),
        KBLikelihoodRatio(
            id="lr-syn-dir-bad",
            disease=Concept(system="SNOMED-CT", code="38362002", display="Synthetic Dengue"),
            finding=Concept(system="LOCAL", code="BAD_DIR", display="Direction Mismatch"),
            lr_positive=0.4,
            expected_direction=EvidenceDirection.SUPPORT,
            population="Synthetic Study",
            source_id="SRC-FIX-DIR",
            source_type="study",
            citation="Synthetic Direction Conflict Paper",
            quality="moderate",
            reviewed_by=["clin-lead", "clin-2"],
            clinically_approved=True,
        ),
    ]

    return KnowledgeBase.from_fixtures(
        conditions=[dengue, scrub, lepto, chik],
        priors=priors,
        likelihood_ratios=lrs,
    )


def _create_case_with_findings(findings: list[Finding], *, setting: str = "OPD") -> CaseView:
    store = SQLiteCaseGraphStore(":memory:")
    clock = FixedClock(datetime(2026, 12, 6, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    ing = GraphClient("ingestion", "0.1.0", "enc-syn-1", store, clock=clock, id_factory=ids)
    ing.create_case("pat-syn-1", context=PatientContext(age_years=32, sex="M", setting=setting, season="monsoon", region="south_india"))
    for idx, f in enumerate(findings):
        ing.add_finding(f, _syn_trace(ing_id=f"ing-{idx}-{f.id}"))
    return ing.view()


def test_prior_odds_conversion_and_extreme_bounds() -> None:
    assert prob_to_odds(0.20) == pytest.approx(0.25, rel=1e-9)
    assert prob_to_log_odds(0.20) == pytest.approx(math.log(0.25), rel=1e-9)
    assert log_odds_to_prob(prob_to_log_odds(0.20)) == pytest.approx(0.20, rel=1e-9)

    for invalid in (0.0, 1.0, -0.1, 1.2, float("nan"), float("inf")):
        with pytest.raises(SchemaValidationError):
            validate_probability(invalid)

    assert log_odds_to_prob(2000.0) == 1.0
    assert log_odds_to_prob(-2000.0) == 0.0
    assert clip_lr(5.0, "expert-opinion") == (2.0, True)
    assert clip_lr(0.2, "expert-opinion") == (0.5, True)
    assert clip_lr(5.0, "high") == (5.0, False)

    # Extreme numerical stability inside full engine: 1e-6 prior + 150 extreme LR updates without OverflowError
    ext_cond = ConditionDefinition(
        condition_id="cond-ext",
        name="Extreme Synthetic Test",
        snomed_ct="999999",
        clinically_approved=True,
    )
    ext_lrs = [
        KBLikelihoodRatio(
            id=f"lr-ext-{i}",
            disease=Concept(system="SNOMED-CT", code="999999", display="Extreme"),
            finding=Concept(system="LOCAL", code=f"EXT_{i}", display=f"Ext {i}"),
            lr_positive=1e6,
            lr_negative=1e-6,
            population="Synthetic Extreme",
            source_id="SRC-EXT",
            source_type="study",
            citation="Synthetic Extreme Fixture",
            quality="high",
            reviewed_by=["c1", "c2"],
            clinically_approved=True,
        )
        for i in range(150)
    ]
    ext_kb = KnowledgeBase.from_fixtures(
        conditions=[ext_cond],
        priors=[
            PriorEntry(
                condition_id="cond-ext",
                disease_code="999999",
                prior=1e-6,
                source_id="SRC-EXT",
                citation="Synthetic Extreme Prior",
                clinically_approved=True,
            )
        ],
        likelihood_ratios=ext_lrs,
    )
    ext_findings = [
        _syn_finding(
            fid=f"f-ext-{i}",
            enc_id="enc-syn-1",
            system="LOCAL",
            code=f"EXT_{i}",
            display=f"Ext {i}",
            trust_tier=TrustTier.T1,
        )
        for i in range(150)
    ]
    ext_view = _create_case_with_findings(ext_findings)
    ext_res = BayesianReasoningEngine(ext_kb, clock=FixedClock()).evaluate_condition(
        ext_view, "cond-ext"
    )
    assert math.isfinite(ext_res.log_odds_posterior or 0.0)
    assert math.isfinite(ext_res.posterior_odds or 0.0)
    assert ext_res.posterior_probability == 1.0
    assert any("clamped" in lim.lower() for lim in ext_res.uncertainty_and_limitations)


def test_bayesian_worked_example_dependent_group_and_sequential_updating() -> None:
    kb = _build_synthetic_fixture_kb()
    engine = BayesianReasoningEngine(kb, clock=FixedClock(datetime(2026, 12, 6, 12, 0, tzinfo=UTC)))

    # Round 1: Platelets (3.0) + WBC (2.0) in same group `cbc_dengue_pattern` -> MUST use combined 4.0 (NOT 6.0)
    # Plus Retro-orbital pain (1.5) -> prior 0.20 (odds 0.25) * 4.0 * 1.5 = 1.50 -> p = 0.600
    f_plt = _syn_finding(fid="f-plt", enc_id="enc-syn-1", system="LOINC", code="777-3", display="Platelets low", trust_tier=TrustTier.T4, kind=FindingKind.LAB)
    f_wbc = _syn_finding(fid="f-wbc", enc_id="enc-syn-1", system="LOINC", code="6690-2", display="WBC low", trust_tier=TrustTier.T4, kind=FindingKind.LAB)
    f_retro = _syn_finding(fid="f-retro", enc_id="enc-syn-1", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", trust_tier=TrustTier.T1)
    f_eschar_abs = _syn_finding(fid="f-eschar", enc_id="enc-syn-1", system="SNOMED-CT", code="48055004", display="Eschar", assertion=Assertion.ABSENT, trust_tier=TrustTier.T1)

    view = _create_case_with_findings([f_plt, f_wbc, f_retro, f_eschar_abs])
    res_dengue_r1 = engine.evaluate_condition(view, "cond-syn-dengue", illness_day=4)

    assert res_dengue_r1.prior_probability == pytest.approx(0.20)
    assert res_dengue_r1.prior_odds == pytest.approx(0.25)
    assert res_dengue_r1.posterior_odds == pytest.approx(1.50, abs=0.001)
    assert res_dengue_r1.posterior_probability == pytest.approx(0.600, abs=0.001)
    assert len(res_dengue_r1.calculation_trace) == 2
    assert res_dengue_r1.is_diagnostic_verdict is False

    # Verify individual CBC members recorded as deduplicated into group combined
    assert any(
        ex.reason == ExclusionReason.DEDUPLICATED_INTO_GROUP_COMBINED
        for ex in res_dengue_r1.excluded_evidence
    )
    # Verify non-India inpatient caveat triggered cleanly
    assert any("international/non-india" in w.lower() for w in res_dengue_r1.uncertainty_and_limitations)
    assert any("spectrum bias" in w.lower() for w in res_dengue_r1.uncertainty_and_limitations)

    # Scrub typhus: prior 0.06 (0.06383) * eschar absent (0.6) * platelets (1.5) -> odds 0.0574, p = 0.054
    res_scrub = engine.evaluate_condition(view, "cond-syn-scrub", illness_day=4)
    assert res_scrub.posterior_odds == pytest.approx(0.0574, abs=0.001)
    assert res_scrub.posterior_probability == pytest.approx(0.054, abs=0.001)

    # Round 2 sequential update: NS1 positive (LR+ = 20.0) -> 1.50 * 20 = 30.0 -> p = 0.968
    f_ns1 = FindingNode(
        id="f-ns1",
        encounter_id="enc-syn-1",
        finding=_syn_finding(fid="f-ns1", enc_id="enc-syn-1", system="LOCAL", code="LAB-NS1", display="Dengue NS1", trust_tier=TrustTier.T2, kind=FindingKind.LAB),
        traceability=_syn_trace(ing_id="ing-ns1"),
    )
    res_dengue_r2 = engine.evaluate_condition(
        view,
        "cond-syn-dengue",
        illness_day=4,
        starting_result=res_dengue_r1,
        additional_findings=[f_ns1],
    )
    assert res_dengue_r2.posterior_odds == pytest.approx(30.0, abs=0.001)
    assert res_dengue_r2.posterior_probability == pytest.approx(0.968, abs=0.001)
    assert len(res_dengue_r2.calculation_trace) == 3

    # Verify NS1 outside valid illness window (day 10 > [1, 6]) is excluded cleanly
    res_day10 = engine.evaluate_condition(
        view,
        "cond-syn-dengue",
        illness_day=10,
        starting_result=res_dengue_r1,
        additional_findings=[f_ns1],
    )
    assert res_day10.posterior_probability == pytest.approx(0.600, abs=0.001)
    assert any(
        ex.reason == ExclusionReason.OUTSIDE_VALID_ILLNESS_WINDOW
        for ex in res_day10.excluded_evidence
    )


def test_missing_prior_null_lr_unapproved_t6_and_direction_disagreement() -> None:
    kb = _build_synthetic_fixture_kb()
    engine = BayesianReasoningEngine(kb, clock=FixedClock())

    f_null = _syn_finding(fid="f-null", enc_id="enc-syn-1", system="LOCAL", code="NULL_LR_TEST", display="Null LR Assay", trust_tier=TrustTier.T2)
    f_unapp = _syn_finding(fid="f-unapp", enc_id="enc-syn-1", system="LOCAL", code="UNAPPROVED_SIGN", display="Unapproved Sign", trust_tier=TrustTier.T1)
    f_t6 = _syn_finding(fid="f-t6", enc_id="enc-syn-1", system="LOCAL", code="LAB-NS1", display="Unconfirmed NS1", trust_tier=TrustTier.T6)
    f_dir = _syn_finding(fid="f-dir", enc_id="enc-syn-1", system="LOCAL", code="BAD_DIR", display="Direction Mismatch", trust_tier=TrustTier.T1)
    f_unknown = _syn_finding(fid="f-unk", enc_id="enc-syn-1", system="SNOMED-CT", code="48055004", display="Eschar", assertion=Assertion.UNKNOWN, trust_tier=TrustTier.T1)

    view = _create_case_with_findings([f_null, f_unapp, f_t6, f_dir, f_unknown])

    # 1. Missing prior -> INSUFFICIENT_EVIDENCE with explicit unavailable status
    res_no_prior = engine.evaluate_condition(view, "cond-syn-chik")
    assert res_no_prior.status == ReasoningStatus.INSUFFICIENT_EVIDENCE
    assert res_no_prior.prior_status == "UNAVAILABLE"
    assert res_no_prior.prior_probability is None
    assert res_no_prior.posterior_probability is None

    # 2. Null LR never replaced by sensitivity/specificity, unapproved KB excluded, T6 excluded, unknown excluded, bad direction excluded
    res_dengue = engine.evaluate_condition(view, "cond-syn-dengue")
    assert res_dengue.posterior_probability == pytest.approx(0.20, abs=1e-9)
    reasons = {e.reason for e in res_dengue.excluded_evidence}
    assert {
        ExclusionReason.NULL_LR_NOT_ESTIMATED,
        ExclusionReason.UNAPPROVED_KB_EVIDENCE,
        ExclusionReason.UNCONFIRMED_T6_FINDING,
        ExclusionReason.DIRECTION_DISAGREEMENT,
        ExclusionReason.UNKNOWN_ASSERTION,
    }.issubset(reasons)


def test_dependent_group_without_combined_lr_expert_clip_and_contradictions() -> None:
    kb = _build_synthetic_fixture_kb()
    engine = BayesianReasoningEngine(kb, clock=FixedClock())

    # Lepto: cluster has 2.0 and 4.0 WITHOUT combined LR -> picks ONLY strongest (4.0)
    # Plus expert-opinion 5.0 -> clipped to 2.0 -> total LR = 4.0 * 2.0 = 8.0
    # Prior 0.04 (odds 0.04/0.96) * 8.0 = 1/3 -> posterior 0.25
    f_ga = _syn_finding(fid="f-ga", enc_id="enc-syn-1", system="LOCAL", code="LEPTO_A", display="Lepto A", trust_tier=TrustTier.T1)
    f_gb = _syn_finding(fid="f-gb", enc_id="enc-syn-1", system="LOCAL", code="LEPTO_B", display="Lepto B", trust_tier=TrustTier.T1)
    f_exp = _syn_finding(fid="f-exp", enc_id="enc-syn-1", system="LOCAL", code="EXPERT_SIGN", display="Expert", trust_tier=TrustTier.T1)

    view = _create_case_with_findings([f_ga, f_gb, f_exp])
    res_lepto = engine.evaluate_condition(view, "cond-syn-lepto")
    assert res_lepto.posterior_probability == pytest.approx(0.25, abs=1e-6)
    assert any(
        ex.reason == ExclusionReason.CORRELATED_FINDING_GROUP_SUPPRESSED
        for ex in res_lepto.excluded_evidence
    )
    assert any(u.clipped and u.lr_effective == 2.0 for u in res_lepto.likelihood_ratios_used)

    # Contradictory findings: same-tier opposing assertions -> BOTH excluded cleanly
    store = SQLiteCaseGraphStore(":memory:")
    clock = FixedClock()
    ids = SequentialIdFactory()
    ing = GraphClient("ingestion", "0.1.0", "enc-c", store, clock=clock, id_factory=ids)
    ing.create_case("pat-c", context=PatientContext(age_years=35, sex="F"))
    ing.add_finding(
        _syn_finding(fid="f-retro-pos", enc_id="enc-c", system="SNOMED-CT", code="404684003", display="Retro", assertion=Assertion.PRESENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-1"),
    )
    ing.add_finding(
        _syn_finding(fid="f-retro-neg", enc_id="enc-c", system="SNOMED-CT", code="404684003", display="Retro", assertion=Assertion.ABSENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-2"),
    )
    res_conflict = engine.evaluate_condition(ing.view(), "cond-syn-dengue")
    assert res_conflict.posterior_probability == pytest.approx(0.20, abs=1e-9)
    assert all(
        ex.reason == ExclusionReason.CONTRADICTORY_EVIDENCE_UNRESOLVED
        for ex in res_conflict.excluded_evidence
    )


def test_normalization_modes_extreme_stability_and_reproducibility() -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 6, 12, 0, tzinfo=UTC))
    engine = BayesianReasoningEngine(kb, clock=clock)

    f_retro = _syn_finding(fid="f-retro", enc_id="enc-syn-1", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", trust_tier=TrustTier.T1)
    f_plt = _syn_finding(fid="f-plt", enc_id="enc-syn-1", system="LOINC", code="777-3", display="Platelets low", trust_tier=TrustTier.T4)

    view1 = _create_case_with_findings([f_retro, f_plt])
    view2 = _create_case_with_findings([f_plt, f_retro])  # Reversed finding insertion order

    # Cohort with NONE normalization vs MUTUALLY_EXCLUSIVE normalization
    cohort_none = engine.evaluate_conditions(view1, normalization_mode=NormalizationMode.NONE)
    assert "cond-syn-chik" in cohort_none.insufficient_evidence_conditions
    assert all(r.normalized_probability is None for r in cohort_none.results.values())

    cohort_norm = engine.evaluate_conditions(view1, normalization_mode=NormalizationMode.MUTUALLY_EXCLUSIVE)
    assert cohort_norm.normalization_sum_check == pytest.approx(1.0, abs=1e-12)

    # Shuffled order produces identical posterior & steps
    cohort_rev = engine.evaluate_conditions(view2, normalization_mode=NormalizationMode.MUTUALLY_EXCLUSIVE)
    assert cohort_norm.results["cond-syn-dengue"] == cohort_rev.results["cond-syn-dengue"]
