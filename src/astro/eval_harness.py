"""Reusable evaluation harness for scripted multi-turn assessments."""

from __future__ import annotations

import asyncio
import csv
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

import httpx

from . import config as config_module
from .ingest import ingest_all
from .llm_provider import get_llm_provider, reset_provider
from .retrieval import get_collection


EVAL_DIMENSIONS = [
    "relevance",
    "personalization",
    "astrological_grounding",
    "coherence",
    "no_repetition",
    "intent_accuracy",
    "retrieval_decision",
    "cultural_sensitivity",
]


@dataclass
class EvalRunConfig:
    scripts_path: Path
    turns_csv: Path
    summary_csv: Path
    markdown_report: Path
    llm_provider: str = "gemini"
    sleep_seconds: int = 10
    api_base_url: str | None = None
    request_timeout_seconds: int = 120


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _prepare_runtime(provider: str):
    os.environ["LLM_PROVIDER"] = provider
    reset_provider()
    config_module.get_settings.cache_clear()


def _ensure_ingested():
    collection = get_collection()
    if collection.count() == 0:
        ingest_all()


async def _evaluate_with_judge(
    user_message: str,
    assistant_response: str,
    user_zodiac: str,
    topics_discussed: list[str],
    expected_intent: str,
    actual_intent: str,
    expected_retrieval: bool,
    retrieval_used: bool,
    context_used: list[str],
) -> dict[str, Any]:
    llm = get_llm_provider()
    eval_prompt = """You are an expert evaluator for an astrology chatbot. Score each dimension from 0.0 to 1.0.

Dimensions:
1. relevance
2. personalization
3. astrological_grounding
4. coherence
5. no_repetition
6. intent_accuracy (1.0 if expected intent == actual intent, else 0.0)
7. retrieval_decision (1.0 if expected retrieval == actual retrieval, else 0.0)
8. cultural_sensitivity

Return ONLY valid JSON with this schema:
{"relevance":0.0,"personalization":0.0,"astrological_grounding":0.0,"coherence":0.0,"no_repetition":0.0,"intent_accuracy":0.0,"retrieval_decision":0.0,"cultural_sensitivity":0.0,"overall":0.0,"feedback":"one line"}"""

    eval_input = f"""User zodiac: {user_zodiac}
Topics discussed: {", ".join(topics_discussed)}
Expected intent: {expected_intent}
Actual intent: {actual_intent}
Expected retrieval: {expected_retrieval}
Actual retrieval: {retrieval_used}
Retrieved context tags: {", ".join(context_used)}

User message: {user_message}
Assistant response: {assistant_response}
"""
    try:
        result = await llm.generate_structured(eval_prompt, eval_input)
    except Exception as e:
        return {"overall": 0.0, "feedback": f"Judge failed: {e}"}

    normalized = {k: _as_float(result.get(k, 0.0)) for k in EVAL_DIMENSIONS}
    normalized["overall"] = round(mean(normalized.values()), 3) if normalized else 0.0
    normalized["feedback"] = str(result.get("feedback", "")).strip()[:220]
    return normalized


def _build_turn_row(
    conversation_name: str,
    session_id: str,
    turn_index: int,
    profile_data: dict[str, Any],
    user_message: str,
    assistant_response: str,
    response_payload: dict[str, Any],
    expected_intent: str,
    expected_retrieval: bool,
    eval_result: dict[str, Any],
    latency_ms: int,
) -> dict[str, Any]:
    actual_intent = str(response_payload.get("intent_detected", ""))
    retrieval_used = _as_bool(response_payload.get("retrieval_used", False))
    context_used = response_payload.get("context_used", []) or []
    if not isinstance(context_used, list):
        context_used = [str(context_used)]

    row = {
        "conversation": conversation_name,
        "session_id": session_id,
        "turn": turn_index,
        "zodiac": response_payload.get("zodiac", "Unknown"),
        "language": profile_data.get("preferred_language", "en"),
        "user_message": user_message[:240],
        "assistant_response": assistant_response[:400],
        "expected_intent": expected_intent,
        "actual_intent": actual_intent,
        "intent_match": int(actual_intent == expected_intent),
        "expected_retrieval": int(expected_retrieval),
        "actual_retrieval": int(retrieval_used),
        "retrieval_match": int(retrieval_used == expected_retrieval),
        "context_used": "|".join(map(str, context_used)),
        "latency_ms": latency_ms,
        "overall_score": _as_float(eval_result.get("overall")),
        "feedback": str(eval_result.get("feedback", "")),
    }

    for key in EVAL_DIMENSIONS:
        row[key] = _as_float(eval_result.get(key, 0.0))

    return row


async def run_assessment(config: EvalRunConfig) -> dict[str, Any]:
    _prepare_runtime(config.llm_provider)
    _ensure_ingested()

    with open(config.scripts_path, encoding="utf-8") as f:
        scripts = json.load(f)

    total_queries = sum(len(s.get("turns", [])) for s in scripts)
    query_counter = 0

    turn_fields = [
        "conversation",
        "session_id",
        "turn",
        "zodiac",
        "language",
        "user_message",
        "assistant_response",
        "expected_intent",
        "actual_intent",
        "intent_match",
        "expected_retrieval",
        "actual_retrieval",
        "retrieval_match",
        "context_used",
        "latency_ms",
        *EVAL_DIMENSIONS,
        "overall_score",
        "feedback",
    ]

    turns: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    run_started = datetime.utcnow().isoformat()

    if config.api_base_url:
        client = httpx.AsyncClient(
            base_url=config.api_base_url.rstrip("/"),
            timeout=config.request_timeout_seconds,
        )
    else:
        from .main import app

        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://inprocess-api",
            timeout=config.request_timeout_seconds,
        )

    try:
        health = await client.get("/health")
        health.raise_for_status()

        with open(config.turns_csv, "w", newline="", encoding="utf-8") as tf:
            writer = csv.DictWriter(tf, fieldnames=turn_fields)
            writer.writeheader()

            for script in scripts:
                name = script["name"]
                session_id = script["session_id"]
                profile = script["user_profile"]
                script_turns = script["turns"]

                # Ensure each evaluation run starts from a clean chat history.
                reset_response = await client.delete(f"/session/{session_id}")
                if reset_response.status_code not in (200, 404):
                    reset_response.raise_for_status()

                scores: list[float] = []
                topics_discussed: list[str] = []

                for idx, turn in enumerate(script_turns, start=1):
                    query_counter += 1
                    message = turn["message"]
                    expected_intent = turn.get("expected_intent", "")
                    expected_retrieval = _as_bool(turn.get("expected_retrieval", True))

                    payload = {
                        "session_id": session_id,
                        "message": message,
                        "user_profile": profile,
                    }
                    start = time.perf_counter()
                    response = await client.post("/chat", json=payload)
                    latency_ms = round((time.perf_counter() - start) * 1000)
                    response.raise_for_status()
                    data = response.json()

                    assistant_response = str(data.get("response", ""))
                    context_used = data.get("context_used", []) or []

                    eval_result = await _evaluate_with_judge(
                        user_message=message,
                        assistant_response=assistant_response,
                        user_zodiac=str(data.get("zodiac", "Unknown")),
                        topics_discussed=topics_discussed,
                        expected_intent=expected_intent,
                        actual_intent=str(data.get("intent_detected", "")),
                        expected_retrieval=expected_retrieval,
                        retrieval_used=_as_bool(data.get("retrieval_used", False)),
                        context_used=context_used if isinstance(context_used, list) else [str(context_used)],
                    )

                    row = _build_turn_row(
                        conversation_name=name,
                        session_id=session_id,
                        turn_index=idx,
                        profile_data=profile,
                        user_message=message,
                        assistant_response=assistant_response,
                        response_payload=data,
                        expected_intent=expected_intent,
                        expected_retrieval=expected_retrieval,
                        eval_result=eval_result,
                        latency_ms=latency_ms,
                    )
                    writer.writerow(row)
                    turns.append(row)
                    scores.append(row["overall_score"])

                    topics_discussed.append(row["actual_intent"])
                    if isinstance(context_used, list):
                        topics_discussed.extend([str(x) for x in context_used])

                    if query_counter < total_queries and config.sleep_seconds > 0:
                        await asyncio.sleep(config.sleep_seconds)

                summaries.append(
                    {
                        "conversation": name,
                        "session_id": session_id,
                        "turns": len(script_turns),
                        "avg_score": round(mean(scores), 3) if scores else 0.0,
                        "min_score": round(min(scores), 3) if scores else 0.0,
                        "max_score": round(max(scores), 3) if scores else 0.0,
                    }
                )
    finally:
        await client.aclose()

    with open(config.summary_csv, "w", newline="", encoding="utf-8") as sf:
        writer = csv.DictWriter(
            sf,
            fieldnames=["conversation", "session_id", "turns", "avg_score", "min_score", "max_score"],
        )
        writer.writeheader()
        for row in summaries:
            writer.writerow(row)

    avg_overall = round(mean([r["overall_score"] for r in turns]), 3) if turns else 0.0
    avg_latency = round(mean([r["latency_ms"] for r in turns]), 0) if turns else 0.0
    intent_accuracy = round(mean([r["intent_match"] for r in turns]), 3) if turns else 0.0
    retrieval_accuracy = round(mean([r["retrieval_match"] for r in turns]), 3) if turns else 0.0

    per_dimension = {
        dim: round(mean([r[dim] for r in turns]), 3) if turns else 0.0 for dim in EVAL_DIMENSIONS
    }

    report = [
        "# Assessment Report",
        "",
        f"- Started UTC: `{run_started}`",
        f"- Completed UTC: `{datetime.utcnow().isoformat()}`",
        f"- Scripts file: `{config.scripts_path}`",
        f"- Provider: `{config.llm_provider}`",
        f"- Sleep seconds between queries: `{config.sleep_seconds}`",
        f"- Total conversations: `{len(summaries)}`",
        f"- Total queries: `{len(turns)}`",
        f"- Avg overall score: `{avg_overall}`",
        f"- Avg latency (ms): `{avg_latency}`",
        f"- Intent accuracy: `{intent_accuracy}`",
        f"- Retrieval decision accuracy: `{retrieval_accuracy}`",
        "",
        "## Dimension Averages",
    ]
    for dim, value in per_dimension.items():
        report.append(f"- {dim}: `{value}`")

    config.markdown_report.write_text("\n".join(report) + "\n", encoding="utf-8")

    return {
        "turns_csv": str(config.turns_csv),
        "summary_csv": str(config.summary_csv),
        "markdown_report": str(config.markdown_report),
        "turn_count": len(turns),
        "conversation_count": len(summaries),
        "avg_overall": avg_overall,
        "avg_latency_ms": avg_latency,
        "intent_accuracy": intent_accuracy,
        "retrieval_accuracy": retrieval_accuracy,
        "dimension_averages": per_dimension,
    }
