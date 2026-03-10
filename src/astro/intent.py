"""Intent-aware classification — decides when to retrieve and when not to."""

import json
import logging

from .llm_provider import get_llm_provider
from .models import IntentResult

logger = logging.getLogger(__name__)

INTENT_SYSTEM_PROMPT = """You are an intent classifier for an astrology chatbot. Classify the user's message into one of these intents:

- astro_query: General astrological question needing knowledge (zodiac traits, planetary effects)
- career_guidance: Career-specific astrological insight
- daily_prediction: Today/this week/this month prediction
- love_guidance: Love and relationship astrological question
- spiritual_guidance: Spiritual, meditation, or karma question
- meta_conversation: Question about the conversation itself ("summarize what you told me", "why are you repeating?")
- follow_up: Continuation of previous topic, no new info needed ("tell me more", "explain that")
- correction: User corrects or updates information ("my birth time is actually 3pm")
- greeting: Casual greeting or thanks ("hi", "thanks")
- profile_update: User provides new birth/profile details

Decide if retrieval from knowledge base is needed:
- YES for: astro_query, career_guidance, daily_prediction, love_guidance, spiritual_guidance
- NO for: meta_conversation, follow_up, correction, greeting, profile_update

If retrieval is needed, write an enhanced search query that includes the user's zodiac sign and specific topic.

Respond ONLY with valid JSON:
{"intent": "...", "needs_retrieval": true/false, "retrieval_query": "...", "confidence": 0.0-1.0}"""


async def classify_intent(
    message: str,
    recent_messages: list[dict] | None = None,
    user_zodiac: str = "",
) -> IntentResult:
    """Classify user intent and decide whether retrieval is needed."""
    llm = get_llm_provider()

    # Build context from recent messages
    context = ""
    if recent_messages:
        last_3 = recent_messages[-3:]
        context = "Recent conversation:\n"
        for msg in last_3:
            role = msg.get("role", "user")
            content = msg.get("content", "")[:200]
            context += f"{role}: {content}\n"

    user_prompt = f"""{context}
User's zodiac sign: {user_zodiac}
Current message: {message}

Classify the intent and decide on retrieval."""

    try:
        result = await llm.generate_structured(INTENT_SYSTEM_PROMPT, user_prompt)
        return IntentResult(**result)
    except Exception as e:
        logger.warning(f"Intent classification failed: {e}. Defaulting to astro_query.")
        return IntentResult(
            intent="astro_query",
            needs_retrieval=True,
            retrieval_query=f"{user_zodiac} {message}",
            confidence=0.3,
        )
