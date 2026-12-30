import os
import json
import logging
import numpy as np
import faiss
from pathlib import Path
from typing import Optional
from sentence_transformers import SentenceTransformer
from app.core.config import settings

logger = logging.getLogger(__name__)

_model: Optional[SentenceTransformer] = None


def get_embedding_model() -> SentenceTransformer:
    global _model
    if _model is None:
        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def generate_embeddings(texts: list[str]) -> np.ndarray:
    """Generate embeddings for a list of texts."""
    model = get_embedding_model()
    embeddings = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
    return embeddings.astype(np.float32)


def build_vector_index(document_id: int, chunks: list[dict]) -> str:
    """Build and save a FAISS index for a document's chunks."""
    index_dir = settings.VECTOR_STORE_DIR / str(document_id)
    index_dir.mkdir(parents=True, exist_ok=True)

    texts = [chunk["content"] for chunk in chunks]
    embeddings = generate_embeddings(texts)

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)  # Inner product = cosine similarity on normalized vectors
    index.add(embeddings)

    index_path = index_dir / "index.faiss"
    metadata_path = index_dir / "metadata.json"

    faiss.write_index(index, str(index_path))

    # Store chunk metadata (without full content to save space)
    metadata = [
        {
            "chunk_index": c.get("chunk_index", i),
            "page_number": c.get("page_number"),
            "section_name": c.get("section_name", ""),
            "section_type": c.get("section_type", ""),
            "content": c["content"]
        }
        for i, c in enumerate(chunks)
    ]
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False)

    logger.info(f"Built FAISS index for document {document_id}: {len(chunks)} chunks")
    return str(index_path)


def search_similar_chunks(document_id: int, query: str, top_k: int = None) -> list[dict]:
    """Retrieve the most relevant chunks for a query."""
    if top_k is None:
        top_k = settings.TOP_K_RESULTS

    index_dir = settings.VECTOR_STORE_DIR / str(document_id)
    index_path = index_dir / "index.faiss"
    metadata_path = index_dir / "metadata.json"

    if not index_path.exists() or not metadata_path.exists():
        logger.warning(f"No vector index found for document {document_id}")
        return []

    index = faiss.read_index(str(index_path))
    with open(metadata_path, "r", encoding="utf-8") as f:
        metadata = json.load(f)

    query_embedding = generate_embeddings([query])
    scores, indices = index.search(query_embedding, min(top_k, len(metadata)))

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(metadata):
            continue
        chunk = metadata[idx].copy()
        chunk["relevance_score"] = float(score)
        results.append(chunk)

    return results


def delete_vector_index(document_id: int):
    """Delete FAISS index files for a document."""
    import shutil
    index_dir = settings.VECTOR_STORE_DIR / str(document_id)
    if index_dir.exists():
        shutil.rmtree(index_dir)
        logger.info(f"Deleted vector index for document {document_id}")
