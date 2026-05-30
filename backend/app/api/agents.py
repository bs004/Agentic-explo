"""Agent CRUD endpoints with Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.agent import Agent
from app.runtime.tools import TOOL_DESCRIPTIONS

router = APIRouter(prefix="/agents", tags=["agents"])


# --------------------------------------------------------------------------- #
# Schemas                                                                     #
# --------------------------------------------------------------------------- #

class GuardrailsSchema(BaseModel):
    max_response_length: int = 2000
    banned_topics: list[str] = []
    require_citations: bool = False


class AgentCreate(BaseModel):
    name: str
    role: str = "assistant"
    system_prompt: str = "You are a helpful assistant."
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_iterations: int = Field(default=10, ge=1, le=50)
    max_tokens: int = Field(default=2000, ge=100, le=8000)
    tools: list[str] = []
    memory_enabled: bool = True
    memory_window: int = Field(default=10, ge=1, le=100)
    guardrails: dict[str, Any] = {}
    schedule_enabled: bool = False
    schedule_cron: str | None = None
    schedule_input: str | None = None
    channel: str = "none"
    skills: list[str] = []


class AgentUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    system_prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    temperature: float | None = None
    max_iterations: int | None = None
    max_tokens: int | None = None
    tools: list[str] | None = None
    memory_enabled: bool | None = None
    memory_window: int | None = None
    guardrails: dict[str, Any] | None = None
    schedule_enabled: bool | None = None
    schedule_cron: str | None = None
    schedule_input: str | None = None
    channel: str | None = None
    skills: list[str] | None = None


class AgentResponse(BaseModel):
    id: str
    name: str
    role: str
    system_prompt: str
    provider: str
    model: str
    temperature: float
    max_iterations: int
    max_tokens: int
    tools: list[str]
    memory_enabled: bool
    memory_window: int
    guardrails: dict[str, Any]
    schedule_enabled: bool
    schedule_cron: str | None
    schedule_input: str | None
    channel: str
    skills: list[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------- #
# Routes                                                                      #
# --------------------------------------------------------------------------- #

@router.get("/tools")
async def list_available_tools():
    return {"tools": [{"name": k, "description": v} for k, v in TOOL_DESCRIPTIONS.items()]}


@router.get("/", response_model=list[AgentResponse])
async def list_agents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Agent).order_by(Agent.created_at.desc()))
    return result.scalars().all()


@router.post("/", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def create_agent(payload: AgentCreate, db: AsyncSession = Depends(get_db)):
    agent = Agent(
        id=str(uuid.uuid4()),
        **payload.model_dump(),
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    return agent


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: str, db: AsyncSession = Depends(get_db)):
    agent = await _get_or_404(db, agent_id)
    return agent


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(agent_id: str, payload: AgentUpdate, db: AsyncSession = Depends(get_db)):
    agent = await _get_or_404(db, agent_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(agent, field, value)
    agent.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(agent)
    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: str, db: AsyncSession = Depends(get_db)):
    agent = await _get_or_404(db, agent_id)
    await db.delete(agent)
    await db.commit()


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #

async def _get_or_404(db: AsyncSession, agent_id: str) -> Agent:
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent
