import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

REFERENCE_PATTERNS = [
    # [1] Author, A. (year). Title. Journal, volume(issue), pages.
    r"^\[(\d+)\]\s+(.+)$",
    # 1. Author, A. (year). Title.
    r"^(\d+)\.\s+(.+)$",
    # Author, A., & Author, B. (year). Title...
    r"^([A-Z][a-zA-Z\s\-]+(?:,\s*[A-Z]\.)(?:,\s*&?\s*[A-Z][a-zA-Z\s\-]+(?:,\s*[A-Z]\.)?)*)\s*\((\d{4})\)\.\s*(.+)$",
]

YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")
DOI_PATTERN = re.compile(r"doi[:\s]+10\.\d{4,}/[^\s,]+", re.IGNORECASE)


def extract_references(references_text: str) -> list[dict]:
    """Extract structured citations from references section text."""
    if not references_text:
        return []

    refs = []
    lines = [l.strip() for l in references_text.split("\n") if l.strip()]

    # Try to detect reference boundaries
    ref_blocks = _split_into_references(lines)

    for i, block in enumerate(ref_blocks):
        if not block.strip():
            continue
        parsed = _parse_reference_block(block, i + 1)
        if parsed:
            refs.append(parsed)

    return refs


def _split_into_references(lines: list[str]) -> list[str]:
    """Split text lines into individual reference blocks."""
    blocks = []
    current_block = []

    for line in lines:
        # New reference starts with [N] or N. or looks like an author name
        is_new_ref = (
            re.match(r"^\[\d+\]", line) or
            re.match(r"^\d+\.\s+[A-Z]", line) or
            (re.match(r"^[A-Z][a-z]+,\s+[A-Z]\.", line) and current_block)
        )
        if is_new_ref and current_block:
            blocks.append(" ".join(current_block))
            current_block = []
        current_block.append(line)

    if current_block:
        blocks.append(" ".join(current_block))

    return blocks if blocks else [" ".join(lines)]


def _parse_reference_block(text: str, default_num: int) -> Optional[dict]:
    """Parse a single reference block into structured data."""
    ref = {
        "reference_number": default_num,
        "raw_text": text,
        "title": None,
        "authors": None,
        "publication_year": None,
        "journal_conference": None,
        "doi": None,
        "category": _classify_reference(text),
    }

    # Extract reference number
    num_match = re.match(r"^\[(\d+)\]|^(\d+)\.\s", text)
    if num_match:
        ref["reference_number"] = int(num_match.group(1) or num_match.group(2))

    # Extract year
    year_match = YEAR_PATTERN.search(text)
    if year_match:
        ref["publication_year"] = year_match.group()

    # Extract DOI
    doi_match = DOI_PATTERN.search(text)
    if doi_match:
        ref["doi"] = doi_match.group()

    # Extract title (text in quotes or between period and journal name)
    title_match = re.search(r'"([^"]{10,})"', text)
    if title_match:
        ref["title"] = title_match.group(1)
    else:
        # Try to extract title after year
        year_pos = text.find(ref["publication_year"]) if ref["publication_year"] else -1
        if year_pos > 0:
            after_year = text[year_pos + 6:].strip().lstrip(".)").strip()
            # Title is usually the first sentence after the year
            sentence_end = after_year.find(".")
            if sentence_end > 10:
                ref["title"] = after_year[:sentence_end].strip()

    # Extract authors (text before year)
    if ref["publication_year"]:
        year_pos = text.find(ref["publication_year"])
        before_year = text[:year_pos].strip()
        # Clean up bracket/number prefixes
        before_year = re.sub(r"^\[\d+\]\s*|\d+\.\s*", "", before_year).strip()
        if before_year:
            ref["authors"] = before_year.rstrip("(").strip()

    return ref


def _classify_reference(text: str) -> str:
    """Classify reference type."""
    text_lower = text.lower()
    if any(kw in text_lower for kw in ["proceedings", "conference", "workshop", "symposium", "icml", "nips", "cvpr", "aaai", "acl", "iccv"]):
        return "conference"
    elif any(kw in text_lower for kw in ["journal", "transactions", "letters", "review", "ieee", "acm"]):
        return "journal"
    elif any(kw in text_lower for kw in ["arxiv", "preprint", "technical report"]):
        return "preprint"
    elif any(kw in text_lower for kw in ["book", "publisher", "press", "edition"]):
        return "book"
    elif "http" in text_lower or "www." in text_lower:
        return "web"
    return "other"


def analyze_citation_patterns(citations: list[dict]) -> dict:
    """Analyze citation patterns and statistics."""
    if not citations:
        return {}

    years = [c["publication_year"] for c in citations if c.get("publication_year")]
    categories = [c["category"] for c in citations if c.get("category")]

    year_distribution = {}
    for year in years:
        year_distribution[year] = year_distribution.get(year, 0) + 1

    category_distribution = {}
    for cat in categories:
        category_distribution[cat] = category_distribution.get(cat, 0) + 1

    return {
        "total_references": len(citations),
        "year_distribution": dict(sorted(year_distribution.items())),
        "category_distribution": category_distribution,
        "earliest_citation": min(years) if years else None,
        "latest_citation": max(years) if years else None,
        "has_doi": sum(1 for c in citations if c.get("doi")),
    }
