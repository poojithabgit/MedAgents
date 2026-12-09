"""Environment-based PostgreSQL connection configuration for the MedAgents Case Graph."""

import os
from dataclasses import dataclass
from urllib.parse import quote_plus, urlparse

from src.common.errors import SourceUnavailableError


@dataclass(frozen=True)
class PostgresConfig:
    """Validated PostgreSQL connection and pooling settings (never hardcodes credentials)."""

    host: str = "127.0.0.1"
    port: int = 5433
    database: str = "medagents_casegraph"
    user: str = "medagents_user"
    password: str = ""
    sslmode: str = "prefer"
    pool_min: int = 1
    pool_max: int = 5
    connect_timeout: int = 5
    dsn_override: str | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "PostgresConfig":
        """Load PostgreSQL settings strictly from environment variables."""
        source = env if env is not None else os.environ
        dsn_override = (source.get("MEDAGENTS_DATABASE_URL") or "").strip() or None
        host = (source.get("MEDAGENTS_PG_HOST") or "127.0.0.1").strip()
        port_raw = (source.get("MEDAGENTS_PG_PORT") or "5433").strip()
        database = (source.get("MEDAGENTS_PG_DATABASE") or "medagents_casegraph").strip()
        user = (source.get("MEDAGENTS_PG_USER") or "medagents_user").strip()
        password = source.get("MEDAGENTS_PG_PASSWORD") or ""
        sslmode = (source.get("MEDAGENTS_PG_SSLMODE") or "prefer").strip()
        pool_min_raw = (source.get("MEDAGENTS_PG_POOL_MIN") or "1").strip()
        pool_max_raw = (source.get("MEDAGENTS_PG_POOL_MAX") or "5").strip()
        timeout_raw = (source.get("MEDAGENTS_PG_CONNECT_TIMEOUT") or "5").strip()

        try:
            port = int(port_raw)
            pool_min = int(pool_min_raw)
            pool_max = int(pool_max_raw)
            connect_timeout = int(timeout_raw)
        except ValueError as exc:
            raise SourceUnavailableError(
                f"Invalid integer PostgreSQL configuration value: {exc}"
            ) from exc

        if pool_min < 1 or pool_max < pool_min:
            raise SourceUnavailableError(
                f"Invalid PostgreSQL pool bounds: min={pool_min}, max={pool_max}."
            )
        if not dsn_override and not password:
            raise SourceUnavailableError(
                "PostgreSQL credentials missing: set MEDAGENTS_PG_PASSWORD or MEDAGENTS_DATABASE_URL."
            )

        return cls(
            host=host,
            port=port,
            database=database,
            user=user,
            password=password,
            sslmode=sslmode,
            pool_min=pool_min,
            pool_max=pool_max,
            connect_timeout=connect_timeout,
            dsn_override=dsn_override,
        )

    @property
    def dsn(self) -> str:
        """Build a PostgreSQL connection URI without logging raw credentials."""
        if self.dsn_override:
            return self.dsn_override
        user_enc = quote_plus(self.user)
        pwd_enc = quote_plus(self.password)
        db_enc = quote_plus(self.database)
        return (
            f"postgresql://{user_enc}:{pwd_enc}@{self.host}:{self.port}/{db_enc}"
            f"?sslmode={quote_plus(self.sslmode)}&connect_timeout={self.connect_timeout}"
        )

    def masked_dsn(self) -> str:
        """Return a safe diagnostic DSN with password redacted."""
        if self.dsn_override:
            parsed = urlparse(self.dsn_override)
            host_part = parsed.hostname or "<host>"
            port_part = f":{parsed.port}" if parsed.port else ""
            user_part = f"{parsed.username}:***@" if parsed.username else ""
            return f"{parsed.scheme}://{user_part}{host_part}{port_part}{parsed.path}"
        return f"postgresql://{self.user}:***@{self.host}:{self.port}/{self.database}"
