"""Tests for FHIR R4 ingestion (mocked pagination/failures, local bundles, and live HAPI FHIR R4)."""

from pathlib import Path

import httpx
import pytest

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.types import ValidationStatus
from src.ingestion.pipeline import IngestionPipeline


def test_fhir_ingester_mocked_pagination_and_validation(pipeline: IngestionPipeline) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "Patient" in url and "page=2" not in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "type": "searchset",
                    "link": [
                        {
                            "relation": "next",
                            "url": "http://mock-fhir/fhir/Patient?page=2",
                        }
                    ],
                    "entry": [
                        {
                            "fullUrl": "http://mock-fhir/fhir/Patient/101",
                            "resource": {
                                "resourceType": "Patient",
                                "id": "101",
                                "birthDate": "1990-04-12",
                                "gender": "female",
                            },
                        }
                    ],
                },
            )
        if "Patient" in url and "page=2" in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "type": "searchset",
                    "entry": [
                        {
                            "fullUrl": "http://mock-fhir/fhir/Patient/102",
                            "resource": {
                                "resourceType": "Patient",
                                "id": "102",
                                "birthDate": "2015-05-01",
                                "gender": "male",
                            },
                        }
                    ],
                },
            )
        if "Observation" in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "type": "searchset",
                    "entry": [
                        {
                            "fullUrl": "http://mock-fhir/fhir/Observation/obs-1",
                            "resource": {
                                "resourceType": "Observation",
                                "id": "obs-1",
                                "status": "final",
                                "subject": {"reference": "Patient/101"},
                                "encounter": {"reference": "Encounter/enc-missing"},
                                "code": {"coding": [{"system": "http://loinc.org", "code": "8310-5"}]},
                                "valueQuantity": {"value": 38.7, "unit": "Cel"},
                            },
                        }
                    ],
                },
            )
        return httpx.Response(200, json={"resourceType": "Bundle", "type": "searchset", "entry": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = pipeline.run_fhir_server(
        base_url="http://mock-fhir/fhir",
        resource_types=("Patient", "Observation"),
        client=client,
        verify_references=True,
        fail_on_rejected=True,
    )
    assert len(res.records) == 3
    p101 = next(r for r in res.records if r.original_record_id == "Patient/101")
    p102 = next(r for r in res.records if r.original_record_id == "Patient/102")
    obs1 = next(r for r in res.records if r.original_record_id == "Observation/obs-1")

    assert p101.validation_status == ValidationStatus.ACCEPTED
    assert p102.validation_status == ValidationStatus.REJECTED
    assert any(i.code == "ADULT_COHORT_VIOLATION" for i in p102.issues)
    assert obs1.validation_status == ValidationStatus.REJECTED
    assert any(i.code == "BROKEN_ENCOUNTER_REFERENCE" for i in obs1.issues)


def test_fhir_ingester_handles_server_errors_and_malformed_json(
    pipeline: IngestionPipeline,
) -> None:
    def fail_500(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    with pytest.raises(SourceUnavailableError):
        pipeline.run_fhir_server(
            base_url="http://mock-fhir/fhir",
            resource_types=("Patient",),
            client=httpx.Client(transport=httpx.MockTransport(fail_500)),
        )

    def bad_json(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="{broken")

    with pytest.raises(MalformedInputError):
        pipeline.run_fhir_server(
            base_url="http://mock-fhir/fhir",
            resource_types=("Patient",),
            client=httpx.Client(transport=httpx.MockTransport(bad_json)),
        )


def test_synthea_local_bundle_file_ingestion(
    project_root: Path, pipeline: IngestionPipeline
) -> None:
    fhir_dir = project_root / "data sets" / "synthea" / "fhir"
    if not fhir_dir.exists():
        pytest.skip("Synthea FHIR directory not found.")

    patient_bundles = [
        p
        for p in sorted(fhir_dir.glob("*.json"))
        if not p.name.startswith(("hospitalInformation", "practitionerInformation"))
    ]
    assert len(patient_bundles) > 0

    res = pipeline.run_fhir_bundle_file(patient_bundles[0])
    assert len(res.records) > 0
    assert res.audit_log.counts_by_status["REJECTED"] == 0
    assert res.checkpoint_report.passed is True


@pytest.mark.integration
def test_live_local_hapi_fhir_r4_non_destructive_ingestion(
    pipeline: IngestionPipeline,
) -> None:
    base_url = pipeline.config.hapi_fhir_base_url
    try:
        probe = httpx.get(f"{base_url}/metadata", timeout=3.0)
        if probe.status_code != 200:
            pytest.skip(f"Local HAPI FHIR returned {probe.status_code}")
    except httpx.HTTPError as exc:
        pytest.skip(f"Local HAPI FHIR unreachable from current network context: {exc}")

    res = pipeline.run_fhir_server(
        base_url=base_url,
        max_resources_per_type=25,
        verify_references=False,
        fail_on_rejected=True,
    )
    retrieved_types = {r.normalized_payload["resourceType"] for r in res.records}
    assert retrieved_types == {
        "Patient",
        "Encounter",
        "Observation",
        "Condition",
        "MedicationRequest",
        "Procedure",
    }
    assert res.audit_log.counts_by_status["REJECTED"] == 0
    assert res.checkpoint_report.passed is True
    assert all(r.provenance.clinically_approved is False for r in res.records)
