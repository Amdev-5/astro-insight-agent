"""FastAPI application — Astro Conversational Insight Agent."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .graph import process_chat
from .ingest import ingest_all
from .memory import get_store
from .models import ChatRequest, ChatResponse, HealthResponse
from .retrieval import get_collection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: ingest knowledge base if collection is empty."""
    settings = get_settings()
    logger.info(f"Starting Astro Insight Agent | LLM Provider: {settings.llm_provider}")

    try:
        collection = get_collection()
        if collection.count() == 0:
            logger.info("ChromaDB collection is empty — running ingestion...")
            ingest_all()
            logger.info(f"Ingestion complete. Collection size: {collection.count()}")
        else:
            logger.info(f"ChromaDB collection loaded with {collection.count()} documents")
    except Exception as e:
        logger.error(f"Failed to initialize ChromaDB: {e}")

    yield
    logger.info("Shutting down Astro Insight Agent")


app = FastAPI(
    title="Astro Conversational Insight Agent",
    description="Multi-turn conversational AI with RAG for personalized astrology insights",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Main chat endpoint for multi-turn astrology conversations."""
    try:
        return await process_chat(request)
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health", response_model=HealthResponse)
async def health():
    """Health check endpoint."""
    settings = get_settings()
    chroma_status = "unknown"
    try:
        collection = get_collection()
        chroma_status = f"ok ({collection.count()} docs)"
    except Exception as e:
        chroma_status = f"error: {e}"

    return HealthResponse(
        status="healthy",
        llm_provider=settings.llm_provider,
        chroma_status=chroma_status,
        session_store=settings.session_store,
    )


@app.get("/session/{session_id}")
async def get_session(session_id: str):
    """Retrieve session state and history."""
    store = get_store()
    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Clear session memory."""
    store = get_store()
    store.delete_session(session_id)
    return {"status": "deleted", "session_id": session_id}


@app.get("/profile/{session_id}")
async def get_profile(session_id: str):
    """Retrieve computed user profile from session."""
    store = get_store()
    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session.get("user_profile", {})
