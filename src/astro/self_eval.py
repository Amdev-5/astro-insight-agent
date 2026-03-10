"""Self-evaluation loop: agent scores its own response quality and retries if too low."""

import logging

from .llm_provider import get_llm_provider

logger = logging.getLogger(__name__)

EVAL_SYSTEM_PROMPT = """You are a quality evaluator for an astrology chatbot. Score the assistant's response on these criteria:

1. **Relevance** (0-1): Does it answer the user's actual question?
2. **Personalization** (0-1): Is it specific to the user's zodiac sign and birth details?
3. **Grounding** (0-1): Is it grounded in astrological knowledge (not generic life advice)?
4. **Coherence** (0-1): Is it well-structured and easy to understand?
5. **No Repetition** (0-1): Does it avoid repeating earlier conversation points?

Return ONLY valid JSON:
{"relevance": 0.0, "personalization": 0.0, "grounding": 0.0, "coherence": 0.0, "no_repetition": 0.0, "overall": 0.0, "feedback": "..."}

The "overall" score is the average of all 5 scores. The "feedback" is a one-line suggestion for improvement."""


async def evaluate_response(
    user_message: str,
    assistant_response: str,
    user_zodiac: str = "",
    topics_discussed: list[str] | None = None,
) -> dict:
    """Evaluate the quality of an assistant response.
    Returns dict with scores and feedback."""
    llm = get_llm_provider()

    eval_input = f"""User's zodiac: {user_zodiac}
Topics already discussed: {', '.join(topics_discussed or [])}

User message: {user_message}

Assistant response: {assistant_response}

Score this response."""

    try:
        result = await llm.generate_structured(EVAL_SYSTEM_PROMPT, eval_input)
        overall = result.get("overall", 0.0)
        logger.info(f"Self-eval score: {overall:.2f} | Feedback: {result.get('feedback', 'N/A')}")
        return result
    except Exception as e:
        logger.warning(f"Self-evaluation failed: {e}")
        return {"overall": 0.0, "feedback": "Evaluation failed"}


async def generate_with_self_eval(
    system_prompt: str,
    user_message: str,
    user_zodiac: str = "",
    topics_discussed: list[str] | None = None,
    min_quality: float = 0.5,
    max_retries: int = 1,
) -> tuple[str, dict]:
    """Generate a response with self-evaluation. Retry if quality is below threshold.

    Returns (response_text, eval_result).
    """
    llm = get_llm_provider()

    for attempt in range(max_retries + 1):
        response = await llm.generate(system_prompt, user_message)

        eval_result = await evaluate_response(
            user_message=user_message,
            assistant_response=response,
            user_zodiac=user_zodiac,
            topics_discussed=topics_discussed,
        )

        score = eval_result.get("overall", 0.0)
        if score >= min_quality or attempt == max_retries:
            if attempt > 0:
                logger.info(f"Self-eval passed after {attempt + 1} attempts (score: {score:.2f})")
            return response, eval_result

        logger.info(
            f"Self-eval below threshold ({score:.2f} < {min_quality}), "
            f"retrying (attempt {attempt + 2}/{max_retries + 1})..."
        )
        # Add feedback to prompt for retry
        feedback = eval_result.get("feedback", "")
        if feedback:
            user_message = f"{user_message}\n\n[INTERNAL: Previous response scored low. Feedback: {feedback}. Please improve.]"

    return response, eval_result
