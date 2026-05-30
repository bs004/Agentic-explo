"""Agent memory helpers — load/save conversation history from AgentMemory table."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.execution import AgentMemory


async def load_history(db: AsyncSession, agent_id: str) -> list[dict]:
    result = await db.execute(select(AgentMemory).where(AgentMemory.agent_id == agent_id))
    row = result.scalar_one_or_none()
    return row.history if row else []


async def save_history(db: AsyncSession, agent_id: str, history: list[dict]):
    result = await db.execute(select(AgentMemory).where(AgentMemory.agent_id == agent_id))
    row = result.scalar_one_or_none()
    if row:
        row.history = history
    else:
        row = AgentMemory(agent_id=agent_id, history=history)
        db.add(row)
    await db.commit()


async def append_turn(db: AsyncSession, agent_id: str, role: str, content: str, window: int = 20):
    history = await load_history(db, agent_id)
    history.append({"role": role, "content": content})
    # Keep only last `window` turns
    if len(history) > window:
        history = history[-window:]
    await save_history(db, agent_id, history)
