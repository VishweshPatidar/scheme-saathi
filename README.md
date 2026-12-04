# Scheme Saathi

Telegram bot that answers questions about Indian government schemes in Hindi and English, using only verified scheme data and citing official sources.

Current state: the backend runs a Telegram **echo bot** (S1.2). Questions are not answered yet.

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

See `CLAUDE.md` for architecture, rules and roadmap, and `docs/PLAN.md` for the full plan.
