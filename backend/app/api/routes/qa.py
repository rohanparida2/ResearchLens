import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.db.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.rag import Question, Answer
from app.core.security import get_current_user
from app.services.rag_service import search_similar_chunks
from app.services.ai_service import answer_question
import json

router = APIRouter(prefix="/api/qa", tags=["Q&A"])
logger = logging.getLogger(__name__)


class QuestionRequest(BaseModel):
    question: str
    top_k: int = 5


@router.post("/{document_id}/ask")
def ask_question(
    document_id: int,
    request: QuestionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Ask a question about an uploaded research document using RAG."""
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.status != "analyzed":
        raise HTTPException(
            status_code=400,
            detail=f"Document is not yet analyzed (status: {doc.status}). Please wait for analysis to complete."
        )

    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    # Save question
    q = Question(
        document_id=document_id,
        user_id=current_user.id,
        question_text=request.question.strip()
    )
    db.add(q)
    db.flush()

    # Retrieve relevant chunks
    chunks = search_similar_chunks(document_id, request.question, top_k=request.top_k)

    if not chunks:
        answer_data = {
            "answer": "I could not find relevant content in the document to answer this question. The document may not contain this information, or the vector index may not be available.",
            "confidence": "low",
            "sources": [],
            "caveat": "No relevant chunks found in vector store."
        }
    else:
        answer_data = answer_question(
            question=request.question,
            context_chunks=chunks,
            document_title=doc.title or doc.original_filename
        )

    # Save answer
    a = Answer(
        question_id=q.id,
        answer_text=answer_data.get("answer", ""),
        source_chunks=json.dumps([
            {"page": c.get("page_number"), "section": c.get("section_name"), "snippet": c.get("content", "")[:200]}
            for c in chunks[:5]
        ]),
        page_references=json.dumps([s.get("page") for s in answer_data.get("sources", [])]),
        section_references=json.dumps([s.get("section") for s in answer_data.get("sources", [])]),
        confidence_score={"high": 0.9, "medium": 0.6, "low": 0.3}.get(answer_data.get("confidence", "medium"), 0.6),
        model_used="rag+llm"
    )
    db.add(a)
    db.commit()

    return {
        "question": request.question,
        "answer": answer_data.get("answer", ""),
        "confidence": answer_data.get("confidence", "medium"),
        "sources": answer_data.get("sources", []),
        "caveat": answer_data.get("caveat", ""),
        "retrieved_chunks": [
            {
                "page_number": c.get("page_number"),
                "section_name": c.get("section_name"),
                "relevance_score": c.get("relevance_score"),
                "snippet": c.get("content", "")[:300]
            }
            for c in chunks[:5]
        ],
        "question_id": q.id,
        "answer_id": a.id,
    }


@router.get("/{document_id}/history")
def get_qa_history(
    document_id: int,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get Q&A history for a document."""
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.user_id == current_user.id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    questions = db.query(Question).filter(
        Question.document_id == document_id,
        Question.user_id == current_user.id
    ).order_by(Question.asked_at.desc()).offset(skip).limit(limit).all()

    result = []
    for q in questions:
        answers = sorted(q.answers, key=lambda a: a.created_at)
        result.append({
            "question_id": q.id,
            "question": q.question_text,
            "asked_at": q.asked_at.isoformat(),
            "answers": [
                {
                    "answer_id": a.id,
                    "answer": a.answer_text,
                    "confidence": a.confidence_score,
                    "page_references": json.loads(a.page_references) if a.page_references else [],
                    "section_references": json.loads(a.section_references) if a.section_references else [],
                    "created_at": a.created_at.isoformat(),
                }
                for a in answers
            ]
        })

    return {"document_id": document_id, "history": result, "total": len(result)}
