"""Tests for intent classification."""

import pytest
from src.astro.intent import classify_intent


@pytest.mark.asyncio
async def test_classify_intent_returns_result():
    result = await classify_intent("How will my career be this month?", user_zodiac="Leo")
    assert result.intent is not None
    assert isinstance(result.needs_retrieval, bool)
    assert result.confidence >= 0


@pytest.mark.asyncio
async def test_classify_intent_with_context():
    recent = [
        {"role": "user", "content": "Tell me about my career"},
        {"role": "assistant", "content": "Your career looks good..."},
    ]
    result = await classify_intent("Tell me more", recent_messages=recent, user_zodiac="Aries")
    assert result.intent is not None
