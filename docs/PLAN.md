# Scheme Saathi: plan for Phases 2–6 (plus Phase 1 catch-up)

## Context
Scheme Saathi is a Telegram bot that answers questions about Indian government schemes in Hindi and English. Every answer must come only from scheme data you have checked against official sources, and must cite those sources. You asked for a plan for Phases 2–6. Checking the repo showed that Phase 1 is mostly missing, so the plan starts with a short catch-up phase.

**Your answers (all took my recommended option):** your prompt serves as the brief (no CLAUDE.md exists) · rag-service in Python FastAPI · Gemini for both chat and embeddings, called through its OpenAI-compatible endpoint · free tiers only (₹0) · first data batch is about 20 central schemes · you review Hindi answers by hand · fewer than 25 beta users · Docker Desktop for local Postgres.

---

## 1. Current state and gaps (checked in the repo)

| Item | State |
|---|---|
| `CLAUDE.md` / `AGENTS.md` | **Missing.** The brief exists only in your prompt. |
| Git | One commit, `fa107c1` (README only). HEAD is **detached** at that commit. `backend/` is **untracked**. |
| `backend/` | Spring Boot **4.2.0** skeleton on Java 21, with actuator, validation and webmvc. `application.yaml` contains only the app name. |
| Backend build | **Fails to compile.** `backend/src/main/java/com/schemesaathi/backend/BackendApplication.java` contains stray `Pair`/`Solution` LeetCode code: `LinkedList` is not imported, and `void enclaves` returns an `int`. |
| Telegram bot | **None.** No code and no dependency. |
| `rag-service/`, `data/`, `docker-compose.yml`, `.env.example` | **None of these exist.** |
| DB access | No JDBC driver, no Postgres, no migrations. |
| Local toolchain | Java 21.0.11 and Python 3.13 are installed. **Docker is not installed** (you'll install Docker Desktop). |

That means Phase 1 (skeleton, compose, polling bot) has to be finished first, as **Phase 1 catch-up**.

---

## 2. Target architecture

```
Telegram ⇄ (long-poll) backend [Spring Boot] ──HTTP /ask──▶ rag-service [FastAPI] ──▶ Gemini (OpenAI-compatible)
                         │                                         │
                         └──────────────── Postgres 16 + pgvector ─┘
backend: users, profiles, sessions, rate limits, query_log, Telegram I/O
rag-service: embed query, retrieve chunks, generate grounded answer (stateless)
```
- **Schema owner:** Flyway in `backend` holds every migration, so there is one migration history. rag-service checks that its tables exist at startup and stops if they don't.
- **The `/ask` call is stateless.** The backend sends the profile and recent history with each request. rag-service stores nothing about users.
- **Writing `query_log`:** the backend writes it from the `/ask` response. The response carries retrieval details, token usage and timings.

### `/ask` contract (`POST http://rag-service:8000/ask`)
Request:
```json
{
  "request_id": "7f1c…-uuid",
  "question": "पीएम किसान में कितना पैसा मिलता है?",
  "lang": "hi",
  "profile": {                      // optional, every field nullable, coarse bands only
    "state_code": "MP", "age_band": "26-40", "gender": "female",
    "occupation": "farmer", "income_band": "lt_2_5L"
  },
  "history": [ {"role": "user", "text": "…"}, {"role": "assistant", "text": "…"} ],  // ≤ 3 turns
  "top_k": 5
}
```
Response `200`:
```json
{
  "request_id": "…",
  "status": "answered | no_match | degraded",
  "lang": "hi",
  "answer": "… [1] …",                 // null when degraded
  "sources": [ {"ref": 1, "scheme_id": "pm-kisan", "scheme_name": "PM-KISAN",
                "url": "https://pmkisan.gov.in/", "last_verified": "2026-11-20"} ],
  "retrieved": [ {"chunk_id": 12, "scheme_id": "pm-kisan", "section": "benefits",
                  "score": 0.81, "content_hash": "sha256:…"} ],
  "grounding_warnings": ["number_not_in_context:5000"],
  "model": {"llm": "<LLM_MODEL>", "embedding": "<EMBEDDING_MODEL>", "prompt_version": "v1"},
  "usage": {"prompt_tokens": 1430, "completion_tokens": 210},
  "timings_ms": {"embed": 180, "retrieve": 12, "generate": 2100, "total": 2320}
}
```
- `sources[].url` always comes from the scheme data. The model never writes URLs.
- `degraded` means retrieval worked but the LLM failed. In that case `sources` is still filled in.
- Errors: `422` for a bad request (FastAPI validation); `503 {"error":"embedding_unavailable"}` when nothing can be retrieved.
- Debug endpoint `POST /retrieve`: same request; returns only `retrieved` and `sources`. The eval scripts use it.

### Postgres schema (`backend/src/main/resources/db/migration/V1__init.sql`, `V2__…`)
```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE scheme (
  id text PRIMARY KEY,                       -- 'pm-kisan'
  name_en text NOT NULL, name_hi text,
  aliases text[] NOT NULL DEFAULT '{}',      -- en + hi + hinglish names
  level text NOT NULL CHECK (level IN ('central','state')),
  state_code text,                           -- null for central
  categories text[] NOT NULL,
  target jsonb NOT NULL DEFAULT '{}',        -- coarse filter hints (gender, occupation…)
  source_urls text[] NOT NULL CHECK (cardinality(source_urls) > 0),
  last_verified date NOT NULL,
  raw jsonb NOT NULL, file_hash text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE scheme_chunk (
  id bigserial PRIMARY KEY,
  scheme_id text NOT NULL REFERENCES scheme(id) ON DELETE CASCADE,
  section text NOT NULL,                     -- overview|eligibility|exclusions|benefits|documents|how_to_apply|faq_n
  lang text NOT NULL DEFAULT 'en',
  content text NOT NULL, content_hash text NOT NULL,
  embedding vector(768) NOT NULL, embedding_model text NOT NULL,
  UNIQUE (scheme_id, section, lang)
);
-- no ANN index at ~150 rows (exact scan is faster); add HNSW when > ~5k rows

CREATE TABLE app_user (
  user_id bigint PRIMARY KEY,                -- Telegram user id (= private chat id)
  lang text NOT NULL DEFAULT 'hi', consent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(), last_seen_at timestamptz
);
CREATE TABLE user_profile (
  user_id bigint PRIMARY KEY REFERENCES app_user ON DELETE CASCADE,
  state_code text, age_band text, gender text, occupation text, income_band text,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE chat_session (
  user_id bigint PRIMARY KEY REFERENCES app_user ON DELETE CASCADE,
  wizard_step text,                          -- null = free chat
  turns jsonb NOT NULL DEFAULT '[]',         -- last 3 Q/A pairs
  expires_at timestamptz NOT NULL
);
CREATE TABLE query_log (
  request_id uuid PRIMARY KEY,
  user_ref text NOT NULL,                    -- HMAC-SHA256(user_id, LOG_HMAC_SECRET), never the raw id
  created_at timestamptz NOT NULL DEFAULT now(),
  lang text, question text NOT NULL, profile jsonb,
  status text NOT NULL, answer text,
  retrieved jsonb, sources jsonb, grounding_warnings jsonb,
  model jsonb, usage jsonb, timings_ms jsonb,
  error text, feedback smallint              -- +1 / -1 from /feedback (Phase 6)
);
CREATE INDEX ON query_log (user_ref, created_at);
CREATE INDEX ON query_log (created_at);
```

### Environment variables (`.env.example`; compose passes them to each service)
| Var | Service | Default / example |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | db | `saathi` / `saathi` / *(set)* |
| `DB_URL`, `DB_USER`, `DB_PASSWORD` | backend | `jdbc:postgresql://db:5432/saathi` |
| `TELEGRAM_BOT_TOKEN` | backend | *(secret)* |
| `TELEGRAM_POLL_TIMEOUT_S` | backend | `30` |
| `RAG_BASE_URL`, `RAG_TIMEOUT_MS` | backend | `http://rag-service:8000`, `25000` |
| `USER_DAILY_LIMIT`, `USER_MIN_INTERVAL_S` | backend | `20`, `5` |
| `GLOBAL_DAILY_LIMIT` | backend | `300` (kept below the free-tier daily quota; see §3) |
| `SESSION_TTL_MIN` | backend | `30` |
| `LOG_HMAC_SECRET` | backend | *(secret)* |
| `QUERY_LOG_RETENTION_DAYS` | backend | `90` |
| `BETA_ALLOWLIST` | backend | comma-separated Telegram user ids; empty means open (Phase 6) |
| `DATABASE_URL` | rag-service | `postgresql://saathi:…@db:5432/saathi` |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | rag-service | `https://generativelanguage.googleapis.com/v1beta/openai/`, *(secret)*, a current Gemini Flash model |
| `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS` | rag-service | `15`, `2`, `0.2`, `700` |
| `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIM` | rag-service | same Gemini base URL, a Gemini embedding model, `768` |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_MIN_SCORE` | rag-service | `5`, `0.55` (tune in S3.3) |
| `SOURCE_DOMAIN_ALLOWLIST` | ingest | `gov.in,nic.in` (URL suffixes) |
| `LOG_LEVEL` | both | `INFO` |

*Assumptions to check in S3.2:* the exact Gemini model names, today's free-tier quotas, and whether Gemini's OpenAI-compatible `/embeddings` endpoint accepts a `dimensions` parameter. I can't confirm these from the repo.

---

## 3. Key design decisions

| Decision | Options | Recommendation |
|---|---|---|
| **LLM + embeddings** | (a) Gemini chat + Gemini embeddings: free, strong Hindi, one key. (b) Groq + Jina: fast, weaker Hindi, two vendors. (c) OpenRouter + Cohere: flexible but paid. | **(a)**, behind one `OpenAICompatClient` that uses `httpx` against `/chat/completions` and `/embeddings`. Base URL, key and model come from env vars. No vendor SDK, so switching provider is a config change. |
| **Python HTTP / SDK** | (a) raw `httpx`. (b) `openai` SDK. (c) LangChain/LlamaIndex. | **(a).** One small dependency, full control over timeouts and retries, nothing hidden. (c) is heavy and adds nothing at this size. |
| **Chunking** | (a) One chunk per scheme section from the structured JSON, each prefixed with the scheme name. (b) Fixed-token splitter over joined text. (c) One chunk per scheme. | **(a).** The data is already structured, so section boundaries are the natural chunks. Citations can name the section, and the chunks stay small (~150–400 tokens). A section longer than ~500 tokens is split on paragraphs. |
| **Retrieval** | (a) pgvector cosine only. (b) Metadata SQL filter + vector + boost for alias/name matches. (c) Add Postgres FTS (BM25-like). | **(b).** `WHERE level='central' OR state_code=:state`, plus a gender/occupation hard filter only when the scheme's `target` makes someone strictly ineligible. Order by `embedding <=> :q`, and add +0.15 to the score when the question contains a scheme alias (`ILIKE ANY(aliases)`). Postgres FTS has no Hindi stemmer, so (c) adds little. |
| **Language** | (a) Detect from script; the LLM answers in the user's language from English chunks. (b) Store Hindi chunks for every section. (c) Translate the query to English before retrieving. | **(a)** to start: Devanagari ratio over 30% → `hi`; Roman script with Hinglish markers or the user's saved `/lang` setting → `hi`; otherwise `en`. Embeddings are multilingual, and Hindi aliases help matching. If Hindi hit-rate in S3.3 is more than 10 points below English, add a short Hindi `overview` chunk that you author (option b, partly). Numbers and ₹ amounts must be copied exactly (prompt rule plus the post-check). |
| **Rate limit & spend cap** | (a) In-memory Bucket4j. (b) Count today's `query_log` rows (per `user_ref` and global). (c) Redis. | **(b).** No new dependency, survives restarts, and is exact at under 25 users. The minimum interval is checked against the user's last `created_at`. `GLOBAL_DAILY_LIMIT` keeps spend at ₹0: when it's hit, users get a "try tomorrow" message. |
| **User state** | (a) In-memory map. (b) Postgres tables (`app_user`, `user_profile`, `chat_session`). (c) Redis. | **(b).** It's needed anyway for `/delete`, survives restarts, and is cheap. |
| **Telegram client** | (a) Plain Spring `RestClient` long-poll loop (`getUpdates`, `sendMessage`). (b) `telegrambots` library. | **(a).** About 150 lines, no dependency risk with Spring Boot 4.2, and easy to test with `MockRestServiceServer`. |
| **Backend DB access** | (a) `JdbcClient` + Flyway. (b) Spring Data JPA. | **(a).** Lighter memory use and startup. There are only 5 tables. |

**New dependencies (each one justified)**
- backend: the Postgres JDBC driver; the Spring Boot JDBC starter; the Flyway starter plus `flyway-database-postgresql`; Testcontainers postgres (test scope; real pgvector in tests). *Assumption:* Spring Boot 4 split its starters into modules, so the exact artifact names are checked in S1.3.
- rag-service: `fastapi`, `uvicorn`, `httpx` (provider calls), `psycopg[binary]` + `pgvector` (DB and vector type). Dev only: `pytest`, `respx` (mocks httpx calls).

---

## 4. Phased task breakdown
Effort assumes about 8 focused hours a day. Writing scheme data is your own time and isn't counted.
**PowerShell 5.1 and Hindi text:** send request bodies as UTF-8 bytes, e.g. `$b=[Text.Encoding]::UTF8.GetBytes(($req|ConvertTo-Json -Depth 5)); Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask -ContentType 'application/json; charset=utf-8' -Body $b`.

### Phase 1 catch-up: buildable skeleton (2.5 d)
**S1.1 Repo hygiene and build fix (0.5 d)**
- Goal: the repo is on a branch, the backend compiles, and the brief lives in the repo.
- Files: `git switch main` (it's the same commit as HEAD). Delete `Pair`/`Solution` from `BackendApplication.java`. Clean up the empty `<licenses>`/`<developers>`/`<scm>` blocks in `pom.xml` and set `<name>`. Add a root `.gitignore` (`.env`, `.idea/`, `__pycache__/`, `.venv/`). Add `CLAUDE.md` (brief, scope, data rules, roadmap). Make `README.md` a short "run it" guide.
- Tests: the existing `BackendApplicationTests.contextLoads`.
- Accept: `cd backend; .\mvnw.cmd -q verify` succeeds. `git status` shows `backend/` tracked.
- Commit: `chore: fix backend build, add CLAUDE.md and repo hygiene`

**S1.2 Telegram polling echo bot (1 d)**
- Goal: a message sent to the bot comes back as an echo.
- Files: `backend/src/main/java/com/schemesaathi/backend/config/AppProperties.java` (`@ConfigurationProperties("saathi")`), `telegram/TelegramClient.java` (`getUpdates`, `sendMessage`, `RestClient`), `telegram/TelegramPoller.java` (`SmartLifecycle`; virtual-thread loop; offset in memory; backoff on errors; logs a 409 conflict), `telegram/dto/{Update,Message,Chat,User}.java` records, `bot/UpdateRouter.java` (echo for now). Add `application.yaml` mappings.
- Tests: `TelegramClientTest` (`MockRestServiceServer`: parses updates, offset handling), `TelegramPollerTest` (stops cleanly, survives a 5xx).
- Accept: `$env:TELEGRAM_BOT_TOKEN='…'; .\mvnw.cmd spring-boot:run`, then send "hi" to the bot and get "hi" back.
- Commit: `feat(backend): telegram long-polling echo bot`

**S1.3 Compose, Postgres + pgvector, Flyway (1 d)**
- Goal: `docker compose up` gives a migrated DB and the backend connects to it.
- Files: `docker-compose.yml` (`db: pgvector/pgvector:pg16` with volume + healthcheck; `backend` built from `backend/Dockerfile`, multi-stage, JRE 21, `-XX:MaxRAMPercentage=75`, memory limit 384m), `.env.example`, `backend/Dockerfile`, pom deps, `db/migration/V1__init.sql` (every table in §2), `user/UserRepository.java` (`JdbcClient`, `upsertSeen`).
- Tests: `MigrationIT` (Testcontainers `pgvector/pgvector:pg16`: tables and the `vector` extension exist), `UserRepositoryIT`.
- Accept: `docker compose up -d --build`; `docker compose exec db psql -U saathi -d saathi -c "\dt"` lists the 6 tables; `docker compose logs backend` shows "Successfully applied 1 migration".
- Commit: `feat: docker compose with pgvector and flyway schema`

### Phase 2: Data (1.5 d dev + your authoring time)
**S2.1 Scheme JSON format and validator (1 d)**
- Goal: you can author scheme files and validate them locally before anything is loaded.
- Files: `rag-service/` project scaffold (`pyproject.toml` or `requirements.txt`), `rag-service/ingest/scheme_model.py` (pydantic models for the format in §5), `rag-service/ingest/validate.py` (CLI: `python -m ingest.validate ..\data\schemes`), `data/schemes/README.md` (authoring guide), `data/schemes/_template.json`. Also `data/schemes/pm-kisan.json`, filled in **by you**.
- Tests: `tests/test_validate.py`. Valid fixture passes. Fails on a missing source, a non-https URL, a URL outside the domain allowlist, an empty `eligibility`/`benefits`/`how_to_apply`, a duplicate id, or a bad `id` slug. Warns when `last_verified` is more than 180 days old.
- Accept: `cd rag-service; python -m ingest.validate ..\data\schemes` prints `OK 1 scheme(s)` and exits 0. A broken fixture exits 1 with the file and field named.
- Commit: `feat(data): scheme json format and validator`

**S2.2 First data batch and golden-set draft (0.5 d dev, mostly yours)**
- Goal: about 20 verified central schemes and 40 golden questions.
- Files: `data/schemes/*.json` (you), `eval/golden.jsonl` (you; I check the format), `eval/validate_golden.py` (checks that every `expected_scheme_ids` entry exists in `data/schemes`).
- Accept: both validators exit 0.
- Commit: `data: first batch of 20 central schemes and golden set`

### Phase 3: Ingestion and retrieval (3.5 d)
**S3.1 rag-service skeleton (0.5 d)**
- Files: `rag-service/app/main.py` (`/health` checks the DB), `app/config.py` (frozen dataclass read from env vars; stops at startup if one is missing), `app/db.py` (psycopg pool + pgvector register), `app/log.py` (JSON line logger), `rag-service/Dockerfile` (python:3.13-slim, non-root), compose service with memory limit 256m.
- Tests: `test_config.py`, `test_health.py` (FastAPI `TestClient`).
- Accept: `docker compose up -d --build rag-service; Invoke-RestMethod http://localhost:8000/health` returns `{status: ok, db: ok}`.
- Commit: `feat(rag): fastapi skeleton with health and config`

**S3.2 Provider client and idempotent ingest (1.5 d)**
- Files: `app/providers.py` (`OpenAICompatClient.embed(texts)` in batches of 50 and `.chat(messages)`; timeout and retry with jitter on 429/5xx; no retry on other 4xx), `ingest/chunker.py` (sections to chunks, name prefix, paragraph split above ~500 tokens), `ingest/load.py` (validate → upsert `scheme` → diff chunks by `content_hash` → embed only changed chunks → upsert; `--prune` deletes schemes whose files are gone; `--dry-run`).
- Tests: `test_providers.py` (respx: retries 429 then succeeds, gives up after N, timeout), `test_chunker.py`, `test_load_it.py` (against the compose DB: a second run embeds 0 chunks; editing one section re-embeds 1).
- Accept: `python -m ingest.load ..\data\schemes` prints `schemes=20 chunks=~130 embedded=~130`. Running it again prints `embedded=0`. `psql -c "select count(*) from scheme_chunk"` matches.
- Commit: `feat(rag): openai-compatible provider client and idempotent ingest`

**S3.3 Hybrid retrieval and hit-rate script (1.5 d)**
- Files: `app/retrieval.py` (`retrieve(question, profile, top_k)`: builds the filter SQL, boosts alias matches, applies the min score, keeps the best chunk per scheme plus up to 2 sections), `app/models.py` (pydantic request/response from §2), `POST /retrieve`, `eval/hit_rate.py`.
- Tests: `test_retrieval_it.py` with seeded chunks and fake embeddings (a central scheme is found for any state; a state scheme is filtered out for another state; an alias boost lifts the scheme to top-1; below the min score returns empty).
- Accept: `python eval\hit_rate.py --k 5` prints hit@1, hit@5 and MRR, split by `hi`/`en`, plus no-match precision. Targets: **hit@5 ≥ 0.90 for both languages; ≥ 4 of 5 no-answer questions return empty.** Tune `RETRIEVAL_MIN_SCORE` here.
- Commit: `feat(rag): hybrid metadata+vector retrieval with hit-rate eval`

### Phase 4: Grounded answers (4.5 d)
**S4.1 `/ask` with grounded generation (2 d)**
- Files: `app/prompting.py` (versioned `PROMPT_VERSION="v1"`; system rules: use only the numbered context, cite `[n]`, answer in `lang`, copy numbers exactly, never write URLs, say "not in my data" when unsure, never decide eligibility for certain), `app/answer.py` (retrieve → if empty return `no_match` without an LLM call → generate → post-checks: drop citations not in context, strip any URL, warn on `number_not_in_context`, warn on `lang_mismatch` → build `sources` only from the cited refs that exist), `/ask` route, the degraded path.
- Tests: `test_answer.py` with respx-mocked LLM: an invented URL is stripped; `[7]` with 5 sources is dropped; ₹ 5000 not in context gives a warning; an LLM timeout gives `degraded` with sources; empty retrieval gives `no_match` and no LLM call.
- Accept: POST the PM-KISAN Hindi question (UTF-8 body as above). You get `status=answered`, a Hindi answer, `sources[0].url` equal to the URL in `pm-kisan.json`, and `grounding_warnings` empty.
- Commit: `feat(rag): grounded /ask with citations and post-checks`

**S4.2 Backend calls `/ask`, replies with sources, logs the query (1.5 d)**
- Files: `rag/RagClient.java` (`RestClient`, `RAG_TIMEOUT_MS`), `rag/AskRequest.java`, `rag/AskResponse.java` records, `bot/AnswerFormatter.java` (answer + "Sources:" list + `last_verified` + a "please verify" line in hi/en; HTML parse mode with escaping; splits at 4096 chars), `bot/LanguageDetector.java`, `log/QueryLogRepository.java`, `log/UserRef.java` (HMAC), `UpdateRouter` (text goes to `/ask`).
- Tests: `RagClientTest` (MockRestServiceServer: ok, 503, timeout), `AnswerFormatterTest` (escaping, splitting, verify line always present), `LanguageDetectorTest` (Devanagari, English, Hinglish), `QueryLogRepositoryIT`.
- Accept: in Telegram, ask "PM Kisan kya hai?" and get a Hindi answer with a gov.in link. `psql -c "select status, lang, timings_ms from query_log order by created_at desc limit 1"` shows the row, and `user_ref` is not the raw id.
- Commit: `feat(backend): answer questions via rag-service with sources and query log`

**S4.3 Answer eval harness and first review (1 d)**
- Files: `eval/run_answers.py` (calls `/ask` for each golden item and writes `eval/out/answers-YYYYMMDD.csv` with the automatic checks and blank rubric columns), `eval/RUBRIC.md`.
- Accept: `python eval\run_answers.py`, then you fill in the rubric. Pass gate in §6.
- Commit: `feat(eval): golden-set answer runner and review rubric`

### Phase 5: Conversation flow and hardening (5.5 d)
| Slice | Goal / files | Tests | Accept | Commit | d |
|---|---|---|---|---|---|
| **S5.1** `/start`, consent, `/lang`, `/help` | `bot/CommandHandler.java`, `bot/Messages.java` (hi/en strings), `app_user.consent_at`. Questions are refused until the user consents; the consent text says what is stored and that the AI provider processes questions. | `CommandHandlerTest` | A new user sees consent buttons. `/lang en` switches the reply language. | `feat(bot): start, consent, language and help commands` | 1 |
| **S5.2** Profile wizard | `bot/ProfileWizard.java` (inline-keyboard steps: state → age band → gender → occupation → income band, each skippable), `user/ProfileRepository.java`, `chat_session.wizard_step`. The profile goes into `/ask`. `/profile` shows and edits it. | `ProfileWizardTest` (step transitions, skip, restart), `ProfileRepositoryIT` | After the wizard, `query_log.profile` holds the bands. A woman-only scheme ranks higher for `gender=female`. | `feat(bot): optional profile wizard passed to /ask` | 1.5 |
| **S5.3** Follow-ups | `user/SessionRepository.java` keeps the last 3 turns with a TTL. The history is sent to `/ask`. The rag-service retrieval query becomes `last user turn + current question` when the question is short or uses a pronoun. | `SessionRepositoryIT`, `test_followup_query.py` | "PM Kisan kya hai?" then "iske liye documents?" returns the PM-KISAN documents section. | `feat: short conversational memory for follow-ups` | 1 |
| **S5.4** Limits, timeouts, fallbacks | `limits/RateLimiter.java` (counts in `query_log`), friendly limit messages, `RagClient` with 1 retry on connect errors only, degraded replies (official links only). Timeouts: rag LLM 15s × (1 + 2 retries) stays under the backend's 25s. | `RateLimiterIT` (21st question refused; under 5s refused; global cap), `UpdateRouterTest` (rag down gives the fallback text) | Set `USER_DAILY_LIMIT=2` and the 3rd question is refused. Stop rag-service (`docker compose stop rag-service`) and the bot replies "temporarily unavailable" with no stack trace. | `feat: rate limits, global spend cap and graceful degradation` | 1.5 |
| **S5.5** `/delete` and retention | `/delete` asks for confirmation, then in one transaction deletes `app_user` (cascades to profile and session) and `query_log WHERE user_ref=…`. A `@Scheduled` daily job purges `query_log` older than `QUERY_LOG_RETENTION_DAYS`. | `DeleteFlowIT`, `RetentionJobIT` | After `/delete`, `psql` finds 0 rows for that user in every table. | `feat(privacy): /delete and query log retention` | 0.5 |

### Phase 6: Private beta (2.5 d)
| Slice | Goal / files | Accept | Commit | d |
|---|---|---|---|---|
| **S6.1** Allowlist and feedback | `BETA_ALLOWLIST` check in `UpdateRouter` (people not on the list get a polite "private beta" message). 👍/👎 inline buttons under each answer write `query_log.feedback`. | A non-listed account is refused. Tapping 👎 sets feedback = -1. | `feat(beta): allowlist and answer feedback` | 1 |
| **S6.2** Weekly review script and runbook | `eval/weekly_report.py` (counts by status, top `no_match` questions, 👎 answers, grounding warnings, p50/p95 latency, LLM calls per day compared with the cap). `docs/RUNBOOK.md` (start/stop, rotate keys, reload data, read logs). | `python eval\weekly_report.py --days 7` prints the report. | `feat(beta): weekly report and runbook` | 1 |
| **S6.3** Go/no-go | Re-run `hit_rate.py` and `run_answers.py`, then work through a checklist in `docs/BETA_CHECKLIST.md`. | All the gates in §6 pass, and `/delete` has been verified by hand. | `chore(beta): release checklist and regression run` | 0.5 |

**Total: about 20 dev days**, plus your data authoring and review time. The beta runs on your own machine with `docker compose up`. Hosting is a "later" item.

---

## 5. Data pipeline
- **One file per scheme**: `data/schemes/<id>.json`. You write and check every value. The code never creates, fills in or "improves" eligibility rules, amounts or URLs.
```json
{
  "id": "pm-kisan",
  "name": {"en": "PM-KISAN", "hi": "पीएम-किसान सम्मान निधि"},
  "aliases": ["pm kisan", "kisan samman nidhi", "किसान सम्मान निधि"],
  "level": "central", "state_code": null,
  "ministry": "…", "categories": ["agriculture"],
  "target": {"occupation": ["farmer"], "gender": null, "min_age": null, "max_age": null},
  "sections": {
    "overview": "…", "eligibility": "…", "exclusions": "…",
    "benefits": "…", "documents": "…", "how_to_apply": "…"
  },
  "faq": [{"q": "…", "a": "…"}],
  "sources": [{"url": "https://…gov.in/…", "title": "…", "accessed": "2026-11-20"}],
  "last_verified": "2026-11-20"
}
```
- **Validation** (`ingest/validate.py`, pydantic):
  - required fields; `id` is a kebab-case slug matching the filename
  - `eligibility`, `benefits`, `how_to_apply` are non-empty
  - at least 1 source; every URL is https and on `SOURCE_DOMAIN_ALLOWLIST`; a URL elsewhere is an error unless the source has `"allow_non_gov": true`
  - ids are unique; `target` uses only known keys
  - **warning** when `last_verified` is more than 180 days old
- **Loading** (`ingest/load.py`):
  - validate everything first; one bad file stops the whole run
  - upsert schemes; re-embed only chunks whose hash changed
  - `--prune` removes schemes whose files were deleted
  - prints a summary line
- `target` is used **only** to filter out strictly ineligible schemes (other state, wrong gender). Eligibility is always explained from your text, with a "please verify" line.
- Your workflow: edit JSON → `python -m ingest.validate` → `python -m ingest.load` → `python eval\hit_rate.py` → commit.

---

## 6. Evaluation
- **Golden set** `eval/golden.jsonl`, 40 lines: **20 hi + 20 en**. Mix: 14 lookup (scheme named), 10 discovery ("schemes for widow / student"), 8 eligibility with a profile, 3 two-turn follow-ups, 5 no-answer (out of scope or not in the data). Include about 4 Hinglish questions.
```json
{"id":"g001","lang":"hi","type":"lookup","question":"पीएम किसान में साल में कितने पैसे मिलते हैं?",
 "profile":null,"history":[],"expected_scheme_ids":["pm-kisan"],"expected_status":"answered",
 "must_include":["6000"],"must_not_include":[],"notes":"benefits section"}
```
  Questions and `must_include` values come from your verified data.
- **Retrieval** `eval/hit_rate.py`: calls `/retrieve`. Reports hit@1, hit@5, MRR and no-match precision, overall and by language and type, and lists the misses. **Gate: hit@5 ≥ 0.90 in both hi and en.**
- **Answers** `eval/run_answers.py`: automatic columns are status match, lang match, sources ⊆ expected schemes, `must_include` present, no URL outside the data, and grounding warnings. Blank columns for you: **correctness 0–2, groundedness 0–2, Hindi/English fluency 0–2, verify-line present y/n**.
  - **Gate:** no factual error (correctness 0) on any answered item; average ≥ 1.6 on each axis; every no-answer item returns `no_match`.
- Re-run both scripts after every prompt, retrieval or data change. Save the CSVs in `eval/out/` (gitignored, except a dated baseline).
- Later: an LLM-as-judge reads the same CSV/`query_log` fields (§8).

---

## 7. Privacy, safety and resilience
- **Minimum data:**
  - stored: the Telegram user id (needed to reply), language, consent time, and optional *coarse* profile bands
  - never stored: name, phone, Aadhaar or exact income
  - logs use an HMAC `user_ref`, never the raw id
  - if a question contains a 12-digit Aadhaar-like number or a phone number, it is masked before logging and before sending to the LLM (regex in `bot/PiiMasker.java`, part of S4.2)
- **Consent:** `/start` explains what is stored, that questions go to a third-party AI provider (on the free tier the provider may use inputs to improve its models; *assumption, check Gemini's current terms*), and how `/delete` works.
- **`/delete`:** after confirmation, removes the user, profile, session and that user's `query_log` rows in one transaction, then confirms. Retention purges logs after 90 days.
- **Citations and verification:**
  - every answer ends with its source links and "last verified on DATE"
  - every answer also ends with a fixed line saying "This is not an official decision. Please verify on the official site before applying." The backend adds it, not the LLM, so it can't be left out
  - `no_match` says the scheme isn't covered yet and gives no made-up link
- **Timeouts:**

  | Call | Timeout |
  |---|---|
  | Telegram poll | 30s long-poll, 40s read |
  | backend → rag | 25s |
  | rag → LLM | 15s |
  | rag → embedding | 8s |
- **Retries:** for the LLM, up to 2 with jittered backoff on 429/5xx/timeout; for backend → rag, 1 retry on connect errors only. No retry after a timeout, so a slow call isn't paid for twice.
- **Fallbacks:** if the LLM fails, return `degraded` with official links only; if rag is down, send a friendly "temporarily unavailable"; if the global cap is hit, send "daily limit reached, try tomorrow". Errors are logged and never shown to users.
- **Input limits:** questions over 500 chars are rejected with a hint; non-text messages get a short "text only" reply.

---

## 8. Observability
- **One JSON log line per question in each service, joined on `request_id`.** The backend generates the id and sends it to rag-service. The backend's `qa.completed` line is the canonical record and is also stored in `query_log`.
```json
{"ts":"2026-12-03T10:15:02.114Z","event":"qa.completed","service":"backend","request_id":"…",
 "user_ref":"hmac:3f9a…","lang":"hi","question":"<masked>","question_norm":"<lowercased, trimmed>",
 "profile":{"state_code":"MP","occupation":"farmer"},"history_turns":1,
 "status":"answered","answer":"…","sources":[{"scheme_id":"pm-kisan","url":"…"}],
 "retrieved":[{"chunk_id":12,"scheme_id":"pm-kisan","section":"benefits","score":0.81,"content_hash":"sha256:…"}],
 "grounding_warnings":[],"model":{"llm":"…","embedding":"…","prompt_version":"v1"},
 "usage":{"prompt_tokens":1430,"completion_tokens":210},
 "timings_ms":{"embed":180,"retrieve":12,"generate":2100,"rag_total":2320,"total":2410},
 "rate_limit":{"user_today":4,"global_today":57},"error":null}
```
- rag-service emits `rag.ask` with the same id, plus the retrieved chunk *text*. That gives the LLM-as-judge the exact context without joining tables.
- **Hooks for later:**
  - semantic cache: `question_norm`, `lang`, the profile hash and `prompt_version` are enough to build a cache key; the cache can sit in front of `/ask` without changing the contract
  - LLM judge: reads (`question`, the context from `rag.ask`, `answer`, `sources`)
- Backend: Logback JSON through Spring Boot 4's built-in structured logging (`logging.structured.format.console=ecs` or `logstash`, so no new dependency; *assumption, check in S1.3*). rag-service: a small `json.dumps` formatter in `app/log.py`.

---

## 9. Risks and open questions (highest impact first)
1. **Wrong eligibility or amount presented as fact.** Mitigation: only the data you supplied is used; post-checks (numbers, URLs, citations); a verify line the LLM can't remove; the golden-set gate requires zero factual errors. Start early with S4.1 tests.
2. **Free-tier quota, model or terms change** (rate limits, model deprecation, free-tier data use). Mitigation: provider set only by env vars; `GLOBAL_DAILY_LIMIT`; the degraded path; check current quotas in S3.2 and set the cap about 30% below them; consent text mentions provider processing.
3. **Weak Hindi retrieval** (Hindi queries against English chunks). Mitigation: Hindi and Hinglish aliases; hit-rate split by language in S3.3 *before* any answer work; fallback is Hindi overview chunks you author.
4. **Data authoring is the bottleneck**, because you check every value by hand. Mitigation: S2.1 comes second, so you can write data while I build S1.2–S3.x.
5. **Stale data.** Mitigation: `last_verified` shown to users, the 180-day validator warning, and the weekly report lists the oldest schemes.
6. **Spring Boot 4.2 starter/API differences** (it's new and modularized). Mitigation: S1.1/S1.3 prove the build, the Flyway and JDBC starters, and structured logging first.
7. **Running on Windows** (Docker Desktop/WSL2 memory). Mitigation: memory limits in compose (db 256m, backend 384m, rag 256m).
8. **Two pollers running at once** (IDE plus compose) give a Telegram 409. Mitigation: the poller logs it clearly; the runbook says to run one instance.

Open questions (none block starting):
- Is "free tier forever" acceptable if Gemini's free tier changes its data-use terms? You may want to revisit this before the beta.
- Should beta users get `/feedback` free text as well as 👍/👎? I've assumed 👍/👎 only.

**Later (out of scope):** hosting and deployment, CI, WhatsApp, web frontend, Kafka, scraping or auto-updating data, semantic-cache gateway, LLM-as-judge service, HNSW index.

---

## 10. Recommended order of work (first three slices)
1. **S1.1 Repo hygiene and build fix.** Nothing else can be built or committed until the backend compiles and the repo is on a branch.
2. **S2.1 Scheme JSON format and validator.** It unblocks the slowest work (you writing and checking ~20 schemes), and it doesn't need Docker or an API key.
3. **S1.2 Telegram echo bot.** It proves the Telegram path end to end without a DB, which reduces risk in the part users actually touch. S1.3 (compose + Flyway) comes next, once Docker Desktop is installed.

## Verification (whole project)
- `cd backend; .\mvnw.cmd verify` (unit tests plus Testcontainers ITs) and `cd rag-service; python -m pytest` are green.
- `docker compose up -d --build`, then `python -m ingest.load ..\data\schemes`, then `python eval\hit_rate.py` and `python eval\run_answers.py` meet the §6 gates.
- Manual Telegram script: `/start` → consent → `/profile` → a Hindi question → a follow-up → 👍 → `/delete` → check in `psql` that no rows remain.
