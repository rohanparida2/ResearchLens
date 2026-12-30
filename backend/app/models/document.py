from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(500), nullable=False)
    original_filename = Column(String(500), nullable=False)
    file_path = Column(String(1000), nullable=False)
    file_size = Column(Float, nullable=True)
    page_count = Column(Integer, nullable=True)
    title = Column(String(1000), nullable=True)
    authors = Column(Text, nullable=True)
    publication_year = Column(String(10), nullable=True)
    abstract = Column(Text, nullable=True)
    status = Column(String(50), default="uploaded")  # uploaded, processing, analyzed, error
    error_message = Column(Text, nullable=True)
    upload_date = Column(DateTime(timezone=True), server_default=func.now())
    analyzed_at = Column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", back_populates="documents")
    sections = relationship("DocumentSection", back_populates="document", cascade="all, delete-orphan")
    analysis = relationship("Analysis", back_populates="document", uselist=False, cascade="all, delete-orphan")
    keywords = relationship("Keyword", back_populates="document", cascade="all, delete-orphan")
    citations = relationship("Citation", back_populates="document", cascade="all, delete-orphan")
    questions = relationship("Question", back_populates="document", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    doc_authors = relationship("Author", back_populates="document", cascade="all, delete-orphan")


class DocumentSection(Base):
    __tablename__ = "document_sections"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    section_name = Column(String(200), nullable=False)
    section_type = Column(String(100), nullable=True)
    content = Column(Text, nullable=True)
    start_page = Column(Integer, nullable=True)
    end_page = Column(Integer, nullable=True)
    order_index = Column(Integer, default=0)

    document = relationship("Document", back_populates="sections")


class Author(Base):
    __tablename__ = "authors"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    name = Column(String(500), nullable=False)
    affiliation = Column(String(500), nullable=True)
    email = Column(String(255), nullable=True)

    document = relationship("Document", back_populates="doc_authors")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    page_number = Column(Integer, nullable=True)
    section_name = Column(String(200), nullable=True)
    embedding_id = Column(String(100), nullable=True)

    document = relationship("Document", back_populates="chunks")


class Keyword(Base):
    __tablename__ = "keywords"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    keyword = Column(String(500), nullable=False)
    frequency = Column(Integer, default=1)
    category = Column(String(100), nullable=True)

    document = relationship("Document", back_populates="keywords")
