"""ChromaDB-based retrieval with semantic embeddings."""

import json
import logging
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from .config import get_settings

logger = logging.getLogger(__name__)

_collection = None
_client = None


def _get_embedding_function():
    return SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")


def get_collection():
    global _collection, _client
    if _collection is None:
        settings = get_settings()
        _client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
        _collection = _client.get_or_create_collection(
            name=settings.chroma_collection,
            embedding_function=_get_embedding_function(),
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            f"ChromaDB collection '{settings.chroma_collection}' loaded with {_collection.count()} documents"
        )
    return _collection


def retrieve(
    query: str,
    zodiac_sign: str | None = None,
    top_k: int | None = None,
    threshold: float | None = None,
) -> list[dict]:
    """Retrieve relevant chunks from the knowledge base.

    Returns list of dicts with keys: text, source, topic, score.
    """
    settings = get_settings()
    top_k = top_k or settings.retrieval_top_k
    threshold = threshold or settings.retrieval_threshold

    collection = get_collection()
    if collection.count() == 0:
        logger.warning("ChromaDB collection is empty. Run ingestion first.")
        return []

    where_filter = None
    if zodiac_sign:
        # Try filtered first, fall back to unfiltered
        where_filter = {
            "$or": [
                {"zodiac_sign": zodiac_sign},
                {"zodiac_sign": "general"},
            ]
        }

    try:
        results = collection.query(
            query_texts=[query],
            n_results=top_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception:
        # Fall back to unfiltered if filter fails
        results = collection.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

    chunks = []
    if results and results["documents"] and results["documents"][0]:
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            # ChromaDB cosine distance: 0 = identical, 2 = opposite
            # Convert to similarity: 1 - (distance / 2)
            similarity = 1.0 - (dist / 2.0)
            if similarity >= threshold:
                chunks.append({
                    "text": doc,
                    "source": meta.get("source_file", "unknown"),
                    "topic": meta.get("topic", "general"),
                    "zodiac_sign": meta.get("zodiac_sign", "general"),
                    "score": round(similarity, 3),
                })

    logger.info(f"Retrieved {len(chunks)} chunks (query: {query[:50]}...)")
    return chunks


def format_context(chunks: list[dict]) -> tuple[str, list[str]]:
    """Format retrieved chunks into a context string for the LLM.

    Returns (context_string, list_of_topic_tags).
    """
    if not chunks:
        return "", []

    context_parts = []
    topics = set()
    for chunk in chunks:
        context_parts.append(f"[Source: {chunk['source']} | Topic: {chunk['topic']}]\n{chunk['text']}")
        topics.add(chunk["topic"])

    return "\n\n---\n\n".join(context_parts), list(topics)
