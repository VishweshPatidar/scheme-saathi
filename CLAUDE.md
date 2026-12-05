# Scheme Saathi

A Telegram bot that answers questions about Indian government schemes in Hindi and English, grounded only in verified scheme data, always citing official sources. Solo project.

Full phased plan (contracts, schema, env vars, slices): `docs/PLAN.md`. Summary below.

## Architecture
- `backend/`: Spring Boot 4.2, Java 21. Telegram long-polling (plain `RestClient`, no bot library), users/profiles/sessions, rate limits, `query_log`. Owns all DB migrations (Flyway, `JdbcClient`, no JPA).
- `rag-service/`: Python 3.13 FastAPI. Stateless `POST /ask` and `POST /retrieve`: embed query, hybrid retrieval (metadata filter + pgvector + alias boost), grounded answer. Raw `httpx` against an OpenAI-compatible API (default: Gemini). No LangChain.
- `data/schemes/*.json`: one verified file per scheme. `eval/`: golden set and eval scripts.
- Postgres 16 + pgvector via `docker-compose.yml`.

## Hard rules
- **Never invent scheme data.** Eligibility rules, amounts, dates and URLs come only from `data/schemes/*.json`, which the owner verifies from official sources. Code and prompts must not generate, fill in or "improve" them.
- **Drafts:** Claude may draft `data/schemes/_draft-<id>.json` files, but only from official pages the owner names and Claude actually read, never from memory. Fields a page does not state are left out, not guessed. Claude reports which page and sentence each field came from, and leaves `last_verified` empty. The owner checks every field, sets `last_verified` and renames the file to `<id>.json`. Only then does it count as verified data.
- Answers cite sources from the data (the model never writes URLs) and always end with a "please verify on the official site" line added by the backend.
- Hosted APIs only (no local ML models). Provider, base URL and model are env-configurable. Free tiers only: enforce `GLOBAL_DAILY_LIMIT`.
- Minimum data: Telegram user id, language, consent time, optional coarse profile bands. Logs use HMAC `user_ref`, never raw ids. `/delete` removes everything for a user.
- Keep memory small; prefer the simplest design; justify every new dependency.

## How I want you to work
1. Before coding, summarise your understanding of the task and your plan in a few lines. If something is ambiguous or conflicts with this brief, ask instead of guessing. Tell me why did you use this particular approach and what other approaches are there.
2. Stay inside the current phase and the in-scope list. If you think something out of scope is needed, propose it and wait for approval.
3. Make small, reviewable changes, and explain non-obvious decisions briefly, because I am here to learn.
4. After each change, tell me exactly how to run it and how to test it, with PowerShell-friendly commands, and what output I should see.
5. Run the tests yourself where you can, and be honest about anything you could not verify.
6. Point out risks, shortcuts and technical debt as you go, instead of hiding them.

## Engineering rules
- **Vertical slices:** each slice works end to end through the whole stack, not layer by layer.
- **Definition of done for every slice:** it works end to end, critical paths have tests, I can run it locally with clear instructions, it is committed, and the README is updated.
- **Tests:** unit tests for core logic (eligibility filtering, language detection, handlers), integration tests with Testcontainers where a real DB is needed, a golden-set evaluation for RAG quality. No need for 90% coverage, but test what would hurt users.
- **Git:** small commits at each meaningful step with clear messages, trunk-based on `main`, no feature branches. Suggest the commit message, and I will run the commit.
- **Secrets:** never commit tokens or keys. Use `.env` (gitignored) with a committed `.env.example`. Never log full request URLs to Telegram, because they contain the bot token.
- **Resilience:** timeouts and retries on every external call, a friendly fallback message when something fails, and stateless services with all configuration from environment variables.
- **Simplicity:** prefer the simplest thing that works. Do not add a library, framework or abstraction without telling me why. Ask before adding any new dependency.

## Scope
In: Telegram bot, ingestion of supplied JSON, retrieval, grounded answers (hi/en), profile wizard, rate limits, `/delete`, evaluation, private beta (< 25 users, run locally with compose).
Later / out of scope: deployment and hosting, CI, WhatsApp, frontend, Kafka, scraping, semantic-cache gateway, LLM-as-judge service.

## Roadmap
1. Phase 1 catch-up: build fix, Telegram echo bot, compose + Flyway.
2. Data: scheme JSON format + validator; ~20 central schemes; 40-question golden set (20 hi / 20 en).
3. Ingestion and retrieval: idempotent loader, hybrid retrieval, hit-rate eval (gate: hit@5 >= 0.90 per language).
4. Grounded answers: `/ask` with citations and post-checks; backend wiring; answer eval with manual rubric.
5. Conversation and hardening: consent, `/lang`, profile wizard, follow-ups, rate limits, fallbacks, `/delete`.
6. Private beta: allowlist, feedback, weekly report, go/no-go checklist.

## Commands (PowerShell)
- Backend build + tests: `cd backend; .\mvnw.cmd verify`
- Python tests: `cd rag-service; .\.venv\Scripts\python -m pytest`
- Validate scheme data: `cd rag-service; .\.venv\Scripts\python -m ingest.validate ..\data\schemes`
