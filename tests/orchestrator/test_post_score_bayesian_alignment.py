"""Synthetic tests for post-score Bayesian verification alignment in MedAgentsOrchestrator."""

from datetime import UTC, datetime
from pathlib import Path

from src.common.clock import FixedClock, SequentialIdFactory
from src.common.models import Concept, FindingConfirmation, PatientContext
from src.common.types import Assertion, ConfirmationStatus, TrustTier
from src.graph import GraphClient, SQLiteCaseGraphStore
from src.ingestion.config import IngestionConfig
from src.ingestion.pipeline import IngestionPipeline
from src.orchestrator import (
    MedAgentsOrchestrator,
    OrchestratorRunStore,
    OrchestratorState,
    PatientInputPayload,
)
from src.reasoning import (
    BayesianCohortResult,
    BayesianConditionResult,
    BayesianReasoningEngine,
    NormalizationMode,
    ReasoningStatus,
    UsedEvidenceItem,
)
from tests.reasoning.test_bayesian_engine import (
    _build_synthetic_fixture_kb,
    _syn_finding,
    _syn_trace,
)
from tests.safety.test_must_not_miss_safety_engine import _make_approved_synthetic_mnm_ruleset


class _MisalignedBayesianStub(BayesianReasoningEngine):
    """Test double injecting a specified finding_id into BayesianConditionResult.evidence_used."""

    def __init__(self, kb, *, injected_finding_id: str, **kwargs) -> None:
        super().__init__(kb, **kwargs)
        self.injected_finding_id = injected_finding_id

    def evaluate_conditions(
        self,
        case_view,
        *,
        condition_identifiers=None,
        normalization_mode: NormalizationMode = NormalizationMode.NONE,
        illness_day: int | None = None,
    ) -> BayesianCohortResult:
        cond_id = "cond-syn-dengue"
        res = BayesianConditionResult(
            encounter_id=case_view.encounter_id,
            condition_id=cond_id,
            condition_name="Synthetic Dengue",
            disease_code="38362002",
            status=ReasoningStatus.SCORED,
            prior_probability=0.20,
            prior_status="AVAILABLE",
            posterior_probability=0.50,
            evidence_used=[
                UsedEvidenceItem(
                    finding_ids=[self.injected_finding_id],
                    concept=Concept(
                        system="SNOMED-CT",
                        code="404684003",
                        display="Retro-orbital pain",
                    ),
                    assertion=Assertion.PRESENT,
                    trust_tier=TrustTier.T1,
                    lr_entry_id="lr-syn-retro",
                    lr_kind="LR+",
                    lr_raw=1.5,
                    lr_effective=1.5,
                    source_id="SRC-FIX-EXT",
                    citation="Synthetic External Study",
                    clinically_approved=True,
                )
            ],
            kb_version=self.kb.version,
            engine_version=self.engine_version,
            timestamp=self.clock.now(),
        )
        return BayesianCohortResult(
            encounter_id=case_view.encounter_id,
            timestamp=self.clock.now(),
            normalization_mode=normalization_mode,
            results={cond_id: res},
            scored_conditions=[cond_id],
            insufficient_evidence_conditions=[],
            kb_version=self.kb.version,
            engine_version=self.engine_version,
        )


def _write_vitals_csv(tmp_path: Path, *, enc_id: str, pat_id: str, sbp: float = 116.0) -> Path:
    vitals_csv = tmp_path / "vitals.csv"
    vitals_csv.write_text(
        "patient_id,encounter_id,temperature_c,pulse_bpm,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_min,spo2_percent,measurement_date,source_id\n"
        f"{pat_id},{enc_id},39.0,100,{sbp},72,18,98,2026-12-07T08:00:00Z,SRC-VIT-ALIGN\n",
        encoding="utf-8",
    )
    return vitals_csv


def _setup(
    tmp_path: Path,
    project_root: Path,
    *,
    bayesian_engine: BayesianReasoningEngine | None = None,
) -> tuple[MedAgentsOrchestrator, SQLiteCaseGraphStore, OrchestratorRunStore]:
    kb = _build_synthetic_fixture_kb()
    mnm_rules = _make_approved_synthetic_mnm_ruleset(project_root)
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, tzinfo=UTC))
    ids = SequentialIdFactory()
    graph_store = SQLiteCaseGraphStore(tmp_path / "graph.db")
    run_store = OrchestratorRunStore(tmp_path / "runs.db")
    pipe = IngestionPipeline(
        config=IngestionConfig(project_root=project_root),
        clock=clock,
        id_factory=ids,
        emit_logs=False,
    )
    orch = MedAgentsOrchestrator(
        kb=kb,
        mnm_rules=mnm_rules,
        graph_store=graph_store,
        run_store=run_store,
        ingestion_pipeline=pipe,
        bayesian_engine=bayesian_engine,
        clock=clock,
        id_factory=ids,
        require_clinically_approved_kb=False,
        require_clinically_approved_rules=True,
    )
    return orch, graph_store, run_store


def test_post_score_alignment_clean_aligned_bayesian_result(
    tmp_path: Path, project_root: Path
) -> None:
    orch, graph_store, run_store = _setup(tmp_path, project_root)
    try:
        ing = GraphClient(
            "ingestion", "0.1.0", "E-ALIGN-OK", graph_store, clock=orch.clock, id_factory=orch.id_factory
        )
        ing.create_case("P-ALIGN-OK", context=PatientContext(age_years=32, sex="F", setting="OPD"))
        ing.add_finding(
            _syn_finding(
                fid="f-retro-ok",
                enc_id="E-ALIGN-OK",
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                trust_tier=TrustTier.T1,
            ),
            _syn_trace(ing_id="ing-ok", clinically_approved=True),
        )
        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-OK", pat_id="P-ALIGN-OK")
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-ALIGN-OK",
                patient_id="P-ALIGN-OK",
                csv_files=[vitals],
                condition_identifiers=["cond-syn-dengue"],
            )
        )
        assert run.state == OrchestratorState.AWAITING_CLINICIAN_REVIEW
        assert run.verification_report is not None
        assert run.verification_report.bayesian_alignment_issues == []
        assert not any(e.action == "post_score_bayesian_alignment" for e in run.audit_trail)
        assert any(
            e.to_state == OrchestratorState.SAFETY_CHECK and "alignment_issues=0" in e.details
            for e in run.audit_trail
        )
    finally:
        graph_store.close()
        run_store.close()


def test_post_score_alignment_detects_rejected_finding_in_bayesian_result(
    tmp_path: Path, project_root: Path
) -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, tzinfo=UTC))
    stub = _MisalignedBayesianStub(kb, injected_finding_id="f-rej-1", clock=clock)
    orch, graph_store, run_store = _setup(tmp_path, project_root, bayesian_engine=stub)
    try:
        ing = GraphClient(
            "ingestion", "0.1.0", "E-ALIGN-REJ", graph_store, clock=orch.clock, id_factory=orch.id_factory
        )
        ing.create_case("P-ALIGN-REJ", context=PatientContext(age_years=32, sex="M", setting="OPD"))
        rejected_finding = _syn_finding(
            fid="f-rej-1",
            enc_id="E-ALIGN-REJ",
            system="SNOMED-CT",
            code="404684003",
            display="Retro-orbital pain",
            trust_tier=TrustTier.T1,
        ).model_copy(update={"confirmation": FindingConfirmation(status=ConfirmationStatus.REJECTED)})
        ing.add_finding(rejected_finding, _syn_trace(ing_id="ing-rej", clinically_approved=True))

        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-REJ", pat_id="P-ALIGN-REJ")
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-ALIGN-REJ",
                patient_id="P-ALIGN-REJ",
                csv_files=[vitals],
            )
        )
        assert run.verification_report is not None
        issues = run.verification_report.bayesian_alignment_issues
        assert len(issues) == 1
        assert "f-rej-1" in issues[0]
        assert "REJECTED" in issues[0]

        align_events = [e for e in run.audit_trail if e.action == "post_score_bayesian_alignment"]
        assert len(align_events) == 1
        assert align_events[0].status == "BLOCKED"

        assert run.clinician_bundle is not None
        assert any("BAYESIAN ALIGNMENT ISSUE" in item for item in run.clinician_bundle.uncertainty_and_limitations)
    finally:
        graph_store.close()
        run_store.close()


def test_post_score_alignment_detects_t6_evidence_in_bayesian_result(
    tmp_path: Path, project_root: Path
) -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, tzinfo=UTC))
    stub = _MisalignedBayesianStub(kb, injected_finding_id="f-t6-1", clock=clock)
    orch, graph_store, run_store = _setup(tmp_path, project_root, bayesian_engine=stub)
    try:
        ing = GraphClient(
            "ingestion", "0.1.0", "E-ALIGN-T6", graph_store, clock=orch.clock, id_factory=orch.id_factory
        )
        ing.create_case("P-ALIGN-T6", context=PatientContext(age_years=28, sex="F", setting="OPD"))
        ing.add_finding(
            _syn_finding(
                fid="f-t6-1",
                enc_id="E-ALIGN-T6",
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                trust_tier=TrustTier.T6,
            ),
            _syn_trace(ing_id="ing-t6", clinically_approved=False),
        )
        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-T6", pat_id="P-ALIGN-T6")
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-ALIGN-T6",
                patient_id="P-ALIGN-T6",
                csv_files=[vitals],
            )
        )
        assert run.verification_report is not None
        issues = run.verification_report.bayesian_alignment_issues
        assert len(issues) == 1
        assert "f-t6-1" in issues[0]
        assert "UNVERIFIED" in issues[0]
        assert any(e.action == "post_score_bayesian_alignment" for e in run.audit_trail)
        assert run.clinician_bundle is not None
        assert any("f-t6-1" in item for item in run.clinician_bundle.uncertainty_and_limitations)
    finally:
        graph_store.close()
        run_store.close()


def test_post_score_alignment_detects_contradictory_evidence_in_bayesian_result(
    tmp_path: Path, project_root: Path
) -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, tzinfo=UTC))
    stub = _MisalignedBayesianStub(kb, injected_finding_id="f-con-a", clock=clock)
    orch, graph_store, run_store = _setup(tmp_path, project_root, bayesian_engine=stub)
    try:
        ing = GraphClient(
            "ingestion", "0.1.0", "E-ALIGN-CON", graph_store, clock=orch.clock, id_factory=orch.id_factory
        )
        ing.create_case("P-ALIGN-CON", context=PatientContext(age_years=40, sex="M", setting="OPD"))
        ing.add_finding(
            _syn_finding(
                fid="f-con-a",
                enc_id="E-ALIGN-CON",
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                assertion=Assertion.PRESENT,
                trust_tier=TrustTier.T1,
            ),
            _syn_trace(ing_id="ing-ca", clinically_approved=True),
        )
        ing.add_finding(
            _syn_finding(
                fid="f-con-b",
                enc_id="E-ALIGN-CON",
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                assertion=Assertion.ABSENT,
                trust_tier=TrustTier.T1,
            ),
            _syn_trace(ing_id="ing-cb", clinically_approved=True),
        )

        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-CON", pat_id="P-ALIGN-CON")
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-ALIGN-CON",
                patient_id="P-ALIGN-CON",
                csv_files=[vitals],
            )
        )
        assert run.verification_report is not None
        issues = run.verification_report.bayesian_alignment_issues
        assert len(issues) == 1
        assert "f-con-a" in issues[0]
        assert "CONTRADICTED" in issues[0]
        assert any(e.action == "post_score_bayesian_alignment" for e in run.audit_trail)
    finally:
        graph_store.close()
        run_store.close()


def test_post_score_alignment_issues_do_not_suppress_safety_escalation(
    tmp_path: Path, project_root: Path
) -> None:
    kb = _build_synthetic_fixture_kb()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, tzinfo=UTC))
    stub = _MisalignedBayesianStub(kb, injected_finding_id="f-t6-esc", clock=clock)
    orch, graph_store, run_store = _setup(tmp_path, project_root, bayesian_engine=stub)
    try:
        ing = GraphClient(
            "ingestion", "0.1.0", "E-ALIGN-ESC", graph_store, clock=orch.clock, id_factory=orch.id_factory
        )
        ing.create_case("P-ALIGN-ESC", context=PatientContext(age_years=45, sex="F", setting="ED"))
        ing.add_finding(
            _syn_finding(
                fid="f-t6-esc",
                enc_id="E-ALIGN-ESC",
                system="SNOMED-CT",
                code="404684003",
                display="Retro-orbital pain",
                trust_tier=TrustTier.T6,
            ),
            _syn_trace(ing_id="ing-t6-esc", clinically_approved=False),
        )
        # SBP=80 triggers MNM-SEPSIS-SBP even though Bayesian alignment has a BLOCKED issue
        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-ESC", pat_id="P-ALIGN-ESC", sbp=80.0)
        run = orch.run_to_completion(
            PatientInputPayload(
                encounter_id="E-ALIGN-ESC",
                patient_id="P-ALIGN-ESC",
                csv_files=[vitals],
            )
        )
        assert run.state == OrchestratorState.AWAITING_CLINICIAN_REVIEW
        assert any(e.action == "post_score_bayesian_alignment" for e in run.audit_trail)
        assert any(e.to_state == OrchestratorState.ESCALATE for e in run.audit_trail)
        assert run.safety_report is not None
        assert run.safety_report.any_escalation_required is True
        assert "mnm-sepsis" in run.safety_report.escalated_conditions
        assert run.clinician_bundle is not None
        assert any("Sepsis" in a for a in run.clinician_bundle.escalation_alerts)
        assert any("BAYESIAN ALIGNMENT ISSUE" in lim for lim in run.clinician_bundle.uncertainty_and_limitations)
    finally:
        graph_store.close()
        run_store.close()


def test_post_score_alignment_preserves_case_graph_events_and_version(
    tmp_path: Path, project_root: Path
) -> None:
    orch, graph_store, run_store = _setup(tmp_path, project_root)
    try:
        vitals = _write_vitals_csv(tmp_path, enc_id="E-ALIGN-RO", pat_id="P-ALIGN-RO")
        payload = PatientInputPayload(
            encounter_id="E-ALIGN-RO",
            patient_id="P-ALIGN-RO",
            csv_files=[vitals],
            condition_identifiers=["cond-syn-dengue"],
        )
        run = orch.start_run(payload)
        while run.state != OrchestratorState.VERIFY:
            run = orch.step(run, payload)

        events_before = len(graph_store.load_events("E-ALIGN-RO"))
        version_before = graph_store.load_view("E-ALIGN-RO").version

        # Execute VERIFY, SCORE (with post-score alignment), SAFETY_CHECK, PREPARE_OUTPUT
        while run.state != OrchestratorState.AWAITING_CLINICIAN_REVIEW:
            run = orch.step(run, payload)

        assert len(graph_store.load_events("E-ALIGN-RO")) == events_before
        assert graph_store.load_view("E-ALIGN-RO").version == version_before
    finally:
        graph_store.close()
        run_store.close()
