"""Synthetic unit tests for deterministic & optional LLM evidence verifiers (P1-4)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import PermissionDenied
from src.common.models import (
    CaseView,
    Concept,
    Finding,
    FindingConfirmation,
    FindingNode,
    IngestedTraceability,
    PatientCase,
    PatientContext,
    Provenance,
    ReferenceRange,
)
from src.common.types import (
    Assertion,
    ConfirmationStatus,
    ExtractionMethod,
    FindingInterpretation,
    FindingKind,
    ProvenanceSourceType,
    TrustTier,
    ValidationStatus,
)
from src.graph import GraphClient, SQLiteCaseGraphStore
from src.verifiers import (
    Citation,
    Claim,
    ClaimType,
    EvidenceVerificationEngine,
    KBLinkChecker,
    OptionalCitationJudge,
    VerdictResult,
)
from tests.reasoning.test_bayesian_engine import (
    _build_synthetic_fixture_kb,
    _syn_finding,
    _syn_trace,
)


class _MockLLMJudgeBackend:
    model_name = "mock-judge-model@1.0"

    def __init__(self, result: VerdictResult, quote: str) -> None:
        self._result = result
        self._quote = quote

    def judge_citation(self, claim: Claim, corpus_text: str) -> tuple[VerdictResult, Citation | None, str]:
        return (
            self._result,
            Citation(source="mock-corpus@1.0", chunk_id="chunk-1", quote=self._quote),
            "Mock judge rationale",
        )


def test_provenance_missing_source_checkpoint1_duplicates_and_t1_t6_tiers() -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 6, 16, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    engine = EvidenceVerificationEngine(kb, clock=clock, id_factory=ids)

    # Construct CaseView directly to test missing provenance, missing source ref, T1-T6, duplicates, CP1 rejection
    case = PatientCase(
        id="case-enc-v1",
        encounter_id="enc-v1",
        patient_id="pat-v1",
        context=PatientContext(age_years=30, sex="M", setting="OPD"),
        created_at=clock.now(),
    )

    # 1. Valid T1 clinically approved finding with traceable source
    fn_valid = FindingNode(
        id="f-t1-ok",
        encounter_id="enc-v1",
        finding=_syn_finding(fid="f-t1-ok", enc_id="enc-v1", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", trust_tier=TrustTier.T1),
        traceability=_syn_trace(ing_id="ing-1", clinically_approved=True),
    )
    # 2. Duplicate of f-t1-ok
    fn_dup = FindingNode(
        id="f-t1-dup",
        encounter_id="enc-v1",
        finding=_syn_finding(fid="f-t1-dup", enc_id="enc-v1", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", trust_tier=TrustTier.T1),
        traceability=_syn_trace(ing_id="ing-2", clinically_approved=True),
    )
    # 3. T6 unconfirmed finding (valid provenance, not clinically approved)
    fn_t6 = FindingNode(
        id="f-t6-unconf",
        encounter_id="enc-v1",
        finding=_syn_finding(fid="f-t6-unconf", enc_id="enc-v1", system="LOCAL", code="LAB-NS1", display="Dengue NS1", trust_tier=TrustTier.T6),
        traceability=_syn_trace(ing_id="ing-3", clinically_approved=False),
    )
    # 4. Checkpoint 1 rejected finding
    fn_cp1_rej = FindingNode(
        id="f-cp1-rej",
        encounter_id="enc-v1",
        finding=_syn_finding(fid="f-cp1-rej", enc_id="enc-v1", system="LOINC", code="777-3", display="Platelets", trust_tier=TrustTier.T2),
        traceability=_syn_trace(ing_id="ing-4", validation_status=ValidationStatus.REJECTED, clinically_approved=False),
    )
    # 5. Missing source_id provenance & missing source traceability
    bad_prov_finding = Finding(
        id="f-no-src",
        encounter_id="enc-v1",
        kind=FindingKind.SYMPTOM,
        code=Concept(system="LOCAL", code="SYM-X", display="Sym X"),
        assertion=Assertion.PRESENT,
        provenance=Provenance(
            source_id="",
            source_type=ProvenanceSourceType.INTAKE_FORM,
            extractor="",
            method=ExtractionMethod.FIELD_MAPPING,
        ),
        trust_tier=TrustTier.T1,
        confirmation=FindingConfirmation(status=ConfirmationStatus.CONFIRMED),
    )
    fn_no_src = FindingNode(
        id="f-no-src",
        encounter_id="enc-v1",
        finding=bad_prov_finding,
        traceability=IngestedTraceability(
            source_dataset="syn",
            source_system="syn",
            original_source_id="",
            ingestion_record_id=None,
            validation_status=ValidationStatus.ACCEPTED,
            clinically_approved=False,
        ),
    )

    view = CaseView(
        encounter_id="enc-v1",
        patient_id="pat-v1",
        version=1,
        case=case,
        finding_nodes=[fn_valid, fn_dup, fn_t6, fn_cp1_rej, fn_no_src],
    )
    report = engine.verify_case(view)

    assert report.is_final_diagnostic_verdict is False
    assert "f-t1-ok" in report.verified_finding_ids
    assert "f-t1-dup" in report.duplicate_finding_ids
    assert "f-t6-unconf" in report.unverified_finding_ids
    assert "f-cp1-rej" in report.rejected_finding_ids
    assert "f-no-src" in report.rejected_finding_ids
    assert report.contains_unapproved_evidence is True

    # Ensure unapproved T6 finding NEVER gets promoted to clinically_approved=True
    t6_audit = next(a for a in report.finding_audits if a.finding_id == "f-t6-unconf")
    assert t6_audit.clinically_approved is False
    assert t6_audit.is_observed_finding is True
    assert t6_audit.is_reference_label is False


def test_contradictions_unsupported_claims_lab_interpreter_and_verdict_schema(
    project_root: Path,
) -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock()
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(":memory:")
    ing = GraphClient("ingestion", "0.1.0", "enc-v2", store, clock=clock, id_factory=ids)
    ver_client = GraphClient("verifiers", "0.1.0", "enc-v2", store, clock=clock, id_factory=ids)

    ing.create_case("pat-v2", context=PatientContext(age_years=40, sex="F"))
    ing.add_finding(
        _syn_finding(fid="f-p1", enc_id="enc-v2", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", assertion=Assertion.PRESENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="i1", clinically_approved=True),
    )
    ing.add_finding(
        _syn_finding(fid="f-p2", enc_id="enc-v2", system="SNOMED-CT", code="404684003", display="Retro-orbital pain", assertion=Assertion.ABSENT, trust_tier=TrustTier.T1),
        _syn_trace(ing_id="i2", clinically_approved=True),
    )
    f_lab_bad_interp = Finding(
        id="f-lab-mismatch",
        encounter_id="enc-v2",
        kind=FindingKind.LAB,
        code=Concept(system="LOINC", code="777-3", display="Platelets"),
        value=80.0,
        unit="10*3/uL",
        reference_range=ReferenceRange(low=150.0, high=450.0, source="local-lab"),
        interpretation=FindingInterpretation.NORMAL,  # Contradicts 80 < 150!
        assertion=Assertion.PRESENT,
        provenance=Provenance(
            source_id="SRC-LIS",
            source_type=ProvenanceSourceType.LAB_LIS,
            extractor="test@0.1",
            method=ExtractionMethod.FIELD_MAPPING,
        ),
        trust_tier=TrustTier.T2,
        confirmation=FindingConfirmation(status=ConfirmationStatus.CONFIRMED),
    )
    ing.add_finding(f_lab_bad_interp, _syn_trace(ing_id="i3", clinically_approved=True))

    claims = [
        Claim(
            claim_id="c-supported",
            encounter_id="enc-v2",
            type=ClaimType.FINDING_DISEASE_LINK,
            finding_id="f-lab-mismatch",
            hypothesis_id="cond-syn-dengue",
            proposed_relation="supports",
            proposed_by="synthetic_proposer@0.1",
        ),
        Claim(
            claim_id="c-unsupported-missing-finding",
            encounter_id="enc-v2",
            type=ClaimType.FINDING_DISEASE_LINK,
            finding_id="f-does-not-exist",
            hypothesis_id="cond-syn-dengue",
            proposed_relation="supports",
            proposed_by="synthetic_proposer@0.1",
        ),
        Claim(
            claim_id="c-consistency-conflict",
            encounter_id="enc-v2",
            type=ClaimType.FACT_CONSISTENCY,
            finding_id="f-p1",
            proposed_by="synthetic_checker@0.1",
        ),
        Claim(
            claim_id="c-lab-mismatch",
            encounter_id="enc-v2",
            type=ClaimType.LAB_INTERPRETATION,
            finding_id="f-lab-mismatch",
            proposed_by="synthetic_lab@0.1",
        ),
    ]

    engine = EvidenceVerificationEngine(kb, clock=clock, id_factory=ids)
    report = engine.verify_from_graph(ver_client, claims=claims)

    assert "f-p1" in report.contradicted_finding_ids
    assert "f-p2" in report.contradicted_finding_ids
    assert "c-unsupported-missing-finding" in report.unsupported_claims

    verdicts_by_claim = {v.claim_id: v for v in report.claim_verdicts}
    assert verdicts_by_claim["c-supported"].result == VerdictResult.SUPPORT
    assert verdicts_by_claim["c-supported"].kb_entry == "lr-syn-plt"
    assert verdicts_by_claim["c-unsupported-missing-finding"].result == VerdictResult.UNVERIFIABLE
    assert verdicts_by_claim["c-consistency-conflict"].result == VerdictResult.REFUTE
    assert verdicts_by_claim["c-lab-mismatch"].result == VerdictResult.REFUTE

    # Verify every emitted Verdict passes schemas/verdict.schema.json strictly
    verdict_schema = json.loads((project_root / "schemas" / "verdict.schema.json").read_text(encoding="utf-8"))
    for v in report.claim_verdicts:
        jsonschema.validate(instance=v.to_schema_dict(), schema=verdict_schema)

    # Permission check: verifier GraphClient cannot add findings
    with pytest.raises(PermissionDenied):
        ver_client.add_finding(f_lab_bad_interp, _syn_trace(ing_id="i4"))
    store.close()


def test_optional_llm_judge_span_guard_and_deterministic_wins() -> None:
    kb = _build_synthetic_fixture_kb()
    view = CaseView(
        encounter_id="enc-llm",
        patient_id="pat-llm",
        version=1,
        case=PatientCase(
            id="case-enc-llm",
            encounter_id="enc-llm",
            patient_id="pat-llm",
            context=PatientContext(age_years=28, sex="F"),
            created_at=datetime(2026, 12, 6, tzinfo=UTC),
        ),
        finding_nodes=[
            FindingNode(
                id="f-plt",
                encounter_id="enc-llm",
                finding=_syn_finding(fid="f-plt", enc_id="enc-llm", system="LOINC", code="777-3", display="Platelets", trust_tier=TrustTier.T2),
                traceability=_syn_trace(ing_id="ing-llm", clinically_approved=True),
            )
        ],
    )
    claim = Claim(
        claim_id="c-llm",
        encounter_id="enc-llm",
        type=ClaimType.FINDING_DISEASE_LINK,
        finding_id="f-plt",
        hypothesis_id="cond-syn-dengue",
        proposed_relation="refutes",  # Deliberately wrong: LR+ is 3.0 (>1), so KBLinkChecker REFUTEs
        proposed_by="proposer@0.1",
    )

    # 1. No backend -> UNVERIFIABLE(tool_unavailable)
    no_backend = OptionalCitationJudge()
    v_unavail = no_backend.verify(claim, view, kb)
    assert v_unavail.result == VerdictResult.UNVERIFIABLE
    assert v_unavail.deterministic is False

    # 2. Hallucinated quote not in corpus -> rejected to UNVERIFIABLE
    bad_quote_judge = OptionalCitationJudge(
        backend=_MockLLMJudgeBackend(VerdictResult.SUPPORT, "invented quote"),
        corpus_lookup={"cond-syn-dengue": "Thrombocytopenia supports dengue in acute fever."},
    )
    v_bad = bad_quote_judge.verify(claim, view, kb)
    assert v_bad.result == VerdictResult.UNVERIFIABLE

    # 3. Deterministic KBLinkChecker wins over LLM judge SUPPORT
    valid_quote_judge = OptionalCitationJudge(
        backend=_MockLLMJudgeBackend(VerdictResult.SUPPORT, "Thrombocytopenia supports dengue"),
        corpus_lookup={"cond-syn-dengue": "Thrombocytopenia supports dengue in acute fever."},
    )
    engine = EvidenceVerificationEngine(
        kb,
        verifiers=[KBLinkChecker(), valid_quote_judge],
    )
    verdicts = engine.verify_claim(claim, view)
    assert len(verdicts) == 1
    assert verdicts[0].deterministic is True
    assert verdicts[0].result == VerdictResult.REFUTE
