import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.db.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.analysis import Analysis
from app.models.comparison import Comparison
from app.core.security import get_current_user
from app.services.ai_service import compare_documents
from app.api.routes.documents import _analysis_dict

router = APIRouter(prefix="/api/compare", tags=["Comparison"])
logger = logging.getLogger(__name__)


class CompareRequest(BaseModel):
    document_id_1: int
    document_id_2: int


@router.post("/")
def compare_two_documents(
    request: CompareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare two research documents."""
    if request.document_id_1 == request.document_id_2:
        raise HTTPException(status_code=400, detail="Cannot compare a document with itself")

    doc1 = db.query(Document).filter(
        Document.id == request.document_id_1,
        Document.user_id == current_user.id
    ).first()
    doc2 = db.query(Document).filter(
        Document.id == request.document_id_2,
        Document.user_id == current_user.id
    ).first()

    if not doc1:
        raise HTTPException(status_code=404, detail="Document 1 not found")
    if not doc2:
        raise HTTPException(status_code=404, detail="Document 2 not found")

    if doc1.status != "analyzed" or doc2.status != "analyzed":
        raise HTTPException(
            status_code=400,
            detail="Both documents must be fully analyzed before comparison"
        )

    analysis1 = doc1.analysis
    analysis2 = doc2.analysis

    if not analysis1 or not analysis2:
        raise HTTPException(status_code=400, detail="Analysis data not available for one or both documents")

    a1_dict = _analysis_dict(analysis1)
    a2_dict = _analysis_dict(analysis2)

    comparison_result = compare_documents(
        doc1_analysis=a1_dict,
        doc2_analysis=a2_dict,
        doc1_title=doc1.title or doc1.original_filename,
        doc2_title=doc2.title or doc2.original_filename
    )

    # Save to DB
    comparison = Comparison(
        user_id=current_user.id,
        document_id_1=doc1.id,
        document_id_2=doc2.id,
        comparison_result=comparison_result,
        summary=comparison_result.get("overview_comparison", "")[:2000]
    )
    db.add(comparison)
    db.commit()
    db.refresh(comparison)

    return {
        "comparison_id": comparison.id,
        "document1": {"id": doc1.id, "title": doc1.title or doc1.original_filename},
        "document2": {"id": doc2.id, "title": doc2.title or doc2.original_filename},
        "comparison": comparison_result,
        "created_at": comparison.created_at.isoformat()
    }


@router.get("/history")
def get_comparison_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get comparison history for the current user."""
    comparisons = db.query(Comparison).filter(
        Comparison.user_id == current_user.id
    ).order_by(Comparison.created_at.desc()).limit(20).all()

    result = []
    for c in comparisons:
        doc1 = db.query(Document).filter(Document.id == c.document_id_1).first()
        doc2 = db.query(Document).filter(Document.id == c.document_id_2).first()
        result.append({
            "comparison_id": c.id,
            "document1": {"id": c.document_id_1, "title": doc1.title if doc1 else "Unknown"},
            "document2": {"id": c.document_id_2, "title": doc2.title if doc2 else "Unknown"},
            "summary": c.summary,
            "created_at": c.created_at.isoformat()
        })

    return {"comparisons": result}


@router.get("/{comparison_id}")
def get_comparison(
    comparison_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a specific comparison result."""
    comp = db.query(Comparison).filter(
        Comparison.id == comparison_id,
        Comparison.user_id == current_user.id
    ).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Comparison not found")

    doc1 = db.query(Document).filter(Document.id == comp.document_id_1).first()
    doc2 = db.query(Document).filter(Document.id == comp.document_id_2).first()

    return {
        "comparison_id": comp.id,
        "document1": {"id": comp.document_id_1, "title": doc1.title if doc1 else "Unknown"},
        "document2": {"id": comp.document_id_2, "title": doc2.title if doc2 else "Unknown"},
        "comparison": comp.comparison_result,
        "created_at": comp.created_at.isoformat()
    }
