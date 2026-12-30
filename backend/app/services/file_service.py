import os
import uuid
import shutil
import logging
import io
import zipfile
from pathlib import Path
from fastapi import UploadFile, HTTPException
from docx import Document as WordDocument

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = settings.MAX_FILE_SIZE_MB * 1024 * 1024


async def save_upload(file: UploadFile, user_id: int) -> dict:
    """Validate and save a supported research document."""
    original_filename = file.filename or ""
    ext = Path(original_filename).suffix.lower().lstrip(".")
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX or TXT files are supported",
        )

    # Read content
    content = await file.read()
    file_size = len(content)

    if file_size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large ({file_size / 1024 / 1024:.1f} MB). Maximum allowed: {settings.MAX_FILE_SIZE_MB} MB"
        )

    if ext == "pdf":
        if not content.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="File does not appear to be a valid PDF.")
        try:
            pdf = fitz.open(stream=content, filetype="pdf")
            try:
                if pdf.needs_pass:
                    raise HTTPException(status_code=400, detail="Password-protected PDFs are not supported.")
                if not pdf.page_count:
                    raise HTTPException(status_code=400, detail="The PDF contains no pages.")
            finally:
                pdf.close()
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail="The PDF is corrupted or unreadable.") from exc
    if ext == "docx":
        try:
            if not zipfile.is_zipfile(io.BytesIO(content)):
                raise ValueError("Invalid DOCX archive")
            WordDocument(io.BytesIO(content))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="File does not appear to be a valid DOCX document.") from exc
    if ext == "txt":
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="TXT files must use UTF-8 encoding.") from exc

    # Save file
    user_dir = settings.UPLOAD_DIR / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    unique_filename = f"{uuid.uuid4().hex}.{ext}"
    file_path = user_dir / unique_filename

    with open(file_path, "wb") as f:
        f.write(content)

    logger.info(f"Saved upload: {file_path}")
    return {
        "filename": unique_filename,
        "original_filename": original_filename,
        "file_path": str(file_path),
        "file_size": file_size / 1024 / 1024,  # MB
    }


def delete_document_files(file_path: str, document_id: int):
    """Delete document file and associated vector index."""
    from app.services.rag_service import delete_vector_index
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        logger.error(f"Failed to delete file {file_path}: {e}")

    try:
        delete_vector_index(document_id)
    except Exception as e:
        logger.error(f"Failed to delete vector index for doc {document_id}: {e}")
