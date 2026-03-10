# Problem Statement and System Design

## Problem Statement
Build a production-grade astrology conversational agent that:
- Handles multi-turn conversations with memory.
- Routes retrieval only when needed (intent-aware RAG).
- Personalizes responses using user birth profile.
- Self-evaluates response quality.
- Produces auditable evaluation artifacts (CSV + summary).
- Exposes an API-first surface for app integration and demos.

## Target Non-Functional Requirements
- Reliability under partial outages (LLM provider hiccups, embedding model download failures).
- Clear observability for latency, retrieval behavior, and quality.
- Shareable evaluation workflow for stakeholders.
- Easy deployment path for both API and demo UI.

## Solution Overview
The implemented design uses a layered architecture:
1. FastAPI boundary (`/chat`, `/health`, `/analytics`, session APIs).
2. Intent classifier to decide retrieval usage.
3. Retrieval engine (Chroma) with thresholded context and caching.
4. Prompt + generation with profile, history, and context.
5. Self-eval loop to retry low-quality generations.
6. Session persistence + analytics.
7. Assessment harness that runs scripted conversations and exports reports.

## Key Design Decisions
- API-first orchestration: all major capabilities available through HTTP endpoints.
- Intent-aware retrieval: avoids unnecessary RAG on greetings/meta/follow-up.
- Offline-safe embedding fallback: if sentence-transformer bootstrap fails, hash embeddings keep system usable.
- Reusable evaluation harness: same core used by CLI and Gradio dashboard.
- Time-delayed evaluation control: explicit sleep between queries for rate-limit safety.

## Assessment Scenario Implemented
- 2 chat histories.
- 5 total queries.
- 10-second sleep between queries.
- Gemini provider for generation and judge scoring.
- CSV output for per-turn and per-conversation scoring.
