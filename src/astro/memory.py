"""Conversation memory management with sliding window and progressive summarization."""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import get_settings
from .llm_provider import get_llm_provider

logger = logging.getLogger(__name__)


class SessionStore:
    """SQLite-based session store for conversation memory."""

    def __init__(self):
        settings = get_settings()
        self.db_path = settings.sqlite_db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_profile TEXT,
                messages TEXT,
                conversation_summary TEXT DEFAULT '',
                topics_discussed TEXT DEFAULT '[]',
                turn_count INTEGER DEFAULT 0,
                last_retrieval_context TEXT DEFAULT '[]',
                last_retrieval_query TEXT DEFAULT '',
                last_intent TEXT DEFAULT '',
                language TEXT DEFAULT 'en',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def get_session(self, session_id: str) -> dict | None:
        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        conn.close()
        if not row:
            return None
        return {
            "session_id": row[0],
            "user_profile": json.loads(row[1]) if row[1] else {},
            "messages": json.loads(row[2]) if row[2] else [],
            "conversation_summary": row[3] or "",
            "topics_discussed": json.loads(row[4]) if row[4] else [],
            "turn_count": row[5] or 0,
            "last_retrieval_context": json.loads(row[6]) if row[6] else [],
            "last_retrieval_query": row[7] or "",
            "last_intent": row[8] or "",
            "language": row[9] or "en",
            "created_at": row[10],
            "updated_at": row[11],
        }

    def save_session(self, session: dict):
        conn = sqlite3.connect(self.db_path)
        now = datetime.utcnow().isoformat()
        conn.execute("""
            INSERT OR REPLACE INTO sessions
            (session_id, user_profile, messages, conversation_summary,
             topics_discussed, turn_count, last_retrieval_context,
             last_retrieval_query, last_intent, language, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session["session_id"],
            json.dumps(session.get("user_profile", {})),
            json.dumps(session.get("messages", [])),
            session.get("conversation_summary", ""),
            json.dumps(session.get("topics_discussed", [])),
            session.get("turn_count", 0),
            json.dumps(session.get("last_retrieval_context", [])),
            session.get("last_retrieval_query", ""),
            session.get("last_intent", ""),
            session.get("language", "en"),
            session.get("created_at", now),
            now,
        ))
        conn.commit()
        conn.close()

    def delete_session(self, session_id: str):
        conn = sqlite3.connect(self.db_path)
        conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        conn.commit()
        conn.close()


_store: SessionStore | None = None


def get_store() -> SessionStore:
    global _store
    if _store is None:
        _store = SessionStore()
    return _store


def get_or_create_session(session_id: str, user_profile: dict, language: str = "en") -> dict:
    """Get existing session or create a new one."""
    store = get_store()
    session = store.get_session(session_id)
    if session is None:
        session = {
            "session_id": session_id,
            "user_profile": user_profile,
            "messages": [],
            "conversation_summary": "",
            "topics_discussed": [],
            "turn_count": 0,
            "last_retrieval_context": [],
            "last_retrieval_query": "",
            "last_intent": "",
            "language": language,
            "created_at": datetime.utcnow().isoformat(),
        }
        store.save_session(session)
        logger.info(f"Created new session: {session_id}")
    else:
        # Update profile if provided
        session["user_profile"] = user_profile
        session["language"] = language
    return session


def add_turn(session: dict, user_message: str, assistant_response: str, intent: str, topics: list[str]):
    """Add a conversation turn and manage window size."""
    settings = get_settings()

    session["messages"].append({"role": "user", "content": user_message})
    session["messages"].append({"role": "assistant", "content": assistant_response})
    session["turn_count"] += 1
    session["last_intent"] = intent

    # Update topics discussed
    for topic in topics:
        if topic not in session["topics_discussed"]:
            session["topics_discussed"].append(topic)

    # Keep topics list bounded
    if len(session["topics_discussed"]) > 50:
        session["topics_discussed"] = session["topics_discussed"][-30:]

    get_store().save_session(session)


async def maybe_summarize(session: dict) -> dict:
    """If message window exceeds limit, summarize older messages."""
    settings = get_settings()
    window = settings.memory_window_size * 2  # Each turn = 2 messages (user + assistant)

    if len(session["messages"]) <= window:
        return session

    # Take oldest messages beyond the window to summarize
    to_summarize = session["messages"][: len(session["messages"]) - window]
    session["messages"] = session["messages"][len(session["messages"]) - window:]

    # Build summary text from old messages
    old_text = ""
    for msg in to_summarize:
        old_text += f"{msg['role']}: {msg['content'][:200]}\n"

    # Use LLM to summarize
    existing_summary = session.get("conversation_summary", "")
    summary_prompt = (
        "Summarize this conversation history concisely. "
        "Keep key facts, zodiac info, topics discussed, and important advice given. "
        "Max 200 words."
    )
    if existing_summary:
        summary_input = f"Previous summary: {existing_summary}\n\nNew messages to incorporate:\n{old_text}"
    else:
        summary_input = old_text

    try:
        llm = get_llm_provider()
        new_summary = await llm.generate(summary_prompt, summary_input)
        session["conversation_summary"] = new_summary
        logger.info(f"Summarized {len(to_summarize)} messages for session {session['session_id']}")
    except Exception as e:
        logger.warning(f"Summarization failed: {e}. Keeping truncated window.")
        # Fallback: just keep a simple text summary
        session["conversation_summary"] = existing_summary + "\n" + old_text[:500]

    get_store().save_session(session)
    return session


def get_recent_messages(session: dict, n: int = 6) -> list[dict]:
    """Get last n messages for context."""
    return session["messages"][-n:]
