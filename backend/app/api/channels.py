"""Channel status and configuration endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.agent import Agent

router = APIRouter(prefix="/channels", tags=["channels"])
settings = get_settings()


class ChannelStatus(BaseModel):
    channel: str
    configured: bool
    agent_name: str | None
    agent_id: str | None


@router.get("/status", response_model=list[ChannelStatus])
async def channel_status(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Agent).where(Agent.channel != "none"))
    agents = result.scalars().all()

    channels_found: dict[str, Agent] = {}
    for agent in agents:
        channels_found[agent.channel] = agent

    statuses = []
    for ch in ["telegram", "slack", "whatsapp"]:
        agent = channels_found.get(ch)
        configured = bool(agent)
        if ch == "telegram":
            configured = configured and bool(settings.telegram_bot_token)
        statuses.append(ChannelStatus(
            channel=ch,
            configured=configured,
            agent_name=agent.name if agent else None,
            agent_id=agent.id if agent else None,
        ))
    return statuses


@router.get("/telegram/info")
async def telegram_info():
    token_set = bool(settings.telegram_bot_token)
    return {
        "configured": token_set,
        "instructions": (
            "1. Create a bot via @BotFather on Telegram.\n"
            "2. Copy the API token to TELEGRAM_BOT_TOKEN in your .env file.\n"
            "3. Set an agent's channel to 'telegram' in the Agents page.\n"
            "4. Restart the backend — the bot will start polling automatically."
        ) if not token_set else "Telegram bot token is configured.",
    }
