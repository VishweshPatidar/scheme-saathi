# Scheme Saathi

Telegram bot that answers questions about Indian government schemes in Hindi and English, using only verified scheme data and citing official sources.

Current state: the backend runs a Telegram **echo bot** (S1.2) on top of Postgres + pgvector with Flyway migrations, all started with Docker Compose (S1.3). The Python **rag-service** runs with a `/health` endpoint that checks the database (S3.1). A validator checks scheme data files (S2.1), and another checks the golden question set (S2.2). Questions are not answered yet.

## Requirements
- Java 21
- Docker Desktop, running (the database, the compose stack and the backend integration tests all use it)
- A Telegram bot token from [@BotFather](https://t.me/BotFather) (send `/newbot`)
- Python 3.13

## One-time setup: `.env`
Copy the example and set a database password (any value; it only protects your local database). Add your bot token if you want polling. `.env` is gitignored: never commit it.
```powershell
Copy-Item .env.example .env
notepad .env
```

## Run everything with Docker Compose
```powershell
docker compose up -d --build
```
Expected: `db` becomes `healthy`, then `backend` and `rag-service` start. Check:
```powershell
docker compose ps
```
```powershell
docker compose logs backend
```
The log shows `Successfully applied 1 migration` on the first start (later starts: `Schema "public" is up to date`) and `Started BackendApplication`. List the tables:
```powershell
docker compose exec db psql -U saathi -d saathi -c "\dt"
```
Expected: `app_user`, `chat_session`, `flyway_schema_history`, `query_log`, `scheme`, `scheme_chunk`, `user_profile`.

Check the rag-service:
```powershell
Invoke-RestMethod http://localhost:8000/health
```
Expected: `status: ok, db: ok`. If the database is down it answers HTTP 503 with `status: degraded, db: error`, and recovers by itself once the database is back. Its logs are one JSON object per line:
```powershell
docker compose logs rag-service
```

Stop with `docker compose down` (data is kept in the `db-data` volume; `docker compose down -v` deletes it).

## Build and test the backend
Docker Desktop must be running: the integration tests (`*IT`) start a throwaway `pgvector/pgvector:pg16` container with Testcontainers. They never touch your compose database.
```powershell
cd backend
.\mvnw.cmd verify
```
Expected: `BUILD SUCCESS`, `Tests run: 13` (unit tests) and then `Tests run: 6` (integration tests), 0 failures.

## Run the echo bot outside Docker (for development)
Start only the database, then run the backend on your machine:
```powershell
docker compose up -d db
```
```powershell
cd backend
$env:DB_PASSWORD = '<POSTGRES_PASSWORD from .env>'
$env:TELEGRAM_BOT_TOKEN = '<token from BotFather>'
.\mvnw.cmd spring-boot:run
```
Expected log lines: `Schema "public" is up to date` (or `Successfully applied 1 migration`) and `Telegram polling started (timeout 30s)`. Send your bot a message in a private chat and it replies with the same text. A photo or sticker gets a "text only" reply. Stop with `Ctrl+C`.

Run only **one** instance per token: stop the compose `backend` first (`docker compose stop backend`) or leave the token empty in `.env`. A second poller makes Telegram return HTTP 409, and the log says "Another process is polling with this bot token".

| Env var | Default | Meaning |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `saathi`, `saathi`, *(required)* | Database name, user and password (`.env`, used by compose). |
| `DB_URL` | `jdbc:postgresql://localhost:5432/saathi` | Backend JDBC URL. Compose sets it to the `db` service. |
| `DB_USER`, `DB_PASSWORD` | `saathi`, *(empty)* | Backend database login. Compose fills them from the `POSTGRES_*` values. |
| `TELEGRAM_BOT_TOKEN` | *(unset)* | Bot token. Unset means the app starts without polling. |
| `TELEGRAM_POLL_TIMEOUT_S` | `30` | Long-poll window in seconds. |

## Scheme data and validator
Scheme files live in `data/schemes/`, one `<id>.json` per scheme. The authoring guide is [data/schemes/README.md](data/schemes/README.md).

One-time setup (creates a private Python environment in `rag-service\.venv`):
```powershell
cd rag-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Validate the scheme files:
```powershell
cd rag-service
.\.venv\Scripts\python -m ingest.validate ..\data\schemes
```
Expected: `OK N scheme(s)`, or `ERROR <file>: <field>: <problem>` lines and exit code 1.

Run the Python tests:
```powershell
cd rag-service
.\.venv\Scripts\python -m pytest
```
Expected: `40 passed`.

## Run the rag-service outside Docker (for development)
Start the database (`docker compose up -d db`), then:
```powershell
cd rag-service
$env:DATABASE_URL = 'postgresql://saathi:<POSTGRES_PASSWORD from .env>@localhost:5432/saathi'
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --port 8000
```
Expected log line: `"msg": "rag-service started"`. Without `DATABASE_URL` it stops at once with `ConfigError: DATABASE_URL is required`. Install the new packages first if your `.venv` predates S3.1: `.\.venv\Scripts\python -m pip install -r requirements-dev.txt`.

| Env var | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | *(required)* | Postgres URL. Compose builds it from the `POSTGRES_*` values. URL-encode characters like `@ : /` in the password. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `DB_POOL_MAX` | `4` | Most database connections the service keeps open (1-20). |

## Golden question set
`eval/golden.jsonl` holds the evaluation questions, one JSON object per line (format in `docs/PLAN.md`, section 6). The target is 60 questions: 30 Hindi, 30 English, with every scheme covered at least once. Every `expected_scheme_ids` entry must have a verified file in `data/schemes`, and every `must_include` value must appear in that scheme's data.

Validate it (from the repository root, using the rag-service environment):
```powershell
rag-service\.venv\Scripts\python eval\validate_golden.py
```
Expected while the set is incomplete: `WARN` lines about the language/type mix, then `OK N question(s) (hi X, en Y)`. Real problems print `ERROR line N (gNNN): ...` and exit with code 1.

Run its tests:
```powershell
rag-service\.venv\Scripts\python -m pytest eval
```
Expected: `21 passed`.

See `CLAUDE.md` for architecture, rules and roadmap, and `docs/PLAN.md` for the full plan.
