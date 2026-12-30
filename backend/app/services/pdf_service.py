try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 preferred import
except ImportError:
    import fitz  # fallback for older versions
import pdfplumber
import re
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from docx import Document as WordDocument

logger = logging.getLogger(__name__)

SECTION_PATTERNS = {
    "abstract": r"^(abstract|summary)\s*$",
    "introduction": r"^(\d+[\.\s]*)?(introduction|background|overview)\s*$",
    "literature_review": r"^(\d+[\.\s]*)?(literature\s*review|related\s*work|prior\s*work|background\s*and\s*related)\s*$",
    "methodology": r"^(\d+[\.\s]*)?(methodology|methods?|approach|proposed\s*(method|approach|framework|model|system))\s*$",
    "dataset": r"^(\d+[\.\s]*)?(dataset|data\s*(collection|description|preparation|preprocessing))\s*$",
    "experiments": r"^(\d+[\.\s]*)?(experiment(s|al\s*(setup|evaluation|results))?|evaluation|implementation)\s*$",
    "results": r"^(\d+[\.\s]*)?(results?|findings?|performance\s*analysis)\s*$",
    "discussion": r"^(\d+[\.\s]*)?(discussion|analysis|interpretation)\s*$",
    "conclusion": r"^(\d+[\.\s]*)?(conclusion(s)?|summary\s*and\s*conclusion|closing\s*remarks)\s*$",
    "future_work": r"^(\d+[\.\s]*)?(future\s*(work|directions?|research)|limitations?\s*and\s*future)\s*$",
    "limitations": r"^(\d+[\.\s]*)?(limitations?|constraints?|challenges)\s*$",
    "references": r"^(\d+[\.\s]*)?(references|bibliography|works\s*cited)\s*$",
    "acknowledgments": r"^(\d+[\.\s]*)?(acknowledgments?|acknowledgements?)\s*$",
    "appendix": r"^(\d+[\.\s]*)?(appendix|appendices)\s*$",
}


@dataclass
class ExtractedSection:
    name: str
    section_type: str
    content: str
    start_page: int
    end_page: int
    order_index: int


@dataclass
class ExtractedDocument:
    full_text: str
    pages: list[dict]
    sections: list[ExtractedSection]
    title: str = ""
    authors: str = ""
    abstract: str = ""
    page_count: int = 0
    metadata: dict = field(default_factory=dict)


def extract_pdf(file_path: str) -> ExtractedDocument:
    """Primary extraction using PyMuPDF with pdfplumber fallback."""
    try:
        extracted = _extract_with_pymupdf(file_path)
    except Exception as e:
        logger.warning(f"PyMuPDF failed: {e}, falling back to pdfplumber")
        extracted = _extract_with_pdfplumber(file_path)

    if not extracted.full_text.strip():
        raise ValueError(
            "No searchable text was found in this PDF. It may be scanned or image-only; "
            "OCR is not currently supported."
        )
    return extracted


def extract_document(file_path: str) -> ExtractedDocument:
    """Extract text from a supported PDF, DOCX, or TXT document."""
    extension = Path(file_path).suffix.lower()
    if extension == ".pdf":
        return extract_pdf(file_path)

    if extension == ".docx":
        document = WordDocument(file_path)
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    elif extension == ".txt":
        text = Path(file_path).read_text(encoding="utf-8-sig")
    else:
        raise ValueError(f"Unsupported document type: {extension}")

    pages = [{"page_number": 1, "text": text, "char_count": len(text)}]
    sections = _detect_sections(pages)
    title, authors, abstract = _extract_header_info(pages, sections)
    return ExtractedDocument(
        full_text=text,
        pages=pages,
        sections=sections,
        title=title,
        authors=authors,
        abstract=abstract,
        page_count=1,
        metadata={},
    )


def _extract_with_pymupdf(file_path: str) -> ExtractedDocument:
    doc = fitz.open(file_path)
    pages = []
    full_text_parts = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        pages.append({
            "page_number": page_num + 1,
            "text": text,
            "char_count": len(text)
        })
        full_text_parts.append(text)

    full_text = "\n".join(full_text_parts)
    meta = doc.metadata or {}
    doc.close()

    sections = _detect_sections(pages)
    title, authors, abstract = _extract_header_info(pages, sections)

    return ExtractedDocument(
        full_text=full_text,
        pages=pages,
        sections=sections,
        title=title,
        authors=authors,
        abstract=abstract,
        page_count=len(pages),
        metadata={
            "pdf_title": meta.get("title", ""),
            "pdf_author": meta.get("author", ""),
            "pdf_subject": meta.get("subject", ""),
            "pdf_creator": meta.get("creator", ""),
        }
    )


def _extract_with_pdfplumber(file_path: str) -> ExtractedDocument:
    pages = []
    full_text_parts = []
    with pdfplumber.open(file_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            pages.append({
                "page_number": page_num + 1,
                "text": text,
                "char_count": len(text)
            })
            full_text_parts.append(text)

    full_text = "\n".join(full_text_parts)
    sections = _detect_sections(pages)
    title, authors, abstract = _extract_header_info(pages, sections)

    return ExtractedDocument(
        full_text=full_text,
        pages=pages,
        sections=sections,
        title=title,
        authors=authors,
        abstract=abstract,
        page_count=len(pages),
        metadata={}
    )


def _detect_sections(pages: list[dict]) -> list[ExtractedSection]:
    """Detect standard academic paper sections."""
    sections = []
    current_section = None
    current_content = []
    current_start_page = 1
    order_index = 0

    def flush_section():
        nonlocal current_section, current_content, current_start_page, order_index
        if current_section and current_content:
            content = "\n".join(current_content).strip()
            if content:
                sections.append(ExtractedSection(
                    name=current_section["name"],
                    section_type=current_section["type"],
                    content=content,
                    start_page=current_start_page,
                    end_page=current_section.get("end_page", current_start_page),
                    order_index=order_index
                ))
                order_index += 1

    for page_data in pages:
        page_num = page_data["page_number"]
        lines = page_data["text"].split("\n")

        for line in lines:
            stripped = line.strip()
            if not stripped:
                current_content.append("")
                continue

            matched_type = _match_section_header(stripped)
            if matched_type:
                flush_section()
                current_section = {"name": stripped, "type": matched_type, "end_page": page_num}
                current_content = []
                current_start_page = page_num
            else:
                if current_section:
                    current_section["end_page"] = page_num
                current_content.append(line)

    flush_section()

    # If no sections found, treat everything as body
    if not sections and pages:
        all_text = "\n".join(p["text"] for p in pages)
        sections.append(ExtractedSection(
            name="Body",
            section_type="body",
            content=all_text,
            start_page=1,
            end_page=len(pages),
            order_index=0
        ))

    return sections


def _match_section_header(line: str) -> Optional[str]:
    """Return section type if line matches a known section header."""
    normalized = line.lower().strip()
    # Remove common numbering
    normalized = re.sub(r"^\d+[\.\s]+", "", normalized).strip()
    for section_type, pattern in SECTION_PATTERNS.items():
        if re.match(pattern, normalized, re.IGNORECASE):
            return section_type
    return None


def _extract_header_info(pages: list[dict], sections: list[ExtractedSection]):
    """Extract title, authors, and abstract from first pages."""
    title = ""
    authors = ""
    abstract = ""

    # Abstract from sections
    for sec in sections:
        if sec.section_type == "abstract":
            abstract = sec.content[:2000]
            break

    # Title: largest text on first page heuristic — use first non-empty lines
    if pages:
        first_page_lines = [l.strip() for l in pages[0]["text"].split("\n") if l.strip()]
        if first_page_lines:
            # Title is usually the first prominent line(s)
            title_lines = []
            for line in first_page_lines[:5]:
                if len(line) > 10 and not re.match(r"^(proceedings|journal|conference|vol\.|doi:)", line, re.I):
                    title_lines.append(line)
                    if len(" ".join(title_lines)) > 50:
                        break
            title = " ".join(title_lines)

        # Authors: typically after title, before abstract
        author_candidates = []
        for line in first_page_lines[1:15]:
            if re.match(r"^(abstract|introduction|\d+\.)", line, re.I):
                break
            if re.match(r"^[A-Z][a-zA-Z\s\.,\-]+$", line) and 3 < len(line) < 200:
                author_candidates.append(line)
        authors = "; ".join(author_candidates[:5])

    return title, authors, abstract


def chunk_text(
    pages: list[dict],
    sections: list[ExtractedSection],
    chunk_size: int = 800,
    chunk_overlap: int = 100
) -> list[dict]:
    """Chunk text for embedding, preserving page and section context."""
    chunks = []
    chunk_index = 0

    for section in sections:
        words = section.content.split()
        if not words:
            continue

        i = 0
        while i < len(words):
            chunk_words = words[i:i + chunk_size]
            chunk_text_str = " ".join(chunk_words)
            chunks.append({
                "chunk_index": chunk_index,
                "content": chunk_text_str,
                "page_number": section.start_page,
                "section_name": section.name,
                "section_type": section.section_type,
            })
            chunk_index += 1
            i += chunk_size - chunk_overlap

    return chunks
