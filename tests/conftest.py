import os
import pytest

# Force stub provider for tests
os.environ["LLM_PROVIDER"] = "stub"
os.environ["CHROMA_PERSIST_DIR"] = "./test_chroma_data"
os.environ["SQLITE_DB_PATH"] = "./test_sessions.db"


@pytest.fixture(autouse=True)
def clean_test_artifacts():
    """Clean up test artifacts after each test."""
    yield
    import shutil
    for path in ["./test_chroma_data", "./test_sessions.db"]:
        if os.path.exists(path):
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)

    # Reset singletons
    from src.astro import llm_provider, retrieval, memory, config
    llm_provider.reset_provider()
    retrieval._collection = None
    retrieval._client = None
    memory._store = None
    config.get_settings.cache_clear()
