# Scheme Saathi

**A Telegram bot that answers questions about Indian government schemes in Hindi and English.** It answers only from scheme data that was checked against official websites, and it shows the official source with every answer.

[Website and demo](https://vishweshpatidar.github.io/scheme-saathi/) | [Open the bot in Telegram](https://t.me/SchemeSaathiBot) (it runs on a personal computer, so it is not always online)

![The Scheme Saathi website, with the bot's chat on a phone in front of a marigold](docs/images/website.png)

## Why

Scheme rules are spread over many websites and long PDFs. A normal AI chatbot can explain them in simple words, but it can also invent an amount or an age limit. Scheme Saathi explains in simple words too, but only from verified text. When it has no verified information, it says so.

## What it does

- Covers **19 central government schemes**, such as PM-KISAN, Ayushman Bharat PM-JAY, Atal Pension Yojana and Ujjwala
- Understands questions in Hindi, English and Hinglish, and answers in Hindi or English
- Gives the official link and the date the information was checked
- Remembers the last few questions, so "which documents do I need?" works as a follow-up
- Takes your age group and work into account, if you choose to share them
- Deletes everything it saved about you when you send `/delete`

Example:

> **You:** What are the minimum and maximum amounts I can deposit in a Sukanya Samriddhi account in one year?
>
> **Bot:** In the Sukanya Samriddhi Account Scheme, the minimum deposit is ₹ 250/- and the maximum deposit is ₹ 1.5 Lakh in a financial year [1].
>
> 📚 Sources: [1] Sukanya Samriddhi Account Scheme: nsiindia.gov.in (verified: 08-12-2026)
>
> ⚠️ This is not an official decision. Please verify on the official website before applying.

## How it works

```mermaid
flowchart LR
    U[User in Telegram] <--> B[Backend<br/>Java, Spring Boot]
    B <--> R[RAG service<br/>Python, FastAPI]
    R <--> D[(PostgreSQL<br/>+ pgvector)]
    R <--> G[Google Gemini]
    B <--> D
```

1. The **backend** receives the question, asks new users for consent, applies the daily limits and hides Aadhaar and phone numbers.
2. The **RAG service** finds the scheme texts that fit the question. If nothing fits, the bot says so and the AI model is not asked.
3. **Gemini** writes an answer using only those texts. The code then removes any links the model wrote and flags numbers that are not in the texts.
4. The **backend** adds the official links and the "please verify" line from the data, so the model cannot change them or leave them out.

More detail: [How it works](docs/HOW_IT_WORKS.md).

### How well does it work?

Tested in December 2026 on 60 questions, half in Hindi and half in English:

| Check | Result |
|---|---|
| The right scheme is found first | 100% in both languages |
| Questions outside the data get "no information" | 6 of 6 |
| Answers marked by hand, out of 2 | correctness 1.89, based on the data 1.98, language 1.85 |

This is a small test set, so the bot can still make mistakes.

## Run it yourself

You need:

- [Docker](https://docs.docker.com/get-docker/) with Docker Compose
- A Telegram bot token: send `/newbot` to [@BotFather](https://t.me/BotFather)
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/)

**1. Get the code**

```bash
git clone https://github.com/VishweshPatidar/scheme-saathi.git
cd scheme-saathi
cp .env.example .env
```

**2. Fill in these four lines in `.env`**

| Setting | Value |
|---|---|
| `POSTGRES_PASSWORD` | Any password made of letters and digits |
| `TELEGRAM_BOT_TOKEN` | The token from BotFather |
| `LOG_HMAC_SECRET` | Any random text of at least 32 characters |
| `EMBEDDING_API_KEY` | Your Gemini API key |

**3. Start everything**

```bash
docker compose up -d --build
```

**4. Load the schemes** (once, about 3 minutes)

```bash
docker compose run --rm rag-service python -m ingest.load /data/schemes
```

Now open your bot in Telegram, send `/start` and ask: *PM Kisan kya hai?*

To stop it, run `docker compose down`. If something does not work, look at `docker compose logs backend rag-service`.

## Project structure

| Folder | Contents |
|---|---|
| `backend/` | Telegram bot, consent, limits and database tables (Java 21, Spring Boot) |
| `rag-service/` | Search, answers and the data loader (Python 3.13, FastAPI) |
| `data/schemes/` | The verified scheme data, one JSON file per scheme |
| `eval/` | Test questions and the scripts that measure answer quality |
| `website/` | The project website (React, Vite, Three.js) |
| `docs/` | Documentation |

## Documentation

- [How it works](docs/HOW_IT_WORKS.md): search, answer checks, privacy, limits and known weak spots
- [Development](docs/DEVELOPMENT.md): run the parts separately, test them, and measure answer quality
- [Configuration](docs/CONFIGURATION.md): all settings
- [Writing scheme files](data/schemes/README.md): how to add or update a scheme

## Feedback

Found a wrong answer or an outdated scheme? Please [open an issue](https://github.com/VishweshPatidar/scheme-saathi/issues/new) with the question you asked and, if you can, the official page that shows the correct information.

## Disclaimer

This is a personal project, not a government service. Its answers are not official decisions. Always check the official website before you apply.

## License

The code is available under the [MIT License](LICENSE). The scheme texts in `data/schemes/` come from official government sources, which are listed in each file, and are not covered by this license.
