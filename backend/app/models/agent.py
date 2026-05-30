import uuid
from datetime import datetime
from typing import Any
from sqlalchemy import String, DateTime, JSON, Boolean, Float, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default="assistant")
    system_prompt: Mapped[str] = mapped_column(Text, default="You are a helpful assistant.")
    provider: Mapped[str] = mapped_column(String, default="openai")
    model: Mapped[str] = mapped_column(String, default="gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_iterations: Mapped[int] = mapped_column(Integer, default=10)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2000)

    # Tools as JSON array of tool names
    tools: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Memory config
    memory_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    memory_window: Mapped[int] = mapped_column(Integer, default=10)

    # Guardrails
    guardrails: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    # Schedule (cron)
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    schedule_cron: Mapped[str | None] = mapped_column(String, nullable=True)
    schedule_input: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Channel binding (telegram, slack, none)
    channel: Mapped[str] = mapped_column(String, default="none")

    # Skills: comma-separated or JSON list of named capability tags
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
