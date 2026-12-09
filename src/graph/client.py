"""Case Graph client enforcing permissions, schemas, transactions, and traceability."""

import hashlib
from typing import Any

from src.common.clock import Clock, IdFactory, SequentialIdFactory, SystemClock
from src.common.errors import (
    InvalidGraphInputError,
    ReferentialIntegrityError,
    SchemaValidationError,
)
from src.common.models import (
    CaseView,
    Claim,
    ConceptNode,
    Edge,
    EvidenceNode,
    Finding,
    FindingNode,
    GraphEvent,
    Hypothesis,
    IngestedTraceability,
    LRTrailEntry,
    PatientCase,
    PatientContext,
    SourceNode,
    Span,
    Verdict,
)
from src.common.types import (
    Assertion,
    Band,
    ConfirmationStatus,
    EdgeType,
    EventType,
    HypothesisStatus,
    MappingStatus,
    NodeType,
    ReviewStatus,
    TrustTier,
)
from src.graph.permissions import check_write_permission
from src.graph.schema_validation import GraphSchemaValidator
from src.graph.store import CaseGraphStore


class GraphClient:
    """Scoped Case Graph facade bound to a single component and single encounter."""

    def __init__(
        self,
        component: str,
        component_version: str,
        encounter_id: str,
        store: CaseGraphStore,
        *,
        clock: Clock | None = None,
        id_factory: IdFactory | None = None,
        schema_validator: GraphSchemaValidator | None = None,
    ) -> None:
        self.component = component
        self.component_version = component_version
        self.encounter_id = encounter_id
        self.store = store
        self.clock = clock or SystemClock()
        self.id_factory = id_factory or SequentialIdFactory()
        self.validator = schema_validator or GraphSchemaValidator()

    @property
    def actor(self) -> str:
        return f"{self.component}@{self.component_version}"

    # ------------------------------------------------------------------
    # Reads (available to every component; strictly encounter-isolated)
    # ------------------------------------------------------------------

    def view(self) -> CaseView:
        """Return immutable snapshot for `self.encounter_id` only."""
        return self.store.load_view(self.encounter_id)

    def reconstruct_view(self) -> CaseView:
        """Rebuild CaseView purely from the append-only event log."""
        return self.store.reconstruct_view(self.encounter_id)

    def events(self, since_seq: int | None = None) -> list[GraphEvent]:
        """Return ordered events for `self.encounter_id`."""
        return self.store.load_events(self.encounter_id, since_seq=since_seq)

    def verify_parity(self) -> bool:
        """Verify live materialized state matches event-log reconstruction identically."""
        return self.view() == self.reconstruct_view()

    # ------------------------------------------------------------------
    # Writes (permission checked, schema validated, transactional)
    # ------------------------------------------------------------------

    def create_case(
        self,
        patient_id: str,
        *,
        context: PatientContext | None = None,
        traceability: IngestedTraceability | None = None,
    ) -> PatientCase:
        """Create isolated PatientCase root node for `self.encounter_id`."""
        check_write_permission(self.component, "create_case")
        if not patient_id or not patient_id.strip():
            raise SchemaValidationError("PatientCase requires non-empty patient_id.")
        ctx = context or PatientContext()
        self.validator.validate_patient_context(ctx, enforce_adult=True)

        case_node_id = f"case-{self.encounter_id}"
        now = self.clock.now()
        case = PatientCase(
            id=case_node_id,
            encounter_id=self.encounter_id,
            patient_id=patient_id.strip(),
            context=ctx,
            traceability=traceability,
            version=1,
            created_at=now,
        )
        return self.store.insert_case(
            case,
            event_id=self.id_factory.new_id("ev"),
            actor=self.actor,
            at=now,
        )

    def ensure_concept(
        self,
        *,
        system: str,
        code: str,
        display: str,
        mapping_status: MappingStatus = MappingStatus.UNKNOWN,
        reject_duplicate: bool = False,
        expected_version: int | None = None,
    ) -> ConceptNode:
        """Insert or reuse a coded ConceptNode scoped to this encounter."""
        check_write_permission(self.component, "add_concept")
        logical_key = f"concept:{system}:{code}"
        if not reject_duplicate:
            existing = self.store.get_node_by_logical_key(
                self.encounter_id, NodeType.CONCEPT, logical_key
            )
            if existing is not None:
                return ConceptNode.model_validate(existing)

        concept_id = _stable_id("con", self.encounter_id, f"{system}:{code}")
        node = ConceptNode(
            id=concept_id,
            encounter_id=self.encounter_id,
            system=system,  # type: ignore[arg-type]
            code=code,
            display=display,
            mapping_status=mapping_status,
            version=1,
        )
        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=node.id,
            node_type=NodeType.CONCEPT,
            logical_key=logical_key,
            data=node.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.CONCEPT_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return node

    def ensure_source(
        self,
        *,
        source_id: str,
        source_dataset: str,
        source_system: str,
        file_or_resource_id: str,
        original_record_id: str | None = None,
        ingestion_record_id: str | None = None,
        run_id: str | None = None,
        locator: dict[str, Any] | None = None,
        reject_duplicate: bool = False,
        expected_version: int | None = None,
    ) -> SourceNode:
        """Insert or reuse a SourceNode anchoring original data provenance."""
        check_write_permission(self.component, "add_source")
        src_key = f"src:{source_dataset}:{file_or_resource_id}:{original_record_id or ''}"
        if not reject_duplicate:
            existing = self.store.get_node_by_logical_key(
                self.encounter_id, NodeType.SOURCE, src_key
            )
            if existing is not None:
                return SourceNode.model_validate(existing)

        node_id = _stable_id("src", self.encounter_id, src_key)
        node = SourceNode(
            id=node_id,
            encounter_id=self.encounter_id,
            source_id=source_id,
            source_dataset=source_dataset,
            source_system=source_system,
            file_or_resource_id=file_or_resource_id,
            original_record_id=original_record_id,
            ingestion_record_id=ingestion_record_id,
            run_id=run_id,
            locator=dict(locator or {}),
            version=1,
        )
        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=node.id,
            node_type=NodeType.SOURCE,
            logical_key=src_key,
            data=node.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.SOURCE_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return node

    def add_evidence(
        self,
        *,
        evidence_kind: str,
        citation_or_ref: str,
        kb_entry_id: str | None = None,
        source_id: str | None = None,
        span: Span | None = None,
        quote: str | None = None,
        is_missing: bool = False,
        uncertainty_note: str | None = None,
        review_status: ReviewStatus = ReviewStatus.PENDING_CLINICIAN_REVIEW,
        clinically_approved: bool = False,
        node_id: str | None = None,
        expected_version: int | None = None,
    ) -> EvidenceNode:
        """Insert a traceable EvidenceNode (supporting, contradicting, or explicit missingness)."""
        check_write_permission(self.component, "add_evidence")
        ev_id = node_id or self.id_factory.new_id("evi")
        node = EvidenceNode(
            id=ev_id,
            encounter_id=self.encounter_id,
            evidence_kind=evidence_kind,  # type: ignore[arg-type]
            citation_or_ref=citation_or_ref,
            kb_entry_id=kb_entry_id,
            source_id=source_id,
            span=span,
            quote=quote,
            is_missing=is_missing,
            uncertainty_note=uncertainty_note,
            review_status=review_status,
            clinically_approved=clinically_approved,
            version=1,
        )
        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=node.id,
            node_type=NodeType.EVIDENCE,
            logical_key=f"evidence:{node.id}",
            data=node.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.EVIDENCE_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return node

    def add_finding(
        self,
        finding: Finding,
        traceability: IngestedTraceability,
        *,
        missing_fields: list[str] | None = None,
        concept: ConceptNode | None = None,
        source: SourceNode | None = None,
        expected_version: int | None = None,
        auto_detect_conflicts: bool = True,
    ) -> FindingNode:
        """Persist a schema-validated Finding plus HAS_FINDING, MAPS_TO, and DERIVED_FROM links atomically."""
        check_write_permission(self.component, "add_finding")
        if finding.encounter_id != self.encounter_id:
            raise ReferentialIntegrityError(
                f"Cross-case leakage prevented: Finding.encounter_id='{finding.encounter_id}' "
                f"does not match client encounter '{self.encounter_id}'."
            )
        self.validator.validate_finding(finding)

        with self.store.transaction():
            case_ver = self.store.get_case_version(self.encounter_id)
            if expected_version is not None and expected_version != case_ver:
                from src.common.errors import StaleVersion

                raise StaleVersion(
                    f"Expected case version {expected_version}, found {case_ver}."
                )

            dedup_key = (
                f"ingestion:{traceability.ingestion_record_id}"
                if traceability.ingestion_record_id
                else f"finding:{finding.id}"
            )
            fnode = FindingNode(
                id=finding.id,
                encounter_id=self.encounter_id,
                finding=finding,
                traceability=traceability,
                missing_fields=list(missing_fields or []),
                version=1,
            )
            self.store.insert_node(
                encounter_id=self.encounter_id,
                node_id=fnode.id,
                node_type=NodeType.FINDING,
                logical_key=dedup_key,
                data=fnode.model_dump(mode="json"),
                event_id=self.id_factory.new_id("ev"),
                event_type=EventType.FINDING_ADDED,
                actor=self.actor,
                at=self.clock.now(),
                expected_version=None,
            )

            case_node_id = f"case-{self.encounter_id}"
            self.add_edge(
                EdgeType.HAS_FINDING,
                case_node_id,
                fnode.id,
                data={"trust_tier": finding.trust_tier.value},
            )

            target_concept = concept or self.ensure_concept(
                system=finding.code.system,
                code=finding.code.code,
                display=finding.code.display,
                mapping_status=traceability.mapping_status,
            )
            self.add_edge(
                EdgeType.MAPS_TO,
                fnode.id,
                target_concept.id,
                data={"mapping_status": traceability.mapping_status.value},
            )

            if source is not None:
                self.add_edge(
                    EdgeType.DERIVED_FROM,
                    fnode.id,
                    source.id,
                    data={"source_id": source.source_id},
                )

            if auto_detect_conflicts:
                self._link_polarity_contradictions(fnode)

        return fnode

    def confirm_finding(
        self,
        finding_id: str,
        *,
        by: str,
        status: ConfirmationStatus = ConfirmationStatus.CONFIRMED,
        edited_value: Any | None = None,
        new_trust_tier: TrustTier | None = None,
        expected_version: int | None = None,
    ) -> FindingNode:
        """Record clinician Checkpoint 1 confirmation/edit while preserving original_value."""
        check_write_permission(self.component, "confirm_finding")
        loaded = self.store.get_node(self.encounter_id, finding_id)
        if loaded is None or loaded[0] != NodeType.FINDING.value:
            raise ReferentialIntegrityError(
                f"Finding '{finding_id}' does not exist in encounter '{self.encounter_id}'."
            )

        existing = FindingNode.model_validate(loaded[1])
        before_dict = existing.model_dump(mode="json")
        orig_value = existing.finding.value

        new_conf = existing.finding.confirmation.model_copy(
            update={
                "status": status,
                "by": by,
                "at": self.clock.now(),
                "original_value": orig_value if edited_value is not None else existing.finding.confirmation.original_value,
            }
        )
        updated_finding = existing.finding.model_copy(
            update={
                "value": edited_value if edited_value is not None else existing.finding.value,
                "trust_tier": new_trust_tier or existing.finding.trust_tier,
                "confirmation": new_conf,
            }
        )
        self.validator.validate_finding(updated_finding)

        updated_trace = existing.traceability.model_copy(
            update={
                "review_status": (
                    ReviewStatus.CLINICALLY_APPROVED
                    if status in {ConfirmationStatus.CONFIRMED, ConfirmationStatus.EDITED}
                    else ReviewStatus.REJECTED
                ),
                "clinically_approved": status in {ConfirmationStatus.CONFIRMED, ConfirmationStatus.EDITED},
            }
        )
        updated_node = existing.model_copy(
            update={
                "finding": updated_finding,
                "traceability": updated_trace,
                "version": existing.version + 1,
            }
        )
        self.store.update_node(
            encounter_id=self.encounter_id,
            node_id=finding_id,
            node_type=NodeType.FINDING,
            updated_data=updated_node.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.FINDING_CONFIRMED,
            actor=self.actor,
            at=self.clock.now(),
            before_snapshot=before_dict,
            expected_version=expected_version,
        )
        return updated_node

    def add_edge(
        self,
        edge_type: EdgeType | str,
        src: str,
        dst: str,
        *,
        data: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> Edge:
        """Add a directed relationship inside `self.encounter_id` with integrity checks."""
        resolved_type = edge_type if isinstance(edge_type, EdgeType) else EdgeType(edge_type)
        required_action = "add_contradiction" if resolved_type in {EdgeType.CONTRADICTS, EdgeType.CONTRADICTED_BY} else "add_edge"
        if self.component == "ingestion" and required_action == "add_contradiction":
            check_write_permission(self.component, "add_contradiction")
        else:
            check_write_permission(self.component, "add_edge")

        edge_id = _stable_id("edge", self.encounter_id, f"{resolved_type.value}:{src}->{dst}")
        edge = Edge(
            id=edge_id,
            encounter_id=self.encounter_id,
            type=resolved_type,
            src=src,
            dst=dst,
            data=dict(data or {}),
            version=1,
        )
        self.store.insert_edge(
            edge,
            event_id=self.id_factory.new_id("ev"),
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return edge

    def link_finding_to_evidence(
        self,
        finding_id: str,
        evidence_id: str,
        *,
        contradicts: bool = False,
        data: dict[str, Any] | None = None,
    ) -> Edge:
        """Connect a Finding to supporting or contradicting Evidence."""
        edge_type = EdgeType.CONTRADICTED_BY if contradicts else EdgeType.SUPPORTED_BY
        return self.add_edge(edge_type, finding_id, evidence_id, data=data)

    def relate_findings(
        self,
        src_finding_id: str,
        dst_finding_id: str,
        *,
        contradicts: bool = False,
        data: dict[str, Any] | None = None,
    ) -> Edge:
        """Connect two findings in the same encounter (`related_to` or `contradicts`)."""
        edge_type = EdgeType.CONTRADICTS if contradicts else EdgeType.RELATED_TO
        return self.add_edge(edge_type, src_finding_id, dst_finding_id, data=data)

    def add_hypothesis(
        self,
        hypothesis: Hypothesis,
        *,
        expected_version: int | None = None,
    ) -> Hypothesis:
        """Persist a validated Hypothesis node into this encounter's Case Graph."""
        check_write_permission(self.component, "add_hypothesis")
        if hypothesis.encounter_id != self.encounter_id:
            raise InvalidGraphInputError(
                f"Hypothesis '{hypothesis.id}' encounter_id='{hypothesis.encounter_id}' "
                f"does not match GraphClient encounter '{self.encounter_id}'."
            )
        self.validator.validate_hypothesis(hypothesis)
        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=hypothesis.id,
            node_type=NodeType.HYPOTHESIS,
            logical_key=None,
            data=hypothesis.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.HYPOTHESIS_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return hypothesis

    def add_claim(
        self,
        claim: Claim,
        *,
        expected_version: int | None = None,
    ) -> Claim:
        """Persist a validated Claim node with encounter-scoped referential integrity."""
        check_write_permission(self.component, "add_claim")
        if claim.encounter_id != self.encounter_id:
            raise InvalidGraphInputError(
                f"Claim '{claim.claim_id}' encounter_id='{claim.encounter_id}' "
                f"does not match GraphClient encounter '{self.encounter_id}'."
            )
        self.validator.validate_claim(claim)

        if claim.finding_id is not None:
            fnode = self.store.get_node(self.encounter_id, claim.finding_id)
            if fnode is None or fnode[0] != NodeType.FINDING.value:
                raise ReferentialIntegrityError(
                    f"Claim '{claim.claim_id}' references missing Finding '{claim.finding_id}' "
                    f"in encounter '{self.encounter_id}'."
                )
        if claim.hypothesis_id is not None:
            hnode = self.store.get_node(self.encounter_id, claim.hypothesis_id)
            if hnode is None or hnode[0] != NodeType.HYPOTHESIS.value:
                raise ReferentialIntegrityError(
                    f"Claim '{claim.claim_id}' references missing Hypothesis '{claim.hypothesis_id}' "
                    f"in encounter '{self.encounter_id}'."
                )

        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=claim.claim_id,
            node_type=NodeType.CLAIM,
            logical_key=None,
            data=claim.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.CLAIM_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return claim

    def add_verdict(
        self,
        verdict: Verdict,
        *,
        expected_version: int | None = None,
    ) -> Verdict:
        """Persist a schema-validated Verdict anchored to an existing Claim in this encounter."""
        check_write_permission(self.component, "add_verdict")
        self.validator.validate_verdict(verdict)

        cnode = self.store.get_node(self.encounter_id, verdict.claim_id)
        if cnode is None or cnode[0] != NodeType.CLAIM.value:
            raise ReferentialIntegrityError(
                f"Verdict '{verdict.verdict_id}' references missing Claim '{verdict.claim_id}' "
                f"in encounter '{self.encounter_id}'."
            )

        self.store.insert_node(
            encounter_id=self.encounter_id,
            node_id=verdict.verdict_id,
            node_type=NodeType.VERDICT,
            logical_key=None,
            data=verdict.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.VERDICT_ADDED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
        )
        return verdict

    def update_scores(
        self,
        hypothesis_id: str,
        *,
        prior: float | None,
        p_raw: float | None,
        p_calibrated: float | None,
        band: Band,
        lr_trail: list[LRTrailEntry | dict[str, Any]],
        because: list[str],
        expected_version: int,
        kb_version: str | None = None,
        calibration_version: str | None = None,
        round_num: int | None = None,
    ) -> Hypothesis:
        """Update Hypothesis scores with optimistic concurrency and verdict provenance."""
        check_write_permission(self.component, "update_scores")
        existing = self.store.get_node(self.encounter_id, hypothesis_id)
        if existing is None or existing[0] != NodeType.HYPOTHESIS.value:
            raise ReferentialIntegrityError(
                f"Cannot score missing Hypothesis '{hypothesis_id}' in encounter '{self.encounter_id}'."
            )

        trail_objs = [
            entry if isinstance(entry, LRTrailEntry) else LRTrailEntry.model_validate(entry)
            for entry in lr_trail
        ]
        referenced_verdicts = list(dict.fromkeys([*because, *(t.verdict_id for t in trail_objs)]))
        for vid in referenced_verdicts:
            vnode = self.store.get_node(self.encounter_id, vid)
            if vnode is None or vnode[0] != NodeType.VERDICT.value:
                raise ReferentialIntegrityError(
                    f"Score update for '{hypothesis_id}' references missing Verdict '{vid}' "
                    f"in encounter '{self.encounter_id}'."
                )

        before_hyp = Hypothesis.model_validate(existing[1])
        updates: dict[str, Any] = {
            "prior": prior,
            "p_raw": p_raw,
            "p_calibrated": p_calibrated,
            "band": band,
            "lr_trail": trail_objs,
        }
        if kb_version is not None:
            updates["kb_version"] = kb_version
        if calibration_version is not None:
            updates["calibration_version"] = calibration_version
        if round_num is not None:
            updates["round"] = round_num

        after_hyp = before_hyp.model_copy(update=updates)
        self.validator.validate_hypothesis(after_hyp)

        self.store.update_node(
            encounter_id=self.encounter_id,
            node_id=hypothesis_id,
            node_type=NodeType.HYPOTHESIS,
            updated_data=after_hyp.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.HYPOTHESIS_RESCORED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
            before_snapshot=before_hyp.model_dump(mode="json"),
            extra_payload={"because": list(because)},
        )
        return after_hyp

    def set_hypothesis_status(
        self,
        hypothesis_id: str,
        status: HypothesisStatus,
        reason: str,
        *,
        ruled_out_by: str | None = None,
        expected_version: int | None = None,
    ) -> Hypothesis:
        """Transition an active Hypothesis to a terminal status with audit reason."""
        check_write_permission(self.component, "set_hypothesis_status")
        existing = self.store.get_node(self.encounter_id, hypothesis_id)
        if existing is None or existing[0] != NodeType.HYPOTHESIS.value:
            raise ReferentialIntegrityError(
                f"Cannot update status of missing Hypothesis '{hypothesis_id}' in encounter '{self.encounter_id}'."
            )

        before_hyp = Hypothesis.model_validate(existing[1])
        self.validator.validate_hypothesis_status_transition(before_hyp.status, status, reason)

        after_hyp = before_hyp.model_copy(
            update={
                "status": status,
                "ruled_out_by": ruled_out_by if ruled_out_by is not None else before_hyp.ruled_out_by,
            }
        )
        self.validator.validate_hypothesis(after_hyp)

        self.store.update_node(
            encounter_id=self.encounter_id,
            node_id=hypothesis_id,
            node_type=NodeType.HYPOTHESIS,
            updated_data=after_hyp.model_dump(mode="json"),
            event_id=self.id_factory.new_id("ev"),
            event_type=EventType.HYPOTHESIS_STATUS_CHANGED,
            actor=self.actor,
            at=self.clock.now(),
            expected_version=expected_version,
            before_snapshot=before_hyp.model_dump(mode="json"),
            extra_payload={"reason": reason},
        )
        return after_hyp

    def _link_polarity_contradictions(self, new_fnode: FindingNode) -> None:
        """Detect explicit present-vs-absent conflicts on the same clinical concept without dropping facts."""
        new_pol = new_fnode.finding.assertion
        if new_pol not in {Assertion.PRESENT, Assertion.ABSENT}:
            return
        opposite = Assertion.ABSENT if new_pol == Assertion.PRESENT else Assertion.PRESENT
        view = self.store.load_view(self.encounter_id)
        for existing in view.finding_nodes:
            if existing.id == new_fnode.id:
                continue
            if (
                existing.finding.code.system == new_fnode.finding.code.system
                and existing.finding.code.code == new_fnode.finding.code.code
                and existing.finding.assertion == opposite
                and existing.finding.confirmation.status != ConfirmationStatus.REJECTED
            ):
                self.add_edge(
                    EdgeType.CONTRADICTS,
                    existing.id,
                    new_fnode.id,
                    data={
                        "reason": "opposite_assertion_on_same_concept",
                        "concept_code": new_fnode.finding.code.code,
                        "requires_clinician_review": True,
                    },
                )


def _stable_id(prefix: str, encounter_id: str, raw_key: str) -> str:
    digest = hashlib.sha256(f"{encounter_id}::{raw_key}".encode()).hexdigest()[:12]
    return f"{prefix}-{digest}"
