from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, JSON, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, unique=True)
    research_title = Column(Text, nullable=True)
    research_problem = Column(Text, nullable=True)
    objectives = Column(Text, nullable=True)
    research_questions = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    methodology_simple = Column(Text, nullable=True)
    dataset_info = Column(Text, nullable=True)
    algorithms_models = Column(Text, nullable=True)
    technologies_tools = Column(Text, nullable=True)
    key_findings = Column(Text, nullable=True)
    results = Column(Text, nullable=True)
    limitations = Column(Text, nullable=True)
    future_work = Column(Text, nullable=True)
    conclusions = Column(Text, nullable=True)
    structured_summary = Column(Text, nullable=True)
    simple_summary = Column(Text, nullable=True)
    technical_summary = Column(Text, nullable=True)
    performance_metrics = Column(JSON, nullable=True)
    research_gaps = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    document = relationship("Document", back_populates="analysis")
    findings = relationship("ResearchFinding", back_populates="analysis", cascade="all, delete-orphan")


class ResearchFinding(Base):
    __tablename__ = "research_findings"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    finding_type = Column(String(100), nullable=False)
    title = Column(String(500), nullable=True)
    content = Column(Text, nullable=False)
    importance_score = Column(Float, default=0.5)
    page_reference = Column(Integer, nullable=True)
    section_reference = Column(String(200), nullable=True)

    analysis = relationship("Analysis", back_populates="findings")
