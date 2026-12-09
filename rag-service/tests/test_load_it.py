"""Integration tests for the loader against a real Postgres + pgvector (the compose `db` service).

Needs TEST_DATABASE_URL, for example postgresql://saathi:<password>@localhost:5432/saathi.
Without it (or if the database is down) these tests are skipped, not failed.

Each test gets its own throwaway schema (a separate namespace inside the database), built from the backend's own
V1__init.sql, so the real tables are never touched and there is only one copy of the table definitions.
A fake embedder replaces the provider: no internet, no API key, and it counts how many texts it was asked to embed.
Made-up test schemes only, except test_real_data_loads, which reads data/schemes.
"""

import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest

from app.providers import ProviderError
from ingest.load import PartialLoad, load

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "backend" / "src" / "main" / "resources" / "db" / "migration" / "V1__init.sql"
DIM = 768
TEMPLATE = "title: {title} | text: {text}"


def _database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    return url


@pytest.fixture
def conn():
    url = _database_url()
    try:
        admin = psycopg.connect(url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("test database not reachable")
    schema = "test_load_" + uuid.uuid4().hex[:8]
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


class FakeEmbedder:
    model = "fake-model"
    dim = DIM

    def __init__(self):
        self.texts: list[str] = []

    def embed(self, texts):
        self.texts.extend(texts)
        return [[(len(t) % 7 + 1) / 10] * DIM for t in texts]


def fake_scheme(scheme_id="test-scheme", **sections) -> dict:
    base = {"eligibility": "Test eligibility.", "benefits": "Test benefits.", "how_to_apply": "Test steps."}
    base.update(sections)
    return {
        "id": scheme_id,
        "name": {"en": "Test Scheme"},
        "level": "central",
        "state_code": None,
        "categories": ["testing"],
        "sections": base,
        "faq": [{"q": "Test question?", "a": "Test answer."}],
        "sources": [{"url": "https://example.gov.in/t", "title": "t", "accessed": "2026-12-01"}],
        "last_verified": "2026-12-01",
    }


def write(folder: Path, data: dict) -> None:
    (folder / f"{data['id']}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def run(conn, folder, embedder=None, **kw):
    return load(conn, folder, embedder or FakeEmbedder(), TEMPLATE, FakeEmbedder.model, DIM, **kw)


def count(conn, sql="SELECT count(*) FROM scheme_chunk"):
    return conn.execute(sql).fetchone()[0]


def test_second_run_embeds_nothing(conn, tmp_path):
    write(tmp_path, fake_scheme())

    first = run(conn, tmp_path)
    embedder = FakeEmbedder()
    second = run(conn, tmp_path, embedder)

    assert (first.schemes, first.chunks, first.embedded, first.schemes_changed) == (1, 4, 4, 1)
    assert (second.embedded, second.schemes_changed) == (0, 0)
    assert embedder.texts == []
    assert count(conn) == 4
    # The provider got the documented document prefix, with the scheme name as title.
    row = conn.execute("SELECT content, embedding_model FROM scheme_chunk WHERE section = 'benefits'").fetchone()
    assert row == ("Test Scheme - Benefits\nTest benefits.", "fake-model")


def test_editing_one_section_re_embeds_only_that_chunk(conn, tmp_path):
    write(tmp_path, fake_scheme())
    run(conn, tmp_path)

    write(tmp_path, fake_scheme(benefits="Test benefits, corrected."))
    embedder = FakeEmbedder()
    result = run(conn, tmp_path, embedder)

    assert result.embedded == 1 and result.schemes_changed == 1
    assert embedder.texts == ["title: Test Scheme | text: Test Scheme - Benefits\nTest benefits, corrected."]
    assert count(conn, "SELECT count(*) FROM scheme_chunk WHERE content LIKE '%corrected.'") == 1


def test_removed_faq_chunk_is_deleted(conn, tmp_path):
    write(tmp_path, fake_scheme())
    run(conn, tmp_path)

    data = fake_scheme()
    data["faq"] = []
    write(tmp_path, data)
    result = run(conn, tmp_path)

    assert (result.embedded, result.deleted) == (0, 1)
    assert count(conn) == 3


def test_changing_the_model_re_embeds_everything(conn, tmp_path):
    write(tmp_path, fake_scheme())
    run(conn, tmp_path)

    result = load(conn, tmp_path, FakeEmbedder(), TEMPLATE, "another-model", DIM)

    assert result.embedded == 4


def test_missing_file_is_kept_unless_prune(conn, tmp_path):
    write(tmp_path, fake_scheme("scheme-a"))
    write(tmp_path, fake_scheme("scheme-b"))
    run(conn, tmp_path)
    (tmp_path / "scheme-b.json").unlink()

    kept = run(conn, tmp_path)
    assert kept.orphans == ["scheme-b"] and kept.pruned == []
    assert count(conn, "SELECT count(*) FROM scheme") == 2

    pruned = run(conn, tmp_path, prune=True)
    assert pruned.pruned == ["scheme-b"]
    assert count(conn, "SELECT count(*) FROM scheme") == 1
    assert count(conn, "SELECT count(*) FROM scheme_chunk WHERE scheme_id = 'scheme-b'") == 0  # cascade


def test_dry_run_writes_nothing_and_calls_no_provider(conn, tmp_path):
    write(tmp_path, fake_scheme())

    result = load(conn, tmp_path, None, TEMPLATE, "fake-model", DIM, dry_run=True)

    assert (result.chunks, result.embedded, result.schemes_changed) == (4, 4, 1)
    assert count(conn, "SELECT count(*) FROM scheme") == 0


def test_invalid_file_loads_nothing(conn, tmp_path):
    write(tmp_path, fake_scheme("good-scheme"))
    bad = fake_scheme("bad-scheme")
    del bad["sources"]
    write(tmp_path, bad)

    with pytest.raises(ValueError, match="validation error"):
        run(conn, tmp_path)
    assert count(conn, "SELECT count(*) FROM scheme") == 0


def test_real_data_loads(conn):
    folder = ROOT / "data" / "schemes"

    result = run(conn, folder)

    assert result.schemes == count(conn, "SELECT count(*) FROM scheme")
    assert result.chunks == result.embedded == count(conn)
    assert count(conn, "SELECT count(*) FROM scheme WHERE raw ? 'sections'") == result.schemes


class QuotaEmbedder(FakeEmbedder):
    """Works for the first call, then fails like a used-up daily quota."""

    def embed(self, texts):
        if self.texts:
            raise ProviderError("embeddings failed after 3 attempt(s): HTTP 429: quota", 429)
        return super().embed(texts)


def test_provider_failure_keeps_finished_schemes_and_next_run_continues(conn, tmp_path):
    write(tmp_path, fake_scheme("scheme-a"))
    write(tmp_path, fake_scheme("scheme-b"))

    with pytest.raises(PartialLoad) as err:
        run(conn, tmp_path, QuotaEmbedder())

    assert err.value.result.embedded == 4  # scheme-a was saved before the failure
    assert count(conn, "SELECT count(*) FROM scheme") == 1

    embedder = FakeEmbedder()
    result = run(conn, tmp_path, embedder)

    assert result.embedded == 4  # only scheme-b's chunks
    assert count(conn) == 8
