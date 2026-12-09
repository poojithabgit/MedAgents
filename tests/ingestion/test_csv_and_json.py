"""Tests for CSV and JSON/JSONL ingestion, schema checks, and clean-dataset compatibility."""

import json
from pathlib import Path

import pytest

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.types import MappingStatus, ValidationStatus
from src.ingestion.pipeline import IngestionPipeline


def test_csv_ingester_valid_vitals_and_symptoms_accepted(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    vitals_csv = tmp_path / "vitals.csv"
    vitals_csv.write_text(
        "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
        "P001,E001,38.9,102,118,76,20,98,2026-01-10T08:00:00Z,SRC-EHR-1\n",
        encoding="utf-8",
    )
    symptoms_csv = tmp_path / "symptoms_normalized.csv"
    symptoms_csv.write_text(
        "patient_id,encounter_id,concept,concept_code,snomed_concept_id,snomed_display_name,mapping_status,assertion,temporality,duration_days,certainty,source_id,normalized_by\n"
        "P001,E001,Rash,SYM-0010,271807003,Eruption of skin,VERIFIED,absent,current,,certain,SRC-NOTE-1,rule_norm\n",
        encoding="utf-8",
    )

    vitals_res = pipeline.run_csv_file(vitals_csv)
    assert len(vitals_res.records) == 1
    assert vitals_res.records[0].validation_status == ValidationStatus.ACCEPTED
    assert vitals_res.checkpoint_report.passed is True

    sym_res = pipeline.run_csv_file(symptoms_csv)
    assert len(sym_res.records) == 1
    assert sym_res.records[0].validation_status == ValidationStatus.ACCEPTED
    # Critical non-fabrication check: absent symptom missing duration_days must remain None.
    assert sym_res.records[0].normalized_payload["duration_days"] is None


def test_csv_ingester_malformed_rows_and_implausible_values_rejected_without_breaking_valid_rows(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    vitals_csv = tmp_path / "vitals.csv"
    vitals_csv.write_text(
        "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
        "P001,E001,38.5,96,120,78,18,98,2026-01-10T08:00:00Z,SRC-1\n"
        "P002,E002,52.0,96,120,78,18,98,2026-01-10T08:00:00Z,SRC-1\n"
        "P003,E003,37.8,not_a_number,80,95,18,98,bad-date,SRC-1\n"
        "P004,E004,37.8,90,115,75,18,98,2026-01-10T08:00:00Z,SRC-1,EXTRA_COLUMN\n",
        encoding="utf-8",
    )

    res = pipeline.run_csv_file(vitals_csv, fail_on_rejected=True)
    statuses = [r.validation_status for r in res.records]
    assert statuses[0] == ValidationStatus.ACCEPTED
    assert statuses[1] == ValidationStatus.REJECTED
    assert statuses[2] == ValidationStatus.REJECTED
    assert statuses[3] == ValidationStatus.REJECTED
    # Raw impossible value must remain untouched in raw_payload.
    assert res.records[1].raw_payload["temperature_c"] == "52.0"
    assert res.checkpoint_report.passed is False
    assert len(res.passed_records()) == 1


def test_csv_ingester_rejects_non_clinical_csv_schema(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    non_clinical = tmp_path / "Student_Performance_100_Notclean.csv"
    non_clinical.write_text(
        "student_id,math_score,reading_score\n"
        "S1,85,90\n",
        encoding="utf-8",
    )
    res = pipeline.run_csv_file(non_clinical)
    assert res.records[0].validation_status == ValidationStatus.REJECTED
    assert any(i.code == "UNRECOGNIZED_CLINICAL_CSV_SCHEMA" for i in res.records[0].issues)
    assert res.checkpoint_report.passed is False


def test_cleaned_adult_only_dataset_sample_ingests_cleanly(
    project_root: Path, pipeline: IngestionPipeline
) -> None:
    cleaned_dir = project_root / "data sets" / "cleaned_adult_only"
    if not cleaned_dir.exists():
        pytest.skip("cleaned_adult_only dataset not present.")

    res = pipeline.run_csv_directory(cleaned_dir, limit_per_file=50, fail_on_rejected=False)
    assert len(res.records) > 0
    assert res.audit_log.counts_by_status["REJECTED"] == 0
    # Unmapped / provisional clinical concepts in cleaned_adult_only retain explicit mapping status.
    mapping_statuses = {r.provenance.terminology_mapping_status for r in res.records}
    assert MappingStatus.VERIFIED in mapping_statuses


def test_json_and_jsonl_ingestion_handles_valid_and_malformed_lines(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    schema = {
        "type": "object",
        "required": ["id", "patient_id", "age", "timestamp"],
        "properties": {
            "id": {"type": "string"},
            "patient_id": {"type": "string"},
            "age": {"type": "number"},
            "timestamp": {"type": "string"},
        },
    }
    jsonl_file = tmp_path / "events.jsonl"
    jsonl_file.write_text(
        json.dumps({"id": "rec-1", "patient_id": "P1", "age": 34, "timestamp": "2026-01-12T10:00:00Z"})
        + "\n"
        + "{broken_json\n"
        + json.dumps({"id": "rec-2", "patient_id": "P2", "age": 12, "timestamp": "2026-01-12T10:00:00Z"})
        + "\n"
        + json.dumps({"id": "rec-3", "patient_id": "P3", "timestamp": "2026-01-12T10:00:00Z"})
        + "\n",
        encoding="utf-8",
    )

    res = pipeline.run_json_file(
        jsonl_file,
        data_type="patient_intake",
        required_fields=("id", "patient_id", "timestamp"),
        json_schema=schema,
    )
    assert [r.validation_status for r in res.records] == [
        ValidationStatus.ACCEPTED,
        ValidationStatus.REJECTED,
        ValidationStatus.REJECTED,
        ValidationStatus.REJECTED,
    ]
    assert any(i.code == "MALFORMED_JSON_LINE" for i in res.records[1].issues)
    assert any(i.code == "ADULT_COHORT_VIOLATION" for i in res.records[2].issues)
    assert any(i.code == "JSON_SCHEMA_VALIDATION_FAILED" for i in res.records[3].issues)


def test_missing_and_corrupt_json_raise_typed_errors(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    with pytest.raises(SourceUnavailableError):
        pipeline.run_json_file(tmp_path / "does_not_exist.json")

    bad_doc = tmp_path / "bad.json"
    bad_doc.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(MalformedInputError):
        pipeline.run_json_file(bad_doc)
