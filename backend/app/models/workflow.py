import uuid
from datetime import datetime
from typing import Any
from sqlalchemy import String, DateTime, JSON, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


class Workflow(Base):
    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    is_template: Mapped[bool] = mapped_column(Boolean, default=False)
    template_name: Mapped[str | None] = mapped_column(String, nullable=True)

    # React Flow compatible node/edge definitions
    # nodes: [{id, agent_id, position: {x, y}, data: {label}}]
    nodes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    # edges: [{id, source, target, condition, label}]
    # condition: "always" | "on_success" | "on_failure" | "on_keyword:<word>"
    edges: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
