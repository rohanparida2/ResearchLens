import logging
import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.report import Report
from app.models.citation import Citation
from app.core.security import get_current_user
from app.core.config import settings
from app.services.report_service import generate_report
from app.api.routes.documents import _analysis_dict, _doc_summary
import uuid

router = APIRouter(prefix="/api/reports", tags=["Reports"])
logger = logging.getLogger(__name__)


@router.post("/{document_id}/generate")
def generate_document_report(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Generate a downloadable PDF analysis report for a document."""
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.status != "analyzed":
        raise HTTPException(status_code=400, detail="Document must be analyzed before generating a report")

    analysis = doc.analysis
    if not analysis:
        raise HTTPException(status_code=400, detail="No analysis found for this document")

    citations = db.query(Citation).filter(Citation.document_id == document_id).all()
    citations_data = [
        {
            "reference_number": c.reference_number,
            "raw_text": c.raw_text,
            "title": c.title,
            "authors": c.authors,
            "publication_year": c.publication_year,
            "doi": c.doi,
            "category": c.category,
        }
        for c in citations
    ]

    # Prepare paths
    user_reports_dir = settings.REPORTS_DIR / str(current_user.id)
    user_reports_dir.mkdir(parents=True, exist_ok=True)
    report_filename = f"report_{document_id}_{uuid.uuid4().hex[:8]}.pdf"
    report_path = str(user_reports_dir / report_filename)

    # Generate
    doc_dict = _doc_summary(doc)
    analysis_dict = _analysis_dict(analysis)

    generate_report(
        document=doc_dict,
        analysis=analysis_dict,
        citations=citations_data,
        report_path=report_path
    )

    # Save to DB
    report_record = Report(
        document_id=document_id,
        user_id=current_user.id,
        report_filename=report_filename,
        report_path=report_path,
        report_type="full_analysis"
    )
    db.add(report_record)
    db.commit()
    db.refresh(report_record)

    return {
        "report_id": report_record.id,
        "filename": report_filename,
        "download_url": f"/api/reports/{report_record.id}/download",
        "created_at": report_record.created_at.isoformat()
    }


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Download a generated PDF report."""
    report = db.query(Report).filter(
        Report.id == report_id,
        Report.user_id == current_user.id
    ).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    if not os.path.exists(report.report_path):
        raise HTTPException(status_code=404, detail="Report file not found. Please regenerate.")

    return FileResponse(
        path=report.report_path,
        filename=report.report_filename,
        media_type="application/pdf"
    )


@router.get("/")
def list_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List all generated reports for the current user."""
    reports = db.query(Report).filter(Report.user_id == current_user.id).order_by(
        Report.created_at.desc()
    ).limit(50).all()

    return {
        "reports": [
            {
                "report_id": r.id,
                "document_id": r.document_id,
                "filename": r.report_filename,
                "report_type": r.report_type,
                "download_url": f"/api/reports/{r.id}/download",
                "created_at": r.created_at.isoformat()
            }
            for r in reports
        ]
    }
