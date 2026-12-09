"""PII-free structured audit logging for MedAgents ingestion runs."""

import json
import logging
from collections import Counter
from datetime import datetime

from src.common.models import IngestedRecord, IngestionAuditLog
from src.common.types import SourceType, ValidationStatus


def get_ingestion_logger(name: str = "medagents.ingestion") -> logging.Logger:
    """Return a logger configured without duplicating handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def build_audit_log(
    *,
    run_id: str,
    source_name: str,
    source_type: SourceType,
    started_at: datetime,
    ended_at: datetime,
    records: list[IngestedRecord],
    checkpoint_passed: bool | None = None,
    max_sample_ids: int = 10,
) -> IngestionAuditLog:
    """Summarize an ingestion run using record IDs, statuses, and error codes only (no PII)."""
    status_counts = Counter(r.validation_status.value for r in records)
    error_counts: Counter[str] = Counter()
    samples: dict[str, list[str]] = {}

    for rec in records:
        status_key = rec.validation_status.value
        bucket = samples.setdefault(status_key, [])
        if len(bucket) < max_sample_ids:
            bucket.append(rec.ingestion_record_id)
        for issue in rec.issues:
            error_counts[f"{issue.severity.value}:{issue.code}"] += 1

    duration_ms = max(0.0, (ended_at - started_at).total_seconds() * 1000.0)
    return IngestionAuditLog(
        run_id=run_id,
        source_name=source_name,
        source_type=source_type,
        started_at=started_at,
        ended_at=ended_at,
        duration_ms=round(duration_ms, 3),
        total_records=len(records),
        counts_by_status={status.value: status_counts.get(status.value, 0) for status in ValidationStatus},
        error_summary=dict(sorted(error_counts.items())),
        sample_record_ids_by_status=samples,
        checkpoint_passed=checkpoint_passed,
    )


def emit_audit_log(logger: logging.Logger, audit_log: IngestionAuditLog) -> None:
    """Emit the audit summary as compact single-line JSON (IDs and codes only)."""
    payload = {
        "event": "ingestion_run_audit",
        "run_id": audit_log.run_id,
        "source_name": audit_log.source_name,
        "source_type": audit_log.source_type.value,
        "total_records": audit_log.total_records,
        "counts_by_status": audit_log.counts_by_status,
        "error_summary": audit_log.error_summary,
        "duration_ms": audit_log.duration_ms,
        "checkpoint_passed": audit_log.checkpoint_passed,
    }
    logger.info(json.dumps(payload, sort_keys=True))
