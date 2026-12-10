"""The instructions and context we send to the chat model.

The model gets: rules (system message), the last few chat turns, then one user message with the numbered
scheme texts and the question. Example of the context part:

    [1] PM-KISAN (प्रधानमंत्री किसान सम्मान निधि)
    PM-KISAN (...) - Benefits
    ...verified text...

    [2] PM-KMY (...)
    ...

The numbers [1], [2] are the same as `ref` in the response's sources, so a citation like [1] in the answer
points at a source whose URL comes from our verified data.

PROMPT_VERSION goes into every response and query_log row. Change it whenever these rules change, so the
answer eval can compare versions.
"""

from app.models import Profile
from app.retrieval import SchemeMatch

PROMPT_VERSION = "v1"

# The model writes exactly this when the texts don't answer the question; the code turns it into "no_match".
NOT_IN_DATA = "NOT_IN_DATA"

LANGUAGE_RULE = {
    "hi": "Write the whole answer in simple Hindi, in Devanagari script. Keep scheme names as they are.",
    "en": "Write the whole answer in simple English.",
}

SYSTEM_RULES = """You are Scheme Saathi, a helper for questions about Indian government schemes.

Rules:
1. Use ONLY the numbered scheme texts in the user's message. Do not use any other knowledge.
2. After each fact, cite its text number like [1] or [2]. Cite only numbers that exist.
3. Copy every amount, age, date and limit exactly as written in the texts, in digits. Do not calculate
   new numbers (no dividing, adding or converting).
4. Never write web addresses or links. The app adds the official links itself.
5. Never say for certain that the user IS eligible. Say what the rules are. You may say clearly when a rule in
   the text excludes them. Do not add a "check the official website" line: the app always adds one itself.
6. If a text has an "Official note" about enrolment, do not say that applications are open; mention the note.
7. If the texts do not answer the question, reply with exactly: NOT_IN_DATA
8. Keep it short: at most about 120 words, simple words, short sentences or a short list.
"""


def _context(matches: list[SchemeMatch]) -> str:
    blocks = []
    for ref, match in enumerate(matches, start=1):
        lines = [f"[{ref}] {match.scheme_name}"]
        if match.enrolment:
            # The exact official sentence from the verified file, never a paraphrase.
            lines.append(f"Official note: new applications may not be accepted. "
                         f"The official site says: \"{match.enrolment.get('evidence', '')}\"")
        lines.extend(hit.content for hit, _ in match.chunks)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _profile_line(profile: Profile | None) -> str:
    if profile is None:
        return "not given"
    fields = {k: v for k, v in profile.model_dump().items() if v}
    return ", ".join(f"{k}={v}" for k, v in fields.items()) or "not given"


def build_messages(question: str, lang: str, matches: list[SchemeMatch],
                   history: list[tuple[str, str]], profile: Profile | None) -> tuple[list[dict], str]:
    """The chat messages, plus the context text (the answer checks compare numbers against it)."""
    context = _context(matches)
    messages = [{"role": "system", "content": SYSTEM_RULES + "\n" + LANGUAGE_RULE[lang]}]
    # Earlier turns help with follow-ups ("what about its documents?"). At most 3 turns (6 messages).
    for role, text in history[-6:]:
        messages.append({"role": role, "content": text})
    messages.append({"role": "user", "content": (
        f"Scheme texts:\n\n{context}\n\n"
        f"User profile (coarse, may be incomplete): {_profile_line(profile)}\n\n"
        f"Question: {question}"
    )})
    return messages, context
