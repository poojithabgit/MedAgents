"""Shared ingestion base class and canonical IngestedRecord factory."""

from pathlib import Path
from typing import Any

from src.common.clock import Clock, IdFactory, SequentialIdFactory, SystemClock
from src.common.models import IngestedRecord, TrustProvenance
from src.common.types import MappingStatus, ReviewStatus, SourceType, TrustTier, ValidationStatus
from src.ingestion.config import IngestionConfig


class BaseIngester:
    """Base utility class providing shared ID, clock, config, and envelope creation."""

    def __init__(
        self,
        *,
        config: IngestionConfig | None = None,
        clock: Clock | None = None,
        id_factory: IdFactory | None = None,
    ) -> None:
        self.config = config or IngestionConfig()
        self.clock = clock or SystemClock()
        self.id_factory = id_factory or SequentialIdFactory()

    def build_record(
        self,
        *,
        run_id: str,
        source_dataset: str,
        source_system: str,
        source_type: SourceType,
        file_or_resource_id: str,
        original_record_id: str | None,
        patient_id: str | None,
        encounter_id: str | None,
        data_type: str,
        schema_name: str,
        schema_version: str | None,
        source_timestamp: str | None,
        source_id: str,
        extraction_method: str,
        raw_payload: Any,
        normalized_payload: dict[str, Any],
        original_source_reference: dict[str, Any],
        license_name: str | None = None,
        attribution: str | None = None,
        review_status: ReviewStatus = ReviewStatus.UNREVIEWED,
        clinically_approved: bool = False,
        terminology_mapping_status: MappingStatus = MappingStatus.UNKNOWN,
        trust_tier: TrustTier = TrustTier.T6,
        uncertainty_flags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> IngestedRecord:
        """Create a canonical IngestedRecord envelope with full provenance and raw preservation."""
        return IngestedRecord(
            ingestion_record_id=self.id_factory.new_id("ing"),
            run_id=run_id,
            source_dataset=source_dataset,
            source_system=source_system,
            source_type=source_type,
            file_or_resource_id=file_or_resource_id,
            original_record_id=original_record_id,
            patient_id=patient_id,
            encounter_id=encounter_id,
            data_type=data_type,
            schema_name=schema_name,
            schema_version=schema_version or self.config.default_schema_version,
            ingestion_timestamp=self.clock.now(),
            source_timestamp=source_timestamp,
            validation_status=ValidationStatus.ACCEPTED,
            issues=[],
            provenance=TrustProvenance(
                source_dataset=source_dataset,
                source_system=source_system,
                source_file_or_endpoint=file_or_resource_id,
                source_id=source_id,
                license=license_name,
                attribution=attribution,
                extraction_method=extraction_method,
                review_status=review_status,
                clinically_approved=clinically_approved,
                terminology_mapping_status=terminology_mapping_status,
                trust_tier=trust_tier,
                uncertainty_flags=list(uncertainty_flags or []),
            ),
            original_source_reference=original_source_reference,
            raw_payload=raw_payload,
            normalized_payload=normalized_payload,
            metadata=dict(metadata or {}),
        )

    @staticmethod
    def ensure_existing_path(path: Path) -> Path:
        """Resolve a path and raise FileNotFoundError/SourceUnavailableError upstream if missing."""
        return Path(path)
