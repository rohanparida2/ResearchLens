from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Citation(Base):
    __tablename__ = "citations"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    reference_number = Column(Integer, nullable=True)
    raw_text = Column(Text, nullable=False)
    title = Column(Text, nullable=True)
    authors = Column(Text, nullable=True)
    publication_year = Column(String(10), nullable=True)
    journal_conference = Column(Text, nullable=True)
    doi = Column(String(500), nullable=True)
    category = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("Document", back_populates="citations")
