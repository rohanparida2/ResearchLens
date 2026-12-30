from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Comparison(Base):
    __tablename__ = "comparisons"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    document_id_1 = Column(Integer, ForeignKey("documents.id"), nullable=False)
    document_id_2 = Column(Integer, ForeignKey("documents.id"), nullable=False)
    comparison_result = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="comparisons")
    document1 = relationship("Document", foreign_keys=[document_id_1])
    document2 = relationship("Document", foreign_keys=[document_id_2])
