"""Load the verified scheme files into Postgres, with an embedding for every chunk.

Usage (inside Docker, which reads the API key from .env):
    docker compose run --rm rag-service python -m ingest.load /data/schemes
    ... --dry-run   show what would change; no API calls, no writes
    ... --prune     also delete schemes whose file was removed

Safe to run again and again ("idempotent"): each chunk keeps a fingerprint (a sha256 hash) of the exact text sent
to the model, plus the model name and size. A chunk is sent to the provider only when its fingerprint changed.
Example: fix one sentence in pmjdy.json, run again, and only that one chunk is embedded ("embedded=1").
Calls are paced to stay under the provider's per-minute limits (app/pacing.py), so a full load takes a few minutes.
Switching EMBEDDING_MODEL changes every fingerprint, so everything is re-embedded automatically.
"""

import argparse
import hashlib
import json
import logging
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

import psycopg
from psycopg.types.json import Jsonb

from app.config import ConfigError, EmbeddingSettings, Settings
from app.pacing import MinuteBudget, estimate_tokens
from app.providers import OpenAICompatClient, ProviderError
from ingest.chunker import Chunk, chunk_scheme
from ingest.scheme_model import Scheme
from ingest.validate import allowlist_from_env, validate_folder

log = logging.getLogger(__name__)


class Embedder(Protocol):
    """What the loader needs: a model name, a vector size and an embed() call. Tests pass a fake."""

    model: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


# Small batches spread the work evenly over each minute instead of using the whole budget at once.
PACED_BATCH_SIZE = 20


class ProviderEmbedder:
    """The real Embedder: sends texts to the configured provider, paced to stay under its per-minute limits."""

    def __init__(self, client: OpenAICompatClient, settings: EmbeddingSettings, budget: MinuteBudget):
        self._client = client
        self._budget = budget
        self.model = settings.model
        self.dim = settings.dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), PACED_BATCH_SIZE):
            batch = texts[start:start + PACED_BATCH_SIZE]
            waited = self._budget.acquire(len(batch), sum(estimate_tokens(t) for t in batch))
            if waited >= 1:
                print(f"  waited {waited:.0f}s for the provider's per-minute limit")
            vectors.extend(self._client.embed(batch, self.model, self.dim))
        return vectors


class PartialLoad(Exception):
    """The provider failed part-way. Schemes finished before that are saved; `result` says how far it got."""

    def __init__(self, result: "Result", cause: ProviderError):
        super().__init__(str(cause))
        self.result = result


@dataclass
class Result:
    schemes: int = 0
    schemes_changed: int = 0
    chunks: int = 0
    embedded: int = 0
    deleted: int = 0
    pruned: list[str] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)  # in the database but no file, and --prune not given

    def summary(self) -> str:
        return (f"schemes={self.schemes} changed={self.schemes_changed} chunks={self.chunks} "
                f"embedded={self.embedded} deleted={self.deleted} pruned={len(self.pruned)}")


@dataclass
class _Planned:
    """One chunk that needs a (new) embedding."""

    chunk: Chunk
    embed_text: str
    content_hash: str
    vector: list[float] | None = None


def embed_text(chunk: Chunk, title: str, template: str) -> str:
    # str.replace, not str.format: scheme text may contain { } characters.
    return template.replace("{title}", title).replace("{text}", chunk.content)


def fingerprint(text: str, model: str, dim: int) -> str:
    return "sha256:" + hashlib.sha256(f"{model}\n{dim}\n{text}".encode("utf-8")).hexdigest()


def to_vector_literal(vector: list[float]) -> str:
    # pgvector accepts the text form '[0.1,0.2,...]', so no extra Python package is needed.
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


def _upsert_scheme(conn: psycopg.Connection, scheme: Scheme, raw: dict, file_hash: str) -> None:
    """Insert the scheme row, or update it if the file changed (the WHERE skips unchanged files)."""
    conn.execute(
        """
        INSERT INTO scheme (id, name_en, name_hi, aliases, level, state_code, categories, target,
                            source_urls, last_verified, raw, file_hash)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
            name_en = EXCLUDED.name_en, name_hi = EXCLUDED.name_hi, aliases = EXCLUDED.aliases,
            level = EXCLUDED.level, state_code = EXCLUDED.state_code, categories = EXCLUDED.categories,
            target = EXCLUDED.target, source_urls = EXCLUDED.source_urls, last_verified = EXCLUDED.last_verified,
            raw = EXCLUDED.raw, file_hash = EXCLUDED.file_hash, updated_at = now()
        WHERE scheme.file_hash IS DISTINCT FROM EXCLUDED.file_hash
        """,
        (scheme.id, scheme.name.en, scheme.name.hi, scheme.aliases, scheme.level, scheme.state_code,
         scheme.categories, Jsonb(scheme.target.model_dump(mode="json", exclude_none=True)),
         [s.url for s in scheme.sources], scheme.last_verified, Jsonb(raw), file_hash),
    )


def load(conn: psycopg.Connection, folder: Path, embedder: Embedder | None, doc_template: str,
         model: str, dim: int, prune: bool = False, dry_run: bool = False,
         today: date | None = None) -> Result:
    """Validate, compare with the database, embed what changed, write. `conn` must be in autocommit mode."""
    report = validate_folder(folder, today=today, domain_allowlist=allowlist_from_env())
    for warning in report.warnings:
        print(f"WARN  {warning}")
    if not report.ok:
        for error in report.errors:
            print(f"ERROR {error}")
        raise ValueError(f"{len(report.errors)} validation error(s); nothing was loaded")

    result = Result(schemes=len(report.schemes))
    ids = [s.id for s in report.schemes]

    # What the database has now: {(scheme_id, section, lang): content_hash}.
    stored = {
        (row[0], row[1], row[2]): row[3]
        for row in conn.execute(
            "SELECT scheme_id, section, lang, content_hash FROM scheme_chunk WHERE scheme_id = ANY(%s)", (ids,))
    }

    stored_files = {row[0]: row[1] for row in conn.execute("SELECT id, file_hash FROM scheme")}

    # 1. Plan: which files and chunks are new or changed, and which stored chunks no longer exist.
    files: dict[str, tuple[dict, str]] = {}
    per_scheme: dict[str, tuple[list[_Planned], list[tuple[str, str]]]] = {}
    to_embed = 0
    for scheme in report.schemes:
        data = (folder / f"{scheme.id}.json").read_bytes()
        file_hash = "sha256:" + hashlib.sha256(data).hexdigest()
        files[scheme.id] = (json.loads(data.decode("utf-8-sig")), file_hash)
        if stored_files.get(scheme.id) != file_hash:
            result.schemes_changed += 1
        chunks = chunk_scheme(scheme)
        result.chunks += len(chunks)
        changed = []
        for chunk in chunks:
            text = embed_text(chunk, scheme.name.en, doc_template)
            digest = fingerprint(text, model, dim)
            if stored.get((scheme.id, chunk.section, chunk.lang)) != digest:
                changed.append(_Planned(chunk, text, digest))
        current = {(c.section, c.lang) for c in chunks}
        gone = [(sec, lang) for (sid, sec, lang) in stored if sid == scheme.id and (sec, lang) not in current]
        per_scheme[scheme.id] = (changed, gone)
        to_embed += len(changed)

    missing_files = sorted(set(stored_files) - set(ids))
    if dry_run:
        result.embedded = to_embed
        result.deleted = sum(len(gone) for _, gone in per_scheme.values())
        (result.pruned if prune else result.orphans).extend(missing_files)
        return result
    if to_embed and embedder is None:
        raise ValueError("an embedder is required unless dry_run is set")

    # 2. Scheme by scheme: embed what changed, then write it in one transaction (all of it or nothing).
    #    Saving each scheme straight away means a provider failure (e.g. the daily quota) keeps the work done
    #    so far, and the next run continues where this one stopped.
    for scheme in report.schemes:
        raw, file_hash = files[scheme.id]
        changed, gone = per_scheme[scheme.id]
        if changed:
            try:
                vectors = embedder.embed([p.embed_text for p in changed])
            except ProviderError as e:
                raise PartialLoad(result, e) from e
            for p, vector in zip(changed, vectors, strict=True):
                p.vector = vector
        with conn.transaction():
            _upsert_scheme(conn, scheme, raw, file_hash)
            with conn.cursor() as cur:
                if gone:
                    cur.executemany(
                        "DELETE FROM scheme_chunk WHERE scheme_id = %s AND section = %s AND lang = %s",
                        [(scheme.id, sec, lang) for sec, lang in gone])
                if changed:
                    cur.executemany(
                        """
                        INSERT INTO scheme_chunk (scheme_id, section, lang, content, content_hash, embedding,
                                                  embedding_model)
                        VALUES (%s, %s, %s, %s, %s, %s::vector, %s)
                        ON CONFLICT (scheme_id, section, lang) DO UPDATE SET
                            content = EXCLUDED.content, content_hash = EXCLUDED.content_hash,
                            embedding = EXCLUDED.embedding, embedding_model = EXCLUDED.embedding_model
                        """,
                        [(scheme.id, p.chunk.section, p.chunk.lang, p.chunk.content, p.content_hash,
                          to_vector_literal(p.vector), model) for p in changed])
        result.embedded += len(changed)
        result.deleted += len(gone)

    if missing_files:
        if prune:
            # ON DELETE CASCADE removes their chunks too.
            conn.execute("DELETE FROM scheme WHERE id = ANY(%s)", (missing_files,))
            result.pruned.extend(missing_files)
        else:
            result.orphans.extend(missing_files)
    return result


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Load verified scheme files into the database.")
    parser.add_argument("folder", nargs="?", default="../data/schemes")
    parser.add_argument("--dry-run", action="store_true", help="show what would change; no API calls, no writes")
    parser.add_argument("--prune", action="store_true", help="delete schemes whose file was removed")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"ERROR folder not found: {folder}")
        return 2
    try:
        settings = Settings.from_env()
        embedding = EmbeddingSettings.from_env(require_key=not args.dry_run)
    except ConfigError as e:
        print(f"ERROR {e}")
        return 2

    client = None if args.dry_run else OpenAICompatClient(
        embedding.base_url, embedding.api_key, embedding.timeout_s, embedding.max_retries)
    try:
        with psycopg.connect(settings.database_url, autocommit=True, connect_timeout=5) as conn:
            embedder = None if client is None else ProviderEmbedder(
                client, embedding, MinuteBudget(embedding.max_texts_per_min, embedding.max_tokens_per_min))
            result = load(conn, folder, embedder,
                          embedding.doc_template, embedding.model, embedding.dim,
                          prune=args.prune, dry_run=args.dry_run)
    except ValueError as e:
        print(f"FAILED {e}")
        return 1
    except PartialLoad as e:
        print(f"FAILED embedding provider: {e}")
        print(f"Saved before the failure: {e.result.summary()}. Run again later to continue from there.")
        return 1
    except psycopg.Error as e:
        print(f"FAILED database: {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
        return 1
    finally:
        if client:
            client.close()

    if result.orphans:
        print(f"WARN  in the database but no file: {', '.join(result.orphans)} (use --prune to delete them)")
    if result.pruned:
        verb = "would delete" if args.dry_run else "deleted"
        print(f"{verb} schemes without a file: {', '.join(result.pruned)}")
    prefix = "DRY RUN (nothing written) " if args.dry_run else ""
    print(prefix + result.summary())
    return 0


if __name__ == "__main__":
    sys.exit(main())
