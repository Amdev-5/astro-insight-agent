"""Tests for memory management."""

import pytest
from src.astro.memory import get_or_create_session, add_turn, get_recent_messages, maybe_summarize


@pytest.fixture
def sample_session():
    return get_or_create_session(
        session_id="test-001",
        user_profile={"name": "Test", "sun_sign": "Leo", "birth_date": "1995-08-20"},
        language="en",
    )


def test_create_session(sample_session):
    assert sample_session["session_id"] == "test-001"
    assert sample_session["turn_count"] == 0
    assert sample_session["messages"] == []


def test_get_existing_session(sample_session):
    session2 = get_or_create_session("test-001", {"name": "Test"}, "en")
    assert session2["session_id"] == "test-001"


def test_add_turn(sample_session):
    add_turn(sample_session, "Hello", "Hi there!", "greeting", ["greeting"])
    assert sample_session["turn_count"] == 1
    assert len(sample_session["messages"]) == 2
    assert "greeting" in sample_session["topics_discussed"]


def test_recent_messages(sample_session):
    for i in range(5):
        add_turn(sample_session, f"Q{i}", f"A{i}", "astro_query", [f"topic_{i}"])
    recent = get_recent_messages(sample_session, n=4)
    assert len(recent) == 4


@pytest.mark.asyncio
async def test_summarize_triggers_on_overflow():
    session = get_or_create_session("test-overflow", {"name": "Test"}, "en")
    # Add 12 turns (24 messages, exceeds window of 20)
    for i in range(12):
        add_turn(session, f"Question {i}", f"Answer {i}", "astro_query", [f"topic_{i}"])

    session = await maybe_summarize(session)
    # After summarization, messages should be trimmed
    assert len(session["messages"]) <= 20


def test_topics_tracking(sample_session):
    add_turn(sample_session, "career?", "good", "career_guidance", ["career_guidance", "leo_traits"])
    add_turn(sample_session, "love?", "good", "love_guidance", ["love_guidance"])
    assert "career_guidance" in sample_session["topics_discussed"]
    assert "love_guidance" in sample_session["topics_discussed"]
    assert "leo_traits" in sample_session["topics_discussed"]
