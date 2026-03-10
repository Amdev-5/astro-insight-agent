from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    # LLM Provider
    llm_provider: str = Field(default="stub", description="anthropic | gemini | openai | ollama | stub")

    # Anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-5-20250929"

    # Gemini
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    # Vector Store
    chroma_persist_dir: str = "./chroma_data"
    chroma_collection: str = "astro_knowledge"

    # Session
    session_store: str = "sqlite"
    redis_url: str = "redis://localhost:6379"
    sqlite_db_path: str = "./sessions.db"

    # Memory
    memory_window_size: int = 10
    summarize_after_turns: int = 10

    # Retrieval
    retrieval_top_k: int = 5
    retrieval_threshold: float = 0.3

    # App
    default_language: str = "en"
    app_port: int = 8000
    debug: bool = True

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
