"""Tests for retrieval layer."""

import pytest
from src.astro.retrieval import retrieve, format_context, get_collection
from src.astro.ingest import ingest_all


@pytest.fixture
def ingested_db():
    """Ingest data before retrieval tests."""
    ingest_all()
    yield


def test_collection_created():
    collection = get_collection()
    assert collection is not None


def test_ingest_populates_collection():
    ingest_all()
    collection = get_collection()
    assert collection.count() > 0


def test_retrieve_returns_results(ingested_db):
    results = retrieve("Leo career guidance")
    assert isinstance(results, list)
    assert len(results) > 0
    assert "text" in results[0]
    assert "score" in results[0]


def test_retrieve_with_zodiac_filter(ingested_db):
    results = retrieve("career advice", zodiac_sign="Leo")
    assert isinstance(results, list)


def test_retrieve_threshold_filtering(ingested_db):
    results = retrieve("completely unrelated nonsense xyz", threshold=0.9)
    # High threshold should filter out low-quality results
    for r in results:
        assert r["score"] >= 0.9


def test_format_context():
    chunks = [
        {"text": "Leo is bold", "source": "zodiac_traits", "topic": "zodiac_traits", "score": 0.8},
        {"text": "Career will improve", "source": "career_guidance", "topic": "career_guidance", "score": 0.7},
    ]
    context, topics = format_context(chunks)
    assert "Leo is bold" in context
    assert "zodiac_traits" in topics
    assert "career_guidance" in topics


def test_format_context_empty():
    context, topics = format_context([])
    assert context == ""
    assert topics == []
