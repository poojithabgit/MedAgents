"""FHIR R4 ingester supporting local HAPI FHIR R4 REST API and Synthea FHIR Bundle files."""

import json
from pathlib import Path
from typing import Any

import httpx

from src.common.errors import MalformedInputError, SourceUnavailableError
from src.common.models import IngestedRecord
from src.common.types import IssueSeverity, MappingStatus, ReviewStatus, SourceType, TrustTier
from src.ingestion.base import BaseIngester
from src.ingestion.validators import (
    add_issue,
    apply_batch_integrity_checks,
    safe_float,
    validate_adult_age,
    validate_required_fields,
    validate_timestamp,
)

SUPPORTED_FHIR_RESOURCES: tuple[str, ...] = (
    "Patient",
    "Encounter",
    "Observation",
    "Condition",
    "MedicationRequest",
    "Procedure",
)

_DATA_TYPE_MAP: dict[str, str] = {
    "Patient": "fhir_patient",
    "Encounter": "fhir_encounter",
    "Observation": "fhir_observation",
    "Condition": "fhir_condition",
    "MedicationRequest": "fhir_medication_request",
    "Procedure": "fhir_procedure",
}


class FHIRIngester(BaseIngester):
    """Ingests FHIR R4 resources from a HAPI FHIR endpoint or FHIR Bundle JSON files."""

    def ingest_from_server(
        self,
        *,
        run_id: str,
        resource_types: tuple[str, ...] = SUPPORTED_FHIR_RESOURCES,
        base_url: str | None = None,
        client: httpx.Client | None = None,
        max_resources_per_type: int | None = None,
        verify_references: bool = False,
        source_dataset: str = "hapi_fhir_synthea_r4",
    ) -> list[IngestedRecord]:
        """Query local HAPI FHIR R4 with pagination and validate retrieved resources."""
        endpoint = (base_url or self.config.hapi_fhir_base_url).rstrip("/")
        owns_client = client is None
        http_client = client or httpx.Client(timeout=self.config.http_timeout_seconds)
        records: list[IngestedRecord] = []

        try:
            for rtype in resource_types:
                if rtype not in SUPPORTED_FHIR_RESOURCES:
                    raise MalformedInputError(f"Unsupported FHIR resource type requested: {rtype}")

                next_url: str | None = f"{endpoint}/{rtype}?_count={self.config.fhir_page_size}"
                pages_fetched = 0
                fetched_for_type = 0
                visited_urls: set[str] = set()

                while next_url and pages_fetched < self.config.max_fhir_pages:
                    if next_url in visited_urls:
                        raise SourceUnavailableError(
                            f"Pagination cycle detected while fetching FHIR {rtype}: {next_url}"
                        )
                    visited_urls.add(next_url)
                    pages_fetched += 1

                    try:
                        resp = http_client.get(next_url, headers={"Accept": "application/fhir+json"})
                    except httpx.HTTPError as exc:
                        raise SourceUnavailableError(
                            f"Failed to connect to HAPI FHIR endpoint '{next_url}': {exc}"
                        ) from exc

                    if resp.status_code >= 400:
                        raise SourceUnavailableError(
                            f"HAPI FHIR returned HTTP {resp.status_code} for '{next_url}'."
                        )

                    try:
                        bundle = resp.json()
                    except ValueError as exc:
                        raise MalformedInputError(
                            f"Invalid JSON payload received from HAPI FHIR at '{next_url}'."
                        ) from exc

                    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
                        raise MalformedInputError(
                            f"Expected FHIR Bundle from '{next_url}', got '{bundle.get('resourceType') if isinstance(bundle, dict) else type(bundle).__name__}'."
                        )

                    entries = bundle.get("entry") or []
                    for idx, entry in enumerate(entries):
                        if max_resources_per_type is not None and fetched_for_type >= max_resources_per_type:
                            break
                        if not isinstance(entry, dict) or not isinstance(entry.get("resource"), dict):
                            continue
                        rec = self._convert_resource(
                            resource=entry["resource"],
                            full_url=entry.get("fullUrl"),
                            run_id=run_id,
                            source_dataset=source_dataset,
                            source_system="hapi_fhir_r4",
                            source_endpoint=endpoint,
                            locator={
                                "endpoint": endpoint,
                                "page": pages_fetched,
                                "entry_index": idx,
                                "fullUrl": entry.get("fullUrl"),
                            },
                        )
                        records.append(rec)
                        fetched_for_type += 1

                    if max_resources_per_type is not None and fetched_for_type >= max_resources_per_type:
                        break
                    next_url = _extract_next_link(bundle)
        finally:
            if owns_client:
                http_client.close()

        apply_batch_integrity_checks(
            records,
            reject_on_duplicate_id=self.config.reject_on_duplicate_id,
            require_encounter_parent=verify_references,
        )
        return records

    def ingest_bundle_file(
        self,
        bundle_path: Path | str,
        *,
        run_id: str,
        source_dataset: str = "synthea_fhir_r4",
        verify_references: bool = True,
    ) -> list[IngestedRecord]:
        """Ingest a local Synthea or FHIR R4 Bundle JSON file without modifying it."""
        path = Path(bundle_path)
        if not path.exists():
            raise SourceUnavailableError(f"FHIR Bundle file not found: {path}")

        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise MalformedInputError(f"Malformed FHIR JSON file '{path.name}': {exc}") from exc

        return self.ingest_bundle_dict(
            doc,
            run_id=run_id,
            source_dataset=source_dataset,
            file_label=str(path),
            verify_references=verify_references,
        )

    def ingest_bundle_dict(
        self,
        bundle: dict[str, Any],
        *,
        run_id: str,
        source_dataset: str = "synthea_fhir_r4",
        file_label: str = "in_memory_bundle.json",
        verify_references: bool = True,
    ) -> list[IngestedRecord]:
        """Ingest an in-memory FHIR R4 Bundle dictionary."""
        if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
            raise MalformedInputError("Provided document is not a valid FHIR R4 Bundle.")

        records: list[IngestedRecord] = []
        entries = bundle.get("entry") or []
        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict) or not isinstance(entry.get("resource"), dict):
                continue
            resource = entry["resource"]
            rtype = resource.get("resourceType")
            if rtype not in SUPPORTED_FHIR_RESOURCES:
                continue
            records.append(
                self._convert_resource(
                    resource=resource,
                    full_url=entry.get("fullUrl"),
                    run_id=run_id,
                    source_dataset=source_dataset,
                    source_system="fhir_bundle_r4",
                    source_endpoint=file_label,
                    locator={
                        "file_path": file_label,
                        "entry_index": idx,
                        "fullUrl": entry.get("fullUrl"),
                    },
                )
            )

        apply_batch_integrity_checks(
            records,
            reject_on_duplicate_id=self.config.reject_on_duplicate_id,
            require_encounter_parent=verify_references,
        )
        return records

    def _convert_resource(
        self,
        *,
        resource: dict[str, Any],
        full_url: str | None,
        run_id: str,
        source_dataset: str,
        source_system: str,
        source_endpoint: str,
        locator: dict[str, Any],
    ) -> IngestedRecord:
        rtype = str(resource.get("resourceType") or "Unknown")
        res_id = str(resource.get("id") or "")
        canonical_ref = f"{rtype}/{res_id}" if res_id else (full_url or f"{rtype}/missing-id")
        data_type = _DATA_TYPE_MAP.get(rtype, f"fhir_{rtype.lower()}")

        patient_id, encounter_id = _extract_fhir_refs(rtype, res_id, full_url, resource)
        source_ts = _extract_fhir_timestamp(rtype, resource)
        code_info = _extract_coding(resource)

        normalized: dict[str, Any] = {
            "resourceType": rtype,
            "id": res_id or None,
            "fullUrl": full_url,
            "subject_reference": _nested_get(resource, "subject", "reference"),
            "encounter_reference": _nested_get(resource, "encounter", "reference"),
            "status": resource.get("status"),
            "coding": code_info,
            "source_timestamp": source_ts,
        }
        if rtype == "Patient":
            normalized["birthDate"] = resource.get("birthDate")
            normalized["gender"] = resource.get("gender")
        elif rtype == "Observation":
            normalized["valueQuantity"] = resource.get("valueQuantity")
            normalized["valueString"] = resource.get("valueString")
        elif rtype == "MedicationRequest":
            normalized["intent"] = resource.get("intent")
            normalized["medicationCodeableConcept"] = resource.get("medicationCodeableConcept")

        version_id = _nested_get(resource, "meta", "versionId")
        mapping_status = MappingStatus.VERIFIED if code_info.get("code") else MappingStatus.UNKNOWN
        if rtype in {"Patient", "Encounter"}:
            mapping_status = MappingStatus.VERIFIED

        trust_tier = (
            TrustTier.T2
            if rtype in {"Observation", "MedicationRequest", "Procedure"}
            else TrustTier.T6
        )

        record = self.build_record(
            run_id=run_id,
            source_dataset=source_dataset,
            source_system=source_system,
            source_type=SourceType.FHIR,
            file_or_resource_id=canonical_ref,
            original_record_id=canonical_ref,
            patient_id=patient_id,
            encounter_id=encounter_id,
            data_type=data_type,
            schema_name=f"fhir.r4.{rtype}",
            schema_version=f"R4:{version_id}" if version_id else "R4",
            source_timestamp=source_ts,
            source_id=source_endpoint,
            extraction_method="fhir_r4_resource_mapper",
            raw_payload=resource,
            normalized_payload=normalized,
            original_source_reference=locator,
            review_status=ReviewStatus.PENDING_CLINICIAN_REVIEW,
            clinically_approved=False,
            terminology_mapping_status=mapping_status,
            trust_tier=trust_tier,
        )

        self._validate_fhir_resource(record, rtype, resource)
        return record

    def _validate_fhir_resource(
        self,
        record: IngestedRecord,
        rtype: str,
        resource: dict[str, Any],
    ) -> None:
        now_utc = self.clock.now()

        if not resource.get("id"):
            add_issue(
                record,
                code="MISSING_FHIR_RESOURCE_ID",
                severity=IssueSeverity.ERROR,
                criterion="schema_validity",
                field="id",
                message=f"FHIR {rtype} resource is missing required 'id'.",
            )

        if rtype == "Patient":
            validate_adult_age(
                record,
                birth_date=resource.get("birthDate"),
                reference_date=now_utc.date(),
                bounds=self.config.bounds,
                enforce_adult=self.config.enforce_adult_cohort,
            )
            if not resource.get("birthDate"):
                add_issue(
                    record,
                    code="MISSING_BIRTHDATE",
                    severity=IssueSeverity.WARNING,
                    criterion="completeness",
                    field="birthDate",
                    message="FHIR Patient resource lacks birthDate; cannot verify adult age.",
                )
        elif rtype == "Encounter":
            validate_required_fields(record, resource, ("status",))
            if not resource.get("class"):
                add_issue(
                    record,
                    code="MISSING_REQUIRED_FIELD",
                    severity=IssueSeverity.ERROR,
                    criterion="completeness",
                    field="class",
                    message="FHIR Encounter missing mandatory R4 'class'.",
                )
            validate_timestamp(
                record,
                _nested_get(resource, "period", "start"),
                field="period.start",
                now_utc=now_utc,
                allow_missing=True,
            )
        elif rtype == "Observation":
            validate_required_fields(record, resource, ("status",))
            if not resource.get("code"):
                add_issue(
                    record,
                    code="MISSING_REQUIRED_FIELD",
                    severity=IssueSeverity.ERROR,
                    criterion="completeness",
                    field="code",
                    message="FHIR Observation missing mandatory R4 'code'.",
                )
            if not _nested_get(resource, "subject", "reference"):
                add_issue(
                    record,
                    code="MISSING_PATIENT_REFERENCE",
                    severity=IssueSeverity.ERROR,
                    criterion="referential_integrity",
                    field="subject.reference",
                    message="FHIR Observation missing 'subject.reference'.",
                )
            vq = resource.get("valueQuantity")
            if isinstance(vq, dict) and "value" in vq:
                if safe_float(vq.get("value")) is None:
                    add_issue(
                        record,
                        code="INVALID_NUMERIC_TYPE",
                        severity=IssueSeverity.ERROR,
                        criterion="type_correctness",
                        field="valueQuantity.value",
                        message="FHIR Observation valueQuantity.value is not numeric.",
                    )
            validate_timestamp(
                record,
                record.source_timestamp,
                field="effectiveDateTime",
                now_utc=now_utc,
                allow_missing=True,
            )
        elif rtype == "Condition":
            if not resource.get("code"):
                add_issue(
                    record,
                    code="MISSING_REQUIRED_FIELD",
                    severity=IssueSeverity.ERROR,
                    criterion="completeness",
                    field="code",
                    message="FHIR Condition missing 'code'.",
                )
            if not _nested_get(resource, "subject", "reference"):
                add_issue(
                    record,
                    code="MISSING_PATIENT_REFERENCE",
                    severity=IssueSeverity.ERROR,
                    criterion="referential_integrity",
                    field="subject.reference",
                    message="FHIR Condition missing 'subject.reference'.",
                )
        elif rtype == "MedicationRequest":
            validate_required_fields(record, resource, ("status", "intent"))
            if not _nested_get(resource, "subject", "reference"):
                add_issue(
                    record,
                    code="MISSING_PATIENT_REFERENCE",
                    severity=IssueSeverity.ERROR,
                    criterion="referential_integrity",
                    field="subject.reference",
                    message="FHIR MedicationRequest missing 'subject.reference'.",
                )
        elif rtype == "Procedure":
            validate_required_fields(record, resource, ("status",))
            if not _nested_get(resource, "subject", "reference"):
                add_issue(
                    record,
                    code="MISSING_PATIENT_REFERENCE",
                    severity=IssueSeverity.ERROR,
                    criterion="referential_integrity",
                    field="subject.reference",
                    message="FHIR Procedure missing 'subject.reference'.",
                )


def _extract_next_link(bundle: dict[str, Any]) -> str | None:
    for link in bundle.get("link") or []:
        if isinstance(link, dict) and link.get("relation") == "next" and link.get("url"):
            return str(link["url"])
    return None


def _nested_get(obj: dict[str, Any], *keys: str) -> Any:
    cur: Any = obj
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def _strip_ref_prefix(ref: str | None) -> str | None:
    if not ref:
        return None
    if ref.startswith("urn:uuid:"):
        return ref[len("urn:uuid:") :]
    if "/" in ref:
        return ref.split("/")[-1]
    return ref


def _extract_fhir_refs(
    rtype: str,
    res_id: str,
    full_url: str | None,
    resource: dict[str, Any],
) -> tuple[str | None, str | None]:
    if rtype == "Patient":
        pid = res_id or _strip_ref_prefix(full_url)
        return pid, None
    subject_ref = _nested_get(resource, "subject", "reference")
    enc_ref = _nested_get(resource, "encounter", "reference")
    if rtype == "Encounter":
        eid = res_id or _strip_ref_prefix(full_url)
        return _strip_ref_prefix(subject_ref), eid
    return _strip_ref_prefix(subject_ref), _strip_ref_prefix(enc_ref)


def _extract_fhir_timestamp(rtype: str, resource: dict[str, Any]) -> str | None:
    if rtype == "Patient":
        return _opt_str(resource.get("birthDate"))
    if rtype == "Encounter":
        return _opt_str(_nested_get(resource, "period", "start"))
    if rtype == "Observation":
        return _opt_str(resource.get("effectiveDateTime") or _nested_get(resource, "effectivePeriod", "start") or resource.get("issued"))
    if rtype == "Condition":
        return _opt_str(resource.get("onsetDateTime") or resource.get("recordedDate"))
    if rtype == "MedicationRequest":
        return _opt_str(resource.get("authoredOn"))
    if rtype == "Procedure":
        return _opt_str(resource.get("performedDateTime") or _nested_get(resource, "performedPeriod", "start"))
    return None


def _extract_coding(resource: dict[str, Any]) -> dict[str, Any]:
    concept = resource.get("code") or resource.get("medicationCodeableConcept")
    if not isinstance(concept, dict):
        return {}
    codings = concept.get("coding") or []
    first = codings[0] if codings and isinstance(codings[0], dict) else {}
    return {
        "system": first.get("system"),
        "code": first.get("code"),
        "display": first.get("display") or concept.get("text"),
    }


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None
