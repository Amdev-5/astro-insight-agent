"""End-to-end chat tests."""

import pytest
from httpx import AsyncClient, ASGITransport
from src.astro.main import app
from src.astro.ingest import ingest_all


@pytest.fixture(autouse=True)
def setup_data():
    ingest_all()
    yield


@pytest.mark.asyncio
async def test_chat_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/chat", json={
            "session_id": "e2e-test-001",
            "message": "How will my career be this month?",
            "user_profile": {
                "name": "Ritika",
                "birth_date": "1995-08-20",
                "birth_time": "14:30",
                "birth_place": "Jaipur, India",
                "preferred_language": "en",
            },
        })
        assert response.status_code == 200
        data = response.json()
        assert "response" in data
        assert data["zodiac"] == "Leo"
        assert "intent_detected" in data
        assert data["turn_number"] >= 1


@pytest.mark.asyncio
async def test_chat_hindi():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/chat", json={
            "session_id": "e2e-hindi-001",
            "message": "मेरा करियर कैसा रहेगा?",
            "user_profile": {
                "name": "Amit",
                "birth_date": "1990-04-05",
                "preferred_language": "hi",
            },
        })
        assert response.status_code == 200
        data = response.json()
        assert data["zodiac"] == "Aries"


@pytest.mark.asyncio
async def test_multi_turn_conversation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        profile = {
            "name": "Sike",
            "birth_date": "1995-08-20",
            "birth_time": "14:30",
            "birth_place": "Delhi, India",
            "preferred_language": "en",
        }

        # Turn 1
        r1 = await client.post("/chat", json={
            "session_id": "multi-turn-001",
            "message": "Which planet affects my love life?",
            "user_profile": profile,
        })
        assert r1.status_code == 200
        assert r1.json()["turn_number"] == 1

        # Turn 2 - follow up
        r2 = await client.post("/chat", json={
            "session_id": "multi-turn-001",
            "message": "Tell me more about that",
            "user_profile": profile,
        })
        assert r2.status_code == 200
        assert r2.json()["turn_number"] == 2

        # Turn 3 - meta question
        r3 = await client.post("/chat", json={
            "session_id": "multi-turn-001",
            "message": "Summarize what you told me so far",
            "user_profile": profile,
        })
        assert r3.status_code == 200
        assert r3.json()["turn_number"] == 3


@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["llm_provider"] == "stub"


@pytest.mark.asyncio
async def test_session_endpoints():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create session via chat
        await client.post("/chat", json={
            "session_id": "session-test-001",
            "message": "Hello",
            "user_profile": {"name": "Test", "birth_date": "2000-01-15"},
        })

        # Get session
        r = await client.get("/session/session-test-001")
        assert r.status_code == 200
        assert r.json()["session_id"] == "session-test-001"

        # Get profile
        r = await client.get("/profile/session-test-001")
        assert r.status_code == 200

        # Delete session
        r = await client.delete("/session/session-test-001")
        assert r.status_code == 200

        # Verify deleted
        r = await client.get("/session/session-test-001")
        assert r.status_code == 404
