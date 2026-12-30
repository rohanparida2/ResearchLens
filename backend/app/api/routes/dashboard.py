import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.db.database import get_db
from app.models.user import User
from app.models.document import Document, Keyword
from app.models.analysis import Analysis
from app.models.rag import Question
from app.models.citation import Citation
from app.models.comparison import Comparison
from app.models.report import Report
from app.core.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])
logger = logging.getLogger(__name__)


@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get comprehensive dashboard statistics."""
    user_id = current_user.id

    docs = db.query(Document).filter(Document.user_id == user_id).all()
    total_docs = len(docs)
    analyzed_docs = sum(1 for d in docs if d.status == "analyzed")
    total_pages = sum(d.page_count or 0 for d in docs)

    keywords = db.query(Keyword).join(Document).filter(Document.user_id == user_id).all()
    keyword_freq = {}
    for kw in keywords:
        keyword_freq[kw.keyword] = keyword_freq.get(kw.keyword, 0) + 1
    top_keywords = sorted(keyword_freq.items(), key=lambda x: -x[1])[:20]

    total_questions = db.query(Question).filter(Question.user_id == user_id).count()
    total_comparisons = db.query(Comparison).filter(Comparison.user_id == user_id).count()
    total_reports = db.query(Report).filter(Report.user_id == user_id).count()

    citations = db.query(Citation).join(Document).filter(Document.user_id == user_id).all()
    total_citations = len(citations)

    year_distribution = {}
    for c in citations:
        if c.publication_year:
            year_distribution[c.publication_year] = year_distribution.get(c.publication_year, 0) + 1

    cat_distribution = {}
    for c in citations:
        if c.category:
            cat_distribution[c.category] = cat_distribution.get(c.category, 0) + 1

    algorithms = []
    datasets = []
    methodologies = []

    for doc in docs:
        if doc.analysis:
            a = doc.analysis
            if a.algorithms_models:
                algorithms.append(a.algorithms_models[:200])
            if a.dataset_info:
                datasets.append(a.dataset_info[:200])
            if a.methodology:
                methodologies.append(a.methodology[:200])

    recent_docs = [
        {
            "id": d.id,
            "title": d.title or d.original_filename,
            "status": d.status,
            "upload_date": d.upload_date.isoformat() if d.upload_date else None,
            "page_count": d.page_count,
        }
        for d in sorted(docs, key=lambda x: x.upload_date or 0, reverse=True)[:5]
    ]

    return {
        "overview": {
            "total_documents": total_docs,
            "analyzed_documents": analyzed_docs,
            "total_pages_analyzed": total_pages,
            "total_questions_asked": total_questions,
            "total_comparisons": total_comparisons,
            "total_reports": total_reports,
            "total_citations": total_citations,
        },
        "top_keywords": [{"keyword": k, "count": v} for k, v in top_keywords],
        "citation_year_distribution": [
            {"year": k, "count": v}
            for k, v in sorted(year_distribution.items())
        ],
        "citation_category_distribution": [
            {"category": k, "count": v}
            for k, v in sorted(cat_distribution.items(), key=lambda x: -x[1])
        ],
        "algorithms_sample": algorithms[:5],
        "datasets_sample": datasets[:5],
        "methodologies_sample": methodologies[:5],
        "recent_documents": recent_docs,
        "document_status_distribution": {
            "uploaded": sum(1 for d in docs if d.status == "uploaded"),
            "processing": sum(1 for d in docs if d.status == "processing"),
            "analyzed": analyzed_docs,
            "error": sum(1 for d in docs if d.status == "error"),
        }
    }
