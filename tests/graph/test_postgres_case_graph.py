"""Tests for PostgreSQL Case Graph configuration, migrations, persistence, and SQLite parity."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.errors import (
    DuplicateEdgeError,
    DuplicateNodeError,
    InvalidGraphInputError,
    PermissionDenied,
    ReferentialIntegrityError,
    SourceUnavailableError,
    StaleVersion,
)
from src.common.models import (
    Hypothesis,
    HypothesisCode,
    LRTrailEntry,
    PatientContext,
)
from src.common.types import (
    Assertion,
    Band,
    ConfirmationStatus,
    EdgeType,
    EventType,
    HypothesisStatus,
    TrustTier,
)
from src.graph import (
    GraphClient,
    PostgresCaseGraphStore,
    PostgresConfig,
    PostgresMigrationRunner,
    SQLiteCaseGraphStore,
)
from src.ingestion.config import IngestionConfig
from src.ingestion.pipeline import IngestionPipeline
from src.orchestrator import (
    MedAgentsOrchestrator,
    OrchestratorRunStore,
    OrchestratorState,
    PatientInputPayload,
)
from src.verifiers import Claim, ClaimType, Verdict, VerdictResult
from tests.reasoning.test_bayesian_engine import (
    _build_synthetic_fixture_kb,
    _syn_finding,
    _syn_trace,
)
from tests.safety.test_must_not_miss_safety_engine import _make_approved_synthetic_mnm_ruleset


def _get_live_pg_config() -> PostgresConfig | None:
    """Return PostgresConfig if an isolated test PostgreSQL instance is configured & reachable."""
    if "MEDAGENTS_DATABASE_URL" in os.environ or "MEDAGENTS_PG_PASSWORD" in os.environ:
        cfg = PostgresConfig.from_env()
    else:
        return None
    try:
        store = PostgresCaseGraphStore(cfg, auto_migrate=False)
        store.close()
        return cfg
    except SourceUnavailableError:
        return None


@pytest.fixture
def pg_store() -> PostgresCaseGraphStore:
    """Connect to an isolated disposable PostgreSQL test DB and clean Case Graph tables per test."""
    cfg = _get_live_pg_config()
    if cfg is None:
        pytest.skip(
            "Isolated PostgreSQL test DB not configured/reachable "
            "(set MEDAGENTS_PG_* or MEDAGENTS_DATABASE_URL)."
        )
    store = PostgresCaseGraphStore(cfg, auto_migrate=True)
    with store.transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE events, edges, nodes, cases RESTART IDENTITY CASCADE;")
    try:
        yield store
    finally:
        store.close()


def test_postgres_config_from_env_and_safe_failure_without_credentials() -> None:
    with pytest.raises(SourceUnavailableError):
        PostgresConfig.from_env({"MEDAGENTS_PG_HOST": "127.0.0.1", "MEDAGENTS_PG_PORT": "5433"})

    with pytest.raises(SourceUnavailableError):
        PostgresConfig.from_env(
            {
                "MEDAGENTS_PG_HOST": "127.0.0.1",
                "MEDAGENTS_PG_PORT": "not_an_int",
                "MEDAGENTS_PG_PASSWORD": "secret",
            }
        )

    cfg = PostgresConfig.from_env(
        {
            "MEDAGENTS_PG_HOST": "127.0.0.1",
            "MEDAGENTS_PG_PORT": "5433",
            "MEDAGENTS_PG_DATABASE": "medagents_casegraph",
            "MEDAGENTS_PG_USER": "medagents_user",
            "MEDAGENTS_PG_PASSWORD": "super_secret_value",
        }
    )
    assert cfg.port == 5433
    assert cfg.database == "medagents_casegraph"
    assert "super_secret_value" not in cfg.masked_dsn()
    assert "***" in cfg.masked_dsn()


def test_postgres_connection_failure_raises_source_unavailable_without_leaking_password() -> None:
    bad_cfg = PostgresConfig(
        host="127.0.0.1",
        port=59999,
        database="medagents_casegraph",
        user="medagents_user",
        password="secret_password_check",
        connect_timeout=1,
    )
    with pytest.raises(SourceUnavailableError) as exc_info:
        PostgresCaseGraphStore(bad_cfg)
    assert "secret_password_check" not in str(exc_info.value)


def test_migration_runner_discovers_initial_migration_file() -> None:
    runner = PostgresMigrationRunner()
    files = runner.list_migration_files()
    assert len(files) >= 1
    assert files[0].name == "0001_initial_case_graph.sql"


@pytest.mark.integration
def test_postgres_migrations_crud_fk_concurrency_permissions_and_replay(
    pg_store: PostgresCaseGraphStore,
) -> None:
    # 1. Migration idempotency check
    with pg_store.transaction() as conn:
        applied = PostgresMigrationRunner.list_applied(conn)
        assert any(m.version == "0001" for m in applied)
    assert pg_store.run_migrations() == []

    clock = FixedClock(datetime(2026, 12, 9, 11, 0, tzinfo=UTC))
    ids = SequentialIdFactory()

    ing = GraphClient("ingestion", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    cp1 = GraphClient("checkpoint_1", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    kb = GraphClient("kb_lookup", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    proposer = GraphClient("proposer", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    verifier = GraphClient("verifiers", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    scorer = GraphClient("scorer", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)
    clinician = GraphClient("clinician", "0.1.0", "pg-enc-1", pg_store, clock=clock, id_factory=ids)

    # 2. Case creation & retrieval
    ing.create_case("pat-pg-1", context=PatientContext(age_years=36, sex="F", setting="OPD"))
    assert pg_store.case_exists("pg-enc-1") is True
    assert pg_store.list_cases_for_patient("pat-pg-1") == ["pg-enc-1"]
    with pytest.raises(DuplicateNodeError):
        ing.create_case("pat-pg-1")

    # 3. Node & edge persistence + contradiction auto-linking
    f1 = _syn_finding(
        fid="f-pg-1",
        enc_id="pg-enc-1",
        system="SNOMED-CT",
        code="404684003",
        display="Retro-orbital pain",
        assertion=Assertion.PRESENT,
        trust_tier=TrustTier.T6,
    )
    f2 = _syn_finding(
        fid="f-pg-2",
        enc_id="pg-enc-1",
        system="SNOMED-CT",
        code="404684003",
        display="Retro-orbital pain",
        assertion=Assertion.ABSENT,
        trust_tier=TrustTier.T1,
    )
    ing.add_finding(f1, _syn_trace(ing_id="ing-pg-1", clinically_approved=False))
    ing.add_finding(f2, _syn_trace(ing_id="ing-pg-2", clinically_approved=True))
    cp1.confirm_finding(
        "f-pg-1",
        by="dr-pg",
        status=ConfirmationStatus.CONFIRMED,
        new_trust_tier=TrustTier.T1,
    )

    hyp = Hypothesis(
        id="h-pg-dengue",
        encounter_id="pg-enc-1",
        code=HypothesisCode(code="38362002", display="Dengue"),
        name="Dengue",
        origin=["KB"],
        must_not_miss=False,
        prior=0.20,
        status=HypothesisStatus.ACTIVE,
        kb_version="kb-0.1",
        round=0,
    )
    kb.add_hypothesis(hyp)
    cl = Claim(
        claim_id="cl-pg-1",
        encounter_id="pg-enc-1",
        type=ClaimType.FINDING_DISEASE_LINK,
        finding_id="f-pg-1",
        hypothesis_id="h-pg-dengue",
        proposed_relation="supports",
        proposed_by="proposer@0.1.0",
        round=0,
    )
    proposer.add_claim(cl)
    vd = Verdict(
        verdict_id="vd-pg-1",
        claim_id="cl-pg-1",
        claim_type=ClaimType.FINDING_DISEASE_LINK,
        result=VerdictResult.SUPPORT,
        kb_entry="lr-syn-retro",
        deterministic=True,
        verifier="kb_link_checker@0.1.0",
        reason="Matched synthetic LR.",
    )
    verifier.add_verdict(vd)

    # 4. Optimistic concurrency check
    ver_now = scorer.view().version
    scored = scorer.update_scores(
        "h-pg-dengue",
        prior=0.20,
        p_raw=0.2727,
        p_calibrated=0.27,
        band=Band.MODERATE,
        lr_trail=[
            LRTrailEntry(
                finding_or_group="Retro-orbital pain",
                lr=1.5,
                kb_entry="lr-syn-retro",
                verdict_id="vd-pg-1",
            )
        ],
        because=["vd-pg-1"],
        expected_version=ver_now,
    )
    assert scored.band == Band.MODERATE
    with pytest.raises(StaleVersion):
        scorer.update_scores(
            "h-pg-dengue",
            prior=0.20,
            p_raw=0.30,
            p_calibrated=0.30,
            band=Band.MODERATE,
            lr_trail=[],
            because=[],
            expected_version=ver_now,
        )

    # 5. Permission enforcement
    with pytest.raises(PermissionDenied):
        ing.add_hypothesis(hyp)
    with pytest.raises(PermissionDenied):
        proposer.add_verdict(vd)
    with pytest.raises(PermissionDenied):
        scorer.set_hypothesis_status("h-pg-dengue", HypothesisStatus.RULED_OUT, "denied")

    # 6. Foreign-key & duplicate edge enforcement
    with pytest.raises(ReferentialIntegrityError):
        ing.add_edge(EdgeType.RELATED_TO, "f-pg-1", "f-does-not-exist")
    with pytest.raises(DuplicateEdgeError):
        ing.add_edge(EdgeType.CONTRADICTS, "f-pg-1", "f-pg-2")

    # 7. Event persistence, status update & full replay parity
    clinician.set_hypothesis_status(
        "h-pg-dengue",
        HypothesisStatus.CONFIRMED_BY_CLINICIAN,
        "Confirmed on NS1",
    )
    assert clinician.verify_parity() is True
    event_types = [e.type for e in clinician.events()]
    assert EventType.CASE_CREATED in event_types
    assert EventType.FINDING_CONFIRMED in event_types
    assert EventType.HYPOTHESIS_RESCORED in event_types
    assert EventType.HYPOTHESIS_STATUS_CHANGED in event_types


@pytest.mark.integration
def test_postgres_atomic_transaction_and_rollback(pg_store: PostgresCaseGraphStore) -> None:
    clock = FixedClock(datetime(2026, 12, 9, 11, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    ing = GraphClient("ingestion", "0.1.0", "pg-enc-tx", pg_store, clock=clock, id_factory=ids)
    kb = GraphClient("kb_lookup", "0.1.0", "pg-enc-tx", pg_store, clock=clock, id_factory=ids)
    proposer = GraphClient("proposer", "0.1.0", "pg-enc-tx", pg_store, clock=clock, id_factory=ids)
    clinician = GraphClient("clinician", "0.1.0", "pg-enc-tx", pg_store, clock=clock, id_factory=ids)

    # Atomic commit of multiple operations
    with pg_store.transaction():
        ing.create_case("pat-pg-tx", context=PatientContext(age_years=40, sex="M", setting="ED"))
        kb.add_hypothesis(
            Hypothesis(
                id="h-tx",
                encounter_id="pg-enc-tx",
                name="Sepsis",
                origin=["MNM"],
                must_not_miss=True,
                round=0,
            )
        )
    assert pg_store.case_exists("pg-enc-tx") is True
    assert len(ing.view().hypotheses) == 1

    # Rollback of earlier valid write when a subsequent operation in the same transaction fails
    ver_before = ing.view().version
    events_before = len(ing.events())
    with pytest.raises(InvalidGraphInputError):
        with pg_store.transaction():
            proposer.add_claim(
                Claim(
                    claim_id="cl-tx-rollback",
                    encounter_id="pg-enc-tx",
                    type=ClaimType.MNM_STATUS,
                    hypothesis_id="h-tx",
                    proposed_by="proposer@0.1.0",
                )
            )
            clinician.set_hypothesis_status("h-tx", HypothesisStatus.RULED_OUT, "   ")

    assert ing.view().version == ver_before
    assert len(ing.events()) == events_before
    assert ing.view().claims == []


@pytest.mark.integration
def test_sqlite_and_postgres_behavioral_parity(pg_store: PostgresCaseGraphStore) -> None:
    def _run_sequence(store, enc_id: str):
        clock = FixedClock(datetime(2026, 12, 9, 12, 0, tzinfo=UTC))
        ids = SequentialIdFactory()
        ing = GraphClient("ingestion", "0.1.0", enc_id, store, clock=clock, id_factory=ids)
        kb = GraphClient("kb_lookup", "0.1.0", enc_id, store, clock=clock, id_factory=ids)
        proposer = GraphClient("proposer", "0.1.0", enc_id, store, clock=clock, id_factory=ids)
        verifier = GraphClient("verifiers", "0.1.0", enc_id, store, clock=clock, id_factory=ids)
        scorer = GraphClient("scorer", "0.1.0", enc_id, store, clock=clock, id_factory=ids)

        ing.create_case("pat-parity", context=PatientContext(age_years=29, sex="F", setting="OPD"))
        ing.add_finding(
            _syn_finding(
                fid="f-par-1",
                enc_id=enc_id,
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                trust_tier=TrustTier.T1,
            ),
            _syn_trace(ing_id="ing-par-1", clinically_approved=True),
        )
        kb.add_hypothesis(
            Hypothesis(
                id="h-par",
                encounter_id=enc_id,
                code=HypothesisCode(code="38362002", display="Dengue"),
                name="Dengue",
                origin=["KB"],
                must_not_miss=False,
                prior=0.20,
                round=0,
            )
        )
        proposer.add_claim(
            Claim(
                claim_id="cl-par",
                encounter_id=enc_id,
                type=ClaimType.FINDING_DISEASE_LINK,
                finding_id="f-par-1",
                hypothesis_id="h-par",
                proposed_relation="supports",
                proposed_by="proposer@0.1.0",
            )
        )
        verifier.add_verdict(
            Verdict(
                verdict_id="vd-par",
                claim_id="cl-par",
                claim_type=ClaimType.FINDING_DISEASE_LINK,
                result=VerdictResult.SUPPORT,
                kb_entry="lr-syn-retro",
                deterministic=True,
                verifier="kb@0.1",
                reason="ok",
            )
        )
        scorer.update_scores(
            "h-par",
            prior=0.20,
            p_raw=0.2727,
            p_calibrated=0.27,
            band=Band.MODERATE,
            lr_trail=[
                LRTrailEntry(
                    finding_or_group="Retro-orbital pain",
                    lr=1.5,
                    kb_entry="lr-syn-retro",
                    verdict_id="vd-par",
                )
            ],
            because=["vd-par"],
            expected_version=scorer.view().version,
        )
        return ing.view(), ing.reconstruct_view(), ing.events()

    sqlite_store = SQLiteCaseGraphStore(":memory:")
    try:
        sq_view, sq_replay, sq_events = _run_sequence(sqlite_store, "enc-parity")
        pg_view, pg_replay, pg_events = _run_sequence(pg_store, "enc-parity")

        assert sq_view == sq_replay
        assert pg_view == pg_replay
        assert sq_view == pg_view
        assert [e.type for e in sq_events] == [e.type for e in pg_events]
        assert [e.new_version for e in sq_events] == [e.new_version for e in pg_events]
    finally:
        sqlite_store.close()


@pytest.mark.integration
def test_orchestrator_end_to_end_on_postgres_store(
    pg_store: PostgresCaseGraphStore, tmp_path: Path, project_root: Path
) -> None:
    kb = _build_synthetic_fixture_kb()
    mnm_rules = _make_approved_synthetic_mnm_ruleset(project_root)
    clock = FixedClock(datetime(2026, 12, 9, 12, 30, tzinfo=UTC))
    ids = SequentialIdFactory()
    run_store = OrchestratorRunStore(tmp_path / "pg_orch_runs.db")
    pipe = IngestionPipeline(
        config=IngestionConfig(project_root=project_root),
        clock=clock,
        id_factory=ids,
        emit_logs=False,
    )
    orch = MedAgentsOrchestrator(
        kb=kb,
        mnm_rules=mnm_rules,
        graph_store=pg_store,
        run_store=run_store,
        ingestion_pipeline=pipe,
        clock=clock,
        id_factory=ids,
        require_clinically_approved_kb=False,
        require_clinically_approved_rules=True,
    )
    try:
        vitals_csv = tmp_path / "vitals.csv"
        vitals_csv.write_text(
            "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
            "P-PG-ORCH,E-PG-ORCH,39.2,104,116,74,18,98,2026-12-09T08:00:00Z,SRC-PG-VIT\n",
            encoding="utf-8",
        )
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-PG-ORCH",
                patient_id="P-PG-ORCH",
                csv_files=[vitals_csv],
                condition_identifiers=["cond-syn-dengue"],
                persist_graph_artifacts=True,
            )
        )
        assert run.state == OrchestratorState.AWAITING_CLINICIAN_REVIEW
        view = pg_store.load_view("E-PG-ORCH")
        assert len(view.finding_nodes) == 6
        assert [h.id for h in view.hypotheses] == ["cond-syn-dengue"]
        assert view == pg_store.reconstruct_view("E-PG-ORCH")
    finally:
        run_store.close()
