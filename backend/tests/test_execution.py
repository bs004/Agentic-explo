"""Tests for workflow execution — uses mocked LangGraph executor."""
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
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


@pytest_asyncio.fixture
async def agent_and_workflow(client):
    agent_resp = await client.post("/api/agents/", json={
        "name": "Exec Agent",
        "role": "assistant",
        "system_prompt": "You are helpful.",
        "provider": "openai",
        "model": "gpt-4o-mini",
        "tools": [],
    })
    agent_id = agent_resp.json()["id"]

    wf_resp = await client.post("/api/workflows/", json={
        "name": "Exec Workflow",
        "description": "",
        "nodes": [{"id": "n1", "agent_id": agent_id, "position": {"x": 100, "y": 100}, "data": {}}],
        "edges": [],
    })
    return agent_id, wf_resp.json()["id"]


@pytest.mark.asyncio
async def test_trigger_execution_creates_record(client, agent_and_workflow):
    _, wf_id = agent_and_workflow

    with patch("app.api.executions._run_in_background", new_callable=AsyncMock):
        resp = await client.post("/api/executions/", json={
            "workflow_id": wf_id,
            "input_text": "Hello agent",
        })

    assert resp.status_code == 202
    data = resp.json()
    assert data["workflow_id"] == wf_id
    assert data["status"] == "pending"
    assert data["input_text"] == "Hello agent"


@pytest.mark.asyncio
async def test_list_executions(client, agent_and_workflow):
    _, wf_id = agent_and_workflow

    with patch("app.api.executions._run_in_background", new_callable=AsyncMock):
        await client.post("/api/executions/", json={"workflow_id": wf_id, "input_text": "Test 1"})
        await client.post("/api/executions/", json={"workflow_id": wf_id, "input_text": "Test 2"})

    resp = await client.get("/api/executions/")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_execution_logs_empty_initially(client, agent_and_workflow):
    _, wf_id = agent_and_workflow

    with patch("app.api.executions._run_in_background", new_callable=AsyncMock):
        exec_resp = await client.post("/api/executions/", json={
            "workflow_id": wf_id,
            "input_text": "test",
        })
    exec_id = exec_resp.json()["id"]

    resp = await client.get(f"/api/executions/{exec_id}/logs")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_tools_are_functional():
    """Unit test: calculator tool returns correct result."""
    from app.runtime.tools import calculator
    result = calculator.invoke({"expression": "2 ** 10"})
    assert result == "1024"


@pytest.mark.asyncio
async def test_datetime_tool():
    from app.runtime.tools import get_current_datetime
    result = get_current_datetime.invoke({})
    assert "UTC" in result
    assert "2" in result  # year starts with 2
