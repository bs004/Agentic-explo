"""Execution trigger + history endpoints."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.execution import Execution, ExecutionLog
from app.models.workflow import Workflow
from app.models.agent import Agent
from app.runtime.executor import executor

router = APIRouter(prefix="/executions", tags=["executions"])


# --------------------------------------------------------------------------- #
# Schemas                                                                     #
# --------------------------------------------------------------------------- #

class ExecutionTrigger(BaseModel):
    workflow_id: str
    input_text: str


class LogResponse(BaseModel):
    id: str
    execution_id: str
    agent_id: str
    agent_name: str
    log_type: str
    content: str
    extra: dict[str, Any]
    tokens_used: int
    created_at: datetime

    class Config:
        from_attributes = True


class ExecutionResponse(BaseModel):
    id: str
    workflow_id: str
    workflow_name: str
    status: str
    trigger: str
    input_text: str
    output_text: str
    total_tokens: int
    total_cost_usd: float
    started_at: datetime
    completed_at: datetime | None

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------- #
# Routes                                                                      #
# --------------------------------------------------------------------------- #

@router.post("/", response_model=ExecutionResponse, status_code=202)
async def trigger_execution(
    payload: ExecutionTrigger,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Workflow).where(Workflow.id == payload.workflow_id))
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    # Load all agents referenced in workflow
    agent_ids = [n.get("agent_id") for n in workflow.nodes if n.get("agent_id")]
    result = await db.execute(select(Agent).where(Agent.id.in_(agent_ids)))
    agents_by_id = {a.id: a for a in result.scalars().all()}

    execution_id = str(uuid.uuid4())
    execution = Execution(
        id=execution_id,
        workflow_id=workflow.id,
        workflow_name=workflow.name,
        status="pending",
        trigger="manual",
        input_text=payload.input_text,
        started_at=datetime.utcnow(),
    )
    db.add(execution)
    await db.commit()
    await db.refresh(execution)

    # Snapshot for background task (avoid passing db session to background)
    wf_snapshot = workflow
    agents_snapshot = agents_by_id

    background_tasks.add_task(
        _run_in_background,
        execution_id=execution_id,
        workflow=wf_snapshot,
        agents_by_id=agents_snapshot,
        input_text=payload.input_text,
    )

    return execution


async def _run_in_background(execution_id: str, workflow, agents_by_id: dict, input_text: str):
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Execution).where(Execution.id == execution_id))
        execution = result.scalar_one_or_none()
        if not execution:
            return

        execution.status = "running"
        await db.commit()

        async def log_cb(**kwargs):
            log = ExecutionLog(**kwargs)
            db.add(log)
            await db.commit()

        try:
            output = await executor.run(
                workflow=workflow,
                agents_by_id=agents_by_id,
                input_text=input_text,
                execution_id=execution_id,
                db_log_callback=log_cb,
            )
            execution.status = "completed"
            execution.output_text = str(output)
        except Exception as e:
            execution.status = "failed"
            execution.output_text = f"Error: {e}"
        finally:
            execution.completed_at = datetime.utcnow()

            # Count total tokens from logs
            logs_result = await db.execute(
                select(ExecutionLog).where(ExecutionLog.execution_id == execution_id)
            )
            logs = logs_result.scalars().all()
            total_tokens = sum(log.tokens_used for log in logs)
            execution.total_tokens = total_tokens
            # Rough cost estimate ($/token, blended input+output rate)
            _COST_PER_TOKEN: dict[str, float] = {
                "gpt-4.1":                   0.000003,
                "gpt-4.1-mini":              0.0000006,
                "gpt-4o":                    0.0000025,
                "gpt-4o-mini":               0.00000015,
                "claude-opus-4-7":           0.0000225,
                "claude-sonnet-4-6":         0.000003,
                "claude-haiku-4-5-20251001": 0.0000008,
            }
            # Determine which model was used (majority agent wins, else gpt-4o-mini rate)
            agent_models = [a.model for a in agents_by_id.values()]
            rate = _COST_PER_TOKEN.get(agent_models[0] if agent_models else "", 0.00000015)
            execution.total_cost_usd = round(total_tokens * rate, 6)

            await db.commit()


@router.get("/", response_model=list[ExecutionResponse])
async def list_executions(
    workflow_id: str | None = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    query = select(Execution).order_by(Execution.started_at.desc()).limit(limit)
    if workflow_id:
        query = query.where(Execution.workflow_id == workflow_id)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{execution_id}", response_model=ExecutionResponse)
async def get_execution(execution_id: str, db: AsyncSession = Depends(get_db)):
    return await _get_exec_or_404(db, execution_id)


@router.get("/{execution_id}/logs", response_model=list[LogResponse])
async def get_execution_logs(execution_id: str, db: AsyncSession = Depends(get_db)):
    await _get_exec_or_404(db, execution_id)
    result = await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.execution_id == execution_id)
        .order_by(ExecutionLog.created_at.asc())
    )
    return result.scalars().all()


@router.delete("/{execution_id}", status_code=204)
async def cancel_execution(execution_id: str, db: AsyncSession = Depends(get_db)):
    execution = await _get_exec_or_404(db, execution_id)
    executor.cancel(execution_id)
    if execution.status == "running":
        execution.status = "failed"
        execution.output_text = "Cancelled by user"
        execution.completed_at = datetime.utcnow()
        await db.commit()


async def _get_exec_or_404(db: AsyncSession, execution_id: str) -> Execution:
    result = await db.execute(select(Execution).where(Execution.id == execution_id))
    ex = result.scalar_one_or_none()
    if not ex:
        raise HTTPException(status_code=404, detail="Execution not found")
    return ex
