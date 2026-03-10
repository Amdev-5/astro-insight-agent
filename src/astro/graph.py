"""Core conversation graph — orchestrates intent classification, retrieval, generation, and memory."""

import logging

from .config import get_settings
from .intent import classify_intent
from .llm_provider import get_llm_provider
from .memory import (
    add_turn,
    get_or_create_session,
    get_recent_messages,
    maybe_summarize,
)
from .models import ChatRequest, ChatResponse, IntentResult
from .profile import build_enriched_profile
from .prompts import build_system_prompt
from .retrieval import format_context, retrieve

logger = logging.getLogger(__name__)


async def process_chat(request: ChatRequest) -> ChatResponse:
    """Main chat processing pipeline.

    Flow:
    1. Load/create session
    2. Enrich user profile (compute zodiac)
    3. Classify intent
    4. Conditionally retrieve from knowledge base
    5. Build prompt and generate response
    6. Update memory
    7. Return structured response
    """
    settings = get_settings()

    # 1. Session management
    profile_dict = request.user_profile.model_dump()
    enriched_profile = build_enriched_profile(profile_dict)
    language = request.user_profile.preferred_language or settings.default_language

    session = get_or_create_session(
        session_id=request.session_id,
        user_profile=enriched_profile,
        language=language,
    )

    # 2. Intent classification
    recent = get_recent_messages(session, n=6)
    intent_result: IntentResult = await classify_intent(
        message=request.message,
        recent_messages=recent,
        user_zodiac=enriched_profile.get("sun_sign", ""),
    )
    logger.info(f"Intent: {intent_result.intent} | Retrieval: {intent_result.needs_retrieval}")

    # 3. Conditional retrieval
    retrieved_context = ""
    context_topics: list[str] = []
    retrieval_used = False

    if intent_result.needs_retrieval:
        # Check if we already retrieved for a similar query recently
        last_query = session.get("last_retrieval_query", "")
        if (
            last_query
            and intent_result.retrieval_query
            and _queries_similar(last_query, intent_result.retrieval_query)
            and session.get("last_retrieval_context")
        ):
            # Reuse cached context
            chunks = session["last_retrieval_context"]
            logger.info("Reusing cached retrieval context")
        else:
            # Fresh retrieval
            chunks = retrieve(
                query=intent_result.retrieval_query or request.message,
                zodiac_sign=enriched_profile.get("sun_sign"),
            )
            # Cache for reuse
            session["last_retrieval_context"] = chunks
            session["last_retrieval_query"] = intent_result.retrieval_query

        if chunks:
            retrieved_context, context_topics = format_context(chunks)
            retrieval_used = True
        else:
            logger.info("Retrieval returned no results above threshold")

    # 4. Build prompt and generate
    system_prompt = build_system_prompt(
        user_profile=enriched_profile,
        conversation_summary=session.get("conversation_summary", ""),
        topics_discussed=session.get("topics_discussed", []),
        retrieved_context=retrieved_context,
        language=language,
    )

    llm = get_llm_provider()

    # Build user message with conversation context
    conversation_context = ""
    if recent:
        conversation_context = "Recent conversation:\n"
        for msg in recent[-4:]:
            role = "User" if msg["role"] == "user" else "Astro"
            conversation_context += f"{role}: {msg['content'][:300]}\n"
        conversation_context += "\n"

    full_user_message = f"{conversation_context}User: {request.message}"

    try:
        response_text = await llm.generate(system_prompt, full_user_message)
    except Exception as e:
        logger.error(f"LLM generation failed: {e}")
        response_text = _fallback_response(enriched_profile, language)

    # 5. Update memory
    all_topics = context_topics + [intent_result.intent]
    add_turn(
        session=session,
        user_message=request.message,
        assistant_response=response_text,
        intent=intent_result.intent,
        topics=all_topics,
    )

    # Maybe summarize if window exceeded
    session = await maybe_summarize(session)

    # 6. Build response
    return ChatResponse(
        response=response_text,
        zodiac=enriched_profile.get("sun_sign", "Unknown"),
        moon_sign=enriched_profile.get("moon_sign"),
        context_used=context_topics if retrieval_used else [],
        retrieval_used=retrieval_used,
        intent_detected=intent_result.intent,
        turn_number=session.get("turn_count", 1),
        confidence=intent_result.confidence,
    )


def _queries_similar(q1: str, q2: str) -> bool:
    """Simple heuristic: check if queries share significant words."""
    w1 = set(q1.lower().split())
    w2 = set(q2.lower().split())
    if not w1 or not w2:
        return False
    overlap = len(w1 & w2) / max(len(w1), len(w2))
    return overlap > 0.6


def _fallback_response(profile: dict, language: str) -> str:
    sign = profile.get("sun_sign", "your sign")
    if language == "hi":
        return (
            f"मुझे क्षमा करें, अभी मुझे आपके प्रश्न का उत्तर देने में कठिनाई हो रही है। "
            f"कृपया थोड़ी देर बाद पुनः प्रयास करें। "
            f"एक {sign} के रूप में, धैर्य आपकी शक्ति है।"
        )
    return (
        f"I apologize, I'm having difficulty processing your question right now. "
        f"Please try again in a moment. "
        f"As a {sign}, patience is one of your strengths."
    )
