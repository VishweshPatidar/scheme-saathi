# How it works

This page explains what happens to a question, how answers are kept correct, and what is saved.

## The path of a question

1. **Consent.** Until a user agrees, every message gets the consent question. Nothing is saved or sent to the AI before that. `/delete` works even without consent.
2. **Masking.** 12-digit Aadhaar-like numbers and 10-digit phone numbers are replaced by `[aadhaar]` and `[phone]`.
3. **Limits.** The daily limits are checked (see [Limits](#limits)).
4. **Search.** The RAG service finds the scheme texts that fit the question.
5. **Answer.** Gemini writes an answer from those texts, and the code checks it.
6. **Reply.** The backend adds the sources, any notice that a scheme may be closed, and the "not an official decision" line.
7. **Log.** The masked question, the answer, the sources and the timings are saved.

## Search

Each scheme is cut into small pieces, one per section and FAQ. An embedding model turns every piece into a list of numbers that represents its meaning. A question is turned into numbers the same way, and the closest pieces win.

- A scheme that the question names, such as "PMJJBY" or "जन धन", gets a higher score.
- A follow-up question is searched together with the previous one. If it names a different scheme, the previous question is left out.
- If even the best score is too low, the result is "no information", and the AI model is not called.
- Age and work do not hide schemes. Someone who asks "I'm 72, can I get PMSBY?" should be told about the age limit.

## Answer checks

The model gets numbered texts and strict rules: use only these texts, cite them as `[1]`, copy numbers exactly, write no links, and never promise that someone is eligible. The code then checks the answer:

| Problem | What happens |
|---|---|
| The answer contains a link | The link is removed |
| It cites a text that does not exist | The citation is removed |
| It has a number that is not in the texts | It is flagged in the log, not blocked |
| It is in the wrong language | It is flagged in the log |
| It cites nothing | The best matching scheme is shown as the source |

Age limits are compared by code, not by the model. Source links and dates always come from the scheme files.

## Commands

| Command | What it does |
|---|---|
| `/start` | Welcome message with an example |
| `/lang` | Change the language. `/lang hi` and `/lang en` work too |
| `/profile` | Add, change or delete your age group and work (optional) |
| `/delete` | Delete everything saved about you |
| `/help` | Help |

## Privacy

| Data | Where it goes |
|---|---|
| Telegram ID, language, time of consent | Saved until the user sends `/delete` |
| Age group and work, only if given | Saved, and sent to Google with each question |
| Questions and answers | Saved for 90 days with a code instead of the Telegram ID. Questions are sent to Google |
| The last 3 questions, for follow-ups | Kept in memory for 30 minutes, never written to disk |

On the free plan, Google may use the questions to improve its services. The bot tells users this before they agree.

`/delete` removes the user's data from all tables in one step. It cannot take back questions already sent to Google, and it cannot delete the chat in the user's own Telegram. Program logs contain no user IDs.

The consent text is in [`Messages.java`](../backend/src/main/java/com/schemesaathi/backend/bot/Messages.java). If the bot starts to save or share something new, that text has to change and users have to agree again.

## Limits

By default each user can ask 20 questions in 24 hours, and all users together 300, so the bot stays inside Google's free quota. "24 hours" is a moving window, not a calendar day. Commands and buttons are not limited.

When something fails, the user gets a clear message:

| Situation | Reply |
|---|---|
| A limit is reached | When to try again |
| The AI model fails or is too slow | The official links, without an answer |
| The RAG service or the database is down | "Temporarily unavailable" |

One question may take 30 seconds at most, including retries.

## Known weak spots

- "Which scheme is for me?" is too general. Asking about a topic works: "Which pension scheme can I join?"
- A follow-up on a new topic that names no scheme is still searched together with the previous question.
- With a profile, the answer sometimes sounds too sure, for example "you can get it" before it lists the conditions.
- A user can reset their own question count with `/delete`.
