"""Cut one verified scheme into small, searchable pieces ("chunks").

One chunk per section, and one per FAQ entry. Each chunk starts with the scheme name, so a piece like
"Rs 6000 per year" still says which scheme it belongs to. Example chunk:

    PM-KISAN (प्रधानमंत्री किसान सम्मान निधि) - Benefits
    ...the benefits text, exactly as in the verified file...

A section longer than MAX_CHUNK_CHARS (about 500 tokens) is split at line breaks into "benefits.1", "benefits.2"...
Smaller pieces match questions more precisely, and the answer can cite the exact part.

The chunk text is copied from the file, never changed: the bot may only say what the verified data says.
The enrolment block is not a chunk; the answer step (Phase 4) reads it from the scheme row instead.
"""

from dataclasses import dataclass

from ingest.scheme_model import Scheme

# About 500 tokens: English text averages roughly 4 characters per token. This only decides where to split;
# the embedding model accepts up to 8192 tokens, so an estimate is safe here.
MAX_CHUNK_CHARS = 2000

# Fixed order, so the same file always gives the same chunks.
SECTION_TITLES = {
    "overview": "Overview",
    "eligibility": "Eligibility",
    "exclusions": "Who is not eligible",
    "benefits": "Benefits",
    "documents": "Documents needed",
    "how_to_apply": "How to apply",
}


@dataclass(frozen=True)
class Chunk:
    scheme_id: str
    section: str  # "benefits", "benefits.2" or "faq_3"; unique per scheme, like the database's UNIQUE key
    content: str  # what is stored and later shown to the answer model
    lang: str = "en"


def _heading(scheme: Scheme, title: str) -> str:
    name = scheme.name.en if scheme.name.hi is None else f"{scheme.name.en} ({scheme.name.hi})"
    return f"{name} - {title}"


def _split_lines(text: str, limit: int) -> list[str]:
    """Group whole lines into parts of at most `limit` characters. A single longer line stays whole."""
    parts: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines():
        if current and size + len(line) + 1 > limit:
            parts.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        parts.append("\n".join(current))
    return parts


def chunk_scheme(scheme: Scheme) -> list[Chunk]:
    chunks: list[Chunk] = []
    for key, title in SECTION_TITLES.items():
        text = getattr(scheme.sections, key)
        if text is None:
            continue  # optional section not in the file
        parts = _split_lines(text, MAX_CHUNK_CHARS)
        if len(parts) == 1:
            chunks.append(Chunk(scheme.id, key, f"{_heading(scheme, title)}\n{parts[0]}"))
        else:
            for n, part in enumerate(parts, start=1):
                heading = _heading(scheme, f"{title} (part {n} of {len(parts)})")
                chunks.append(Chunk(scheme.id, f"{key}.{n}", f"{heading}\n{part}"))
    for n, faq in enumerate(scheme.faq, start=1):
        chunks.append(Chunk(scheme.id, f"faq_{n}", f"{_heading(scheme, 'FAQ')}\nQ: {faq.q}\nA: {faq.a}"))
    return chunks
