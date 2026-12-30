import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, Query
from sqlalchemy.orm import Session
from datetime import datetime
from app.db.database import get_db, SessionLocal
from app.models.user import User
from app.models.document import Document, DocumentSection, DocumentChunk, Keyword, Author
from app.models.analysis import Analysis, ResearchFinding
from app.models.citation import Citation
from app.core.security import get_current_user
from app.services.file_service import save_upload, delete_document_files
from app.services.pdf_service import extract_document, chunk_text
from app.services.ai_service import analyze_document, get_client
from app.services.rag_service import build_vector_index, delete_vector_index
from app.services.citation_service import extract_references, analyze_citation_patterns
import json

router = APIRouter(prefix="/api/documents", tags=["Documents"])
logger = logging.getLogger(__name__)


async def process_document_background(document_id: int, _unused_db: Session = None):
    """Full processing pipeline — opens its own DB session for background execution."""
    db = SessionLocal()
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        db.close()
        return

    try:
        doc.status = "processing"
        db.commit()

        # 1. Extract document text and sections
        extracted = extract_document(doc.file_path)

        doc.page_count = extracted.page_count
        if not doc.title and extracted.title:
            doc.title = extracted.title[:1000]
        if not doc.authors and extracted.authors:
            doc.authors = extracted.authors
        if not doc.abstract and extracted.abstract:
            doc.abstract = extracted.abstract[:5000]

        # 2. Save sections to DB
        for sec in extracted.sections:
            section = DocumentSection(
                document_id=doc.id,
                section_name=sec.name,
                section_type=sec.section_type,
                content=sec.content[:50000],
                start_page=sec.start_page,
                end_page=sec.end_page,
                order_index=sec.order_index
            )
            db.add(section)

        # 3. AI Analysis
        sections_summary = ", ".join(s.name for s in extracted.sections)
        analysis_data = analyze_document(
            full_text=extracted.full_text,
            title=doc.title or "",
            abstract=doc.abstract or "",
            sections_summary=sections_summary
        )

        # Update doc title/authors from analysis if better
        if analysis_data.get("research_title") and not doc.title:
            doc.title = analysis_data["research_title"][:1000]
        if analysis_data.get("authors") and not doc.authors:
            doc.authors = analysis_data["authors"]

        # 4. Save analysis
        analysis = Analysis(
            document_id=doc.id,
            research_title=analysis_data.get("research_title", "")[:1000] if analysis_data.get("research_title") else None,
            research_problem=analysis_data.get("research_problem"),
            objectives=analysis_data.get("objectives"),
            research_questions=analysis_data.get("research_questions"),
            methodology=analysis_data.get("methodology"),
            methodology_simple=analysis_data.get("methodology_simple"),
            dataset_info=analysis_data.get("dataset_info"),
            algorithms_models=analysis_data.get("algorithms_models"),
            technologies_tools=analysis_data.get("technologies_tools"),
            key_findings=analysis_data.get("key_findings"),
            results=analysis_data.get("results"),
            limitations=analysis_data.get("limitations"),
            future_work=analysis_data.get("future_work"),
            conclusions=analysis_data.get("conclusions"),
            structured_summary=analysis_data.get("structured_summary"),
            simple_summary=analysis_data.get("simple_summary"),
            technical_summary=analysis_data.get("technical_summary"),
            performance_metrics=analysis_data.get("performance_metrics"),
            research_gaps=analysis_data.get("research_gaps"),
        )
        db.add(analysis)
        db.flush()

        # Save research findings
        findings_text = analysis_data.get("key_findings", "")
        if findings_text:
            db.add(ResearchFinding(
                analysis_id=analysis.id,
                finding_type="key_finding",
                title="Key Findings",
                content=findings_text,
                importance_score=0.9
            ))
        if analysis_data.get("limitations"):
            db.add(ResearchFinding(
                analysis_id=analysis.id,
                finding_type="limitation",
                title="Limitations",
                content=analysis_data["limitations"],
                importance_score=0.7
            ))
        if analysis_data.get("future_work"):
            db.add(ResearchFinding(
                analysis_id=analysis.id,
                finding_type="future_work",
                title="Future Work",
                content=analysis_data["future_work"],
                importance_score=0.7
            ))

        # 5. Save keywords
        keywords = analysis_data.get("keywords", [])
        if isinstance(keywords, list):
            for kw in keywords[:30]:
                if kw:
                    db.add(Keyword(document_id=doc.id, keyword=str(kw)))

        # 6. Extract and save citations
        ref_section = next((s for s in extracted.sections if s.section_type == "references"), None)
        if ref_section:
            citations_data = extract_references(ref_section.content)
            for cit in citations_data:
                citation = Citation(
                    document_id=doc.id,
                    reference_number=cit.get("reference_number"),
                    raw_text=cit.get("raw_text", "")[:2000],
                    title=cit.get("title", "")[:500] if cit.get("title") else None,
                    authors=cit.get("authors", "")[:500] if cit.get("authors") else None,
                    publication_year=cit.get("publication_year"),
                    doi=cit.get("doi", "")[:500] if cit.get("doi") else None,
                    category=cit.get("category"),
                )
                db.add(citation)

        # 7. Build RAG chunks and vector index
        chunks = chunk_text(
            pages=extracted.pages,
            sections=extracted.sections
        )
        for chunk in chunks:
            db.add(DocumentChunk(
                document_id=doc.id,
                chunk_index=chunk["chunk_index"],
                content=chunk["content"][:5000],
                page_number=chunk.get("page_number"),
                section_name=chunk.get("section_name"),
            ))

        db.flush()
        build_vector_index(doc.id, chunks)

        doc.status = "analyzed"
        doc.analyzed_at = datetime.utcnow()
        db.commit()
        logger.info(f"Document {doc.id} analysis complete")

    except Exception as e:
        logger.error(f"Error processing document {document_id}: {e}", exc_info=True)
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc:
            doc.status = "error"
            doc.error_message = str(e)[:1000]
            db.commit()
    finally:
        db.close()


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Upload a PDF research document."""
    file_info = await save_upload(file, current_user.id)

    doc = Document(
        user_id=current_user.id,
        filename=file_info["filename"],
        original_filename=file_info["original_filename"],
        file_path=file_info["file_path"],
        file_size=file_info["file_size"],
        status="uploaded",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Process in background (function creates its own session)
    background_tasks.add_task(process_document_background, doc.id)

    return {
        "id": doc.id,
        "filename": doc.original_filename,
        "status": doc.status,
        "message": "Document uploaded. Analysis starting in background."
    }


@router.get("/")
def list_documents(
    skip: int = 0,
    limit: int = 20,
    search: str = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List all documents for the current user."""
    query = db.query(Document).filter(Document.user_id == current_user.id)
    if search:
        query = query.filter(
            Document.title.ilike(f"%{search}%") |
            Document.original_filename.ilike(f"%{search}%") |
            Document.authors.ilike(f"%{search}%")
        )
    total = query.count()
    docs = query.order_by(Document.upload_date.desc()).offset(skip).limit(limit).all()

    return {
        "total": total,
        "documents": [_doc_summary(d) for d in docs]
    }


@router.get("/{document_id}")
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get full document details including analysis."""
    doc = _get_user_doc(document_id, current_user.id, db)
    analysis = doc.analysis
    keywords = [k.keyword for k in doc.keywords]
    sections = [
        {
            "id": s.id, "name": s.section_name, "type": s.section_type,
            "start_page": s.start_page, "end_page": s.end_page,
            "content_preview": s.content[:500] if s.content else ""
        }
        for s in sorted(doc.sections, key=lambda x: x.order_index)
    ]

    return {
        "document": _doc_summary(doc),
        "sections": sections,
        "keywords": keywords,
        "analysis": _analysis_dict(analysis) if analysis else None,
    }


@router.get("/{document_id}/status")
def get_document_status(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = _get_user_doc(document_id, current_user.id, db)
    return {"id": doc.id, "status": doc.status, "error": doc.error_message}


@router.post("/{document_id}/retry", status_code=202)
def retry_document_analysis(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retry analysis for a failed document using the configured AI provider."""
    doc = _get_user_doc(document_id, current_user.id, db)
    if doc.status != "error":
        raise HTTPException(
            status_code=409,
            detail="Only documents with a failed analysis can be retried.",
        )

    try:
        get_client(refresh=True)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    delete_vector_index(doc.id)
    doc.sections.clear()
    doc.analysis = None
    doc.keywords.clear()
    doc.citations.clear()
    doc.chunks.clear()
    doc.doc_authors.clear()
    doc.status = "uploaded"
    doc.error_message = None
    doc.analyzed_at = None
    db.commit()

    background_tasks.add_task(process_document_background, doc.id)
    return {
        "id": doc.id,
        "status": doc.status,
        "message": "Document analysis queued for retry.",
    }


@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = _get_user_doc(document_id, current_user.id, db)
    file_path = doc.file_path
    db.delete(doc)
    db.commit()
    delete_document_files(file_path, document_id)
    return {"message": "Document deleted successfully"}


@router.get("/{document_id}/citations")
def get_citations(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = _get_user_doc(document_id, current_user.id, db)
    citations = [
        {
            "id": c.id,
            "reference_number": c.reference_number,
            "raw_text": c.raw_text,
            "title": c.title,
            "authors": c.authors,
            "publication_year": c.publication_year,
            "doi": c.doi,
            "category": c.category,
        }
        for c in doc.citations
    ]
    patterns = analyze_citation_patterns(citations)
    return {"citations": citations, "patterns": patterns}


@router.get("/{document_id}/sections/{section_id}/content")
def get_section_content(
    document_id: int,
    section_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doc = _get_user_doc(document_id, current_user.id, db)
    section = db.query(DocumentSection).filter(
        DocumentSection.id == section_id,
        DocumentSection.document_id == document_id
    ).first()
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    return {"section": section.section_name, "content": section.content}


# Helper functions
def _get_user_doc(document_id: int, user_id: int, db: Session) -> Document:
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == user_id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _doc_summary(doc: Document) -> dict:
    return {
        "id": doc.id,
        "filename": doc.original_filename,
        "title": doc.title or doc.original_filename,
        "authors": doc.authors,
        "publication_year": doc.publication_year,
        "page_count": doc.page_count,
        "file_size": doc.file_size,
        "status": doc.status,
        "error_message": doc.error_message,
        "upload_date": doc.upload_date.isoformat() if doc.upload_date else None,
        "analyzed_at": doc.analyzed_at.isoformat() if doc.analyzed_at else None,
        "abstract": doc.abstract[:500] if doc.abstract else None,
    }


def _analysis_dict(a: Analysis) -> dict:
    if not a:
        return None
    return {
        "id": a.id,
        "research_title": a.research_title,
        "research_problem": a.research_problem,
        "objectives": a.objectives,
        "research_questions": a.research_questions,
        "methodology": a.methodology,
        "methodology_simple": a.methodology_simple,
        "dataset_info": a.dataset_info,
        "algorithms_models": a.algorithms_models,
        "technologies_tools": a.technologies_tools,
        "key_findings": a.key_findings,
        "results": a.results,
        "limitations": a.limitations,
        "future_work": a.future_work,
        "conclusions": a.conclusions,
        "structured_summary": a.structured_summary,
        "simple_summary": a.simple_summary,
        "technical_summary": a.technical_summary,
        "performance_metrics": a.performance_metrics,
        "research_gaps": a.research_gaps,
        "findings": [
            {"type": f.finding_type, "title": f.title, "content": f.content, "score": f.importance_score}
            for f in a.findings
        ],
    }
