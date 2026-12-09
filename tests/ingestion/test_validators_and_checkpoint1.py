"""Tests for adult cohort rules, labs, duplicate quarantine, integrity, Checkpoint 1, and PII-free logs."""

import json
import logging
from pathlib import Path

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import CheckpointFailedError
from src.common.types import ValidationStatus
from src.ingestion.audit import emit_audit_log
from src.ingestion.config import IngestionConfig
from src.ingestion.pipeline import IngestionPipeline


def test_pediatric_patient_and_negative_lab_rejected_in_csv(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    patients_csv = tmp_path / "patients.csv"
    patients_csv.write_text(
        "patient_id,synthetic_name,age_years,sex,synthetic_record,dataset_version\n"
        "P_ADULT,Adult Patient,28,F,true,1.0\n"
        "P_CHILD,Minor Patient,17,M,true,1.0\n",
        encoding="utf-8",
    )
    labs_csv = tmp_path / "lab_results.csv"
    labs_csv.write_text(
        "patient_id,encounter_id,test_name,loinc_num,loinc_long_common_name,value,unit,ucum_unit,reference_low,reference_high,mapping_status,result_date,source_id\n"
        "P_ADULT,E_1,Platelet count,777-3,Platelets,95,x10^3/uL,10*3/uL,150,450,VERIFIED,2026-01-10,SRC-LAB\n"
        "P_ADULT,E_1,Platelet count,777-3,Platelets,-5,x10^3/uL,10*3/uL,150,450,PROVISIONAL,2026-01-10,SRC-LAB\n",
        encoding="utf-8",
    )

    p_res = pipeline.run_csv_file(patients_csv)
    assert p_res.records[0].validation_status == ValidationStatus.ACCEPTED
    assert p_res.records[1].validation_status == ValidationStatus.REJECTED
    assert any(i.code == "ADULT_COHORT_VIOLATION" for i in p_res.records[1].issues)

    l_res = pipeline.run_csv_file(labs_csv)
    assert l_res.records[0].validation_status == ValidationStatus.ACCEPTED
    assert l_res.records[1].validation_status == ValidationStatus.REJECTED
    assert any(i.code == "IMPLAUSIBLE_NEGATIVE_LAB" for i in l_res.records[1].issues)
    # Must never overwrite the raw negative value with 0 or None.
    assert l_res.records[1].raw_payload["value"] == "-5"


def test_duplicate_id_quarantine_and_broken_referential_integrity(
    tmp_path: Path,
    project_root: Path,
    fixed_clock: FixedClock,
    id_factory: SequentialIdFactory,
) -> None:
    cfg = IngestionConfig(project_root=project_root, reject_on_duplicate_id=True)
    pipe = IngestionPipeline(config=cfg, clock=fixed_clock, id_factory=id_factory, emit_logs=False)

    enc_csv = tmp_path / "encounters.csv"
    enc_csv.write_text(
        "encounter_id,patient_id,encounter_date,encounter_type,department,status\n"
        "E001,P001,2026-01-10,ambulatory,Medicine,finished\n"
        "E001,P001,2026-01-10,ambulatory,Medicine,finished\n",
        encoding="utf-8",
    )
    lab_csv = tmp_path / "lab_results.csv"
    lab_csv.write_text(
        "patient_id,encounter_id,test_name,loinc_num,loinc_long_common_name,value,unit,ucum_unit,reference_low,reference_high,mapping_status,result_date,source_id\n"
        "P001,E_MISSING,Platelet count,777-3,Platelets,140,x10^3/uL,10*3/uL,150,450,VERIFIED,2026-01-10,SRC-LAB\n",
        encoding="utf-8",
    )

    dir_res = pipe.run_csv_directory(tmp_path)
    statuses_by_type = [(r.data_type, r.validation_status) for r in dir_res.records]
    assert ("encounter", ValidationStatus.ACCEPTED) in statuses_by_type
    assert ("encounter", ValidationStatus.QUARANTINED) in statuses_by_type
    assert ("lab_result", ValidationStatus.REJECTED) in statuses_by_type

    report = dir_res.checkpoint_report
    assert report.passed is False
    assert len(report.criteria) == 9
    ref_criterion = next(c for c in report.criteria if c.criterion_id == "CP1-04")
    assert ref_criterion.passed is False


def test_strict_checkpoint1_raises_on_blocking_error_and_logs_contain_no_pii(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    pipeline: IngestionPipeline,
) -> None:
    caplog.set_level(logging.INFO, logger="medagents.ingestion")

    patients_csv = tmp_path / "patients.csv"
    patients_csv.write_text(
        "patient_id,synthetic_name,age_years,sex,synthetic_record,dataset_version\n"
        "P099,Aarav Sharma Confidential Name,41,M,true,1.0\n",
        encoding="utf-8",
    )

    res = pipeline.run_csv_file(patients_csv)
    assert res.checkpoint_report.passed is True
    assert len(res.checkpoint_report.criteria) == 9

    emit_audit_log(pipeline.logger, res.audit_log)
    logged_text = "\n".join(rec.message for rec in caplog.records)
    assert "Aarav Sharma Confidential Name" not in logged_text
    parsed = json.loads(caplog.records[-1].message)
    assert parsed["run_id"] == res.audit_log.run_id
    assert parsed["total_records"] == 1

    bad_vitals = tmp_path / "vitals.csv"
    bad_vitals.write_text(
        "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
        "P099,E099,15.0,90,120,80,18,99,2026-01-10,SRC-1\n",
        encoding="utf-8",
    )
    with pytest.raises(CheckpointFailedError):
        pipeline.run_csv_file(bad_vitals, strict_checkpoint=True)
