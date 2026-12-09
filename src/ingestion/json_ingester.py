"""JSON and JSONL ingester with structural and optional JSON Schema validation."""

import json
from pathlib import Path
from typing import Any

import jsonschema

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.models import IngestedRecord
from src.common.types import IssueSeverity, MappingStatus, ReviewStatus, SourceType, TrustTier
from src.ingestion.base import BaseIngester
from src.ingestion.validators import (
    add_issue,
    apply_batch_integrity_checks,
    validate_adult_age,
    validate_required_fields,
    validate_timestamp,
)


class JSONIngester(BaseIngester):
    """Ingests structured JSON files (object or list) and JSONL streams safely."""

    def ingest_file(
        self,
        json_path: Path | str,
        *,
        run_id: str,
        source_dataset: str = "structured_json",
        source_system: str = "json_file",
        data_type: str = "json_record",
        required_fields: tuple[str, ...] = (),
        json_schema: dict[str, Any] | None = None,
        jsonl: bool | None = None,
    ) -> list[IngestedRecord]:
        """Parse and validate a JSON or JSONL file into IngestedRecord items."""
        path = Path(json_path)
        if not path.exists():
            raise SourceUnavailableError(f"JSON file not found: {path}")

        is_jsonl = jsonl if jsonl is not None else path.suffix.lower() == ".jsonl"
        records: list[IngestedRecord] = []

        if is_jsonl:
            raw_lines = path.read_text(encoding="utf-8-sig").splitlines()
            for idx, line in enumerate(raw_lines, start=1):
                if not line.strip():
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError as exc:
                    record = self._make_malformed_json_record(
                        path=path,
                        run_id=run_id,
                        source_dataset=source_dataset,
                        source_system=source_system,
                        data_type=data_type,
                        raw_line=line,
                        line_number=idx,
                        error_msg=str(exc),
                    )
                    records.append(record)
                    continue

                if not isinstance(parsed, dict):
                    record = self._make_malformed_json_record(
                        path=path,
                        run_id=run_id,
                        source_dataset=source_dataset,
                        source_system=source_system,
                        data_type=data_type,
                        raw_line=parsed,
                        line_number=idx,
                        error_msg="Expected JSON object on JSONL line.",
                    )
                    records.append(record)
                    continue

                records.append(
                    self._build_and_validate_object(
                        obj=parsed,
                        path=path,
                        run_id=run_id,
                        source_dataset=source_dataset,
                        source_system=source_system,
                        source_type=SourceType.JSONL,
                        data_type=data_type,
                        required_fields=required_fields,
                        json_schema=json_schema,
                        locator={"file_path": str(path), "line_number": idx},
                        fallback_id=f"{path.stem}:line:{idx}",
                    )
                )
        else:
            try:
                content = path.read_text(encoding="utf-8-sig")
                parsed_doc = json.loads(content)
            except json.JSONDecodeError as exc:
                raise MalformedInputError(f"Malformed JSON document '{path.name}': {exc}") from exc

            if isinstance(parsed_doc, dict):
                items = [(0, parsed_doc)]
            elif isinstance(parsed_doc, list):
                items = list(enumerate(parsed_doc))
            else:
                raise MalformedInputError(f"Unsupported top-level JSON type in '{path.name}'.")

            for idx, item in items:
                if not isinstance(item, dict):
                    records.append(
                        self._make_malformed_json_record(
                            path=path,
                            run_id=run_id,
                            source_dataset=source_dataset,
                            source_system=source_system,
                            data_type=data_type,
                            raw_line=item,
                            line_number=idx,
                            error_msg="Expected JSON object element in array.",
                        )
                    )
                    continue
                records.append(
                    self._build_and_validate_object(
                        obj=item,
                        path=path,
                        run_id=run_id,
                        source_dataset=source_dataset,
                        source_system=source_system,
                        source_type=SourceType.JSON,
                        data_type=data_type,
                        required_fields=required_fields,
                        json_schema=json_schema,
                        locator={"file_path": str(path), "item_index": idx},
                        fallback_id=f"{path.stem}:idx:{idx}",
                    )
                )

        apply_batch_integrity_checks(
            records,
            reject_on_duplicate_id=self.config.reject_on_duplicate_id,
        )
        return records

    def _build_and_validate_object(
        self,
        *,
        obj: dict[str, Any],
        path: Path,
        run_id: str,
        source_dataset: str,
        source_system: str,
        source_type: SourceType,
        data_type: str,
        required_fields: tuple[str, ...],
        json_schema: dict[str, Any] | None,
        locator: dict[str, Any],
        fallback_id: str,
    ) -> IngestedRecord:
        original_id = str(obj.get("id") or obj.get("record_id") or fallback_id)
        patient_id = str(obj["patient_id"]) if obj.get("patient_id") is not None else None
        encounter_id = str(obj["encounter_id"]) if obj.get("encounter_id") is not None else None
        source_ts = str(obj.get("timestamp") or obj.get("created_at")) if (obj.get("timestamp") or obj.get("created_at")) else None

        record = self.build_record(
            run_id=run_id,
            source_dataset=source_dataset,
            source_system=source_system,
            source_type=source_type,
            file_or_resource_id=str(path),
            original_record_id=original_id,
            patient_id=patient_id,
            encounter_id=encounter_id,
            data_type=data_type,
            schema_name=f"json.{data_type}",
            schema_version=str(obj.get("schema_version") or self.config.default_schema_version),
            source_timestamp=source_ts,
            source_id=str(obj.get("source_id") or f"json:{path.name}"),
            extraction_method="structured_json_parser",
            raw_payload=dict(obj),
            normalized_payload=dict(obj),
            original_source_reference=locator,
            review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
            clinically_approved=False,
            terminology_mapping_status=MappingStatus.UNKNOWN,
            trust_tier=TrustTier.T6,
        )

        if json_schema is not None:
            try:
                jsonschema.validate(instance=obj, schema=json_schema)
            except jsonschema.ValidationError as exc:
                add_issue(
                    record,
                    code="JSON_SCHEMA_VALIDATION_FAILED",
                    severity=IssueSeverity.ERROR,
                    criterion="schema_validity",
                    field=".".join(str(p) for p in exc.path) or None,
                    message=exc.message,
                )

        if required_fields:
            validate_required_fields(record, obj, required_fields)

        if "age" in obj or "age_years" in obj or "birthDate" in obj:
            validate_adult_age(
                record,
                age_value=obj.get("age") if "age" in obj else obj.get("age_years"),
                birth_date=obj.get("birthDate") if isinstance(obj.get("birthDate"), str) else None,
                reference_date=self.clock.now().date(),
                bounds=self.config.bounds,
                enforce_adult=self.config.enforce_adult_cohort,
            )

        if source_ts is not None:
            validate_timestamp(record, source_ts, field="timestamp", now_utc=self.clock.now())

        return record

    def _make_malformed_json_record(
        self,
        *,
        path: Path,
        run_id: str,
        source_dataset: str,
        source_system: str,
        data_type: str,
        raw_line: Any,
        line_number: int,
        error_msg: str,
    ) -> IngestedRecord:
        record = self.build_record(
            run_id=run_id,
            source_dataset=source_dataset,
            source_system=source_system,
            source_type=SourceType.JSONL,
            file_or_resource_id=str(path),
            original_record_id=f"{path.stem}:malformed:{line_number}",
            patient_id=None,
            encounter_id=None,
            data_type=data_type,
            schema_name=f"json.{data_type}",
            schema_version=self.config.default_schema_version,
            source_timestamp=None,
            source_id=f"json:{path.name}",
            extraction_method="structured_json_parser",
            raw_payload=raw_line,
            normalized_payload={},
            original_source_reference={"file_path": str(path), "line_number": line_number},
        )
        add_issue(
            record,
            code="MALFORMED_JSON_LINE",
            severity=IssueSeverity.ERROR,
            criterion="schema_validity",
            message=f"Malformed JSON object at line/index {line_number}: {error_msg}",
        )
        return record
