# Development

First follow [Run it yourself](../README.md#run-it-yourself), so you have a `.env` file and a filled database.

The commands here are for Windows PowerShell. On macOS and Linux use `./mvnw` instead of `.\mvnw.cmd`, `.venv/bin/python` instead of `.venv\Scripts\python`, and `export NAME=value` instead of `$env:NAME = 'value'`.

You need Java 21, Python 3.13, Node.js 22 (for the website) and Docker.

## Backend

Run the tests. Docker must be running, because the database tests start their own temporary database.

```powershell
cd backend
.\mvnw.cmd verify
```

Run the backend without Docker, with the database and the RAG service in Docker:

```powershell
docker compose up -d db rag-service
docker compose stop backend
cd backend
$env:DB_PASSWORD = '<POSTGRES_PASSWORD>'
$env:TELEGRAM_BOT_TOKEN = '<bot token>'
$env:LOG_HMAC_SECRET = '<LOG_HMAC_SECRET>'
$env:JAVA_TOOL_OPTIONS = '-Duser.timezone=Asia/Kolkata'
.\mvnw.cmd spring-boot:run
```

- **One bot per token:** Telegram allows only one running program per bot token. A second one gets an HTTP 409 error.
- **Time zone:** Java on Windows may report the old name `Asia/Calcutta`, which the database does not accept. `JAVA_TOOL_OPTIONS` fixes that.

When you add a table with user data, also delete from it in `UserDataService`. `DeleteFlowIT` fails if a table was forgotten.

## RAG service

Set up the Python environment once:

```powershell
cd rag-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Run the tests:

```powershell
.\.venv\Scripts\python -m pytest
```

The database tests are skipped unless `TEST_DATABASE_URL` is set, for example to `postgresql://saathi:<POSTGRES_PASSWORD>@localhost:5432/saathi`. They use their own temporary tables.

Run the service without Docker:

```powershell
docker compose stop rag-service
$env:DATABASE_URL = 'postgresql://saathi:<POSTGRES_PASSWORD>@localhost:5432/saathi'
$env:EMBEDDING_API_KEY = '<Gemini API key>'
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --port 8000
```

| Endpoint | Purpose |
|---|---|
| `GET /health` | Is the service up, and can it reach the database? |
| `POST /retrieve` | Find the schemes that fit a question |
| `POST /ask` | Find the schemes and write an answer |

FastAPI shows them all at `http://localhost:8000/docs`, where you can also try them.

## Scheme data

[Writing scheme files](../data/schemes/README.md) explains the format. After a change, check the files and load them:

```powershell
cd rag-service
.\.venv\Scripts\python -m ingest.validate ..\data\schemes
cd ..
docker compose run --rm rag-service python -m ingest.load /data/schemes
```

Only new and changed texts are sent to the embedding model. Add `--dry-run` to see what would change, or `--prune` to also remove schemes whose file was deleted.

## Measuring quality

`eval/golden.jsonl` holds 60 test questions with the scheme and the facts each answer needs. The RAG service must be running. Both scripts use your Gemini quota.

| What | Command, from the main folder |
|---|---|
| Check the question file | `rag-service\.venv\Scripts\python eval\validate_golden.py` |
| Measure the search | `rag-service\.venv\Scripts\python eval\hit_rate.py` |
| Collect answers to mark | `rag-service\.venv\Scripts\python eval\run_answers.py` |
| Calculate the scores | `rag-service\.venv\Scripts\python eval\run_answers.py --score <file.csv>` |
| Test the scripts | `rag-service\.venv\Scripts\python -m pytest eval` |

One line of `golden.jsonl` looks like this. `type` is `lookup`, `discovery`, `eligibility`, `followup` or `no_answer`:

```json
{"id":"g001","lang":"hi","type":"lookup","question":"पीएम किसान में साल में कितने पैसे मिलते हैं?","profile":null,"history":[],"expected_scheme_ids":["pm-kisan"],"expected_status":"answered","must_include":["6000"],"must_not_include":[],"notes":"benefits section"}
```

Answers are saved in `eval/out/` and marked by hand for correctness, groundedness and language, from 0 to 2. [The rubric](../eval/RUBRIC.md) explains the marks. Save the file as "CSV UTF-8" so the Hindi text stays readable.

## Website

```powershell
cd website
npm install
npm run dev
```

Then open `http://localhost:5173/`. `npm test` runs the tests. Each push to `main` that changes the website publishes it on GitHub Pages, if the tests pass.

- **Data:** `website/tools/export_data.py` creates the files in `website/src/data/` from the scheme files and from recorded answers that got full marks. Run it after a scheme changes, or the website tests fail. The recorded answers (`eval/out/`) are not part of the repository.
- **Privacy text:** `Trust.jsx` says the same as the consent message in `Messages.java`. Change both together.
- **Bot name and links:** they are in `website/src/config.js`.
