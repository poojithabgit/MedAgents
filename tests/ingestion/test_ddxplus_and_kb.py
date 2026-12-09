"""Tests for DDXPlus split-isolation ingestion and MedAgents Fever KB ingestion."""

import csv
import json
import zipfile
from pathlib import Path

import pytest

from src.common.types import ReviewStatus, ValidationStatus
from src.ingestion.ddxplus_ingester import DDXPLUS_LICENSE
from src.ingestion.pipeline import IngestionPipeline


def test_ddxplus_split_isolation_duplicates_preserved_and_labels_separated(
    tmp_path: Path, pipeline: IngestionPipeline
) -> None:
    ddx_dir = tmp_path / "ddxplus"
    ddx_dir.mkdir()
    (ddx_dir / "release_evidences.json").write_text(
        json.dumps({"E_1": {"name": "E_1"}, "E_2": {"name": "E_2"}}),
        encoding="utf-8",
    )
    (ddx_dir / "release_conditions.json").write_text(
        json.dumps({"Influenza": {"condition_name": "Influenza"}}),
        encoding="utf-8",
    )

    row_adult = "29,\"[['Influenza', 0.9]]\",F,Influenza,\"['E_1', 'E_2_@_V_1']\",E_1\n"
    row_child = "10,\"[['Influenza', 0.9]]\",M,Influenza,\"['E_1']\",E_1\n"
    header = "AGE,DIFFERENTIAL_DIAGNOSIS,SEX,PATHOLOGY,EVIDENCES,INITIAL_EVIDENCE\n"

    # Build a ZIP containing a file without `.csv` extension just like official Figshare DDXPlus.
    with zipfile.ZipFile(ddx_dir / "release_validate_patients.zip", "w") as zf:
        zf.writestr("release_validate_patients", header + row_adult + row_adult + row_child)

    res = pipeline.run_ddxplus_split("validate", ddxplus_dir=ddx_dir, limit=10)
    # Must NOT silently drop duplicate adult profile.
    assert len(res.records) == 3
    assert [r.validation_status for r in res.records] == [
        ValidationStatus.ACCEPTED_WITH_WARNINGS,
        ValidationStatus.ACCEPTED_WITH_WARNINGS,
        ValidationStatus.REJECTED,
    ]
    assert res.records[0].provenance.license == DDXPLUS_LICENSE
    assert "Tchango" in (res.records[0].provenance.attribution or "")
    assert res.records[0].normalized_payload["split"] == "validate"
    assert "pathology" not in res.records[0].normalized_payload["observed_findings"]
    assert res.records[0].normalized_payload["reference_labels"]["pathology"] == "Influenza"
    assert res.records[1].metadata["profile_occurrence_in_batch"] == 2
    assert any(i.code == "ADULT_COHORT_VIOLATION" for i in res.records[2].issues)


def test_real_ddxplus_split_smoke_ingestion(
    project_root: Path, pipeline: IngestionPipeline
) -> None:
    ddx_dir = project_root / "data sets" / "ddxplus"
    if not (ddx_dir / "release_test_patients.zip").exists():
        pytest.skip("Official DDXPlus ZIPs not present.")

    res = pipeline.run_ddxplus_split("test", ddxplus_dir=ddx_dir, limit=25, fail_on_rejected=False)
    assert len(res.records) == 25
    assert all(r.provenance.license == DDXPLUS_LICENSE for r in res.records)
    assert all(r.normalized_payload["split"] == "test" for r in res.records)


def test_real_fever_kb_ingests_and_preserves_nulls_and_review_status(
    project_root: Path, pipeline: IngestionPipeline
) -> None:
    if not (project_root / "kb" / "evidence" / "likelihood_ratios.yaml").exists():
        pytest.skip("MedAgents Fever KB not present.")

    res = pipeline.run_kb_bundle(fail_on_rejected=True)
    assert len(res.records) == 118
    assert res.audit_log.counts_by_status["REJECTED"] == 0
    assert res.audit_log.counts_by_status["QUARANTINED"] == 0
    assert res.checkpoint_report.passed is True

    # Ensure no KB item is falsely marked CLINICALLY_APPROVED and null LRs stay None.
    assert all(r.provenance.clinically_approved is False for r in res.records)
    lr_records = [r for r in res.records if r.data_type == "kb_likelihood_ratio"]
    assert len(lr_records) == 30
    lr_0001 = next(r for r in lr_records if r.original_record_id == "lr-0001")
    assert lr_0001.normalized_payload["lr_positive"] is None
    assert lr_0001.normalized_payload["sensitivity"] == pytest.approx(0.66)
    assert lr_0001.provenance.review_status == ReviewStatus.PENDING_CLINICIAN_REVIEW


def test_kb_ingester_detects_missing_source_link_and_invalid_lr_schema(
    tmp_path: Path, project_root: Path, pipeline: IngestionPipeline
) -> None:
    kb_dir = tmp_path / "kb"
    (kb_dir / "sources").mkdir(parents=True)
    (kb_dir / "evidence").mkdir(parents=True)
    (kb_dir / "conditions").mkdir(parents=True)

    with (kb_dir / "sources" / "source_registry.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source_id", "title", "source_type", "verification_status"])
        w.writerow(["SRC-KNOWN", "Known Paper", "study", "SOURCE_VERIFIED"])

    (kb_dir / "conditions" / "bad.yaml").write_text(
        "condition_id: cond-test\n"
        "review_status: NEEDS_CLINICAL_REVIEW\n"
        "source_ids: [SRC-DOES-NOT-EXIST]\n"
        "condition_identification:\n"
        "  standard_terminology:\n"
        "    snomed_ct: '38362002'\n",
        encoding="utf-8",
    )
    (kb_dir / "evidence" / "likelihood_ratios.yaml").write_text(
        "- id: lr-bad\n"
        "  disease: {system: SNOMED-CT, code: '1', display: 'Test'}\n"
        "  finding: {system: LOCAL, code: '2', display: 'Test'}\n"
        "  quality: high\n"
        "  reviewed_by: ['PENDING']\n"
        "  version: 'kb-0.1'\n",
        encoding="utf-8",
    )

    res = pipeline.run_kb_bundle(kb_dir=kb_dir, fail_on_rejected=True)
    assert res.checkpoint_report.passed is False
    cond_rec = next(r for r in res.records if r.data_type == "kb_condition")
    assert any(i.code == "MISSING_SOURCE_REGISTRY_LINK" for i in cond_rec.issues)
    lr_rec = next(r for r in res.records if r.data_type == "kb_likelihood_ratio")
    assert any(i.code == "LR_SCHEMA_VALIDATION_FAILED" for i in lr_rec.issues)
