"""Checks on the model's answer, run by code before anything reaches the user ("post-checks").

The model is told the rules, but we never just trust it. Each check below either fixes the answer or adds a
warning that goes into the response (and later query_log), so the answer review can see what happened:

    strip_urls        "apply at https://fake.gov.in"  -> link removed, warning "url_removed"
    fix_citations     "[7]" when there are 5 texts     -> removed, warning "citation_removed:7"
    unknown_numbers   "₹5000" not in the given texts   -> warning "number_not_in_context:5000"
    language_mismatch Hindi question, English answer   -> warning "lang_mismatch"

Pure functions (text in, text out), so they are easy to test one by one.
"""

import re

from app.language import devanagari_share

# Full links and bare official domains such as "pmkisan.gov.in/register".
_URL = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:gov|nic)\.in\b\S*)", re.IGNORECASE)
# [1], [2], and lists like [1, 3]
_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# Numbers like 6000, 6,000, 2,00,000, 8.2 and Devanagari digits like ६०००
_NUMBER = re.compile(r"[0-9०-९]+(?:[.,][0-9०-९]+)*")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def strip_urls(text: str) -> tuple[str, int]:
    """Remove every link. The app adds official links from the data; the model must never supply one."""
    cleaned, count = _URL.subn("", text)
    return re.sub(r"[ \t]{2,}", " ", cleaned), count


def fix_citations(text: str, max_ref: int) -> tuple[str, list[int], list[int]]:
    """Drop citations to texts that don't exist. Returns (text, refs kept, refs removed)."""
    kept: list[int] = []
    removed: list[int] = []

    def replace(match: re.Match) -> str:
        good = []
        for part in match.group(1).split(","):
            ref = int(part)
            (good if 1 <= ref <= max_ref else removed).append(ref)
        kept.extend(r for r in good if r not in kept)
        return "".join(f"[{r}]" for r in good)

    return _CITATION.sub(replace, text), kept, removed


def _normalize_number(raw: str) -> str:
    # "6,000" and "6000" are the same number; Devanagari digits become 0-9; a trailing "." is a full stop.
    return raw.translate(_DEVANAGARI_DIGITS).replace(",", "").rstrip(".")


def numbers_in(text: str) -> set[str]:
    return {_normalize_number(n) for n in _NUMBER.findall(text)}


def unknown_numbers(answer: str, allowed_text: str) -> list[str]:
    """Numbers in the answer that appear nowhere in the given texts, question or chat history.

    Single digits are skipped: "3 steps" or "1." in a list are too common to be useful warnings.
    Citation markers are removed first, so [1] is not counted as the number 1.
    """
    allowed = numbers_in(allowed_text)
    found = numbers_in(_CITATION.sub("", answer))
    return sorted(n for n in found if len(n.replace(".", "")) > 1 and n not in allowed)


def language_mismatch(answer: str, lang: str) -> bool:
    share = devanagari_share(answer)
    return share < 0.5 if lang == "hi" else share > 0.3
