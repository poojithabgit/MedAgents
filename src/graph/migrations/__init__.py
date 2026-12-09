"""Transactional SQL migration runner for the MedAgents Case Graph PostgreSQL schema."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from src.common.errors import SourceUnavailableError

_MIGRATIONS_DIR = Path(__file__).resolve().parent


def _row_val(row: object, index: int, key: str):
    if isinstance(row, Mapping):
        return row[key]
    return row[index]  # type: ignore[index]


@dataclass(frozen=True)
class AppliedMigration:
    """Record of one applied SQL migration."""

    version: str
    description: str


class PostgresMigrationRunner:
    """Discovers and executes versioned SQL migrations transactionally."""

    def __init__(self, migrations_dir: Path | str | None = None) -> None:
        self.migrations_dir = Path(migrations_dir) if migrations_dir else _MIGRATIONS_DIR

    def list_migration_files(self) -> list[Path]:
        """Return ordered `.sql` migration files sorted by filename prefix."""
        if not self.migrations_dir.exists():
            raise SourceUnavailableError(
                f"PostgreSQL migrations directory not found: {self.migrations_dir}"
            )
        return sorted(self.migrations_dir.glob("*.sql"), key=lambda p: p.name)

    def apply_pending(self, conn) -> list[AppliedMigration]:
        """Apply all unapplied `.sql` migrations atomically using `conn`."""
        files = self.list_migration_files()
        applied_now: list[AppliedMigration] = []

        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version TEXT PRIMARY KEY,
                        description TEXT NOT NULL,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                    """
                )
                cur.execute("SELECT version FROM schema_migrations;")
                already_applied = {str(_row_val(row, 0, "version")) for row in cur.fetchall()}

        for sql_file in files:
            stem = sql_file.stem
            parts = stem.split("_", 1)
            version = parts[0]
            description = parts[1].replace("_", " ") if len(parts) > 1 else stem
            if version in already_applied:
                continue

            sql_text = sql_file.read_text(encoding="utf-8")
            with conn:
                with conn.cursor() as cur:
                    cur.execute(sql_text)
                    cur.execute(
                        """
                        INSERT INTO schema_migrations (version, description)
                        VALUES (%s, %s)
                        ON CONFLICT (version) DO NOTHING;
                        """,
                        (version, description),
                    )
            applied_now.append(AppliedMigration(version=version, description=description))
            already_applied.add(version)

        return applied_now

    @staticmethod
    def list_applied(conn) -> list[AppliedMigration]:
        """Return all applied migrations ordered by version."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT to_regclass('public.schema_migrations') AS tbl;
                """
            )
            row = cur.fetchone()
            exists = row is not None and _row_val(row, 0, "tbl") is not None
            if not exists:
                return []
            cur.execute(
                "SELECT version, description FROM schema_migrations ORDER BY version ASC;"
            )
            return [
                AppliedMigration(
                    version=str(_row_val(r, 0, "version")),
                    description=str(_row_val(r, 1, "description")),
                )
                for r in cur.fetchall()
            ]
