"""Unified orchestration facade for running ingesters + Checkpoint 1 + audit logging."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from src.common.clock import Clock, IdFactory, SequentialIdFactory, SystemClock
from src.common.errors import CheckpointFailedError
from src.common.models import Checkpoint1Report, IngestedRecord, IngestionAuditLog
from src.common.types import SourceType, ValidationStatus
from src.ingestion.audit import build_audit_log, emit_audit_log, get_ingestion_logger
from src.ingestion.checkpoint1 import Checkpoint1Verifier
from src.ingestion.config import IngestionConfig
from src.ingestion.csv_ingester import CSVIngester
from src.ingestion.ddxplus_ingester import DDXPlusIngester, SplitName
from src.ingestion.fhir_ingester import SUPPORTED_FHIR_RESOURCES, FHIRIngester
from src.ingestion.json_ingester import JSONIngester
from src.ingestion.kb_ingester import KBIngester


@dataclass(frozen=True)
class PipelineRunResult:
    """Output bundle from a single supervised ingestion + Checkpoint 1 run."""

    records: list[IngestedRecord]
    checkpoint_report: Checkpoint1Report
    audit_log: IngestionAuditLog

    def passed_records(self) -> list[IngestedRecord]:
        """Return only records eligible to pass Checkpoint 1 (ACCEPTED / ACCEPTED_WITH_WARNINGS)."""
        allowed = {ValidationStatus.ACCEPTED, ValidationStatus.ACCEPTED_WITH_WARNINGS}
        return [r for r in self.records if r.validation_status in allowed]


class IngestionPipeline:
    """Entrypoint composing source ingesters, Checkpoint 1 gate, and structured audit logging."""

    def __init__(
        self,
        *,
        config: IngestionConfig | None = None,
        clock: Clock | None = None,
        id_factory: IdFactory | None = None,
        emit_logs: bool = True,
    ) -> None:
        self.config = config or IngestionConfig()
        self.clock = clock or SystemClock()
        self.id_factory = id_factory or SequentialIdFactory()
        self.emit_logs = emit_logs
        self.logger = get_ingestion_logger()

        self.csv = CSVIngester(config=self.config, clock=self.clock, id_factory=self.id_factory)
        self.json = JSONIngester(config=self.config, clock=self.clock, id_factory=self.id_factory)
        self.fhir = FHIRIngester(config=self.config, clock=self.clock, id_factory=self.id_factory)
        self.ddxplus = DDXPlusIngester(config=self.config, clock=self.clock, id_factory=self.id_factory)
        self.kb = KBIngester(config=self.config, clock=self.clock, id_factory=self.id_factory)
        self.checkpoint = Checkpoint1Verifier(clock=self.clock)

    def _finalize(
        self,
        *,
        run_id: str,
        started_at: Any,
        source_name: str,
        source_type: SourceType,
        records: list[IngestedRecord],
        fail_on_rejected: bool,
        strict_checkpoint: bool,
    ) -> PipelineRunResult:
        report = self.checkpoint.verify(
            records,
            run_id=run_id,
            evaluated_at=self.clock.now(),
            fail_on_rejected=fail_on_rejected,
        )
        ended_at = self.clock.now()
        audit_log = build_audit_log(
            run_id=run_id,
            source_name=source_name,
            source_type=source_type,
            started_at=started_at,
            ended_at=ended_at,
            records=records,
            checkpoint_passed=report.passed,
        )
        if self.emit_logs:
            emit_audit_log(self.logger, audit_log)
        if strict_checkpoint and not report.passed:
            raise CheckpointFailedError(
                f"Checkpoint 1 failed for run '{run_id}': {'; '.join(report.blocking_reasons)}"
            )
        return PipelineRunResult(records=records, checkpoint_report=report, audit_log=audit_log)

    def run_csv_file(
        self,
        csv_path: Path | str,
        *,
        source_name: str | None = None,
        source_dataset: str = "cleaned_adult_only",
        limit: int | None = None,
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.csv.ingest_file(
            csv_path,
            run_id=run_id,
            source_dataset=source_dataset,
            limit=limit,
        )
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name=source_name or Path(csv_path).name,
            source_type=SourceType.CSV,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_csv_directory(
        self,
        directory: Path | str | None = None,
        *,
        source_dataset: str = "cleaned_adult_only",
        limit_per_file: int | None = None,
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        target = Path(directory) if directory else self.config.cleaned_adult_dir
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.csv.ingest_directory(
            target,
            run_id=run_id,
            source_dataset=source_dataset,
            limit_per_file=limit_per_file,
        )
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name=target.name,
            source_type=SourceType.CSV,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_json_file(
        self,
        json_path: Path | str,
        *,
        source_dataset: str = "structured_json",
        data_type: str = "json_record",
        required_fields: tuple[str, ...] = (),
        json_schema: dict[str, Any] | None = None,
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.json.ingest_file(
            json_path,
            run_id=run_id,
            source_dataset=source_dataset,
            data_type=data_type,
            required_fields=required_fields,
            json_schema=json_schema,
        )
        src_type = SourceType.JSONL if Path(json_path).suffix.lower() == ".jsonl" else SourceType.JSON
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name=Path(json_path).name,
            source_type=src_type,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_fhir_server(
        self,
        *,
        resource_types: tuple[str, ...] = SUPPORTED_FHIR_RESOURCES,
        base_url: str | None = None,
        client: httpx.Client | None = None,
        max_resources_per_type: int | None = None,
        verify_references: bool = False,
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.fhir.ingest_from_server(
            run_id=run_id,
            resource_types=resource_types,
            base_url=base_url,
            client=client,
            max_resources_per_type=max_resources_per_type,
            verify_references=verify_references,
        )
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name="hapi_fhir_r4",
            source_type=SourceType.FHIR,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_fhir_bundle_file(
        self,
        bundle_path: Path | str,
        *,
        source_dataset: str = "synthea_fhir_r4",
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.fhir.ingest_bundle_file(
            bundle_path,
            run_id=run_id,
            source_dataset=source_dataset,
        )
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name=Path(bundle_path).name,
            source_type=SourceType.FHIR,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_ddxplus_split(
        self,
        split: SplitName,
        *,
        ddxplus_dir: Path | str | None = None,
        limit: int | None = 100,
        offset: int = 0,
        fail_on_rejected: bool = False,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.ddxplus.ingest_split(
            split,
            run_id=run_id,
            ddxplus_dir=ddxplus_dir,
            limit=limit,
            offset=offset,
        )
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name=f"ddxplus_{split}",
            source_type=SourceType.DDXPLUS,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )

    def run_kb_bundle(
        self,
        kb_dir: Path | str | None = None,
        *,
        fail_on_rejected: bool = True,
        strict_checkpoint: bool = False,
    ) -> PipelineRunResult:
        run_id = self.id_factory.new_id("run")
        started_at = self.clock.now()
        records = self.kb.ingest_kb_bundle(kb_dir, run_id=run_id)
        return self._finalize(
            run_id=run_id,
            started_at=started_at,
            source_name="medagents_fever_kb",
            source_type=SourceType.KB,
            records=records,
            fail_on_rejected=fail_on_rejected,
            strict_checkpoint=strict_checkpoint,
        )
