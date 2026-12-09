"""Integration tests connecting EvidenceVerificationEngine with Case Graph and BayesianReasoningEngine."""

from datetime import UTC, datetime
from pathlib import Path

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.models import PatientContext
from src.common.types import Assertion, TrustTier
from src.graph import GraphClient, SQLiteCaseGraphStore
from src.reasoning import BayesianReasoningEngine, KnowledgeBase, ReasoningStatus
from src.verifiers import (
    Claim,
    ClaimType,
    EvidenceVerificationEngine,
    EvidenceVerificationOutcome,
    VerdictResult,
)
from tests.reasoning.test_bayesian_engine import (
    _build_synthetic_fixture_kb,
    _syn_finding,
    _syn_trace,
)


def test_verifier_integrates_with_case_graph_and_bayesian_engine_read_only() -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 6, 16, 30, tzinfo=UTC))
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")

    ing = GraphClient("ingestion", "0.1.0", "enc-int-1", store, clock=clock, id_factory=ids)
    ver_client = GraphClient("verifiers", "0.1.0", "enc-int-1", store, clock=clock, id_factory=ids)
    scorer_client = GraphClient("scorer", "0.1.0", "enc-int-1", store, clock=clock, id_factory=ids)

    ing.create_case("pat-int-1", context=PatientContext(age_years=33, sex="M", setting="OPD"))
    ing.add_finding(
        _syn_finding(fid="f-retro", enc_id="enc-int-1", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-1", clinically_approved=True),
    )
    ing.add_finding(
        _syn_finding(fid="f-t6-ns1", enc_id="enc-int-1", system="LOCAL", code="LAB-NS1", display="Dengue NS1", trust_tier=TrustTier.T6),
        _syn_trace(ing_id="ing-2", clinically_approved=False),
    )

    events_before = len(ver_client.events())
    version_before = ver_client.view().version

    bayes_engine = BayesianReasoningEngine(kb, clock=clock)
    cohort_res = bayes_engine.evaluate_conditions(scorer_client.view())

    claims = [
        Claim(
            claim_id="c-retro",
            encounter_id="enc-int-1",
            type=ClaimType.FINDING_DISEASE_LINK,
            finding_id="f-retro",
            hypothesis_id="cond-syn-dengue",
            proposed_relation="supports",
            proposed_by="proposer@0.1",
        ),
        Claim(
            claim_id="c-t6-ns1",
            encounter_id="enc-int-1",
            type=ClaimType.FINDING_DISEASE_LINK,
            finding_id="f-t6-ns1",
            hypothesis_id="cond-syn-dengue",
            proposed_relation="supports",
            proposed_by="proposer@0.1",
        ),
    ]

    verifier_engine = EvidenceVerificationEngine(kb, clock=clock, id_factory=ids)
    report = verifier_engine.verify_from_graph(
        ver_client,
        claims=claims,
        bayesian_results=cohort_res,
    )

    # Zero Bayesian alignment issues (Bayesian engine correctly ignored T6 finding)
    assert report.bayesian_alignment_issues == []
    assert "f-retro" in report.verified_finding_ids
    assert "f-t6-ns1" in report.unverified_finding_ids
    assert "c-t6-ns1" in report.unsupported_claims

    verdicts = {v.claim_id: v for v in report.claim_verdicts}
    assert verdicts["c-retro"].result == VerdictResult.SUPPORT
    assert verdicts["c-t6-ns1"].result == VerdictResult.UNVERIFIABLE

    # Read-only guarantee: Case Graph events & version untouched
    assert len(ver_client.events()) == events_before
    assert ver_client.view().version == version_before
    store.close()


def test_verifier_preserves_real_kb_unapproved_status(project_root: Path) -> None:
    kb = KnowledgeBase.load(
        project_root / "kb",
        schema_path=project_root / "schemas" / "likelihood-ratio.schema.json",
    )
    clock = FixedClock()
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")
    ing = GraphClient("ingestion", "0.1.0", "enc-real-v", store, clock=clock, id_factory=ids)
    ing.create_case("pat-real-v", context=PatientContext(age_years=35, sex="F", setting="OPD"))
    ing.add_finding(
        _syn_finding(fid="f-dysuria", enc_id="enc-real-v", system="SNOMED-CT", code="49650001", display="Dysuria", assertion=Assertion.PRESENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="ing-dys", clinically_approved=False),
    )

    claim = Claim(
        claim_id="c-uti-dysuria",
        encounter_id="enc-real-v",
        type=ClaimType.FINDING_DISEASE_LINK,
        finding_id="f-dysuria",
        hypothesis_id="cond-uti",
        proposed_relation="supports",
        proposed_by="proposer@0.1",
    )
    bayes = BayesianReasoningEngine(kb, clock=clock).evaluate_condition(ing.view(), "cond-uti")
    assert bayes.status == ReasoningStatus.INSUFFICIENT_EVIDENCE

    report = EvidenceVerificationEngine(kb, clock=clock, id_factory=ids).verify_case(
        ing.view(),
        claims=[claim],
        bayesian_results=[bayes],
    )
    assert report.contains_unapproved_evidence is True
    assert report.finding_audits[0].clinically_approved is False
    assert report.finding_audits[0].outcome == EvidenceVerificationOutcome.VERIFIED_WITH_CAVEATS
    # Real KB lr-0008 is NOT clinically approved -> MUST return UNVERIFIABLE, not SUPPORT
    assert report.claim_verdicts[0].result == VerdictResult.UNVERIFIABLE
    store.close()
