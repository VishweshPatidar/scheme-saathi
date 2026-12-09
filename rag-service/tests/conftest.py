"""Shared test setup. pytest loads this file automatically (like a shared JUnit base class or extension).

The `conn` fixture gives a test a real Postgres + pgvector connection inside a throwaway schema (a separate
namespace in the database), built from the backend's own V1__init.sql, then dropped after the test.
Needs TEST_DATABASE_URL, e.g. postgresql://saathi:<password>@localhost:5432/saathi; without it, or if the
database is down, tests that use `conn` are skipped, not failed.
"""

import os
import uuid
from pathlib import Path

import psycopg
import pytest

MIGRATION = Path(__file__).resolve().parents[2] / "backend" / "src" / "main" / "resources" / "db" / "migration" / "V1__init.sql"


@pytest.fixture
def conn():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    try:
        admin = psycopg.connect(url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("test database not reachable")
    schema = "test_" + uuid.uuid4().hex[:8]
    with admin:
        admin.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
        admin.execute(f"CREATE SCHEMA {schema}")
        try:
            # search_path: unqualified table names now mean this schema; "public" still provides the vector type.
            with psycopg.connect(url, autocommit=True, options=f"-c search_path={schema},public") as c:
                c.execute(MIGRATION.read_text(encoding="utf-8"))
                yield c
        finally:
            admin.execute(f"DROP SCHEMA {schema} CASCADE")
