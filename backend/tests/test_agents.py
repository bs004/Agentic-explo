"""Tests for agent CRUD endpoints."""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.core.database import get_db, Base

TEST_DB = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(TEST_DB)
TestSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client():
    async def override_get_db():
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


SAMPLE_AGENT = {
    "name": "Test Agent",
    "role": "assistant",
    "system_prompt": "You are a test agent.",
    "provider": "openai",
    "model": "gpt-4o-mini",
    "tools": ["calculator"],
    "memory_enabled": True,
}


@pytest.mark.asyncio
async def test_create_agent(client):
    resp = await client.post("/api/agents/", json=SAMPLE_AGENT)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test Agent"
    assert "id" in data
    assert data["tools"] == ["calculator"]


@pytest.mark.asyncio
async def test_list_agents(client):
    await client.post("/api/agents/", json=SAMPLE_AGENT)
    await client.post("/api/agents/", json={**SAMPLE_AGENT, "name": "Second Agent"})
    resp = await client.get("/api/agents/")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_get_agent(client):
    create_resp = await client.post("/api/agents/", json=SAMPLE_AGENT)
    agent_id = create_resp.json()["id"]
    resp = await client.get(f"/api/agents/{agent_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == agent_id


@pytest.mark.asyncio
async def test_update_agent(client):
    create_resp = await client.post("/api/agents/", json=SAMPLE_AGENT)
    agent_id = create_resp.json()["id"]
    resp = await client.put(f"/api/agents/{agent_id}", json={"name": "Updated Name"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Updated Name"


@pytest.mark.asyncio
async def test_delete_agent(client):
    create_resp = await client.post("/api/agents/", json=SAMPLE_AGENT)
    agent_id = create_resp.json()["id"]
    del_resp = await client.delete(f"/api/agents/{agent_id}")
    assert del_resp.status_code == 204
    get_resp = await client.get(f"/api/agents/{agent_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_list_tools(client):
    resp = await client.get("/api/agents/tools")
    assert resp.status_code == 200
    tools = resp.json()["tools"]
    assert any(t["name"] == "web_search" for t in tools)
    assert any(t["name"] == "calculator" for t in tools)
