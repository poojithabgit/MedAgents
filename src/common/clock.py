"""Injected Clock and IdFactory interfaces to keep ingestion deterministic and testable."""

from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4


class Clock(Protocol):
    """Clock abstraction returning timezone-aware UTC datetimes."""

    def now(self) -> datetime:
        """Return the current UTC datetime."""


class IdFactory(Protocol):
    """Identifier factory abstraction for deterministic record and run IDs."""

    def new_id(self, prefix: str = "rec") -> str:
        """Return a new unique identifier with the requested prefix."""


class SystemClock:
    """Production UTC system clock."""

    def now(self) -> datetime:
        """Return current UTC datetime."""
        return datetime.now(UTC)


class FixedClock:
    """Deterministic clock for tests and reproducible pipelines."""

    def __init__(self, fixed_time: datetime | None = None) -> None:
        self._fixed_time = fixed_time or datetime(2026, 1, 15, 10, 30, 0, tzinfo=UTC)

    def now(self) -> datetime:
        """Return the configured fixed UTC datetime."""
        return self._fixed_time


class UuidIdFactory:
    """Production UUID-backed identifier factory."""

    def new_id(self, prefix: str = "rec") -> str:
        """Return `<prefix>-<12-hex-chars>`."""
        return f"{prefix}-{uuid4().hex[:12]}"


class SequentialIdFactory:
    """Deterministic sequential ID factory for tests."""

    def __init__(self) -> None:
        self._counters: dict[str, int] = {}

    def new_id(self, prefix: str = "rec") -> str:
        """Return `<prefix>-000001`, incrementing per prefix."""
        count = self._counters.get(prefix, 0) + 1
        self._counters[prefix] = count
        return f"{prefix}-{count:06d}"
