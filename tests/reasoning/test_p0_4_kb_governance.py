"""Structural and clinical governance tests for P0-4 Fever KB resources."""

import csv
import json
from pathlib import Path

import jsonschema
import yaml

from src.reasoning import BayesianReasoningEngine, KnowledgeBase, ReasoningStatus
from src.safety import MustNotMissRuleSet


def test_p0_4_conditions_lrs_and_mnm_remain_valid_and_unapproved(project_root: Path) -> None:
    kb_dir = project_root / "kb"
    schema_path = project_root / "schemas" / "likelihood-ratio.schema.json"
    kb = KnowledgeBase.load(kb_dir, schema_path=schema_path)

    conditions = kb.list_conditions()
    assert len(conditions) == 13
    assert all(not c.clinically_approved for c in conditions)

    lr_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    lr_raw = yaml.safe_load((kb_dir / "evidence" / "likelihood_ratios.yaml").read_text(encoding="utf-8"))
    assert len(lr_raw) == 30
    for entry in lr_raw:
        jsonschema.validate(instance=entry, schema=lr_schema)
        assert any("PENDING" in str(r).upper() for r in entry["reviewed_by"])

    mnm = MustNotMissRuleSet.load(kb_dir / "must_not_miss" / "acute_fever.yaml")
    rules = mnm.list_rules()
    assert len(rules) == 4
    assert all(not r.clinically_approved for r in rules)
    assert all(r.alert_threshold_p_calibrated is None for r in rules)


def test_p0_4_priors_csv_preserves_nulls_and_yields_insufficient_evidence(
    project_root: Path,
) -> None:
    kb_dir = project_root / "kb"
    priors_path = kb_dir / "priors.csv"
    assert priors_path.exists()

    with priors_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 13
    for row in rows:
        assert row["prior"].strip().lower() == "null"
        assert row["review_status"] == "NEEDS_CLINICAL_REVIEW"
        assert row["reviewed_by"] == "PENDING_CLINICAL_LEAD"

    kb = KnowledgeBase.load(kb_dir, schema_path=project_root / "schemas" / "likelihood-ratio.schema.json")
    for cond in kb.list_conditions():
        prior_entry, err = kb.get_prior(cond.condition_id, require_approved=True)
        assert prior_entry is None
        assert err is not None
        prior_unapproved, err_null = kb.get_prior(cond.condition_id, require_approved=False)
        assert prior_unapproved is None
        assert err_null is not None

    # Confirm BayesianReasoningEngine does not fabricate priors
    from src.common.clock import FixedClock
    from src.common.models import CaseView, PatientCase, PatientContext

    clock = FixedClock()
    case = PatientCase(
        id="case-p04",
        encounter_id="enc-p04",
        patient_id="pat-p04",
        context=PatientContext(age_years=30, sex="M", setting="OPD", region="india"),
        created_at=clock.now(),
    )
    view = CaseView(encounter_id="enc-p04", patient_id="pat-p04", version=1, case=case)
    cohort = BayesianReasoningEngine(kb, clock=clock, require_clinically_approved_kb=True).evaluate_conditions(view)
    assert cohort.scored_conditions == []
    assert len(cohort.insufficient_evidence_conditions) == 13
    assert all(r.status == ReasoningStatus.INSUFFICIENT_EVIDENCE for r in cohort.results.values())


def test_p0_4_tests_lab_ranges_and_drug_effects_have_no_fabricated_values_or_approvals(
    project_root: Path,
) -> None:
    kb_dir = project_root / "kb"
    with (kb_dir / "sources" / "source_registry.csv").open("r", encoding="utf-8-sig", newline="") as f:
        known_sources = {r["source_id"] for r in csv.DictReader(f)}

    # 1. kb/tests.csv
    with (kb_dir / "tests.csv").open("r", encoding="utf-8-sig", newline="") as f:
        test_rows = list(csv.DictReader(f))
    assert len(test_rows) >= 13
    for row in test_rows:
        assert row["source_id"] in known_sources
        assert row["cost_inr"] == "null"
        assert row["turnaround_hours"] == "null"
        assert row["available_here"] == "null"
        assert row["review_status"] == "NEEDS_CLINICAL_REVIEW"

    # 2. kb/local_lab_ranges.csv
    with (kb_dir / "local_lab_ranges.csv").open("r", encoding="utf-8-sig", newline="") as f:
        lab_rows = list(csv.DictReader(f))
    assert len(lab_rows) >= 13
    for row in lab_rows:
        assert row["ref_low"] == "null"
        assert row["ref_high"] == "null"
        assert row["critical_low"] == "null"
        assert row["critical_high"] == "null"
        assert row["review_status"] == "NEEDS_LOCAL_LAB_CALIBRATION"

    # 3. kb/drug_effects.csv
    with (kb_dir / "drug_effects.csv").open("r", encoding="utf-8-sig", newline="") as f:
        drug_rows = list(csv.DictReader(f))
    assert len(drug_rows) >= 4
    for row in drug_rows:
        assert row["source_id"] in known_sources
        assert row["quantitative_lr_or_threshold"] == "null"
        assert row["review_status"] == "NEEDS_CLINICAL_REVIEW"


def test_p0_4_review_queue_and_mappings_remain_unapproved(project_root: Path) -> None:
    with (project_root / "kb" / "review" / "clinical_review_queue.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        queue_rows = list(csv.DictReader(f))
    assert len(queue_rows) == 22
    assert all(r["decision"] == "PENDING" for r in queue_rows)

    mapping_dir = project_root / "data sets" / "mappings"
    total_mappings = 0
    for fname in (
        "symptoms_snomed_mapping.csv",
        "labs_loinc_mapping.csv",
        "conditions_icd10_snomed_mapping.csv",
    ):
        with (mapping_dir / fname).open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        total_mappings += len(rows)
        assert all(
            r["reviewer_approval"] in {"pending_clinical_lead_signoff", "requires_manual_clinical_review"}
            for r in rows
        )
    assert total_mappings == 90
