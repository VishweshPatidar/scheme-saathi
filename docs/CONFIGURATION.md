# Configuration

All settings are environment variables. Docker Compose reads them from the `.env` file; [`.env.example`](../.env.example) is the template. Only the settings marked **required** have no default.

## Database

| Setting | Default | Meaning |
|---|---|---|
| `POSTGRES_PASSWORD` | **required** | Database password. Letters and digits only, because it becomes part of a URL |
| `POSTGRES_DB`, `POSTGRES_USER` | `saathi` | Database name and user |

## Telegram bot (backend)

| Setting | Default | Meaning |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | empty | Token from BotFather. Without it the backend starts but does not connect to Telegram |
| `LOG_HMAC_SECRET` | **required** with a bot token | Key for the code that replaces the Telegram ID in saved questions. At least 32 characters. If it changes, `/delete` no longer finds a user's older questions |
| `TELEGRAM_POLL_TIMEOUT_S` | `30` | How long one request to Telegram waits for new messages |
| `SESSION_TTL_MIN` | `30` | Minutes the bot remembers questions for follow-ups |
| `USER_DAILY_LIMIT` | `20` | Questions per user in 24 hours |
| `USER_MIN_INTERVAL_S` | `5` | Seconds between two questions from one user |
| `GLOBAL_DAILY_LIMIT` | `300` | Questions from all users in 24 hours. `0` stops all questions |
| `QUERY_LOG_RETENTION_DAYS` | `90` | Days until saved questions are deleted. The consent message shows this number |
| `RAG_TIMEOUT_MS` | `35000` | How long the backend waits for an answer. Keep it a few seconds above `ASK_DEADLINE_S` |

When you run the backend without Docker, it also reads `DB_URL`, `DB_USER`, `DB_PASSWORD` and `RAG_BASE_URL`.

## Search and embeddings (RAG service)

| Setting | Default | Meaning |
|---|---|---|
| `EMBEDDING_API_KEY` | **required** | Gemini API key |
| `EMBEDDING_BASE_URL` | Gemini | Any API that is compatible with OpenAI's |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | If you change it, load the schemes again |
| `EMBEDDING_DIM` | `768` | Numbers per text. Must match the database column |
| `EMBEDDING_TIMEOUT_S`, `EMBEDDING_MAX_RETRIES` | `15`, `2` | Timeout and retries per request |
| `EMBEDDING_MAX_TEXTS_PER_MIN`, `EMBEDDING_MAX_TOKENS_PER_MIN` | `80`, `24000` | Speed limit, set below the free quota |
| `RETRIEVAL_MIN_SCORE` | `0.69` | Below this score the bot says it has no information |
| `RETRIEVAL_ALIAS_BOOST` | `0.15` | Extra score for a scheme named in the question |

## Answers (RAG service)

| Setting | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` | same as `EMBEDDING_API_KEY` | Key for the model that writes answers |
| `LLM_BASE_URL` | Gemini | Any API that is compatible with OpenAI's |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | The model that writes answers |
| `ASK_DEADLINE_S` | `30` | Most seconds for one question, including retries |
| `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES` | `15`, `1` | Timeout and retries per request |
| `LLM_TEMPERATURE`, `LLM_MAX_OUTPUT_TOKENS` | `0`, `700` | Randomness and length of answers |
| `LLM_REASONING_EFFORT` | model default | `minimal`, `low`, `medium` or `high` |
| `LLM_MAX_REQUESTS_PER_MIN`, `LLM_MAX_TOKENS_PER_MIN` | `12`, `200000` | Speed limit, set below the free quota |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

When you run the RAG service without Docker, it also needs `DATABASE_URL`, and it reads `DB_POOL_MAX` (database connections, default `4`) and `EMBEDDING_QUERY_TEMPLATE` (how a question is worded for the embedding model).
