"""DDXPlus official dataset ingester preserving split isolation and attribution."""

import ast
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any, Literal

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.models import IngestedRecord
from src.common.types import IssueSeverity, MappingStatus, ReviewStatus, SourceType, TrustTier
from src.ingestion.base import BaseIngester
from src.ingestion.validators import (
    add_issue,
    safe_float,
    validate_adult_age,
    validate_mapping_status,
    validate_required_fields,
)

DDXPLUS_LICENSE = "CC BY 4.0"
DDXPLUS_ATTRIBUTION = (
    "Tchango AF, Goel R, Wen Z, Martel J, Ghosn J. "
    "DDXPlus: A New Dataset for Automatic Medical Diagnosis. NeurIPS 2022."
)

SplitName = Literal["train", "validate", "test"]

_SPLIT_ZIP_NAMES: dict[SplitName, str] = {
    "train": "release_train_patients.zip",
    "validate": "release_validate_patients.zip",
    "test": "release_test_patients.zip",
}


class DDXPlusIngester(BaseIngester):
    """Ingests DDXPlus patient splits and reference metadata without merging or deduplicating splits."""

    def load_reference_metadata(
        self,
        ddxplus_dir: Path | str | None = None,
        *,
        run_id: str,
    ) -> tuple[list[IngestedRecord], dict[str, Any], dict[str, Any]]:
        """Ingest release_evidences.json and release_conditions.json reference dictionaries."""
        base_dir = Path(ddxplus_dir) if ddxplus_dir else self.config.ddxplus_dir
        ev_path = base_dir / "release_evidences.json"
        cond_path = base_dir / "release_conditions.json"
        if not ev_path.exists():
            raise SourceUnavailableError(f"Missing DDXPlus evidences file: {ev_path}")
        if not cond_path.exists():
            raise SourceUnavailableError(f"Missing DDXPlus conditions file: {cond_path}")

        try:
            evidences = json.loads(ev_path.read_text(encoding="utf-8"))
            conditions = json.loads(cond_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise MalformedInputError(f"Malformed DDXPlus reference JSON: {exc}") from exc

        if not isinstance(evidences, dict) or not isinstance(conditions, dict):
            raise MalformedInputError("DDXPlus evidences and conditions must be JSON objects.")

        records: list[IngestedRecord] = []
        for code, payload in evidences.items():
            records.append(
                self.build_record(
                    run_id=run_id,
                    source_dataset="ddxplus_reference",
                    source_system="ddxplus_json",
                    source_type=SourceType.DDXPLUS,
                    file_or_resource_id=f"{ev_path.name}#{code}",
                    original_record_id=code,
                    patient_id=None,
                    encounter_id=None,
                    data_type="ddxplus_evidence",
                    schema_name="ddxplus.evidence",
                    schema_version="neurips-2022",
                    source_timestamp=None,
                    source_id=ev_path.name,
                    extraction_method="ddxplus_reference_loader",
                    raw_payload=payload,
                    normalized_payload={"code": code, **payload} if isinstance(payload, dict) else {"code": code},
                    original_source_reference={"file_path": str(ev_path), "key": code},
                    license_name=DDXPLUS_LICENSE,
                    attribution=DDXPLUS_ATTRIBUTION,
                    review_status=ReviewStatus.SOURCE_VERIFIED if hasattr(ReviewStatus, "SOURCE_VERIFIED") else ReviewStatus.PENDING_CLINICIAN_REVIEW,
                    clinically_approved=False,
                    terminology_mapping_status=MappingStatus.PROVISIONAL,
                    trust_tier=TrustTier.T6,
                )
            )

        for cond_name, payload in conditions.items():
            records.append(
                self.build_record(
                    run_id=run_id,
                    source_dataset="ddxplus_reference",
                    source_system="ddxplus_json",
                    source_type=SourceType.DDXPLUS,
                    file_or_resource_id=f"{cond_path.name}#{cond_name}",
                    original_record_id=cond_name,
                    patient_id=None,
                    encounter_id=None,
                    data_type="ddxplus_condition",
                    schema_name="ddxplus.condition",
                    schema_version="neurips-2022",
                    source_timestamp=None,
                    source_id=cond_path.name,
                    extraction_method="ddxplus_reference_loader",
                    raw_payload=payload,
                    normalized_payload={"condition_name": cond_name, **payload} if isinstance(payload, dict) else {"condition_name": cond_name},
                    original_source_reference={"file_path": str(cond_path), "key": cond_name},
                    license_name=DDXPLUS_LICENSE,
                    attribution=DDXPLUS_ATTRIBUTION,
                    review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
                    clinically_approved=False,
                    terminology_mapping_status=MappingStatus.PROVISIONAL,
                    trust_tier=TrustTier.T6,
                )
            )

        return records, evidences, conditions

    def ingest_split(
        self,
        split: SplitName,
        *,
        run_id: str,
        ddxplus_dir: Path | str | None = None,
        limit: int | None = None,
        offset: int = 0,
        evidences_map: dict[str, Any] | None = None,
        conditions_map: dict[str, Any] | None = None,
    ) -> list[IngestedRecord]:
        """Ingest one isolated DDXPlus split archive, keeping labels and findings distinct."""
        base_dir = Path(ddxplus_dir) if ddxplus_dir else self.config.ddxplus_dir
        zip_name = _SPLIT_ZIP_NAMES.get(split)
        if not zip_name:
            raise MalformedInputError(f"Invalid DDXPlus split '{split}'.")

        zip_path = base_dir / zip_name
        if not zip_path.exists():
            raise SourceUnavailableError(f"DDXPlus archive not found: {zip_path}")

        if evidences_map is None or conditions_map is None:
            _, ev_loaded, cond_loaded = self.load_reference_metadata(base_dir, run_id=run_id)
            evidences_map = evidences_map if evidences_map is not None else ev_loaded
            conditions_map = conditions_map if conditions_map is not None else cond_loaded

        records: list[IngestedRecord] = []
        seen_profile_hashes: dict[str, int] = {}

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                member_names = [info.filename for info in zf.infolist() if not info.is_dir()]
                if not member_names:
                    raise MalformedInputError(f"DDXPlus ZIP '{zip_path.name}' contains no patient data files.")
                target_member = member_names[0]

                with zf.open(target_member, "r") as binary_stream:
                    text_stream = io.TextIOWrapper(binary_stream, encoding="utf-8-sig", newline="")
                    reader = csv.DictReader(
                        text_stream,
                        restkey="__extra_columns__",
                        restval="__MISSING__",
                    )
                    required_cols = {"AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE", "DIFFERENTIAL_DIAGNOSIS"}
                    if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
                        raise MalformedInputError(
                            f"DDXPlus member '{target_member}' missing required columns: {sorted(required_cols - set(reader.fieldnames or []))}."
                        )

                    for row_idx, row in enumerate(reader):
                        if row_idx < offset:
                            continue
                        if limit is not None and len(records) >= limit:
                            break

                        rec = self._build_patient_record(
                            row=row,
                            row_idx=row_idx,
                            split=split,
                            zip_path=zip_path,
                            member_name=target_member,
                            run_id=run_id,
                            evidences_map=evidences_map,
                            conditions_map=conditions_map,
                            seen_profile_hashes=seen_profile_hashes,
                        )
                        records.append(rec)
        except zipfile.BadZipFile as exc:
            raise MalformedInputError(f"Corrupt DDXPlus ZIP '{zip_path.name}': {exc}") from exc

        return records

    def _build_patient_record(
        self,
        *,
        row: dict[str, Any],
        row_idx: int,
        split: SplitName,
        zip_path: Path,
        member_name: str,
        run_id: str,
        evidences_map: dict[str, Any],
        conditions_map: dict[str, Any],
        seen_profile_hashes: dict[str, int],
    ) -> IngestedRecord:
        safe_row = {str(k): v for k, v in row.items()}
        profile_hash = hashlib.sha256(
            json.dumps(safe_row, sort_keys=True, ensure_ascii=True).encode("utf-8")
        ).hexdigest()[:16]
        seen_count = seen_profile_hashes.get(profile_hash, 0) + 1
        seen_profile_hashes[profile_hash] = seen_count

        parsed_evidences, ev_parse_error = _safe_literal_eval(row.get("EVIDENCES"), expected_type=list)
        parsed_diff, diff_parse_error = _safe_literal_eval(row.get("DIFFERENTIAL_DIAGNOSIS"), expected_type=list)

        parsed_tokens = [_parse_evidence_token(tok) for tok in (parsed_evidences or [])]
        initial_token = _parse_evidence_token(row.get("INITIAL_EVIDENCE"))
        pathology = (row.get("PATHOLOGY") or "").strip() or None

        normalized = {
            "split": split,
            "observed_findings": {
                "age": safe_float(row.get("AGE")),
                "sex": (row.get("SEX") or "").strip() or None,
                "initial_evidence": initial_token,
                "evidences": parsed_tokens,
            },
            # Reference labels are kept strictly isolated from observed findings.
            "reference_labels": {
                "pathology": pathology,
                "differential_diagnosis": parsed_diff,
            },
        }

        uncertainty_flags = [
            "synthetic_benchmark_patient_profile",
            "ddxplus_reference_labels_excluded_from_observations",
        ]
        if seen_count > 1:
            uncertainty_flags.append("duplicate_clinical_profile_in_split")

        original_id = f"{split}:{row_idx}"
        record = self.build_record(
            run_id=run_id,
            source_dataset=f"ddxplus_{split}",
            source_system="ddxplus_archive",
            source_type=SourceType.DDXPLUS,
            file_or_resource_id=f"{zip_path.name}:{member_name}#{row_idx}",
            original_record_id=original_id,
            patient_id=None,
            encounter_id=None,
            data_type="ddxplus_patient",
            schema_name="ddxplus.patient_profile",
            schema_version="neurips-2022",
            source_timestamp=None,
            source_id=f"{zip_path.name}:{member_name}",
            extraction_method="ddxplus_zip_csv_reader",
            raw_payload=dict(row),
            normalized_payload=normalized,
            original_source_reference={
                "zip_path": str(zip_path),
                "zip_member": member_name,
                "split": split,
                "row_index": row_idx,
            },
            license_name=DDXPLUS_LICENSE,
            attribution=DDXPLUS_ATTRIBUTION,
            review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
            clinically_approved=False,
            terminology_mapping_status=MappingStatus.PROVISIONAL,
            trust_tier=TrustTier.T6,
            uncertainty_flags=uncertainty_flags,
            metadata={
                "split": split,
                "clinical_profile_hash": profile_hash,
                "profile_occurrence_in_batch": seen_count,
            },
        )

        validate_required_fields(record, row, ("AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"))
        if "__extra_columns__" in row or any(v == "__MISSING__" for v in row.values()):
            add_issue(
                record,
                code="MALFORMED_CSV_ROW",
                severity=IssueSeverity.ERROR,
                criterion="schema_validity",
                message=f"DDXPlus CSV row {row_idx} column count mismatches header.",
            )
        if ev_parse_error:
            add_issue(
                record,
                code="MALFORMED_EVIDENCES_LIST",
                severity=IssueSeverity.ERROR,
                criterion="schema_validity",
                field="EVIDENCES",
                message=f"Could not parse EVIDENCES column: {ev_parse_error}",
            )
        if diff_parse_error:
            add_issue(
                record,
                code="MALFORMED_DIFFERENTIAL_LIST",
                severity=IssueSeverity.ERROR,
                criterion="schema_validity",
                field="DIFFERENTIAL_DIAGNOSIS",
                message=f"Could not parse DIFFERENTIAL_DIAGNOSIS column: {diff_parse_error}",
            )

        validate_mapping_status(record, "PROVISIONAL")
        validate_adult_age(
            record,
            age_value=row.get("AGE"),
            reference_date=self.clock.now().date(),
            bounds=self.config.bounds,
            enforce_adult=self.config.enforce_adult_cohort,
        )

        if pathology and pathology not in conditions_map:
            add_issue(
                record,
                code="UNKNOWN_DDXPLUS_PATHOLOGY",
                severity=IssueSeverity.ERROR,
                criterion="terminology_mapping",
                field="PATHOLOGY",
                message=f"PATHOLOGY '{pathology}' missing from release_conditions.json.",
            )

        unknown_ev_codes = [
            tok["code"]
            for tok in ([initial_token] + parsed_tokens if initial_token else parsed_tokens)
            if tok and tok["code"] not in evidences_map
        ]
        if unknown_ev_codes:
            add_issue(
                record,
                code="UNKNOWN_DDXPLUS_EVIDENCE_CODE",
                severity=IssueSeverity.ERROR,
                criterion="terminology_mapping",
                field="EVIDENCES",
                message=f"Unknown DDXPlus evidence code(s): {sorted(set(unknown_ev_codes))[:5]}.",
            )

        if seen_count > 1:
            add_issue(
                record,
                code="DUPLICATE_CLINICAL_PROFILE",
                severity=IssueSeverity.INFO,
                criterion="referential_integrity",
                message="Exact clinical profile appears multiple times in split (preserved per audit rules).",
            )

        return record


def _safe_literal_eval(raw: Any, expected_type: type) -> tuple[Any, str | None]:
    if raw is None or not str(raw).strip():
        return None, "Empty literal expression"
    try:
        parsed = ast.literal_eval(str(raw))
    except (ValueError, SyntaxError) as exc:
        return None, str(exc)
    if not isinstance(parsed, expected_type):
        return None, f"Expected {expected_type.__name__}, got {type(parsed).__name__}"
    return parsed, None


def _parse_evidence_token(token: Any) -> dict[str, str | None] | None:
    if token is None or not str(token).strip():
        return None
    text = str(token).strip()
    if "_@_" in text:
        code, value_code = text.split("_@_", 1)
        return {"raw": text, "code": code, "value_code": value_code}
    return {"raw": text, "code": text, "value_code": None}
