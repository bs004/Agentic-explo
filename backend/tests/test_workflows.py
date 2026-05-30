"""Tests for workflow CRUD endpoints."""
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


SAMPLE_WORKFLOW = {
    "name": "Test Workflow",
    "description": "A test workflow",
    "nodes": [
        {"id": "n1", "agent_id": "agent-1", "position": {"x": 100, "y": 100}, "data": {"label": "Agent 1"}},
        {"id": "n2", "agent_id": "agent-2", "position": {"x": 400, "y": 100}, "data": {"label": "Agent 2"}},
    ],
    "edges": [
        {"id": "e1", "source": "n1", "target": "n2", "condition": "always", "label": ""},
    ],
}


@pytest.mark.asyncio
async def test_create_workflow(client):
    resp = await client.post("/api/workflows/", json=SAMPLE_WORKFLOW)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test Workflow"
    assert len(data["nodes"]) == 2
    assert len(data["edges"]) == 1


@pytest.mark.asyncio
async def test_list_workflows(client):
    await client.post("/api/workflows/", json=SAMPLE_WORKFLOW)
    await client.post("/api/workflows/", json={**SAMPLE_WORKFLOW, "name": "Second"})
    resp = await client.get("/api/workflows/")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_update_workflow(client):
    create_resp = await client.post("/api/workflows/", json=SAMPLE_WORKFLOW)
    wf_id = create_resp.json()["id"]
    resp = await client.put(f"/api/workflows/{wf_id}", json={"name": "Renamed"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Renamed"


@pytest.mark.asyncio
async def test_delete_workflow(client):
    create_resp = await client.post("/api/workflows/", json=SAMPLE_WORKFLOW)
    wf_id = create_resp.json()["id"]
    del_resp = await client.delete(f"/api/workflows/{wf_id}")
    assert del_resp.status_code == 204
    get_resp = await client.get(f"/api/workflows/{wf_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_workflow_404(client):
    resp = await client.get("/api/workflows/nonexistent-id")
    assert resp.status_code == 404
