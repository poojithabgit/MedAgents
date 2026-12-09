"""CSV dataset ingester supporting cleaned_adult_only clinical tables and generic CSV validation."""

import csv
from pathlib import Path
from typing import Any

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.models import IngestedRecord
from src.common.types import IssueSeverity, MappingStatus, ReviewStatus, SourceType, TrustTier
from src.ingestion.base import BaseIngester
from src.ingestion.validators import (
    add_issue,
    apply_batch_integrity_checks,
    validate_adult_age,
    validate_lab_value,
    validate_mapping_status,
    validate_required_fields,
    validate_timestamp,
    validate_vitals_plausibility,
)

# Signature columns mapped to canonical table data types.
_TABLE_SIGNATURES: list[tuple[str, tuple[str, ...]]] = [
    ("patient", ("patient_id", "age_years", "sex")),
    ("encounter", ("encounter_id", "patient_id", "encounter_date")),
    ("symptom", ("patient_id", "encounter_id", "concept", "assertion")),
    ("vital", ("patient_id", "encounter_id", "temperature_c", "pulse_bpm")),
    ("lab_result", ("patient_id", "encounter_id", "test_name", "value")),
    ("timeline_event", ("patient_id", "encounter_id", "event_date", "event_type")),
    ("medication", ("patient_id", "encounter_id", "medication_or_plan")),
    ("medical_history", ("patient_id", "encounter_id", "past_medical_history")),
    ("reference_diagnosis", ("patient_id", "encounter_id", "reference_condition_label")),
    ("differential_candidate", ("patient_id", "encounter_id", "candidate_condition")),
    ("provenance_record", ("patient_id", "fact_id", "fact", "source_type")),
]

_REQUIRED_BY_TYPE: dict[str, tuple[str, ...]] = {
    "patient": ("patient_id", "age_years", "sex"),
    "encounter": ("encounter_id", "patient_id", "encounter_date"),
    "symptom": ("patient_id", "encounter_id", "concept", "assertion"),
    "vital": ("patient_id", "encounter_id", "measurement_date"),
    "lab_result": ("patient_id", "encounter_id", "test_name", "value"),
    "timeline_event": ("patient_id", "encounter_id", "event_date", "event_type"),
    "medication": ("patient_id", "encounter_id", "medication_or_plan"),
    "medical_history": ("patient_id", "encounter_id"),
    "reference_diagnosis": ("patient_id", "encounter_id", "reference_condition_label"),
    "differential_candidate": ("patient_id", "encounter_id", "candidate_condition"),
    "provenance_record": ("patient_id", "fact_id", "fact"),
}


class CSVIngester(BaseIngester):
    """Ingests structured CSV files into canonical IngestedRecord objects."""

    def infer_data_type(self, fieldnames: list[str], override: str | None = None) -> str:
        """Infer canonical table type from CSV headers unless explicitly overridden."""
        if override:
            return override
        header_set = {h.strip() for h in fieldnames if h}
        for table_type, required in _TABLE_SIGNATURES:
            if set(required).issubset(header_set):
                return table_type
        return "unknown_csv"

    def ingest_file(
        self,
        csv_path: Path | str,
        *,
        run_id: str,
        source_dataset: str = "cleaned_adult_only",
        source_system: str = "csv_file",
        data_type_override: str | None = None,
        required_columns: tuple[str, ...] | None = None,
        reject_unknown_schema: bool = True,
        limit: int | None = None,
        known_patient_ids: set[str] | None = None,
        known_encounter_ids: set[str] | None = None,
    ) -> list[IngestedRecord]:
        """Parse and validate a CSV file without mutating clinical payloads."""
        path = Path(csv_path)
        if not path.exists():
            raise SourceUnavailableError(f"CSV file not found: {path}")

        records: list[IngestedRecord] = []
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle, restkey="__extra_columns__", restval="__MISSING__")
                if not reader.fieldnames:
                    raise MalformedInputError(f"CSV file '{path.name}' has no header row.")

                fieldnames = [f.strip() if f is not None else "" for f in reader.fieldnames]
                if any(not f for f in fieldnames):
                    raise MalformedInputError(f"CSV file '{path.name}' contains empty header column name.")

                data_type = self.infer_data_type(fieldnames, override=data_type_override)
                header_set = set(fieldnames)

                missing_expected_cols = (
                    set(required_columns) - header_set if required_columns else set()
                )
                unrecognized_schema = reject_unknown_schema and data_type == "unknown_csv" and not required_columns

                for row_num, raw_row in enumerate(reader, start=2):
                    if limit is not None and len(records) >= limit:
                        break
                    # Copy raw row faithfully while cleaning restkey list if absent
                    row_copy: dict[str, Any] = dict(raw_row)
                    normalized = {
                        k: (None if v == "" or v == "__MISSING__" else v)
                        for k, v in row_copy.items()
                        if k != "__extra_columns__"
                    }
                    patient_id = _opt_str(normalized.get("patient_id"))
                    encounter_id = _opt_str(normalized.get("encounter_id"))
                    original_id = self._derive_original_id(path.stem, data_type, normalized, row_num)
                    source_ts = (
                        _opt_str(normalized.get("measurement_date"))
                        or _opt_str(normalized.get("result_date"))
                        or _opt_str(normalized.get("encounter_date"))
                        or _opt_str(normalized.get("event_date"))
                    )
                    source_id = _opt_str(normalized.get("source_id")) or f"csv:{path.name}"

                    review_status = ReviewStatus.PENDING_CLINICIAN_REVIEW
                    if data_type == "reference_diagnosis":
                        normalized["is_reference_label"] = True

                    record = self.build_record(
                        run_id=run_id,
                        source_dataset=source_dataset,
                        source_system=source_system,
                        source_type=SourceType.CSV,
                        file_or_resource_id=str(path),
                        original_record_id=original_id,
                        patient_id=patient_id,
                        encounter_id=encounter_id,
                        data_type=data_type,
                        schema_name=f"csv.{data_type}",
                        schema_version=self.config.default_schema_version,
                        source_timestamp=source_ts,
                        source_id=source_id,
                        extraction_method="structured_csv_reader",
                        raw_payload=row_copy,
                        normalized_payload=normalized,
                        original_source_reference={
                            "file_path": str(path),
                            "file_name": path.name,
                            "line_number": row_num,
                        },
                        review_status=review_status,
                        clinically_approved=False,
                        terminology_mapping_status=MappingStatus.UNKNOWN,
                        trust_tier=TrustTier.T2 if data_type in {"vital", "lab_result"} else TrustTier.T6,
                    )

                    if "__extra_columns__" in row_copy or any(v == "__MISSING__" for v in row_copy.values()):
                        add_issue(
                            record,
                            code="MALFORMED_CSV_ROW",
                            severity=IssueSeverity.ERROR,
                            criterion="schema_validity",
                            message=f"Row column count does not match header at line {row_num}.",
                        )

                    if unrecognized_schema:
                        add_issue(
                            record,
                            code="UNRECOGNIZED_CLINICAL_CSV_SCHEMA",
                            severity=IssueSeverity.ERROR,
                            criterion="schema_validity",
                            message=f"CSV headers in '{path.name}' do not match any recognized clinical schema.",
                        )
                    elif missing_expected_cols:
                        add_issue(
                            record,
                            code="MISSING_REQUIRED_COLUMNS",
                            severity=IssueSeverity.ERROR,
                            criterion="schema_validity",
                            message=f"Missing required CSV headers: {sorted(missing_expected_cols)}.",
                        )
                    else:
                        self._validate_typed_row(record, data_type, normalized)

                    records.append(record)
        except MalformedInputError:
            raise
        except UnicodeDecodeError as exc:
            raise MalformedInputError(f"Failed to decode CSV '{path.name}' as UTF-8: {exc}") from exc
        except csv.Error as exc:
            raise MalformedInputError(f"CSV parse failure in '{path.name}': {exc}") from exc

        apply_batch_integrity_checks(
            records,
            reject_on_duplicate_id=self.config.reject_on_duplicate_id,
            known_patient_ids=known_patient_ids,
            known_encounter_ids=known_encounter_ids,
            require_encounter_parent=bool(known_encounter_ids),
        )
        return records

    def ingest_directory(
        self,
        directory: Path | str,
        *,
        run_id: str,
        source_dataset: str = "cleaned_adult_only",
        limit_per_file: int | None = None,
    ) -> list[IngestedRecord]:
        """Ingest all clinical CSV tables in a directory while verifying cross-table integrity."""
        dir_path = Path(directory)
        if not dir_path.exists():
            raise SourceUnavailableError(f"CSV directory not found: {dir_path}")

        csv_files = sorted(dir_path.glob("*.csv"))
        # Load patients and encounters first so downstream tables can validate references.
        priority = {"patients.csv": 0, "encounters.csv": 1}
        csv_files.sort(key=lambda p: (priority.get(p.name, 2), p.name))

        all_records: list[IngestedRecord] = []
        known_patients: set[str] = set()
        known_encounters: set[str] = set()

        for file_path in csv_files:
            file_records = self.ingest_file(
                file_path,
                run_id=run_id,
                source_dataset=source_dataset,
                limit=limit_per_file,
                known_patient_ids=known_patients or None,
                known_encounter_ids=known_encounters or None,
            )
            for rec in file_records:
                if rec.data_type == "patient" and rec.patient_id:
                    known_patients.add(rec.patient_id)
                elif rec.data_type == "encounter" and rec.encounter_id:
                    known_encounters.add(rec.encounter_id)
            all_records.extend(file_records)

        return all_records

    def _validate_typed_row(
        self,
        record: IngestedRecord,
        data_type: str,
        payload: dict[str, Any],
    ) -> None:
        required = _REQUIRED_BY_TYPE.get(data_type, ())
        if required:
            validate_required_fields(record, payload, required)

        now_utc = self.clock.now()
        if data_type == "patient":
            validate_adult_age(
                record,
                age_value=payload.get("age_years"),
                reference_date=now_utc.date(),
                bounds=self.config.bounds,
                enforce_adult=self.config.enforce_adult_cohort,
            )
        elif data_type == "encounter":
            validate_timestamp(record, _opt_str(payload.get("encounter_date")), field="encounter_date", now_utc=now_utc)
        elif data_type == "vital":
            validate_timestamp(record, _opt_str(payload.get("measurement_date")), field="measurement_date", now_utc=now_utc)
            validate_vitals_plausibility(record, payload, self.config.bounds)
        elif data_type == "lab_result":
            validate_timestamp(
                record,
                _opt_str(payload.get("result_date")),
                field="result_date",
                now_utc=now_utc,
                allow_missing=True,
            )
            validate_lab_value(
                record,
                value=payload.get("value"),
                test_name=_opt_str(payload.get("test_name")),
                bounds=self.config.bounds,
            )
            validate_mapping_status(record, _opt_str(payload.get("mapping_status")))
        elif data_type == "symptom":
            validate_mapping_status(record, _opt_str(payload.get("mapping_status")))
            assertion = (_opt_str(payload.get("assertion")) or "").lower()
            duration = payload.get("duration_days")
            # Intentionally preserve None for absent symptoms without fabricating zero.
            if duration is not None and assertion != "absent":
                from src.ingestion.validators import safe_float

                parsed_dur = safe_float(duration)
                if parsed_dur is None or parsed_dur < 0 or parsed_dur > self.config.bounds.max_duration_days:
                    add_issue(
                        record,
                        code="INVALID_DURATION_DAYS",
                        severity=IssueSeverity.ERROR,
                        criterion="type_correctness",
                        field="duration_days",
                        message=f"Invalid symptom duration_days '{duration}'.",
                    )
        elif data_type == "timeline_event":
            validate_timestamp(record, _opt_str(payload.get("event_date")), field="event_date", now_utc=now_utc)
        elif data_type in {"reference_diagnosis", "differential_candidate"}:
            validate_mapping_status(record, _opt_str(payload.get("mapping_status")))
            if data_type == "differential_candidate":
                record.provenance.uncertainty_flags.append("non_bayesian_illustrative_candidate")
                record.metadata["role"] = "illustrative_candidate_only"
            else:
                record.metadata["role"] = "reference_label_only"

    @staticmethod
    def _derive_original_id(
        stem: str,
        data_type: str,
        payload: dict[str, Any],
        line_number: int,
    ) -> str:
        if data_type == "patient" and payload.get("patient_id"):
            return str(payload["patient_id"])
        if data_type == "encounter" and payload.get("encounter_id"):
            return str(payload["encounter_id"])
        if data_type == "provenance_record" and payload.get("fact_id"):
            return str(payload["fact_id"])
        return f"{stem}:line:{line_number}"


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None
