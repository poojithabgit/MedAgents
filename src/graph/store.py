"""Transactional, event-sourced relational Case Graph store backed by SQLite."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from src.common.errors import (
    CaseNotFoundError,
    DuplicateEdgeError,
    DuplicateNodeError,
    ReferentialIntegrityError,
    StaleVersion,
)
from src.common.models import (
    CaseView,
    Claim,
    ConceptNode,
    Edge,
    EvidenceNode,
    FindingNode,
    GraphEvent,
    Hypothesis,
    PatientCase,
    SourceNode,
    Verdict,
)
from src.common.types import EventType, NodeType


@runtime_checkable
class CaseGraphStore(Protocol):
    """Backend-agnostic storage protocol shared by SQLiteCaseGraphStore and PostgresCaseGraphStore."""

    def close(self) -> None: ...
    def case_exists(self, encounter_id: str) -> bool: ...
    def list_cases_for_patient(self, patient_id: str) -> list[str]: ...
    def get_case_version(self, encounter_id: str) -> int: ...
    def insert_case(
        self,
        case: PatientCase,
        *,
        event_id: str,
        actor: str,
        at: datetime,
    ) -> PatientCase: ...
    def get_node_by_logical_key(
        self, encounter_id: str, node_type: NodeType, logical_key: str
    ) -> dict[str, Any] | None: ...
    def get_node(self, encounter_id: str, node_id: str) -> tuple[str, dict[str, Any]] | None: ...
    def insert_node(
        self,
        *,
        encounter_id: str,
        node_id: str,
        node_type: NodeType,
        logical_key: str | None,
        data: dict[str, Any],
        event_id: str,
        event_type: EventType,
        actor: str,
        at: datetime,
        expected_version: int | None = None,
    ) -> int: ...
    def update_node(
        self,
        *,
        encounter_id: str,
        node_id: str,
        node_type: NodeType,
        updated_data: dict[str, Any],
        event_id: str,
        event_type: EventType,
        actor: str,
        at: datetime,
        before_snapshot: dict[str, Any],
        expected_version: int | None = None,
        extra_payload: dict[str, Any] | None = None,
    ) -> int: ...
    def insert_edge(
        self,
        edge: Edge,
        *,
        event_id: str,
        actor: str,
        at: datetime,
        expected_version: int | None = None,
    ) -> int: ...
    def load_events(self, encounter_id: str, since_seq: int | None = None) -> list[GraphEvent]: ...
    def load_view(self, encounter_id: str) -> CaseView: ...
    def reconstruct_view(self, encounter_id: str) -> CaseView: ...


def build_case_view(
    *,
    case: PatientCase,
    version: int,
    node_records: list[tuple[str, dict[str, Any]]],
    edge_records: list[dict[str, Any]],
) -> CaseView:
    """Deserialize materialized case, node, and edge dicts into an immutable CaseView."""
    finding_nodes: list[FindingNode] = []
    concepts: list[ConceptNode] = []
    sources: list[SourceNode] = []
    evidence: list[EvidenceNode] = []
    hypotheses: list[Hypothesis] = []
    claims: list[Claim] = []
    verdicts: list[Verdict] = []

    for ntype, obj in node_records:
        if ntype == NodeType.FINDING.value:
            finding_nodes.append(FindingNode.model_validate(obj))
        elif ntype == NodeType.CONCEPT.value:
            concepts.append(ConceptNode.model_validate(obj))
        elif ntype == NodeType.SOURCE.value:
            sources.append(SourceNode.model_validate(obj))
        elif ntype == NodeType.EVIDENCE.value:
            evidence.append(EvidenceNode.model_validate(obj))
        elif ntype == NodeType.HYPOTHESIS.value:
            hypotheses.append(Hypothesis.model_validate(obj))
        elif ntype == NodeType.CLAIM.value:
            claims.append(Claim.model_validate(obj))
        elif ntype == NodeType.VERDICT.value:
            verdicts.append(Verdict.model_validate(obj))

    edges = [Edge.model_validate(e) for e in edge_records]
    return CaseView(
        encounter_id=case.encounter_id,
        patient_id=case.patient_id,
        version=version,
        case=case,
        finding_nodes=finding_nodes,
        concepts=concepts,
        sources=sources,
        evidence=evidence,
        hypotheses=hypotheses,
        claims=claims,
        verdicts=verdicts,
        edges=edges,
    )


def reconstruct_view_from_events(encounter_id: str, events: list[GraphEvent]) -> CaseView:
    """Reconstruct a complete CaseView deterministically from ordered GraphEvent records."""
    if not events:
        raise CaseNotFoundError(f"No events recorded for case '{encounter_id}'.")

    case_obj: PatientCase | None = None
    findings_by_id: dict[str, FindingNode] = {}
    concepts_by_id: dict[str, ConceptNode] = {}
    sources_by_id: dict[str, SourceNode] = {}
    evidence_by_id: dict[str, EvidenceNode] = {}
    hypotheses_by_id: dict[str, Hypothesis] = {}
    claims_by_id: dict[str, Claim] = {}
    verdicts_by_id: dict[str, Verdict] = {}
    edges_by_id: dict[str, Edge] = {}
    latest_version = 1

    for ev in events:
        latest_version = ev.new_version
        if ev.type == EventType.CASE_CREATED:
            case_obj = PatientCase.model_validate(ev.payload["case"])
        elif ev.type == EventType.FINDING_ADDED:
            fn = FindingNode.model_validate(ev.payload["node"])
            findings_by_id[fn.id] = fn
        elif ev.type == EventType.FINDING_CONFIRMED:
            fn = FindingNode.model_validate(ev.payload["after"])
            findings_by_id[fn.id] = fn
        elif ev.type == EventType.CONCEPT_ADDED:
            cn = ConceptNode.model_validate(ev.payload["node"])
            concepts_by_id[cn.id] = cn
        elif ev.type == EventType.SOURCE_ADDED:
            sn = SourceNode.model_validate(ev.payload["node"])
            sources_by_id[sn.id] = sn
        elif ev.type == EventType.EVIDENCE_ADDED:
            en = EvidenceNode.model_validate(ev.payload["node"])
            evidence_by_id[en.id] = en
        elif ev.type == EventType.HYPOTHESIS_ADDED:
            hyp = Hypothesis.model_validate(ev.payload["node"])
            hypotheses_by_id[hyp.id] = hyp
        elif ev.type in {EventType.HYPOTHESIS_RESCORED, EventType.HYPOTHESIS_STATUS_CHANGED}:
            hyp = Hypothesis.model_validate(ev.payload["after"])
            hypotheses_by_id[hyp.id] = hyp
        elif ev.type == EventType.CLAIM_ADDED:
            cl = Claim.model_validate(ev.payload["node"])
            claims_by_id[cl.claim_id] = cl
        elif ev.type == EventType.VERDICT_ADDED:
            vd = Verdict.model_validate(ev.payload["node"])
            verdicts_by_id[vd.verdict_id] = vd
        elif ev.type == EventType.EDGE_ADDED:
            ed = Edge.model_validate(ev.payload["edge"])
            edges_by_id[ed.id] = ed

    if case_obj is None:
        raise CaseNotFoundError(f"Event log for '{encounter_id}' lacks CASE_CREATED.")
    case_with_version = case_obj.model_copy(update={"version": latest_version})

    return CaseView(
        encounter_id=case_with_version.encounter_id,
        patient_id=case_with_version.patient_id,
        version=latest_version,
        case=case_with_version,
        finding_nodes=list(findings_by_id.values()),
        concepts=list(concepts_by_id.values()),
        sources=list(sources_by_id.values()),
        evidence=list(evidence_by_id.values()),
        hypotheses=list(hypotheses_by_id.values()),
        claims=list(claims_by_id.values()),
        verdicts=list(verdicts_by_id.values()),
        edges=list(edges_by_id.values()),
    )


class SQLiteCaseGraphStore:
    """Relational 4-table event-sourced Case Graph persistence store (cases, nodes, edges, events).

    Mirrors docs/04-case-graph.md Section 6 cleanly using Python's built-in SQLite engine
    with ACID transactions, foreign keys, optimistic concurrency, strict encounter isolation,
    and deterministic full-graph reconstruction from the append-only `events` table.
    """

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._initialize_schema()

    def _initialize_schema(self) -> None:
        self._conn.execute("PRAGMA foreign_keys = ON;")
        if self._db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL;")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                encounter_id TEXT PRIMARY KEY,
                patient_id TEXT NOT NULL,
                data_json TEXT NOT NULL,
                version INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT NOT NULL,
                encounter_id TEXT NOT NULL,
                node_type TEXT NOT NULL,
                logical_key TEXT,
                data_json TEXT NOT NULL,
                version INTEGER NOT NULL,
                PRIMARY KEY (encounter_id, id),
                FOREIGN KEY (encounter_id) REFERENCES cases(encounter_id) ON DELETE RESTRICT
            );

            CREATE UNIQUE INDEX IF NOT EXISTS uq_nodes_logical_key
                ON nodes(encounter_id, node_type, logical_key)
                WHERE logical_key IS NOT NULL;

            CREATE TABLE IF NOT EXISTS edges (
                id TEXT NOT NULL,
                encounter_id TEXT NOT NULL,
                edge_type TEXT NOT NULL,
                src TEXT NOT NULL,
                dst TEXT NOT NULL,
                data_json TEXT NOT NULL,
                version INTEGER NOT NULL,
                PRIMARY KEY (encounter_id, id),
                UNIQUE (encounter_id, edge_type, src, dst),
                FOREIGN KEY (encounter_id, src) REFERENCES nodes(encounter_id, id) ON DELETE RESTRICT,
                FOREIGN KEY (encounter_id, dst) REFERENCES nodes(encounter_id, id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL,
                encounter_id TEXT NOT NULL,
                at TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                expected_version INTEGER,
                new_version INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                FOREIGN KEY (encounter_id) REFERENCES cases(encounter_id) ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_cases_patient_id ON cases(patient_id);
            CREATE INDEX IF NOT EXISTS idx_events_encounter_seq ON events(encounter_id, seq);
            """
        )

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute multi-statement mutations inside an atomic IMMEDIATE SQLite transaction."""
        in_tx = self._conn.in_transaction
        if not in_tx:
            self._conn.execute("BEGIN IMMEDIATE;")
        try:
            yield self._conn
        except Exception:
            if not in_tx and self._conn.in_transaction:
                self._conn.execute("ROLLBACK;")
            raise
        else:
            if not in_tx and self._conn.in_transaction:
                self._conn.execute("COMMIT;")

    def case_exists(self, encounter_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM cases WHERE encounter_id = ?;", (encounter_id,)
        ).fetchone()
        return row is not None

    def list_cases_for_patient(self, patient_id: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT encounter_id FROM cases WHERE patient_id = ? ORDER BY created_at;",
            (patient_id,),
        ).fetchall()
        return [str(r["encounter_id"]) for r in rows]

    def get_case_version(self, encounter_id: str) -> int:
        row = self._conn.execute(
            "SELECT version FROM cases WHERE encounter_id = ?;", (encounter_id,)
        ).fetchone()
        if row is None:
            raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
        return int(row["version"])

    def _bump_case_version(
        self,
        conn: sqlite3.Connection,
        encounter_id: str,
        *,
        expected_version: int | None,
        updated_at: datetime,
    ) -> int:
        row = conn.execute(
            "SELECT data_json, version FROM cases WHERE encounter_id = ?;",
            (encounter_id,),
        ).fetchone()
        if row is None:
            raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
        current_version = int(row["version"])
        if expected_version is not None and expected_version != current_version:
            raise StaleVersion(
                f"Expected version {expected_version} for case '{encounter_id}', found {current_version}."
            )
        new_version = current_version + 1
        case_data = json.loads(row["data_json"])
        case_data["version"] = new_version
        conn.execute(
            "UPDATE cases SET data_json = ?, version = ?, updated_at = ? WHERE encounter_id = ?;",
            (json.dumps(case_data, sort_keys=True), new_version, updated_at.isoformat(), encounter_id),
        )
        return new_version

    def _append_event(
        self,
        conn: sqlite3.Connection,
        event: GraphEvent,
    ) -> GraphEvent:
        cursor = conn.execute(
            """
            INSERT INTO events (
                event_id, encounter_id, at, actor, event_type, target_id,
                expected_version, new_version, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                event.event_id,
                event.encounter_id,
                event.at.isoformat(),
                event.actor,
                event.type.value,
                event.target_id,
                event.expected_version,
                event.new_version,
                json.dumps(event.payload, sort_keys=True),
            ),
        )
        return event.model_copy(update={"seq": cursor.lastrowid})

    def insert_case(
        self,
        case: PatientCase,
        *,
        event_id: str,
        actor: str,
        at: datetime,
    ) -> PatientCase:
        """Create a new isolated PatientCase root node and CASE_CREATED event atomically."""
        with self.transaction() as conn:
            if self.case_exists(case.encounter_id):
                raise DuplicateNodeError(
                    f"PatientCase for encounter '{case.encounter_id}' already exists."
                )
            case_json = case.model_dump(mode="json")
            conn.execute(
                """
                INSERT INTO cases (encounter_id, patient_id, data_json, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    case.encounter_id,
                    case.patient_id,
                    json.dumps(case_json, sort_keys=True),
                    case.version,
                    case.created_at.isoformat(),
                    at.isoformat(),
                ),
            )
            conn.execute(
                """
                INSERT INTO nodes (id, encounter_id, node_type, logical_key, data_json, version)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    case.id,
                    case.encounter_id,
                    NodeType.PATIENT_CASE.value,
                    f"case:{case.encounter_id}",
                    json.dumps(case_json, sort_keys=True),
                    case.version,
                ),
            )
            self._append_event(
                conn,
                GraphEvent(
                    event_id=event_id,
                    encounter_id=case.encounter_id,
                    at=at,
                    actor=actor,
                    type=EventType.CASE_CREATED,
                    target_id=case.id,
                    expected_version=None,
                    new_version=case.version,
                    payload={"case": case_json},
                ),
            )
        return case

    def get_node_by_logical_key(
        self, encounter_id: str, node_type: NodeType, logical_key: str
    ) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT data_json FROM nodes
            WHERE encounter_id = ? AND node_type = ? AND logical_key = ?;
            """,
            (encounter_id, node_type.value, logical_key),
        ).fetchone()
        return json.loads(row["data_json"]) if row else None

    def get_node(self, encounter_id: str, node_id: str) -> tuple[str, dict[str, Any]] | None:
        row = self._conn.execute(
            "SELECT node_type, data_json FROM nodes WHERE encounter_id = ? AND id = ?;",
            (encounter_id, node_id),
        ).fetchone()
        if row is None:
            return None
        return str(row["node_type"]), json.loads(row["data_json"])

    def insert_node(
        self,
        *,
        encounter_id: str,
        node_id: str,
        node_type: NodeType,
        logical_key: str | None,
        data: dict[str, Any],
        event_id: str,
        event_type: EventType,
        actor: str,
        at: datetime,
        expected_version: int | None = None,
    ) -> int:
        """Insert a typed node inside the active transaction or create a new transaction."""
        with self.transaction() as conn:
            new_case_version = self._bump_case_version(
                conn, encounter_id, expected_version=expected_version, updated_at=at
            )
            try:
                conn.execute(
                    """
                    INSERT INTO nodes (id, encounter_id, node_type, logical_key, data_json, version)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        node_id,
                        encounter_id,
                        node_type.value,
                        logical_key,
                        json.dumps(data, sort_keys=True),
                        int(data.get("version", 1)),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateNodeError(
                    f"Duplicate {node_type.value} node '{node_id}' (logical_key='{logical_key}') in encounter '{encounter_id}'."
                ) from exc

            self._append_event(
                conn,
                GraphEvent(
                    event_id=event_id,
                    encounter_id=encounter_id,
                    at=at,
                    actor=actor,
                    type=event_type,
                    target_id=node_id,
                    expected_version=expected_version,
                    new_version=new_case_version,
                    payload={"node_type": node_type.value, "logical_key": logical_key, "node": data},
                ),
            )
            return new_case_version

    def update_node(
        self,
        *,
        encounter_id: str,
        node_id: str,
        node_type: NodeType,
        updated_data: dict[str, Any],
        event_id: str,
        event_type: EventType,
        actor: str,
        at: datetime,
        before_snapshot: dict[str, Any],
        expected_version: int | None = None,
        extra_payload: dict[str, Any] | None = None,
    ) -> int:
        """Update an existing node versioned cleanly via append-only event."""
        with self.transaction() as conn:
            new_case_version = self._bump_case_version(
                conn, encounter_id, expected_version=expected_version, updated_at=at
            )
            new_node_ver = int(updated_data.get("version", 1))
            cur = conn.execute(
                """
                UPDATE nodes SET data_json = ?, version = ?
                WHERE encounter_id = ? AND id = ? AND node_type = ?;
                """,
                (
                    json.dumps(updated_data, sort_keys=True),
                    new_node_ver,
                    encounter_id,
                    node_id,
                    node_type.value,
                ),
            )
            if cur.rowcount == 0:
                raise ReferentialIntegrityError(
                    f"{node_type.value} node '{node_id}' not found in encounter '{encounter_id}'."
                )
            payload: dict[str, Any] = {
                "node_type": node_type.value,
                "before": before_snapshot,
                "after": updated_data,
            }
            if extra_payload:
                payload.update(extra_payload)
            self._append_event(
                conn,
                GraphEvent(
                    event_id=event_id,
                    encounter_id=encounter_id,
                    at=at,
                    actor=actor,
                    type=event_type,
                    target_id=node_id,
                    expected_version=expected_version,
                    new_version=new_case_version,
                    payload=payload,
                ),
            )
            return new_case_version

    def insert_edge(
        self,
        edge: Edge,
        *,
        event_id: str,
        actor: str,
        at: datetime,
        expected_version: int | None = None,
    ) -> int:
        """Insert a directed relationship enforcing same-encounter referential integrity & dedup."""
        with self.transaction() as conn:
            src_row = conn.execute(
                "SELECT 1 FROM nodes WHERE encounter_id = ? AND id = ?;",
                (edge.encounter_id, edge.src),
            ).fetchone()
            dst_row = conn.execute(
                "SELECT 1 FROM nodes WHERE encounter_id = ? AND id = ?;",
                (edge.encounter_id, edge.dst),
            ).fetchone()
            if src_row is None or dst_row is None:
                raise ReferentialIntegrityError(
                    f"Cannot create edge '{edge.type.value}' ({edge.src} -> {edge.dst}): "
                    f"both endpoints must exist inside encounter '{edge.encounter_id}'."
                )

            new_case_version = self._bump_case_version(
                conn, edge.encounter_id, expected_version=expected_version, updated_at=at
            )
            edge_json = edge.model_dump(mode="json")
            try:
                conn.execute(
                    """
                    INSERT INTO edges (id, encounter_id, edge_type, src, dst, data_json, version)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        edge.id,
                        edge.encounter_id,
                        edge.type.value,
                        edge.src,
                        edge.dst,
                        json.dumps(edge_json, sort_keys=True),
                        edge.version,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateEdgeError(
                    f"Duplicate edge '{edge.type.value}' from '{edge.src}' to '{edge.dst}' in '{edge.encounter_id}'."
                ) from exc

            self._append_event(
                conn,
                GraphEvent(
                    event_id=event_id,
                    encounter_id=edge.encounter_id,
                    at=at,
                    actor=actor,
                    type=EventType.EDGE_ADDED,
                    target_id=edge.id,
                    expected_version=expected_version,
                    new_version=new_case_version,
                    payload={"edge": edge_json},
                ),
            )
            return new_case_version

    def load_events(self, encounter_id: str, since_seq: int | None = None) -> list[GraphEvent]:
        """Return ordered append-only events strictly isolated to `encounter_id`."""
        if not self.case_exists(encounter_id):
            raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
        if since_seq is None:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE encounter_id = ? ORDER BY seq ASC;",
                (encounter_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE encounter_id = ? AND seq > ? ORDER BY seq ASC;",
                (encounter_id, since_seq),
            ).fetchall()
        return [
            GraphEvent(
                seq=int(r["seq"]),
                event_id=str(r["event_id"]),
                encounter_id=str(r["encounter_id"]),
                at=datetime.fromisoformat(str(r["at"])),
                actor=str(r["actor"]),
                type=EventType(str(r["event_type"])),
                target_id=str(r["target_id"]),
                expected_version=r["expected_version"],
                new_version=int(r["new_version"]),
                payload=json.loads(str(r["payload_json"])),
            )
            for r in rows
        ]

    def load_view(self, encounter_id: str) -> CaseView:
        """Load materialized CaseView snapshot strictly for `encounter_id`."""
        case_row = self._conn.execute(
            "SELECT * FROM cases WHERE encounter_id = ?;", (encounter_id,)
        ).fetchone()
        if case_row is None:
            raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")

        case = PatientCase.model_validate(json.loads(str(case_row["data_json"])))
        node_rows = self._conn.execute(
            "SELECT node_type, data_json FROM nodes WHERE encounter_id = ? ORDER BY rowid ASC;",
            (encounter_id,),
        ).fetchall()
        edge_rows = self._conn.execute(
            "SELECT data_json FROM edges WHERE encounter_id = ? ORDER BY rowid ASC;",
            (encounter_id,),
        ).fetchall()

        return build_case_view(
            case=case,
            version=int(case_row["version"]),
            node_records=[(str(r["node_type"]), json.loads(str(r["data_json"]))) for r in node_rows],
            edge_records=[json.loads(str(r["data_json"])) for r in edge_rows],
        )

    def reconstruct_view(self, encounter_id: str) -> CaseView:
        """Reconstruct a complete CaseView deterministically from the append-only `events` table."""
        return reconstruct_view_from_events(encounter_id, self.load_events(encounter_id))
