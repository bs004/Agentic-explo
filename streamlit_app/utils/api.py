"""Thin wrapper around the FastAPI backend REST API."""
from __future__ import annotations

import os
import requests
from typing import Any

BASE_URL = os.getenv("BACKEND_URL", "http://localhost:8000/api")


def _get(path: str, params: dict | None = None) -> Any:
    r = requests.get(f"{BASE_URL}{path}", params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def _post(path: str, body: Any) -> Any:
    r = requests.post(f"{BASE_URL}{path}", json=body, timeout=30)
    r.raise_for_status()
    return r.json()


def _put(path: str, body: Any) -> Any:
    r = requests.put(f"{BASE_URL}{path}", json=body, timeout=15)
    r.raise_for_status()
    return r.json()


def _delete(path: str) -> None:
    r = requests.delete(f"{BASE_URL}{path}", timeout=10)
    r.raise_for_status()


# ── Agents ───────────────────────────────────────────────────────────────────

def list_agents() -> list[dict]:
    return _get("/agents/")

def get_agent(agent_id: str) -> dict:
    return _get(f"/agents/{agent_id}")

def create_agent(payload: dict) -> dict:
    return _post("/agents/", payload)

def update_agent(agent_id: str, payload: dict) -> dict:
    return _put(f"/agents/{agent_id}", payload)

def delete_agent(agent_id: str) -> None:
    _delete(f"/agents/{agent_id}")

def list_tools() -> list[dict]:
    return _get("/agents/tools")["tools"]


# ── Workflows ────────────────────────────────────────────────────────────────

def list_workflows() -> list[dict]:
    return _get("/workflows/")

def get_workflow(workflow_id: str) -> dict:
    return _get(f"/workflows/{workflow_id}")

def create_workflow(payload: dict) -> dict:
    return _post("/workflows/", payload)

def update_workflow(workflow_id: str, payload: dict) -> dict:
    return _put(f"/workflows/{workflow_id}", payload)

def delete_workflow(workflow_id: str) -> None:
    _delete(f"/workflows/{workflow_id}")

def list_templates() -> list[dict]:
    return _get("/workflows/templates")


# ── Executions ───────────────────────────────────────────────────────────────

def list_executions(workflow_id: str | None = None) -> list[dict]:
    params = {"workflow_id": workflow_id} if workflow_id else None
    return _get("/executions/", params=params)

def get_execution(execution_id: str) -> dict:
    return _get(f"/executions/{execution_id}")

def trigger_execution(workflow_id: str, input_text: str) -> dict:
    return _post("/executions/", {"workflow_id": workflow_id, "input_text": input_text})

def get_execution_logs(execution_id: str) -> list[dict]:
    return _get(f"/executions/{execution_id}/logs")


# ── Channels ─────────────────────────────────────────────────────────────────

def channel_status() -> list[dict]:
    return _get("/channels/status")

def telegram_info() -> dict:
    return _get("/channels/telegram/info")


# ── Health ───────────────────────────────────────────────────────────────────

def is_backend_up() -> bool:
    try:
        _get("/../api/health")  # noqa — just checking reachability
    except Exception:
        pass
    try:
        r = requests.get(f"{BASE_URL.removesuffix('/api')}/api/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False
