"""Shared pytest fixtures for MedAgents ingestion tests."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.ingestion.config import IngestionConfig
from src.ingestion.pipeline import IngestionPipeline

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture
def fixed_clock() -> FixedClock:
    return FixedClock(datetime(2026, 12, 4, 9, 0, 0, tzinfo=UTC))


@pytest.fixture
def id_factory() -> SequentialIdFactory:
    return SequentialIdFactory()


@pytest.fixture
def ingestion_config(project_root: Path) -> IngestionConfig:
    return IngestionConfig(project_root=project_root)


@pytest.fixture
def pipeline(
    ingestion_config: IngestionConfig,
    fixed_clock: FixedClock,
    id_factory: SequentialIdFactory,
) -> IngestionPipeline:
    return IngestionPipeline(
        config=ingestion_config,
        clock=fixed_clock,
        id_factory=id_factory,
        emit_logs=False,
    )
