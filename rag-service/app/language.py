"""Tell Hindi and English apart by the script the letters are written in.

Devanagari (हिंदी) letters are in the Unicode block U+0900 to U+097F. Example:
    devanagari_share("पीएम किसान kya hai") -> about 0.6 (6 of 10 letters are Devanagari)

The answer's language is normally the user's saved /lang choice, which the backend sends as `lang`. This is used when
`lang` is missing, and to notice a Hindi question that needs an English answer.
"""


def devanagari_share(text: str) -> float:
    """Share of letters (0.0 to 1.0) that are Devanagari. Digits, spaces and punctuation are ignored."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if "ऀ" <= c <= "ॿ") / len(letters)


def detect_lang(text: str) -> str:
    return "hi" if devanagari_share(text) > 0.3 else "en"
