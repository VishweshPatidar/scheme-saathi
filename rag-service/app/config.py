"""Settings for rag-service, read once from environment variables at startup.

Like a Spring @ConfigurationProperties record: one immutable object, built at startup. A missing required
variable stops the service immediately with a clear message, instead of failing later on the first request.
New settings (LLM, embeddings, retrieval) are added in the slices that first use them.
"""

import os
from dataclasses import dataclass
from typing import Mapping

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


class ConfigError(Exception):
    """Raised when the environment is missing a required setting or has an invalid one."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    log_level: str = "INFO"
    db_pool_max: int = 4

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        # Tests pass a plain dict; the real service reads os.environ.
        env = os.environ if env is None else env
        problems = []

        database_url = env.get("DATABASE_URL", "").strip()
        if not database_url:
            problems.append("DATABASE_URL is required, e.g. postgresql://saathi:<password>@localhost:5432/saathi")

        log_level = env.get("LOG_LEVEL", "INFO").strip().upper()
        if log_level not in LOG_LEVELS:
            problems.append(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)} (got '{log_level}')")

        raw_pool = env.get("DB_POOL_MAX", "4").strip()
        db_pool_max = 0
        try:
            db_pool_max = int(raw_pool)
        except ValueError:
            pass
        if not 1 <= db_pool_max <= 20:
            problems.append(f"DB_POOL_MAX must be a whole number from 1 to 20 (got '{raw_pool}')")

        if problems:
            # Report every problem at once, so you fix them in one go.
            raise ConfigError("; ".join(problems))
        return cls(database_url=database_url, log_level=log_level, db_pool_max=db_pool_max)

    def __repr__(self) -> str:
        # Never print the database password, even by accident in a log or traceback.
        return f"Settings(database_url='<hidden>', log_level='{self.log_level}', db_pool_max={self.db_pool_max})"
