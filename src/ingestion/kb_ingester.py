"""Knowledge-base ingester for MedAgents Fever KB YAML/CSV files and schema verification."""

import csv
import json
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.models import IngestedRecord
from src.common.types import IssueSeverity, MappingStatus, ReviewStatus, SourceType, TrustTier
from src.ingestion.base import BaseIngester
from src.ingestion.validators import add_issue, safe_float, validate_required_fields


class KBIngester(BaseIngester):
    """Ingests structured Fever KB files with strict schema, provenance, and null preservation."""

    def ingest_kb_bundle(
        self,
        kb_dir: Path | str | None = None,
        *,
        run_id: str,
        lr_schema_path: Path | str | None = None,
    ) -> list[IngestedRecord]:
        """Ingest conditions, LRs, study details, source registry, and must-not-miss pathways."""
        root = Path(kb_dir) if kb_dir else self.config.kb_dir
        if not root.exists():
            raise SourceUnavailableError(f"KB directory not found: {root}")

        schema_file = Path(lr_schema_path) if lr_schema_path else self.config.schema_path("likelihood-ratio")
        lr_path = root / "evidence" / "likelihood_ratios.yaml"
        lr_schema: dict[str, Any] | None = None
        if schema_file.exists():
            lr_schema = json.loads(schema_file.read_text(encoding="utf-8"))
        elif lr_path.exists():
            raise SourceUnavailableError(
                f"Required likelihood-ratio JSON schema not found: {schema_file}"
            )

        records: list[IngestedRecord] = []

        # 1. Source registry first so source_ids can be cross-referenced across KB entries.
        source_records, known_source_ids = self._ingest_source_registry(
            root / "sources" / "source_registry.csv",
            run_id=run_id,
        )
        records.extend(source_records)

        # 2. Conditions YAML files.
        cond_dir = root / "conditions"
        if cond_dir.exists():
            for yaml_path in sorted(cond_dir.glob("*.yaml")):
                records.append(self._ingest_condition_yaml(yaml_path, run_id=run_id, known_sources=known_source_ids))

        # 3. Likelihood ratios YAML (validated against schemas/likelihood-ratio.schema.json).
        lr_path = root / "evidence" / "likelihood_ratios.yaml"
        if lr_path.exists():
            records.extend(
                self._ingest_likelihood_ratios(lr_path, run_id=run_id, lr_schema=lr_schema)
            )

        # 4. LR study details CSV.
        study_csv = root / "evidence" / "lr_study_details.csv"
        if study_csv.exists():
            records.extend(
                self._ingest_study_details(study_csv, run_id=run_id, known_sources=known_source_ids)
            )

        # 5. Must-not-miss pathways YAML.
        mnm_path = root / "must_not_miss" / "acute_fever.yaml"
        if mnm_path.exists():
            records.extend(
                self._ingest_must_not_miss(mnm_path, run_id=run_id, known_sources=known_source_ids)
            )

        return records

    def _ingest_source_registry(self, path: Path, *, run_id: str) -> tuple[list[IngestedRecord], set[str]]:
        if not path.exists():
            raise SourceUnavailableError(f"Missing KB source registry: {path}")
        records: list[IngestedRecord] = []
        known_ids: set[str] = set()

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, restkey="__extra_columns__", restval="__MISSING__")
            for row_num, row in enumerate(reader, start=2):
                src_id = (row.get("source_id") or "").strip()
                if src_id and src_id != "__MISSING__":
                    known_ids.add(src_id)
                clean_row = {
                    str(k): (None if v == "__MISSING__" else v)
                    for k, v in row.items()
                    if k != "__extra_columns__"
                }
                rec = self.build_record(
                    run_id=run_id,
                    source_dataset="medagents_fever_kb",
                    source_system="kb_csv",
                    source_type=SourceType.KB,
                    file_or_resource_id=f"{path.name}#{src_id or row_num}",
                    original_record_id=src_id or f"source:{row_num}",
                    patient_id=None,
                    encounter_id=None,
                    data_type="kb_source_registry",
                    schema_name="kb.source_registry",
                    schema_version="kb-0.1",
                    source_timestamp=None,
                    source_id=src_id or path.name,
                    extraction_method="kb_source_registry_loader",
                    raw_payload={str(k): v for k, v in row.items()},
                    normalized_payload=clean_row,
                    original_source_reference={"file_path": str(path), "line_number": row_num},
                    license_name=clean_row.get("license_or_attribution"),
                    attribution=clean_row.get("organization_or_authors"),
                    review_status=_map_kb_review_status(clean_row.get("verification_status")),
                    clinically_approved=False,
                    terminology_mapping_status=MappingStatus.VERIFIED,
                    trust_tier=TrustTier.T1,
                )
                if "__extra_columns__" in row or any(v == "__MISSING__" for v in row.values()):
                    add_issue(
                        rec,
                        code="MALFORMED_CSV_ROW",
                        severity=IssueSeverity.ERROR,
                        criterion="schema_validity",
                        message=f"Row {row_num} column count mismatches CSV header (unquoted comma or missing column).",
                    )
                validate_required_fields(rec, clean_row, ("source_id", "title", "source_type", "verification_status"))
                records.append(rec)
        return records, known_ids

    def _ingest_condition_yaml(
        self,
        path: Path,
        *,
        run_id: str,
        known_sources: set[str],
    ) -> IngestedRecord:
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise MalformedInputError(f"Malformed condition YAML '{path.name}': {exc}") from exc
        if not isinstance(doc, dict):
            raise MalformedInputError(f"Condition YAML '{path.name}' must parse to a dict.")

        cond_id = str(doc.get("condition_id") or path.stem)
        review_str = str(doc.get("review_status") or "NEEDS_CLINICAL_REVIEW")
        review_enum = _map_kb_review_status(review_str)
        snomed = ((doc.get("condition_identification") or {}).get("standard_terminology") or {}).get("snomed_ct")
        uncertainty = ["pending_clinical_lead_signoff"] if review_enum != ReviewStatus.CLINICALLY_APPROVED else []

        rec = self.build_record(
            run_id=run_id,
            source_dataset="medagents_fever_kb",
            source_system="kb_yaml",
            source_type=SourceType.KB,
            file_or_resource_id=f"{path.name}#{cond_id}",
            original_record_id=cond_id,
            patient_id=None,
            encounter_id=None,
            data_type="kb_condition",
            schema_name="kb.condition",
            schema_version="kb-0.1",
            source_timestamp=None,
            source_id=",".join(doc.get("source_ids") or [path.name]),
            extraction_method="kb_condition_yaml_loader",
            raw_payload=doc,
            normalized_payload={
                "condition_id": cond_id,
                "snomed_ct": snomed,
                "review_status": review_str,
                "is_must_not_miss": bool(doc.get("is_must_not_miss", False)),
                "source_ids": doc.get("source_ids") or [],
                "linked_lr_ids": doc.get("linked_lr_ids") or [],
            },
            original_source_reference={"file_path": str(path), "condition_id": cond_id},
            review_status=review_enum,
            clinically_approved=(review_enum == ReviewStatus.CLINICALLY_APPROVED),
            terminology_mapping_status=MappingStatus.VERIFIED if snomed else MappingStatus.PROVISIONAL,
            trust_tier=TrustTier.T1,
            uncertainty_flags=uncertainty,
        )

        if not doc.get("condition_id") or not doc.get("condition_identification"):
            add_issue(
                rec,
                code="MISSING_REQUIRED_FIELD",
                severity=IssueSeverity.ERROR,
                criterion="completeness",
                message=f"Condition YAML '{path.name}' missing required condition_id or condition_identification.",
            )

        for sid in doc.get("source_ids") or []:
            if known_sources and sid not in known_sources:
                add_issue(
                    rec,
                    code="MISSING_SOURCE_REGISTRY_LINK",
                    severity=IssueSeverity.ERROR,
                    criterion="referential_integrity",
                    field="source_ids",
                    message=f"Condition '{cond_id}' cites unknown source_id '{sid}'.",
                )
        return rec

    def _ingest_likelihood_ratios(
        self,
        path: Path,
        *,
        run_id: str,
        lr_schema: dict[str, Any] | None,
    ) -> list[IngestedRecord]:
        try:
            entries = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise MalformedInputError(f"Malformed likelihood_ratios.yaml: {exc}") from exc
        if not isinstance(entries, list):
            raise MalformedInputError("likelihood_ratios.yaml must parse to a YAML list.")

        records: list[IngestedRecord] = []
        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            lr_id = str(entry.get("id") or f"lr-idx-{idx}")
            reviewed_by = entry.get("reviewed_by") or []
            clinically_approved = bool(reviewed_by) and not any(
                "PENDING" in str(r).upper() or "NEEDS_" in str(r).upper() for r in reviewed_by
            )
            review_enum = (
                ReviewStatus.CLINICALLY_APPROVED
                if clinically_approved
                else ReviewStatus.PENDING_CLINICIAN_REVIEW
            )

            # Never coerce explicit None/null LRs or sensitivities into estimates.
            uncertainty: list[str] = []
            if entry.get("lr_positive") is None and entry.get("lr_negative") is None:
                uncertainty.append("direct_lr_null_uses_published_sens_spec_only")
            if not clinically_approved:
                uncertainty.append("awaiting_clinician_signoff")

            finding_sys = ((entry.get("finding") or {}).get("system") or "").upper()
            mapping_status = (
                MappingStatus.VERIFIED
                if finding_sys in {"SNOMED-CT", "LOINC"}
                else MappingStatus.PROVISIONAL
            )

            rec = self.build_record(
                run_id=run_id,
                source_dataset="medagents_fever_kb",
                source_system="kb_yaml",
                source_type=SourceType.KB,
                file_or_resource_id=f"{path.name}#{lr_id}",
                original_record_id=lr_id,
                patient_id=None,
                encounter_id=None,
                data_type="kb_likelihood_ratio",
                schema_name="schemas/likelihood-ratio.schema.json",
                schema_version=str(entry.get("version") or "kb-0.1"),
                source_timestamp=None,
                source_id=str(((entry.get("source") or {}).get("citation")) or path.name),
                extraction_method="kb_lr_yaml_loader",
                raw_payload=dict(entry),
                normalized_payload={
                    "id": lr_id,
                    "disease": entry.get("disease"),
                    "finding": entry.get("finding"),
                    "lr_positive": entry.get("lr_positive"),
                    "lr_negative": entry.get("lr_negative"),
                    "sensitivity": entry.get("sensitivity"),
                    "specificity": entry.get("specificity"),
                    "quality": entry.get("quality"),
                    "reviewed_by": reviewed_by,
                },
                original_source_reference={"file_path": str(path), "entry_index": idx, "lr_id": lr_id},
                review_status=review_enum,
                clinically_approved=clinically_approved,
                terminology_mapping_status=mapping_status,
                trust_tier=TrustTier.T1,
                uncertainty_flags=uncertainty,
            )

            if lr_schema is not None:
                try:
                    jsonschema.validate(instance=entry, schema=lr_schema)
                except jsonschema.ValidationError as exc:
                    add_issue(
                        rec,
                        code="LR_SCHEMA_VALIDATION_FAILED",
                        severity=IssueSeverity.ERROR,
                        criterion="schema_validity",
                        field=".".join(str(p) for p in exc.path) or None,
                        message=f"LR entry '{lr_id}' failed schema: {exc.message}",
                    )
            records.append(rec)
        return records

    def _ingest_study_details(
        self,
        path: Path,
        *,
        run_id: str,
        known_sources: set[str],
    ) -> list[IngestedRecord]:
        records: list[IngestedRecord] = []
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, restkey="__extra_columns__", restval="__MISSING__")
            for row_num, row in enumerate(reader, start=2):
                lr_id = (row.get("lr_id") or "").strip() or f"study:{row_num}"
                src_id = (row.get("source_id") or "").strip()
                clean_row = {
                    str(k): (None if v == "__MISSING__" else v)
                    for k, v in row.items()
                    if k != "__extra_columns__"
                }
                normalized = {
                    **clean_row,
                    "lr_positive": _parse_null_or_float(clean_row.get("lr_positive")),
                    "lr_negative": _parse_null_or_float(clean_row.get("lr_negative")),
                    "sensitivity": _parse_null_or_float(clean_row.get("sensitivity")),
                    "specificity": _parse_null_or_float(clean_row.get("specificity")),
                }
                rec = self.build_record(
                    run_id=run_id,
                    source_dataset="medagents_fever_kb",
                    source_system="kb_csv",
                    source_type=SourceType.KB,
                    file_or_resource_id=f"{path.name}#{lr_id}",
                    original_record_id=lr_id,
                    patient_id=None,
                    encounter_id=None,
                    data_type="kb_study_detail",
                    schema_name="kb.lr_study_detail",
                    schema_version="kb-0.1",
                    source_timestamp=None,
                    source_id=src_id or path.name,
                    extraction_method="kb_study_details_csv_loader",
                    raw_payload={str(k): v for k, v in row.items()},
                    normalized_payload=normalized,
                    original_source_reference={"file_path": str(path), "line_number": row_num},
                    review_status=_map_kb_review_status(clean_row.get("review_status")),
                    clinically_approved=False,
                    terminology_mapping_status=MappingStatus.VERIFIED,
                    trust_tier=TrustTier.T1,
                )
                if "__extra_columns__" in row or any(v == "__MISSING__" for v in row.values()):
                    add_issue(
                        rec,
                        code="MALFORMED_CSV_ROW",
                        severity=IssueSeverity.ERROR,
                        criterion="schema_validity",
                        message=f"Row {row_num} column count mismatches CSV header.",
                    )
                validate_required_fields(rec, clean_row, ("lr_id", "condition", "finding_or_test", "source_id"))
                if known_sources and src_id and src_id not in known_sources:
                    add_issue(
                        rec,
                        code="MISSING_SOURCE_REGISTRY_LINK",
                        severity=IssueSeverity.ERROR,
                        criterion="referential_integrity",
                        field="source_id",
                        message=f"Study detail '{lr_id}' cites unknown source_id '{src_id}'.",
                    )
                records.append(rec)
        return records

    def _ingest_must_not_miss(
        self,
        path: Path,
        *,
        run_id: str,
        known_sources: set[str],
    ) -> list[IngestedRecord]:
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise MalformedInputError(f"Malformed must-not-miss YAML '{path.name}': {exc}") from exc
        if not isinstance(doc, dict) or not isinstance(doc.get("conditions"), list):
            raise MalformedInputError(f"Must-not-miss YAML '{path.name}' missing 'conditions' list.")

        records: list[IngestedRecord] = []
        top_review = str(doc.get("review_status") or "NEEDS_CLINICAL_REVIEW")
        for idx, cond in enumerate(doc["conditions"]):
            if not isinstance(cond, dict):
                continue
            mnm_id = str(cond.get("id") or f"mnm-{idx}")
            threshold = cond.get("alert_threshold_p_calibrated")
            uncertainty = ["alert_threshold_null_requires_clinical_lead"] if threshold is None else []

            rec = self.build_record(
                run_id=run_id,
                source_dataset="medagents_fever_kb",
                source_system="kb_yaml",
                source_type=SourceType.KB,
                file_or_resource_id=f"{path.name}#{mnm_id}",
                original_record_id=mnm_id,
                patient_id=None,
                encounter_id=None,
                data_type="kb_must_not_miss",
                schema_name="kb.must_not_miss",
                schema_version=str(doc.get("version") or "kb-0.1"),
                source_timestamp=None,
                source_id=",".join(cond.get("sources") or [path.name]),
                extraction_method="kb_mnm_yaml_loader",
                raw_payload=dict(cond),
                normalized_payload={
                    "id": mnm_id,
                    "name": cond.get("name"),
                    "snomed_code": cond.get("snomed_code"),
                    "icd10_code": cond.get("icd10_code"),
                    "alert_threshold_p_calibrated": threshold,
                    "escalation_action": cond.get("escalation_action"),
                },
                original_source_reference={"file_path": str(path), "condition_index": idx, "mnm_id": mnm_id},
                review_status=_map_kb_review_status(top_review),
                clinically_approved=False,
                terminology_mapping_status=MappingStatus.VERIFIED if cond.get("snomed_code") else MappingStatus.PROVISIONAL,
                trust_tier=TrustTier.T1,
                uncertainty_flags=uncertainty,
            )
            validate_required_fields(rec, cond, ("id", "name", "escalation_action"))
            for sid in cond.get("sources") or []:
                if known_sources and sid not in known_sources:
                    add_issue(
                        rec,
                        code="MISSING_SOURCE_REGISTRY_LINK",
                        severity=IssueSeverity.ERROR,
                        criterion="referential_integrity",
                        field="sources",
                        message=f"MNM condition '{mnm_id}' cites unknown source_id '{sid}'.",
                    )
            records.append(rec)
        return records


def _parse_null_or_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lower() in {"", "null", "none", "na"}:
        return None
    return safe_float(value)


def _map_kb_review_status(raw: Any) -> ReviewStatus:
    text = str(raw or "").strip().upper()
    if text == "CLINICALLY_APPROVED":
        return ReviewStatus.CLINICALLY_APPROVED
    if "REJECT" in text:
        return ReviewStatus.REJECTED
    if text in {"SOURCE_VERIFIED", "NEEDS_CLINICAL_REVIEW", "PENDING_CLINICIAN_REVIEW"}:
        return ReviewStatus.PENDING_CLINICIAN_REVIEW
    return ReviewStatus.UNREVIEWED
