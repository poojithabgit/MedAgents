"""Synthetic tests for Case Graph persistence, relationships, reconstruction, and isolation."""

import json
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import (
    CaseNotFoundError,
    DuplicateEdgeError,
    DuplicateNodeError,
    PermissionDenied,
    ReferentialIntegrityError,
    SchemaValidationError,
    StaleVersion,
)
from src.common.models import (
    Concept,
    Finding,
    FindingConfirmation,
    IngestedTraceability,
    PatientContext,
    Provenance,
    ReferenceRange,
    Span,
)
from src.common.types import (
    Assertion,
    ConfirmationStatus,
    EdgeType,
    ExtractionMethod,
    FindingInterpretation,
    FindingKind,
    MappingStatus,
    ProvenanceSourceType,
    ReviewStatus,
    TrustTier,
    ValidationStatus,
)
from src.graph import GraphClient, GraphSchemaValidator, SQLiteCaseGraphStore


def _make_trace(
    *,
    ingestion_id: str | None = "ing-0001",
    mapping_status: MappingStatus = MappingStatus.VERIFIED,
    flags: list[str] | None = None,
) -> IngestedTraceability:
    return IngestedTraceability(
        source_dataset="synthetic_case_fixture",
        source_system="synthetic_ehr",
        original_source_id="SRC-SYN-1",
        original_record_id="rec-1",
        ingestion_record_id=ingestion_id,
        run_id="run-0001",
        validation_status=ValidationStatus.ACCEPTED,
        review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
        clinically_approved=False,
        mapping_status=mapping_status,
        source_timestamp="2026-12-01T09:00:00Z",
        uncertainty_flags=list(flags or []),
    )


def _make_finding(
    *,
    finding_id: str,
    encounter_id: str,
    kind: FindingKind = FindingKind.LAB,
    system: str = "LOINC",
    code: str = "777-3",
    display: str = "Platelet count",
    value: float | str | None = 85.0,
    unit: str | None = "10*3/uL",
    assertion: Assertion = Assertion.PRESENT,
    trust_tier: TrustTier = TrustTier.T4,
) -> Finding:
    return Finding(
        id=finding_id,
        encounter_id=encounter_id,
        kind=kind,
        code=Concept(system=system, code=code, display=display),  # type: ignore[arg-type]
        original_text=f"{display}: {value}",
        value=value,
        unit=unit,
        reference_range=ReferenceRange(low=150.0, high=450.0, source="local-lab")
        if kind == FindingKind.LAB
        else None,
        interpretation=FindingInterpretation.LOW if isinstance(value, float) and value < 150 else None,
        assertion=assertion,
        onset_day=-3,
        duration_days=3.0 if assertion == Assertion.PRESENT else None,
        provenance=Provenance(
            source_id="SRC-SYN-1",
            source_type=ProvenanceSourceType.LAB_LIS
            if kind == FindingKind.LAB
            else ProvenanceSourceType.INTAKE_FORM,
            fhir_resource=f"Observation/{finding_id}",
            char_start=0,
            char_end=15,
            quote="Platelets 85",
            extractor="synthetic_extractor@0.1.0",
            method=ExtractionMethod.FIELD_MAPPING,
        ),
        confidence=0.98,
        trust_tier=trust_tier,
        confirmation=FindingConfirmation(status=ConfirmationStatus.PENDING),
    )


def test_create_case_add_finding_concept_source_and_schema_compliance(
    tmp_path: Path, project_root: Path
) -> None:
    db_file = tmp_path / "case_graph.db"
    store = SQLiteCaseGraphStore(db_file)
    clock = FixedClock(datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    client = GraphClient("ingestion", "0.1.0", "enc-100", store, clock=clock, id_factory=ids)

    case = client.create_case(
        "pat-100",
        context=PatientContext(age_years=32, sex="M", setting="OPD", presenting_complaint="acute_fever"),
        traceability=_make_trace(ingestion_id="ing-case-100"),
    )
    assert case.encounter_id == "enc-100"
    assert case.patient_id == "pat-100"
    assert case.version == 1

    src = client.ensure_source(
        source_id="SRC-LIS-1",
        source_dataset="synthetic_lis",
        source_system="lis_feed",
        file_or_resource_id="Observation/obs-85",
        original_record_id="obs-85",
        ingestion_record_id="ing-obs-85",
        run_id="run-0001",
        locator={"resource": "Observation/obs-85"},
    )
    finding = _make_finding(finding_id="f-01", encounter_id="enc-100")

    # Verify Finding strictly validates against official schemas/finding.schema.json
    schema_path = project_root / "schemas" / "finding.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=finding.to_schema_dict(), schema=schema)

    fnode = client.add_finding(finding, _make_trace(ingestion_id="ing-f-01"), source=src)
    assert fnode.id == "f-01"

    view = client.view()
    assert len(view.finding_nodes) == 1
    assert len(view.concepts) == 1
    assert len(view.sources) == 1
    edge_types = {e.type for e in view.edges}
    assert {EdgeType.HAS_FINDING, EdgeType.MAPS_TO, EdgeType.DERIVED_FROM}.issubset(edge_types)
    assert client.verify_parity() is True
    store.close()


def test_evidence_missingness_contradictions_and_related_findings(tmp_path: Path) -> None:
    store = SQLiteCaseGraphStore(tmp_path / "case_graph.db")
    clock = FixedClock(datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    ing = GraphClient("ingestion", "0.1.0", "enc-200", store, clock=clock, id_factory=ids)
    ver = GraphClient("verifiers", "0.1.0", "enc-200", store, clock=clock, id_factory=ids)

    ing.create_case("pat-200", context=PatientContext(age_years=45, sex="F"))

    # Add present fever from vitals and absent fever from transcript -> auto-detect CONTRADICTS edge
    f_present = _make_finding(
        finding_id="f-temp-high",
        encounter_id="enc-200",
        kind=FindingKind.VITAL,
        system="SNOMED-CT",
        code="386661006",
        display="Fever",
        value=39.2,
        unit="Cel",
        assertion=Assertion.PRESENT,
        trust_tier=TrustTier.T2,
    )
    f_absent = _make_finding(
        finding_id="f-temp-denied",
        encounter_id="enc-200",
        kind=FindingKind.SYMPTOM,
        system="SNOMED-CT",
        code="386661006",
        display="Fever",
        value=None,
        unit=None,
        assertion=Assertion.ABSENT,
        trust_tier=TrustTier.T6,
    )
    f_eschar_unknown = _make_finding(
        finding_id="f-eschar",
        encounter_id="enc-200",
        kind=FindingKind.SIGN,
        system="SNOMED-CT",
        code="48055004",
        display="Eschar",
        value=None,
        unit=None,
        assertion=Assertion.UNKNOWN,
        trust_tier=TrustTier.T6,
    )

    ing.add_finding(f_present, _make_trace(ingestion_id="ing-1"))
    ing.add_finding(f_absent, _make_trace(ingestion_id="ing-2"))
    ing.add_finding(
        f_eschar_unknown,
        _make_trace(ingestion_id="ing-3", flags=["not_examined_yet"]),
        missing_fields=["duration_days", "value"],
    )

    # Link related findings + supporting and contradicting evidence nodes
    ing.relate_findings("f-temp-high", "f-eschar", data={"relationship": "co_evaluated_febrile_exam"})
    sup_ev = ver.add_evidence(
        evidence_kind="clinical_record",
        citation_or_ref="vitals-chart#row-4",
        span=Span(char_start=0, char_end=10),
        quote="Temp 39.2C",
    )
    con_ev = ver.add_evidence(
        evidence_kind="document_span",
        citation_or_ref="intake-transcript#00:45",
        quote="denied subjective fever",
    )
    miss_ev = ver.add_evidence(
        evidence_kind="missing_evidence",
        citation_or_ref="exam-checklist#eschar",
        is_missing=True,
        uncertainty_note="Eschar examination not yet documented",
    )

    ver.link_finding_to_evidence("f-temp-high", sup_ev.id, contradicts=False)
    ver.link_finding_to_evidence("f-temp-high", con_ev.id, contradicts=True)
    ver.link_finding_to_evidence("f-eschar", miss_ev.id, contradicts=False)

    view = ing.view()
    # Both conflicting findings are preserved alongside CONTRADICTS edge
    assert len(view.finding_nodes) == 3
    assert len(view.contradiction_edges()) == 2
    assert any(e.type == EdgeType.RELATED_TO for e in view.edges)
    assert any(e.type == EdgeType.SUPPORTED_BY for e in view.edges)
    assert any(e.type == EdgeType.CONTRADICTED_BY for e in view.edges)
    assert any(ev.is_missing for ev in view.evidence)
    assert len(view.uncertain_or_missing_findings()) == 2
    assert ing.verify_parity() is True
    store.close()


def test_duplicate_prevention_referential_integrity_and_cross_patient_isolation(
    tmp_path: Path,
) -> None:
    store = SQLiteCaseGraphStore(tmp_path / "isolation.db")
    clock = FixedClock(datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()

    client_a = GraphClient("ingestion", "0.1.0", "enc-A", store, clock=clock, id_factory=ids)
    client_b = GraphClient("ingestion", "0.1.0", "enc-B", store, clock=clock, id_factory=ids)

    client_a.create_case("pat-A", context=PatientContext(age_years=25, sex="F"))
    client_b.create_case("pat-B", context=PatientContext(age_years=55, sex="M"))

    f_a = _make_finding(finding_id="f-a1", encounter_id="enc-A")
    client_a.add_finding(f_a, _make_trace(ingestion_id="ing-a1"))

    # 1. Duplicate node prevention (same ID or same logical ingestion key)
    with pytest.raises(DuplicateNodeError):
        client_a.add_finding(f_a, _make_trace(ingestion_id="ing-a1-different"))
    f_a_dup_ing = _make_finding(finding_id="f-a2", encounter_id="enc-A")
    with pytest.raises(DuplicateNodeError):
        client_a.add_finding(f_a_dup_ing, _make_trace(ingestion_id="ing-a1"))

    # 2. Duplicate edge prevention
    with pytest.raises(DuplicateEdgeError):
        client_a.add_edge(EdgeType.HAS_FINDING, "case-enc-A", "f-a1")

    # 3. Cross-patient leakage prevented on add_finding and add_edge
    with pytest.raises(ReferentialIntegrityError):
        client_b.add_finding(f_a, _make_trace(ingestion_id="ing-leak"))
    with pytest.raises(ReferentialIntegrityError):
        client_b.add_edge(EdgeType.RELATED_TO, "f-a1", "case-enc-B")
    with pytest.raises(ReferentialIntegrityError):
        client_a.add_edge(EdgeType.RELATED_TO, "f-a1", "f-nonexistent")

    # 4. Isolated retrieval per encounter
    assert len(client_a.view().finding_nodes) == 1
    assert len(client_b.view().finding_nodes) == 0
    assert store.list_cases_for_patient("pat-A") == ["enc-A"]
    assert store.list_cases_for_patient("pat-B") == ["enc-B"]
    store.close()


def test_update_reconstruction_concurrency_permissions_and_invalid_inputs(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "persist_reopen.db"
    store = SQLiteCaseGraphStore(db_path)
    clock = FixedClock(datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()

    ing = GraphClient("ingestion", "0.1.0", "enc-300", store, clock=clock, id_factory=ids)
    cp1 = GraphClient("checkpoint_1", "0.1.0", "enc-300", store, clock=clock, id_factory=ids)
    proposer = GraphClient("proposer", "0.1.0", "enc-300", store, clock=clock, id_factory=ids)

    # Pediatric patient context must fail adult cohort check
    with pytest.raises(SchemaValidationError):
        ing.create_case("pat-child", context=PatientContext(age_years=14, sex="M"))

    ing.create_case("pat-300", context=PatientContext(age_years=40, sex="F"))
    f_unconfirmed = _make_finding(
        finding_id="f-lab-1",
        encounter_id="enc-300",
        value=90.0,
        trust_tier=TrustTier.T6,
    )
    ing.add_finding(f_unconfirmed, _make_trace(ingestion_id="ing-lab-1"))

    # T6 finding is NOT in confirmed_findings() yet
    assert len(ing.view().confirmed_findings()) == 0

    # Unauthorized component permissions blocked
    with pytest.raises(PermissionDenied):
        proposer.confirm_finding("f-lab-1", by="llm-agent")
    with pytest.raises(PermissionDenied):
        cp1.add_finding(
            _make_finding(finding_id="f-illegal", encounter_id="enc-300"),
            _make_trace(ingestion_id="ing-illegal"),
        )

    # Optimistic concurrency error when stale version passed
    current_ver = ing.view().version
    with pytest.raises(StaleVersion):
        cp1.confirm_finding("f-lab-1", by="dr-sharma", expected_version=current_ver - 1)

    # Clinician confirms + edits value -> upgrades to T4, preserves original_value
    confirmed = cp1.confirm_finding(
        "f-lab-1",
        by="dr-sharma",
        status=ConfirmationStatus.EDITED,
        edited_value=85.0,
        new_trust_tier=TrustTier.T4,
        expected_version=current_ver,
    )
    assert confirmed.finding.value == 85.0
    assert confirmed.finding.confirmation.original_value == 90.0
    assert confirmed.finding.trust_tier == TrustTier.T4
    assert confirmed.traceability.clinically_approved is True
    assert len(ing.view().confirmed_findings()) == 1

    # Reopen SQLite file in fresh store instance and verify full event-log reconstruction
    live_snapshot = ing.view()
    store.close()

    reopened = SQLiteCaseGraphStore(db_path)
    reopened_client = GraphClient("scorer", "0.1.0", "enc-300", reopened, clock=clock, id_factory=ids)
    assert reopened_client.view() == live_snapshot
    assert reopened_client.reconstruct_view() == live_snapshot
    assert len(reopened_client.events()) >= 5
    reopened.close()


def test_missing_case_raises_and_bad_span_fails_schema(tmp_path: Path) -> None:
    store = SQLiteCaseGraphStore(tmp_path / "err.db")
    clock = FixedClock()
    ids = SequentialIdFactory()
    client = GraphClient("ingestion", "0.1.0", "enc-missing", store, clock=clock, id_factory=ids)

    with pytest.raises(CaseNotFoundError):
        client.view()

    client.create_case("pat-9", context=PatientContext(age_years=30, sex="M"))
    bad_span_finding = _make_finding(finding_id="f-bad-span", encounter_id="enc-missing")
    bad_span_finding = bad_span_finding.model_copy(
        update={
            "provenance": bad_span_finding.provenance.model_copy(
                update={"char_start": 20, "char_end": 5}
            )
        }
    )
    with pytest.raises(SchemaValidationError):
        GraphSchemaValidator().validate_finding(bad_span_finding)
    store.close()


def test_transaction_rollback_prevents_partial_writes(tmp_path: Path) -> None:
    store = SQLiteCaseGraphStore(tmp_path / "tx_rollback.db")
    clock = FixedClock(datetime(2026, 12, 5, 10, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    client = GraphClient("ingestion", "0.1.0", "enc-tx", store, clock=clock, id_factory=ids)
    client.create_case("pat-tx", context=PatientContext(age_years=38, sex="M"))
    initial_events = len(client.events())

    # Attempt multi-step add_finding with a Concept already claiming a broken self-duplicate error inside tx:
    # Even simpler: pass an explicit stale expected_version or induce mid-tx ReferentialIntegrityError.
    with pytest.raises(ReferentialIntegrityError):
        with store.transaction():
            f_ok = _make_finding(finding_id="f-rolled-back", encounter_id="enc-tx")
            client.add_finding(f_ok, _make_trace(ingestion_id="ing-rb"))
            # Force failure inside the same outer transaction
            client.add_edge(EdgeType.RELATED_TO, "f-rolled-back", "non-existent-node")

    view = client.view()
    assert len(view.finding_nodes) == 0
    assert len(view.concepts) == 0
    assert len(view.edges) == 0
    assert len(client.events()) == initial_events
    store.close()
