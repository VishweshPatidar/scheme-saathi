# Scheme Saathi

Telegram bot that answers questions about Indian government schemes in Hindi and English, using only verified scheme data and citing official sources.

Current state: the **Telegram bot answers questions** through rag-service, with sources and a log row per question (S4.2). New users must agree first, and pick Hindi or English (S5.1). They can add an optional age group and occupation with `/profile` (S5.2), and ask follow-up questions (S5.3). The backend runs on top of Postgres + pgvector with Flyway migrations, all started with Docker Compose (S1.3). The Python **rag-service** runs with a `/health` endpoint that checks the database (S3.1), a loader puts the verified schemes and their embeddings into Postgres (S3.2), `POST /retrieve` finds the schemes that match a question, measured with a hit-rate eval (S3.3), and `POST /ask` writes a grounded answer with sources (S4.1). A validator checks scheme data files (S2.1), and another checks the golden question set (S2.2).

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
Expected: `BUILD SUCCESS`, `Tests run: 132` (unit tests) and then `Tests run: 29` (integration tests), 0 failures.

## Run the bot outside Docker (for development)
Start the database and rag-service, then run the backend on your machine:
```powershell
docker compose up -d db rag-service
```
```powershell
cd backend
$env:DB_PASSWORD = '<POSTGRES_PASSWORD from .env>'
$env:TELEGRAM_BOT_TOKEN = '<token from BotFather>'
$env:LOG_HMAC_SECRET = '<LOG_HMAC_SECRET from .env>'
$env:JAVA_TOOL_OPTIONS = '-Duser.timezone=Asia/Kolkata'
.\mvnw.cmd spring-boot:run
```
Expected log lines: `Schema "public" is up to date` (or `Successfully applied 1 migration`) and `Telegram polling started (timeout 30s)`. Stop with `Ctrl+C`.

`JAVA_TOOL_OPTIONS` is needed on Windows: Java there reports the time zone as the old name `Asia/Calcutta`, which this Postgres image rejects (`invalid value for parameter "TimeZone"`). Inside Docker the backend runs on Linux and doesn't need it.

Run only **one** instance per token: stop the compose `backend` first (`docker compose stop backend`) or leave the token empty in `.env`. A second poller makes Telegram return HTTP 409, and the log says "Another process is polling with this bot token".

| Env var | Default | Meaning |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `saathi`, `saathi`, *(required)* | Database name, user and password (`.env`, used by compose). |
| `DB_URL` | `jdbc:postgresql://localhost:5432/saathi` | Backend JDBC URL. Compose sets it to the `db` service. |
| `DB_USER`, `DB_PASSWORD` | `saathi`, *(empty)* | Backend database login. Compose fills them from the `POSTGRES_*` values. |
| `TELEGRAM_BOT_TOKEN` | *(unset)* | Bot token. Unset means the app starts without polling. |
| `TELEGRAM_POLL_TIMEOUT_S` | `30` | Long-poll window in seconds. |
| `SESSION_TTL_MIN` | `30` | Minutes the bot remembers recent questions for follow-ups. |
| `RAG_BASE_URL` | `http://localhost:8000` | rag-service address. Compose sets `http://rag-service:8000`. |
| `RAG_TIMEOUT_MS` | `35000` | How long the bot waits for one answer. Keep it a few seconds above `ASK_DEADLINE_S`. |
| `USER_DAILY_LIMIT` | `20` | Questions per user in 24 hours. |
| `USER_MIN_INTERVAL_S` | `5` | Seconds between two questions from one user. |
| `GLOBAL_DAILY_LIMIT` | `300` | Questions from all users together in 24 hours. `0` stops all questions. |
| `LOG_HMAC_SECRET` | *(required with a bot token)* | Key for `user_ref` in `query_log`. At least 32 characters; keep it stable, or old log rows can no longer be linked to a user (for `/delete`). |
| `QUERY_LOG_RETENTION_DAYS` | `90` | Questions and answers older than this are deleted. The consent message shows this number. |

## Website
`website/` is a one-page site that shows what the bot does (React + Vite, needs Node.js 22). It has a 3D phone, a demo chat where visitors tap a question and get the bot's recorded answer, how the bot works, the list of schemes, and its limits and data use. It runs on your computer only and needs neither the bot nor the database.

```powershell
cd website
npm install
npm run dev
```
Expected: `Local: http://localhost:5173/`. Open that address. `npm test` should show `Tests 26 passed`, and `npm run build` checks that the site can be packaged.

- **Website data:** the files in `website/src/data/` are made by a script, so don't edit them by hand. Demo answers are copied word for word from a reviewed eval run (only those scored 2/2/2); scheme names, links and dates come from `data/schemes/`. After you add or change a scheme, `npm test` fails until you run `python website/tools/export_data.py` from the repository root. The script needs `eval/out/answers-20261212-v3.2.csv`, which is not in git.
- **Privacy text:** `website/src/sections/Trust.jsx` says the same as the bot's consent message in `Messages.java`. Change both together.
- **Telegram button:** it opens the bot named in `website/src/config.js`. The bot replies only while the backend and rag-service are running.
- **3D:** it loads after the text. Browsers without 3D support get a plain phone, and visitors who turn animations off get a still picture.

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
Expected: `168 passed, 19 skipped`. The 19 database tests (loader and search) need a database and are skipped without one (see below).

To also run the loader tests against the compose database (`docker compose up -d db` first):
```powershell
cd rag-service
$env:TEST_DATABASE_URL = 'postgresql://saathi:<POSTGRES_PASSWORD from .env>@localhost:5432/saathi'
.\.venv\Scripts\python -m pytest
```
Expected: `187 passed`. These tests use their own throwaway schema, so your loaded data is not touched.

## Load schemes into the database (embeddings)
The loader cuts each scheme into small pieces ("chunks", one per section and FAQ), asks the embedding model for a list of numbers that captures each piece's meaning, and stores both in Postgres. Search (S3.3) compares a question's numbers with these.

One-time: get a free API key at [Google AI Studio](https://aistudio.google.com/) and put it in `.env` as `EMBEDDING_API_KEY=...`. Then:
```powershell
docker compose up -d db backend          # backend creates the tables (Flyway), once
docker compose build rag-service
docker compose run --rm rag-service python -m ingest.load /data/schemes --dry-run
docker compose run --rm rag-service python -m ingest.load /data/schemes
```
Expected: the dry run prints `DRY RUN (nothing written) schemes=19 changed=19 chunks=276 embedded=276 deleted=0 pruned=0`. The real run takes about 3 minutes, because it waits now and then to stay under the free tier's per-minute limit (you see `waited 50s for the provider's per-minute limit`), then prints the same counts without the prefix. **Run it again**: `changed=0 ... embedded=0`, because only new or edited chunks are sent to the provider. After you edit one section of one file, the next run shows `changed=1 ... embedded=1`.

Check the database:
```powershell
docker compose exec db psql -U saathi -d saathi -c "select count(*) from scheme_chunk"
```
Expected: `276`.

- `--prune` also deletes schemes whose file you removed (without it you get a `WARN` naming them).
- Without a key the loader stops with `ERROR EMBEDDING_API_KEY is required`. If the provider fails (quota, network), it prints `FAILED embedding provider: ...` and `Saved before the failure: ...`. Schemes finished before the failure are kept, so running it again later continues from there.

| Env var | Default | Meaning |
|---|---|---|
| `EMBEDDING_API_KEY` | *(required, except `--dry-run`)* | Provider API key. Only in `.env`, never committed. |
| `EMBEDDING_BASE_URL` | Gemini's OpenAI-compatible URL | Any OpenAI-compatible API. |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Changing it re-embeds every chunk on the next run. |
| `EMBEDDING_DIM` | `768` | Numbers per vector; must match `vector(768)` in the database. |
| `EMBEDDING_TIMEOUT_S`, `EMBEDDING_MAX_RETRIES` | `15`, `2` | Per-request timeout, and retries on 429/5xx/timeouts. |
| `EMBEDDING_MAX_TEXTS_PER_MIN`, `EMBEDDING_MAX_TOKENS_PER_MIN` | `80`, `24000` | Pacing: 80% of the free tier (100 texts and 30K tokens per minute). Gemini counts **every text** as one request, even inside a batch. |

## Run the rag-service outside Docker (for development)
Start the database (`docker compose up -d db`), then:
```powershell
cd rag-service
$env:DATABASE_URL = 'postgresql://saathi:<POSTGRES_PASSWORD from .env>@localhost:5432/saathi'
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --port 8000
```
It also needs `$env:EMBEDDING_API_KEY` (the key from `.env`; the chat model reuses it). Expected log line: `"msg": "rag-service started"`. Without `DATABASE_URL` or `EMBEDDING_API_KEY` it stops at once with a `ConfigError` naming the missing setting. Install the new packages first if your `.venv` predates S3.1: `.\.venv\Scripts\python -m pip install -r requirements-dev.txt`.

| Env var | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | *(required)* | Postgres URL. Compose builds it from the `POSTGRES_*` values. URL-encode characters like `@ : /` in the password. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `DB_POOL_MAX` | `4` | Most database connections the service keeps open (1-20). |

## Golden question set
`eval/golden.jsonl` holds the evaluation questions, one JSON object per line, for example:
```json
{"id":"g001","lang":"hi","type":"lookup","question":"पीएम किसान में साल में कितने पैसे मिलते हैं?","profile":null,"history":[],"expected_scheme_ids":["pm-kisan"],"expected_status":"answered","must_include":["6000"],"must_not_include":[],"notes":"benefits section"}
```
`type` is one of `lookup`, `discovery`, `eligibility`, `followup`, `no_answer`. The target is 60 questions: 30 Hindi, 30 English, with every scheme covered at least once. Every `expected_scheme_ids` entry must have a verified file in `data/schemes`, and every `must_include` value must appear in that scheme's data.

Validate it (from the repository root, using the rag-service environment):
```powershell
rag-service\.venv\Scripts\python eval\validate_golden.py
```
Expected while the set is incomplete: `WARN` lines about the language/type mix, then `OK N question(s) (hi X, en Y)`. Real problems print `ERROR line N (gNNN): ...` and exit with code 1.

Run its tests (golden validator, hit-rate maths and answer-eval checks):
```powershell
rag-service\.venv\Scripts\python -m pytest eval
```
Expected: `40 passed`.

## Search (`POST /retrieve`) and the hit-rate eval
Search turns a question into numbers (1 embedding request), compares them with every stored chunk, and returns the best schemes, best first.
- Only the user's state is used as a filter; age, gender and job are **not**, so "I'm 72, can I get PMSBY?" still finds PMSBY and the answer can explain the age limit.
- A scheme named in the question (an alias like "PMJJBY" or "जन धन") gets `+0.15`.
- A follow-up ("what documents does it need?") is searched together with the user's previous message.
- If the best scheme scores below `RETRIEVAL_MIN_SCORE` (0.69), the result is empty: "no match" for off-topic questions.

Try it (rag-service running, the PowerShell way to send Hindi text as UTF-8):
```powershell
$b = [Text.Encoding]::UTF8.GetBytes((@{question='पीएम किसान में कितना पैसा मिलता है?'} | ConvertTo-Json))
(Invoke-RestMethod -Method Post -Uri http://localhost:8000/retrieve -ContentType 'application/json; charset=utf-8' -Body $b).sources | Format-Table ref, scheme_id, url
```
Expected: `pm-kisan` as ref 1, with its official URL from the data. An off-topic question like "How do I apply for a new PAN card?" returns no sources.

Measure search quality on the 60 golden questions (uses 60 embedding requests):
```powershell
rag-service\.venv\Scripts\python eval\hit_rate.py
```
Expected (2026-12-09): `hit@1=1.00 hit@k=1.00` for both `hi` and `en`, `no-match 6 of 6`, a threshold table, and `GATE PASSED`. The gate is hit@5 >= 0.90 in each language and at least 5 of 6 off-topic questions returning nothing. Details per question are saved in `eval\out\hit_rate_<date>.csv` (not committed).

| Env var | Default | Meaning |
|---|---|---|
| `RETRIEVAL_MIN_SCORE` | `0.69` | Below this best score, return nothing. Tuned with the threshold table: off-topic questions scored at most 0.663, right answers at least 0.726. |
| `RETRIEVAL_ALIAS_BOOST` | `0.15` | Extra score for a scheme named in the question. |
| `EMBEDDING_QUERY_TEMPLATE` | `task: search result \| query: {text}` | How a question is sent for embedding (Google's documented format). |

## Answers (`POST /ask`)
`/ask` answers a question **only from the verified scheme texts**:
1. Search (as `/retrieve`). If nothing matches, the answer is `no_match` and the chat model is **not** called.
2. The model (`gemini-3.5-flash-lite`) gets the found texts numbered `[1]`, `[2]`... and strict rules: use only these texts, cite `[n]`, copy numbers exactly, no links, never say for certain that someone is eligible, mention any enrolment note.
3. Code checks the answer before returning it:
   - links are removed (`url_removed`);
   - citations to texts that don't exist are removed (`citation_removed:7`);
   - numbers not found in the texts, question or chat are flagged (`number_not_in_context:5000`; warned, not blocked);
   - a reply in the wrong language is flagged (`lang_mismatch`);
   - if the answer cites nothing, the best match is still given as a source (`no_citation`).
4. `sources` are the schemes the answer cites, with URL, `last_verified` and any `enrolment` note **from the data**.

If the model fails (timeout, quota), the status is `degraded`: no answer text, but the sources are still returned. If search itself fails, the response is `503 {"error": "embedding_unavailable"}`.

Try it (rag-service running):
```powershell
$b = [Text.Encoding]::UTF8.GetBytes((@{question='पीएम किसान में कितना पैसा मिलता है?'} | ConvertTo-Json))
$r = Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask -ContentType 'application/json; charset=utf-8' -Body $b
$r.status; $r.answer; $r.sources | Format-Table ref, scheme_id, url; $r.grounding_warnings
```
Expected: `answered`, a Hindi answer saying Rs. 6000 per year in three instalments of Rs. 2000 with `[1]`, source `pm-kisan https://pmkisan.gov.in/`, and no warnings. It takes about 3-10 seconds. "How do I apply for a new PAN card?" gives `no_match`.

| Env var | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` | *(empty: use `EMBEDDING_API_KEY`)* | Key for the chat model. |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Free tier: 15 requests/min, 500/day. Gemini 4 Hydrogen and 3.x Flash allow only 20/day. |
| `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES` | `15`, `1` | A user is waiting, so only one retry. |
| `ASK_DEADLINE_S` | `30` | Time for one whole question: search, waits, retries and answer. |
| `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS` | `0`, `700` | 0 = least random. In our test 0.2 sometimes named the wrong scheme for the same question. |
| `LLM_REASONING_EFFORT` | *(model default)* | `minimal`, `low`, `medium` or `high`. Gemini 3/4 cannot switch thinking off. |
| `LLM_MAX_REQUESTS_PER_MIN`, `LLM_MAX_TOKENS_PER_MIN` | `12`, `200000` | Pacing at 80% of the free tier. |

### Answer eval (S4.3)
`eval/run_answers.py` asks all golden questions through `POST /ask` and writes `eval/out/answers-YYYYMMDD.csv`. The automatic columns check status, language, sources (only expected schemes) and links (only from the data), and give `must_include` hints. Then **you** score each answered row for correctness, groundedness and fluency (0-2), following [eval/RUBRIC.md](eval/RUBRIC.md).
```powershell
rag-service\.venv\Scripts\python eval\run_answers.py
```
Expected: about 6-8 minutes (it waits 6 s between questions to stay under the model's per-minute limit, and uses about 54 of the 500 daily model calls), then a summary per language, a list of "rows to look at closely", and `Saved eval\out\answers-YYYYMMDD.csv`. It never overwrites an earlier file. `--ids g017,g050` re-asks only those questions.

Open the CSV in Excel, fill in `correctness`, `groundedness` and `fluency` for every `answered` row, save it as **CSV UTF-8**, then check the gate:
```powershell
rag-service\.venv\Scripts\python eval\run_answers.py --score eval\out\answers-YYYYMMDD.csv
```
Expected: the three averages, then `GATE PASSED` when no answered row has correctness 0, each average is at least 1.6, and every off-topic question got `no_match`. Unscored rows are listed and give `GATE NOT PASSED (scoring incomplete)`.

## Consent, language and commands (S5.1)
Until a user taps **I agree**, every message gets the consent question. Nothing is stored, and nothing is sent to the AI provider. The text is in `backend/.../bot/Messages.java`. It must stay true: if the bot starts storing or sharing something new, change the text and ask users again.

| User does | Bot does |
|---|---|
| sends anything before agreeing | shows what is stored, with two buttons (Hindi / English) |
| taps a button | saves Telegram id, language and consent time in `app_user`, then welcomes |
| `/start` | welcome with an example question |
| `/lang` | shows two language buttons |
| `/lang en`, `/lang hi` | switches the language of all replies |
| `/profile` | optional age group and occupation, see below |
| `/delete` | asks "are you sure?", then deletes everything about the user, see S5.5 |
| `/help`, or an unknown command | help |

The saved language always wins: after `/lang en`, a question in Hindi gets an English answer.

If the database is down, the bot says it is unavailable and does **not** answer, because it cannot check consent.

See who agreed (there are no names, only ids):
```powershell
docker compose exec db psql -U saathi -d saathi -c "select user_id, lang, consent_at from app_user"
```
To see the consent question again on your own test bot, send `/delete` and confirm. Don't delete `app_user` rows by hand: the questions in `query_log` would stay behind.

## Optional profile (S5.2)
`/profile` first says what is saved and sent, and asks **OK, continue** or **No thanks**. Then it asks two questions with buttons: age group and occupation. Each can be skipped. Every tap is saved at once in `user_profile`, and the button itself carries its step (`profile:age:41-50`), so there is no "current step" to store.

- **Sent to Google:** the age group and occupation go with every question. The Telegram id never does.
- **Change or delete:** `/profile` again. Delete also removes the profile from the user's old `query_log` rows.
- **Why only two questions:** all schemes are central, so state changes nothing yet; gender and income would change few answers and are more personal.
- **Age limits are checked by code** (`rag-service/app/age_check.py`), not by the AI. It compares the age group with `min_age` / `max_age` in the verified data and gives the AI the result.

Known limits:
- "Which scheme is for me?" is too general for the search. Asking about a topic ("which pension scheme can I join?") works.
- With a profile, the AI still sometimes sounds too sure, for example "you can get it" before naming the conditions. Future improvement: code leaves out schemes whose age limits exclude the user, so the AI never sees them, and adds a fixed line naming them (for example "Not for your age group (41–50): APY, PM-SYM, PM-KMY, joining age 18–40").
- Golden-set check for prompt v3.2 (2026-12-12): the 12 questions with a profile were run again and marked; the other 48 prompts are unchanged. Gate passed (correctness 1.89, groundedness 1.98, fluency 1.85).

See what is saved:
```powershell
docker compose exec db psql -U saathi -d saathi -c "select age_band, occupation from user_profile"
```

## Follow-up questions (S5.3)
The bot remembers each user's last 3 answered questions for 30 minutes (`SESSION_TTL_MIN`), so "iske liye documents?" after "PM Kisan kya hai?" is about PM-KISAN. The backend sends these turns to `/ask` as `history`.

- **Memory only** (`backend/.../bot/ConversationMemory.java`): the turns are never written to disk, so the consent promise ("questions are saved with a code, not your Telegram ID") stays true. After a restart the bot has forgotten them, and the next question is treated as new. The `chat_session` table from the first migration is therefore not used.
- **Failed or "no information" replies are not remembered.** There is nothing to follow up on.
- **New topic:** if the question names a scheme ("What is Ayushman Bharat?"), rag-service leaves the earlier question out of the search and the prompt (prompt v3.3). Without this, the earlier scheme was ranked first and that question got "no information".
- **Known limit:** a new topic that names no scheme ("पेंशन की कौन सी योजना है?" after a PM-KISAN question) is still searched together with the earlier question. In tests the answer was right anyway, but the earlier scheme ranked first.

Try it in Telegram: send `PM Kisan kya hai?`, then `iske liye documents?`. Expected: PM-KISAN documents (Aadhaar, bank account, eKYC). Then `What is Ayushman Bharat?` gives a PM-JAY answer, not PM-KISAN.

## Limits and fallbacks (S5.4)
Before a question goes to the AI, the backend counts rows in `query_log` (`backend/.../limits/RateLimiter.java`). A refused question gets a friendly reason, is not saved and does not count. Commands and buttons are never limited.

| Situation | What the user gets |
|---|---|
| `GLOBAL_DAILY_LIMIT` reached | "The bot has reached its limit for today..." |
| `USER_DAILY_LIMIT` reached | "You have reached your limit of 20 questions in 24 hours..." |
| Less than `USER_MIN_INTERVAL_S` since the last question | "Please wait a few seconds..." |
| The AI is slow or fails | Official links, without an answer |
| rag-service or the database is down | "Temporarily unavailable" |

- **"Daily" means the last 24 hours.** Google's free quota (500 a day) resets in the early afternoon in India, so counting per Indian calendar day could allow 600 questions within one Google day.
- **One time budget per question** (`ASK_DEADLINE_S`, `rag-service/app/deadline.py`). All steps share 30 seconds, and a retry only starts if a full try still fits. The backend waits 35 seconds, so it does not give up while rag-service is still spending quota.
- **One retry in the backend**, only when no connection could be made. After a timeout there is none, because the question may already have used quota.
- **Known limits:** eval runs use the same Google quota but are not counted here. A question that failed during an outage counts towards the user's limit. The limits rely on the bot handling one message at a time.

Try it (PowerShell), with a limit of 2 for this run only:
```powershell
$env:USER_DAILY_LIMIT = '2'; docker compose up -d --build
```
Ask questions in Telegram, a few seconds apart. Once you have 2 in the last 24 hours (earlier ones count too), the next one is refused. Then go back to the normal limit:
```powershell
Remove-Item Env:USER_DAILY_LIMIT; docker compose up -d
```
Next, `docker compose stop rag-service` and ask again: the bot says the service is unavailable. Start it with `docker compose start rag-service`.

## Delete my data, and log retention (S5.5)
`/delete` asks for confirmation and then removes the user from `app_user`, `user_profile`, `chat_session` and `query_log` in one transaction (all or nothing), plus the last questions kept in memory. It also works for someone who has not agreed to the consent message.

Questions and answers older than `QUERY_LOG_RETENTION_DAYS` are deleted one minute after the backend starts and then every 24 hours. There is no fixed time such as 3 AM, because the bot's computer may be off then.

- **Adding a table with user data?** Delete from it in `UserDataService`, or use a foreign key to `app_user` with `ON DELETE CASCADE`. `DeleteFlowIT` finds tables with a `user_id` or `user_ref` column by itself and fails if one is forgotten.
- **Program logs** contain no user id and no `user_ref`, because `/delete` cannot reach them. To look up a logged question, use its `request_id` in `query_log`.
- **Not reachable:** questions already sent to Google, and the chat in the user's own Telegram. The messages say so.
- **Known limits:** `/delete` also lowers the 24-hour question counts (S5.4), so someone could delete, agree again and ask more. Google's free quota is then the last stop. And if `LOG_HMAC_SECRET` was changed, `/delete` no longer finds that user's older questions; they go after 90 days.

Try it: ask a question, send `/delete`, tap **Yes, delete everything**, then count the rows:
```powershell
docker compose exec db psql -U saathi -d saathi -c "select (select count(*) from app_user) as users, (select count(*) from user_profile) as profiles, (select count(*) from query_log) as questions"
```
Expected: `0`, `0` and `0` if you are the only user. Your next message gets the consent question.

## Ask the bot in Telegram (S4.2)
Every question from a user who agreed goes through these steps (in `backend/.../bot/UpdateRouter.java`):
1. **Mask:** 12-digit Aadhaar-like and 10-digit phone numbers become `[aadhaar]` / `[phone]` before the question leaves the backend.
2. **Language:** the answer uses the user's saved language (`/lang`), whatever language the question is in.
3. **Ask** rag-service `POST /ask` (the bot shows "typing..." meanwhile).
4. **Reply** with the answer, a "Sources" list (URL and verified date from the data), a fixed notice for schemes whose official site says applications may be closed, and a fixed "This is not an official decision..." line. These fixed lines come from code, so the model can never leave them out.
5. **Log** one `query_log` row: masked question, status, sources, timings. The user is stored only as `user_ref = hmac:...` (a keyed fingerprint of the Telegram id), never the raw id.

| `/ask` result | What the user sees |
|---|---|
| `answered` | answer + sources + notices + verify line |
| `no_match` | "Sorry, I don't have verified information about this yet..." (no link) |
| `degraded` (model failed) | an apology + the official links + verify line |
| rag-service down or too slow | "Sorry, the service is temporarily unavailable..." (`query_log.status = error`) |

Commands, and messages over 500 characters (they get a "too long" hint), never call the model.

Try it: put your token and `LOG_HMAC_SECRET` in `.env` (generate the secret once, see `.env.example`), then:
```powershell
docker compose up -d --build
```
Send your bot `/start`, tap the Hindi button, then send `PM Kisan kya hai?`. Expected: a Hindi answer with `[1]`, a source line with `https://pmkisan.gov.in/`, and the ⚠️ line. Then check the log row:
```powershell
docker compose exec db psql -U saathi -d saathi -c "select status, lang, left(user_ref, 20), timings_ms from query_log order by created_at desc limit 1"
```
Expected: `answered | hi | hmac:...` and timings such as `{"embed": 900, ..., "rag_total": 2400, "total": 2450}`.

