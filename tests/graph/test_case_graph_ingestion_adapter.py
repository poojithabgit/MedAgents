"""Tests integrating validated IngestionPipeline records into the Case Graph."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import InvalidGraphInputError
from src.common.types import Assertion, MappingStatus, ValidationStatus
from src.graph import GraphClient, IngestionGraphAdapter, SQLiteCaseGraphStore
from src.ingestion.config import IngestionConfig
from src.ingestion.pipeline import IngestionPipeline


def test_ingestion_graph_adapter_preserves_provenance_nulls_and_rejects_unverified_records(
    tmp_path: Path, project_root: Path
) -> None:
    clock = FixedClock(datetime(2026, 12, 5, 11, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    pipe = IngestionPipeline(
        config=IngestionConfig(project_root=project_root),
        clock=clock,
        id_factory=ids,
        emit_logs=False,
    )

    patients_csv = tmp_path / "patients.csv"
    patients_csv.write_text(
        "patient_id,synthetic_name,age_years,sex,synthetic_record,dataset_version\n"
        "P101,Synth Adult,35,F,true,1.0\n"
        "P102,Synth Minor,15,M,true,1.0\n",
        encoding="utf-8",
    )
    vitals_csv = tmp_path / "vitals.csv"
    vitals_csv.write_text(
        "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
        "P101,E101,39.1,108,116,74,22,97,2026-12-01T08:00:00Z,SRC-VIT-1\n",
        encoding="utf-8",
    )
    symptoms_csv = tmp_path / "symptoms_normalized.csv"
    symptoms_csv.write_text(
        "patient_id,encounter_id,concept,concept_code,snomed_concept_id,snomed_display_name,mapping_status,assertion,temporality,duration_days,certainty,source_id,normalized_by\n"
        "P101,E101,Retro-orbital pain,SYM-0014,,,UNMAPPED,present,current,,certain,SRC-SYM-1,rule_v1\n",
        encoding="utf-8",
    )

    p_res = pipe.run_csv_file(patients_csv, fail_on_rejected=False)
    v_res = pipe.run_csv_file(vitals_csv, fail_on_rejected=True)
    s_res = pipe.run_csv_file(symptoms_csv, fail_on_rejected=False)

    store = SQLiteCaseGraphStore(tmp_path / "integrated.db")
    client = GraphClient("ingestion", "0.1.0", "E101", store, clock=clock, id_factory=ids)
    adapter = IngestionGraphAdapter()

    # 1. Valid adult patient record creates PatientCase
    adapter.ensure_case_from_record(client, p_res.records[0], checkpoint_report=p_res.checkpoint_report)

    # 2. Rejected pediatric patient (< 18) MUST be blocked from entering Case Graph
    assert p_res.records[1].validation_status == ValidationStatus.REJECTED
    with pytest.raises(InvalidGraphInputError):
        adapter.ingest_record_to_case(client, p_res.records[1], checkpoint_report=p_res.checkpoint_report)

    # 3. Valid vitals (ACCEPTED) & unmapped symptom (ACCEPTED_WITH_WARNINGS) persist cleanly
    v_nodes = adapter.ingest_record_to_case(
        client, v_res.records[0], checkpoint_report=v_res.checkpoint_report
    )
    assert len(v_nodes) == 6  # temp, pulse, sbp, dbp, rr, spo2

    s_nodes = adapter.ingest_record_to_case(
        client, s_res.records[0], checkpoint_report=s_res.checkpoint_report
    )
    assert len(s_nodes) == 1
    sym_node = s_nodes[0]
    # Unmapped LOCAL code and null duration_days preserved without fabrication
    assert sym_node.finding.code.system == "LOCAL"
    assert sym_node.finding.code.code == "SYM-0014"
    assert sym_node.finding.duration_days is None
    assert sym_node.missing_fields == ["duration_days"]
    assert sym_node.traceability.validation_status == ValidationStatus.ACCEPTED_WITH_WARNINGS
    assert sym_node.traceability.mapping_status == MappingStatus.UNMAPPED
    assert sym_node.traceability.run_id == s_res.audit_log.run_id
    assert sym_node.traceability.clinically_approved is False

    view = client.view()
    assert view.case.patient_id == "P101"
    assert len(view.finding_nodes) == 7
    assert any(ev.is_missing for ev in view.evidence)
    assert client.verify_parity() is True
    store.close()


def test_ingestion_adapter_rejects_quarantined_or_unapproved_record_status(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 12, 5, 11, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    store = SQLiteCaseGraphStore(tmp_path / "q.db")
    client = GraphClient("ingestion", "0.1.0", "E-Q", store, clock=clock, id_factory=ids)

    from src.common.models import IngestedRecord, TrustProvenance
    from src.common.types import ReviewStatus, SourceType

    quarantined = IngestedRecord(
        ingestion_record_id="ing-q1",
        run_id="run-q",
        source_dataset="syn",
        source_system="csv",
        source_type=SourceType.CSV,
        file_or_resource_id="f.csv",
        original_record_id="E-Q",
        patient_id="P-Q",
        encounter_id="E-Q",
        data_type="symptom",
        schema_name="csv.symptom",
        schema_version="1.0.0",
        ingestion_timestamp=clock.now(),
        validation_status=ValidationStatus.QUARANTINED,
        provenance=TrustProvenance(
            source_dataset="syn",
            source_system="csv",
            source_file_or_endpoint="f.csv",
            source_id="SRC-Q",
            extraction_method="csv",
            review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
        ),
        original_source_reference={"line": 2},
        raw_payload={},
        normalized_payload={"concept": "Fever", "assertion": Assertion.PRESENT.value},
    )

    with pytest.raises(InvalidGraphInputError):
        IngestionGraphAdapter().ingest_record_to_case(client, quarantined)
    store.close()


def test_adapter_handles_synthetic_fhir_and_ddxplus_records(tmp_path: Path) -> None:
    import json
    import zipfile

    clock = FixedClock(datetime(2026, 12, 5, 11, 30, tzinfo=UTC))
    ids = SequentialIdFactory()
    pipe = IngestionPipeline(config=IngestionConfig(), clock=clock, id_factory=ids, emit_logs=False)
    adapter = IngestionGraphAdapter()

    # 1. Synthetic FHIR bundle integration
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "fullUrl": "urn:uuid:p-syn-1",
                "resource": {"resourceType": "Patient", "id": "p-syn-1", "birthDate": "1988-02-10", "gender": "female"},
            },
            {
                "fullUrl": "urn:uuid:e-syn-1",
                "resource": {
                    "resourceType": "Encounter",
                    "id": "e-syn-1",
                    "status": "finished",
                    "class": {"code": "AMB"},
                    "subject": {"reference": "Patient/p-syn-1"},
                    "period": {"start": "2026-12-01T09:00:00Z"},
                },
            },
            {
                "fullUrl": "urn:uuid:obs-syn-1",
                "resource": {
                    "resourceType": "Observation",
                    "id": "obs-syn-1",
                    "status": "final",
                    "subject": {"reference": "Patient/p-syn-1"},
                    "encounter": {"reference": "Encounter/e-syn-1"},
                    "code": {"coding": [{"system": "http://loinc.org", "code": "8310-5", "display": "Body temperature"}]},
                    "valueQuantity": {"value": 38.8, "unit": "Cel"},
                    "effectiveDateTime": "2026-12-01T09:15:00Z",
                },
            },
        ],
    }
    bundle_file = tmp_path / "syn_bundle.json"
    bundle_file.write_text(json.dumps(bundle), encoding="utf-8")
    fhir_res = pipe.run_fhir_bundle_file(bundle_file)

    store = SQLiteCaseGraphStore(tmp_path / "fhir_ddx.db")
    fhir_client = GraphClient("ingestion", "0.1.0", "e-syn-1", store, clock=clock, id_factory=ids)
    for rec in fhir_res.passed_records():
        adapter.ingest_record_to_case(fhir_client, rec, checkpoint_report=fhir_res.checkpoint_report)

    fview = fhir_client.view()
    assert fview.case.patient_id == "p-syn-1"
    assert len(fview.finding_nodes) == 1
    assert fview.finding_nodes[0].finding.code.system == "LOINC"
    assert fview.finding_nodes[0].finding.provenance.fhir_resource == "Observation/obs-syn-1"

    # 2. Synthetic DDXPlus isolated split adult record integration (minor record blocked)
    ddx_dir = tmp_path / "ddx"
    ddx_dir.mkdir()
    (ddx_dir / "release_evidences.json").write_text(json.dumps({"E_1": {"name": "E_1"}}), encoding="utf-8")
    (ddx_dir / "release_conditions.json").write_text(json.dumps({"Dengue": {"name": "Dengue"}}), encoding="utf-8")
    with zipfile.ZipFile(ddx_dir / "release_test_patients.zip", "w") as zf:
        zf.writestr(
            "release_test_patients",
            "AGE,DIFFERENTIAL_DIAGNOSIS,SEX,PATHOLOGY,EVIDENCES,INITIAL_EVIDENCE\n"
            "31,\"[['Dengue', 0.8]]\",M,Dengue,\"['E_1']\",E_1\n"
            "12,\"[['Dengue', 0.8]]\",F,Dengue,\"['E_1']\",E_1\n",
        )
    ddx_res = pipe.run_ddxplus_split("test", ddxplus_dir=ddx_dir, limit=10, fail_on_rejected=False)
    ddx_client = GraphClient("ingestion", "0.1.0", "ddx-test-0", store, clock=clock, id_factory=ids)
    for rec in ddx_res.passed_records():
        adapter.ingest_record_to_case(ddx_client, rec, checkpoint_report=ddx_res.checkpoint_report)
    with pytest.raises(InvalidGraphInputError):
        adapter.ingest_record_to_case(ddx_client, ddx_res.records[1], checkpoint_report=ddx_res.checkpoint_report)

    dview = ddx_client.view()
    assert len(dview.finding_nodes) == 1
    assert dview.finding_nodes[0].finding.code.code == "E_1"
    assert dview.finding_nodes[0].traceability.mapping_status == MappingStatus.PROVISIONAL
    store.close()
