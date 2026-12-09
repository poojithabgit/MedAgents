"""Transactional, event-sourced relational Case Graph store backed by PostgreSQL."""

import contextvars
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

import psycopg2
import psycopg2.errors
import psycopg2.extras
import psycopg2.pool

from src.common.errors import (
    CaseNotFoundError,
    DuplicateEdgeError,
    DuplicateNodeError,
    ReferentialIntegrityError,
    SourceUnavailableError,
    StaleVersion,
)
from src.common.models import CaseView, Edge, GraphEvent, PatientCase
from src.common.types import EventType, NodeType
from src.graph.config import PostgresConfig
from src.graph.migrations import AppliedMigration, PostgresMigrationRunner
from src.graph.store import build_case_view, reconstruct_view_from_events


def _decode_jsonb(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return json.loads(str(value))


class PostgresCaseGraphStore:
    """PostgreSQL implementation of CaseGraphStore using pooled ACID transactions and JSONB."""

    def __init__(
        self,
        config: PostgresConfig | None = None,
        *,
        auto_migrate: bool = True,
        migration_runner: PostgresMigrationRunner | None = None,
    ) -> None:
        self.config = config or PostgresConfig.from_env()
        self._migration_runner = migration_runner or PostgresMigrationRunner()
        self._active_conn: contextvars.ContextVar[Any] = contextvars.ContextVar(
            f"medagents_pg_conn_{id(self)}", default=None
        )
        self._sp_counter = 0

        try:
            self._pool = psycopg2.pool.ThreadedConnectionPool(
                self.config.pool_min,
                self.config.pool_max,
                dsn=self.config.dsn,
                cursor_factory=psycopg2.extras.RealDictCursor,
            )
        except psycopg2.Error as exc:
            raise SourceUnavailableError(
                f"Failed to connect to PostgreSQL ({self.config.masked_dsn()}): {exc}"
            ) from exc

        if auto_migrate:
            self.run_migrations()

    def close(self) -> None:
        """Close all pooled PostgreSQL connections cleanly."""
        if getattr(self, "_pool", None) is not None and not self._pool.closed:
            self._pool.closeall()

    def run_migrations(self) -> list[AppliedMigration]:
        """Apply pending versioned SQL migrations inside transactions."""
        conn = self._acquire_raw_conn()
        try:
            return self._migration_runner.apply_pending(conn)
        except psycopg2.Error as exc:
            raise SourceUnavailableError(
                f"Failed applying PostgreSQL Case Graph migrations: {exc}"
            ) from exc
        finally:
            self._release_raw_conn(conn)

    def _acquire_raw_conn(self):
        try:
            conn = self._pool.getconn()
            conn.autocommit = False
            return conn
        except psycopg2.Error as exc:
            raise SourceUnavailableError(
                f"Unable to acquire PostgreSQL connection ({self.config.masked_dsn()}): {exc}"
            ) from exc

    def _release_raw_conn(self, conn) -> None:
        if getattr(self, "_pool", None) is not None and not self._pool.closed:
            self._pool.putconn(conn)

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Execute single or multi-statement mutations inside an atomic PostgreSQL transaction."""
        existing_conn = self._active_conn.get()
        if existing_conn is not None:
            self._sp_counter += 1
            sp_name = f"sp_cg_{self._sp_counter}"
            with existing_conn.cursor() as cur:
                cur.execute(f"SAVEPOINT {sp_name};")
            try:
                yield existing_conn
            except Exception:
                with existing_conn.cursor() as cur:
                    cur.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                    cur.execute(f"RELEASE SAVEPOINT {sp_name};")
                raise
            else:
                with existing_conn.cursor() as cur:
                    cur.execute(f"RELEASE SAVEPOINT {sp_name};")
            return

        conn = self._acquire_raw_conn()
        token = self._active_conn.set(conn)
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()
        finally:
            self._active_conn.reset(token)
            self._release_raw_conn(conn)

    @contextmanager
    def _read_cursor(self) -> Iterator[Any]:
        """Yield a cursor on the active transaction connection or a short-lived pooled connection."""
        existing_conn = self._active_conn.get()
        if existing_conn is not None:
            with existing_conn.cursor() as cur:
                yield cur
            return

        conn = self._acquire_raw_conn()
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            self._release_raw_conn(conn)

    def case_exists(self, encounter_id: str) -> bool:
        with self._read_cursor() as cur:
            cur.execute("SELECT 1 FROM cases WHERE encounter_id = %s;", (encounter_id,))
            return cur.fetchone() is not None

    def list_cases_for_patient(self, patient_id: str) -> list[str]:
        with self._read_cursor() as cur:
            cur.execute(
                "SELECT encounter_id FROM cases WHERE patient_id = %s ORDER BY created_at;",
                (patient_id,),
            )
            return [str(r["encounter_id"]) for r in cur.fetchall()]

    def get_case_version(self, encounter_id: str) -> int:
        with self._read_cursor() as cur:
            cur.execute(
                "SELECT version FROM cases WHERE encounter_id = %s;",
                (encounter_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
            return int(row["version"])

    def _bump_case_version(
        self,
        cur: Any,
        encounter_id: str,
        *,
        expected_version: int | None,
        updated_at: datetime,
    ) -> int:
        cur.execute(
            "SELECT data_json, version FROM cases WHERE encounter_id = %s FOR UPDATE;",
            (encounter_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
        current_version = int(row["version"])
        if expected_version is not None and expected_version != current_version:
            raise StaleVersion(
                f"Expected version {expected_version} for case '{encounter_id}', found {current_version}."
            )
        new_version = current_version + 1
        case_data = _decode_jsonb(row["data_json"])
        case_data["version"] = new_version
        cur.execute(
            "UPDATE cases SET data_json = %s::jsonb, version = %s, updated_at = %s WHERE encounter_id = %s;",
            (json.dumps(case_data, sort_keys=True), new_version, updated_at, encounter_id),
        )
        return new_version

    def _append_event(self, cur: Any, event: GraphEvent) -> GraphEvent:
        cur.execute(
            """
            INSERT INTO events (
                event_id, encounter_id, at, actor, event_type, target_id,
                expected_version, new_version, payload_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING seq;
            """,
            (
                event.event_id,
                event.encounter_id,
                event.at,
                event.actor,
                event.type.value,
                event.target_id,
                event.expected_version,
                event.new_version,
                json.dumps(event.payload, sort_keys=True),
            ),
        )
        seq_row = cur.fetchone()
        return event.model_copy(update={"seq": int(seq_row["seq"])})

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
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM cases WHERE encounter_id = %s;",
                    (case.encounter_id,),
                )
                if cur.fetchone() is not None:
                    raise DuplicateNodeError(
                        f"PatientCase for encounter '{case.encounter_id}' already exists."
                    )
                case_json = case.model_dump(mode="json")
                case_json_str = json.dumps(case_json, sort_keys=True)
                cur.execute(
                    """
                    INSERT INTO cases (encounter_id, patient_id, data_json, version, created_at, updated_at)
                    VALUES (%s, %s, %s::jsonb, %s, %s, %s);
                    """,
                    (
                        case.encounter_id,
                        case.patient_id,
                        case_json_str,
                        case.version,
                        case.created_at,
                        at,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO nodes (id, encounter_id, node_type, logical_key, data_json, version)
                    VALUES (%s, %s, %s, %s, %s::jsonb, %s);
                    """,
                    (
                        case.id,
                        case.encounter_id,
                        NodeType.PATIENT_CASE.value,
                        f"case:{case.encounter_id}",
                        case_json_str,
                        case.version,
                    ),
                )
                self._append_event(
                    cur,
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
        with self._read_cursor() as cur:
            cur.execute(
                """
                SELECT data_json FROM nodes
                WHERE encounter_id = %s AND node_type = %s AND logical_key = %s;
                """,
                (encounter_id, node_type.value, logical_key),
            )
            row = cur.fetchone()
            return _decode_jsonb(row["data_json"]) if row else None

    def get_node(self, encounter_id: str, node_id: str) -> tuple[str, dict[str, Any]] | None:
        with self._read_cursor() as cur:
            cur.execute(
                "SELECT node_type, data_json FROM nodes WHERE encounter_id = %s AND id = %s;",
                (encounter_id, node_id),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return str(row["node_type"]), _decode_jsonb(row["data_json"])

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
        """Insert a typed node inside an atomic transaction."""
        with self.transaction() as conn:
            with conn.cursor() as cur:
                new_case_version = self._bump_case_version(
                    cur, encounter_id, expected_version=expected_version, updated_at=at
                )
                try:
                    cur.execute(
                        """
                        INSERT INTO nodes (id, encounter_id, node_type, logical_key, data_json, version)
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s);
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
                except psycopg2.errors.UniqueViolation as exc:
                    raise DuplicateNodeError(
                        f"Duplicate {node_type.value} node '{node_id}' "
                        f"(logical_key='{logical_key}') in encounter '{encounter_id}'."
                    ) from exc

                self._append_event(
                    cur,
                    GraphEvent(
                        event_id=event_id,
                        encounter_id=encounter_id,
                        at=at,
                        actor=actor,
                        type=event_type,
                        target_id=node_id,
                        expected_version=expected_version,
                        new_version=new_case_version,
                        payload={
                            "node_type": node_type.value,
                            "logical_key": logical_key,
                            "node": data,
                        },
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
            with conn.cursor() as cur:
                new_case_version = self._bump_case_version(
                    cur, encounter_id, expected_version=expected_version, updated_at=at
                )
                new_node_ver = int(updated_data.get("version", 1))
                cur.execute(
                    """
                    UPDATE nodes SET data_json = %s::jsonb, version = %s, updated_at = %s
                    WHERE encounter_id = %s AND id = %s AND node_type = %s;
                    """,
                    (
                        json.dumps(updated_data, sort_keys=True),
                        new_node_ver,
                        at,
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
                    cur,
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
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM nodes WHERE encounter_id = %s AND id = %s;",
                    (edge.encounter_id, edge.src),
                )
                src_row = cur.fetchone()
                cur.execute(
                    "SELECT 1 FROM nodes WHERE encounter_id = %s AND id = %s;",
                    (edge.encounter_id, edge.dst),
                )
                dst_row = cur.fetchone()
                if src_row is None or dst_row is None:
                    raise ReferentialIntegrityError(
                        f"Cannot create edge '{edge.type.value}' ({edge.src} -> {edge.dst}): "
                        f"both endpoints must exist inside encounter '{edge.encounter_id}'."
                    )

                new_case_version = self._bump_case_version(
                    cur, edge.encounter_id, expected_version=expected_version, updated_at=at
                )
                edge_json = edge.model_dump(mode="json")
                try:
                    cur.execute(
                        """
                        INSERT INTO edges (id, encounter_id, edge_type, src, dst, data_json, version)
                        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s);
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
                except psycopg2.errors.UniqueViolation as exc:
                    raise DuplicateEdgeError(
                        f"Duplicate edge '{edge.type.value}' from '{edge.src}' to '{edge.dst}' "
                        f"in '{edge.encounter_id}'."
                    ) from exc
                except psycopg2.errors.ForeignKeyViolation as exc:
                    raise ReferentialIntegrityError(
                        f"Foreign key violation creating edge '{edge.id}' in '{edge.encounter_id}': {exc}"
                    ) from exc

                self._append_event(
                    cur,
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
        with self._read_cursor() as cur:
            cur.execute("SELECT 1 FROM cases WHERE encounter_id = %s;", (encounter_id,))
            if cur.fetchone() is None:
                raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")
            if since_seq is None:
                cur.execute(
                    "SELECT * FROM events WHERE encounter_id = %s ORDER BY seq ASC;",
                    (encounter_id,),
                )
            else:
                cur.execute(
                    "SELECT * FROM events WHERE encounter_id = %s AND seq > %s ORDER BY seq ASC;",
                    (encounter_id, since_seq),
                )
            rows = cur.fetchall()
        return [
            GraphEvent(
                seq=int(r["seq"]),
                event_id=str(r["event_id"]),
                encounter_id=str(r["encounter_id"]),
                at=(
                    r["at"].astimezone(UTC)
                    if isinstance(r["at"], datetime) and r["at"].tzinfo is not None
                    else r["at"]
                ),
                actor=str(r["actor"]),
                type=EventType(str(r["event_type"])),
                target_id=str(r["target_id"]),
                expected_version=r["expected_version"],
                new_version=int(r["new_version"]),
                payload=_decode_jsonb(r["payload_json"]),
            )
            for r in rows
        ]

    def load_view(self, encounter_id: str) -> CaseView:
        """Load materialized CaseView snapshot strictly for `encounter_id`."""
        with self._read_cursor() as cur:
            cur.execute("SELECT * FROM cases WHERE encounter_id = %s;", (encounter_id,))
            case_row = cur.fetchone()
            if case_row is None:
                raise CaseNotFoundError(f"Case '{encounter_id}' does not exist.")

            case = PatientCase.model_validate(_decode_jsonb(case_row["data_json"]))
            cur.execute(
                """
                SELECT node_type, data_json FROM nodes
                WHERE encounter_id = %s ORDER BY insertion_order ASC;
                """,
                (encounter_id,),
            )
            node_rows = cur.fetchall()
            cur.execute(
                """
                SELECT data_json FROM edges
                WHERE encounter_id = %s ORDER BY insertion_order ASC;
                """,
                (encounter_id,),
            )
            edge_rows = cur.fetchall()

        return build_case_view(
            case=case,
            version=int(case_row["version"]),
            node_records=[(str(r["node_type"]), _decode_jsonb(r["data_json"])) for r in node_rows],
            edge_records=[_decode_jsonb(r["data_json"]) for r in edge_rows],
        )

    def reconstruct_view(self, encounter_id: str) -> CaseView:
        """Reconstruct a complete CaseView deterministically from the append-only `events` table."""
        return reconstruct_view_from_events(encounter_id, self.load_events(encounter_id))
