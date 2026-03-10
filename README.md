# Astro Conversational Insight Agent

Multi-turn conversational AI service with **intent-aware RAG** for personalized Vedic & Western astrology insights.

## Architecture

```
User Message → FastAPI /chat → Session Lookup → Intent Classifier
    → [If retrieval needed] → Query Enhancement → ChromaDB Semantic Search → Context Assembly
    → [Always] → LLM Generation (profile + memory + context) → Memory Update → Response
```

**6-Layer Architecture:**
- **API Gateway** — FastAPI + Pydantic v2 validation
- **Intent Classifier** — LLM-based zero-shot classification (decides retrieval vs. direct generation)
- **Conversation Manager** — SQLite-backed sessions, sliding window memory, progressive summarization
- **Retrieval Engine** — ChromaDB + sentence-transformers (all-MiniLM-L6-v2)
- **Personalization Engine** — Kerykeion (Vedic) + Flatlib (Western) birth chart computation
- **LLM Generation** — Multi-provider: Claude / Gemini / OpenAI / Ollama / Stub

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env — set LLM_PROVIDER and API key

# 3. Run
make run
# or: uvicorn src.astro.main:app --reload --port 8000
```

The knowledge base is auto-ingested on first startup.

## Configuration

Edit `.env` to switch LLM providers:

```env
# Switch between providers
LLM_PROVIDER=gemini          # Options: anthropic | gemini | openai | ollama | stub

# Claude
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-5-20250929

# Gemini
GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-2.0-flash
```

## API Usage

### POST /chat
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "abc-123",
    "message": "How will my month be in career?",
    "user_profile": {
      "name": "Ritika",
      "birth_date": "1995-08-20",
      "birth_time": "14:30",
      "birth_place": "Jaipur, India",
      "preferred_language": "hi"
    }
  }'
```

**Response:**
```json
{
  "response": "आपके लिए यह महीना अवसर लेकर आ रहा है...",
  "zodiac": "Leo",
  "moon_sign": "Scorpio",
  "context_used": ["career_guidance", "leo_traits"],
  "retrieval_used": true,
  "intent_detected": "career_guidance",
  "turn_number": 1,
  "confidence": 0.92
}
```

### Other Endpoints
| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Service health check |
| `/session/{id}` | GET | Retrieve session state |
| `/session/{id}` | DELETE | Clear session memory |
| `/profile/{session_id}` | GET | Get computed user profile |

## Intent-Aware Retrieval

Not every message needs RAG. The intent classifier routes each turn:

| Intent | Retrieval? | Example |
|---|---|---|
| `astro_query` | YES | "Which planet affects my love life?" |
| `career_guidance` | YES | "What should I focus on in career?" |
| `meta_conversation` | NO | "Summarize what you told me" |
| `follow_up` | NO | "Tell me more about that" |
| `greeting` | NO | "Hi", "Thanks" |

## Memory Management

- **Sliding window**: Last 10 turns kept in full
- **Progressive summarization**: Older turns compressed via LLM into summary
- **Topic tracking**: Agent knows what topics it already covered (no repetition)
- **Session persistence**: SQLite-backed, survives restarts

## Knowledge Base

Files in `/data/`:
- `zodiac_traits.json` — All 12 zodiac personality profiles
- `planetary_impacts.json` — 9 planets with career/love/health/spiritual impacts
- `vedic_astrology.txt` — Houses, dashas, transits, nakshatras, yogas
- `career_guidance.txt` — Career advice by element and planetary transit
- `love_guidance.txt` — Relationship guidance by sign and planet
- `spiritual_guidance.txt` — Meditation, karma, and spiritual timing
- `nakshatra_mapping.json` — All 27 nakshatras with qualities

## Evaluation

**Case where retrieval HELPED:** "Which planet affects my love life?" → Retrieved Venus/7th house data from corpus → Grounded, factual response.

**Case where retrieval HURT:** "Why are you saying this again?" → Meta-question should use conversation memory only. Naive always-retrieve injects irrelevant planetary data.

```bash
# Run all tests
make test

# Run evaluation scenarios
make eval
```

## Testing

```bash
pytest tests/ -v           # Unit + integration tests
pytest tests/eval/ -v      # Evaluation scenarios
```

## Tech Stack

| Component | Technology |
|---|---|
| API | FastAPI + Pydantic v2 |
| LLM | Claude / Gemini / OpenAI / Ollama (switchable) |
| Vector Store | ChromaDB (persistent, cosine similarity) |
| Embeddings | all-MiniLM-L6-v2 (sentence-transformers) |
| Birth Charts | Kerykeion (Vedic/Sidereal) + Flatlib (Western/Tropical) |
| Session Store | SQLite (dev) / Redis (prod) |
| Language | Hindi/English toggle |
