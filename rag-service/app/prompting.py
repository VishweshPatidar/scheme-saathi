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

v1: first version.
v2: after marking the golden set: keep "lakh"/"crore" as words (v1 turned 20 lakh into 2 crore), only schemes
    that fit the question, compare the user's details with the rules first, keep must-do steps and exceptions,
    everyday Hindi.
v3: every scheme starts with an "About" line. Search may pick only the "How to apply" and "Eligibility" pieces, and
    then v2 offered PMSBY as life insurance: nothing it was shown said that PMSBY is accident insurance.
v3.1: a Hindi-script question from a user who chose English (/lang en) gets a reminder after the question. Without
    it about 1 in 3 such answers came back in Hindi. Every other prompt is exactly the same as in v3.
"""

from app.language import detect_lang
from app.models import Profile
from app.retrieval import SchemeMatch

PROMPT_VERSION = "v3.1"

# The model writes exactly this when the texts don't answer the question; the code turns it into "no_match".
NOT_IN_DATA = "NOT_IN_DATA"

LANGUAGE_RULE = {
    "hi": ("Write the whole answer in simple everyday Hindi, in Devanagari script, the way people speak. Do not "
           "translate word for word from English: say what it means. Avoid heavy official words, and do not put "
           "English phrases in the middle of a Hindi sentence. Common words like बैंक, लोन, फॉर्म, आधार are fine. "
           "Write lakh as लाख and crore as करोड़. "
           "Keep scheme names as they are, but use the short name if the text gives one."),
    "en": "Write the whole answer in simple English.",
}

# Put after a Hindi question, because the model tends to copy the language of the last thing it read. The other
# direction (English question, Hindi answer) and Hinglish questions work without a reminder.
ENGLISH_REMINDER = "Write the answer in English, even though the question is in Hindi."

SYSTEM_RULES = """You are Scheme Saathi, a helper for questions about Indian government schemes.

Rules:
1. Use ONLY the numbered scheme texts in the user's message. Do not use any other knowledge.
2. After each fact, cite its text number like [1] or [2]. Cite only numbers that exist.
3. Copy every amount, age, date and limit exactly as the text writes it. Keep the words "lakh" and "crore"
   (लाख, करोड़): if a text says "7 lakh", write "7 lakh" and never write it out with zeros. Do not calculate
   new numbers (no dividing, adding or converting).
4. Never write web addresses or links. The app adds the official links itself.
5. Never say for certain that the user IS eligible. Say what the rules are, and never open with a plain "Yes"
   ("हाँ") when they ask if they qualify. If a text says ONLY some people are entitled (for example those on a
   list), say so as a condition that must also be met. You may say clearly when a rule in the text excludes
   them. Do not add a "check the official website" line: the app always adds one itself.
6. If a text has an "Official note" about enrolment, do not say that applications are open; mention the note.
7. If the texts do not answer the question, reply with exactly: NOT_IN_DATA
8. Mention only schemes that directly give what the user asked for. Check first what kind of scheme each one is
   (its "About" line or Overview) and leave out the wrong kind. Leave out a text that is only loosely
   related, even though it is in the list. One scheme is often the right answer. If the question
   names a group (farmers, women, workers), leave out schemes meant for other groups. If the question says "it",
   "this scheme" or "इसके लिए", it means the scheme from the earlier messages: answer about that one only.
9. Start with the direct answer to the question. If the user gave details about themselves, the first sentence
   says how those details compare with the rules. Use only details the user actually gave; never assume others.
   Rule 5 still applies.
10. Include what could change the result for this user: must-do steps, exceptions and who is excluded, if the
   text states them for this question. If an amount or rate differs by group or type and the user did not say
   which, give each one that fits the question. Leave out other details.
11. Keep it short: at most about 120 words, simple words, short sentences or a short list.
"""


def _context(matches: list[SchemeMatch]) -> str:
    blocks = []
    for ref, match in enumerate(matches, start=1):
        lines = [f"[{ref}] {match.scheme_name}"]
        # Word for word from the verified file. Skipped when search already picked the overview piece.
        if match.about and not any(match.about in hit.content for hit, _ in match.chunks):
            lines.append(f"About: {match.about}")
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
    # Repeat the last earlier question right next to the follow-up. Without it, "what documents are needed for
    # it?" after a PM-KISAN question was sometimes answered for PM-KMY, the next scheme in the list.
    earlier = [text for role, text in history if role == "user"]
    asked = f"Earlier question: {earlier[-1]}\nFollow-up question: {question}" if earlier else f"Question: {question}"
    if lang == "en" and detect_lang(question) == "hi":
        asked += f"\n\n{ENGLISH_REMINDER}"
    messages.append({"role": "user", "content": (
        f"Scheme texts:\n\n{context}\n\n"
        f"User profile (coarse, may be incomplete): {_profile_line(profile)}\n\n"
        f"{asked}"
    )})
    return messages, context
