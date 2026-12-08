# Scheme Saathi

Telegram bot that answers questions about Indian government schemes in Hindi and English, using only verified scheme data and citing official sources.

Current state: the backend runs a Telegram **echo bot** (S1.2), a validator checks scheme data files (S2.1), and another checks the golden question set (S2.2). Questions are not answered yet.

## Requirements
- Java 21
- A Telegram bot token from [@BotFather](https://t.me/BotFather) (send `/newbot`)
- Python 3.13 and Docker Desktop (needed from later slices)

## Build and test the backend
```powershell
cd backend
.\mvnw.cmd verify
```
Expected: `BUILD SUCCESS`, 14 tests, 0 failures.

## Run the echo bot
```powershell
cd backend
$env:TELEGRAM_BOT_TOKEN = '<token from BotFather>'
.\mvnw.cmd spring-boot:run
```
Expected log line: `Telegram polling started (timeout 30s)`. Send your bot a message in a private chat and it replies with the same text. A photo or sticker gets a "text only" reply. Stop with `Ctrl+C`.

Run only **one** instance per token. A second one makes Telegram return HTTP 409, and the log says "Another process is polling with this bot token".

| Env var | Default | Meaning |
|---|---|---|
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
Expected: `27 passed`.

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
