"""Telegram bot channel integration.

The bot is started as a background task alongside FastAPI.
When a user sends a message, it is routed to the agent whose channel == "telegram".
Workflow execution happens async; the result is sent back to the user.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Lazy import to avoid circular dependency at module load time
_app_instance: Application | None = None


async def _get_telegram_agent(db):
    """Find the first agent configured for the Telegram channel."""
    from sqlalchemy import select
    from app.models.agent import Agent
    result = await db.execute(select(Agent).where(Agent.channel == "telegram").limit(1))
    return result.scalar_one_or_none()


async def _find_agent_workflow(db, agent_id: str):
    """Find a workflow that contains this agent as its first node."""
    from sqlalchemy import select
    from app.models.workflow import Workflow
    result = await db.execute(select(Workflow))
    workflows = result.scalars().all()
    for wf in workflows:
        if wf.nodes and wf.nodes[0].get("agent_id") == agent_id:
            return wf
    return None


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Hello! I'm an AI agent. Send me a message and I'll help you out."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text or ""
    chat_id = update.effective_chat.id

    await update.message.reply_text("Processing your request… ⏳")

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.agent import Agent
        from app.runtime.executor import executor
        from app.models.execution import Execution, ExecutionLog
        from sqlalchemy import select
        import uuid

        async with AsyncSessionLocal() as db:
            agent = await _get_telegram_agent(db)
            if not agent:
                await context.bot.send_message(
                    chat_id, "No Telegram-connected agent configured. Please set one up in the platform."
                )
                return

            workflow = await _find_agent_workflow(db, agent.id)
            if not workflow:
                # Run the single agent directly without a workflow
                from app.runtime.executor import build_graph
                from langgraph.graph import StateGraph, END
                from langchain_core.messages import HumanMessage

                # Create a minimal single-node workflow object
                class _FakeWorkflow:
                    id = "telegram-direct"
                    nodes = [{"id": "tg_node", "agent_id": agent.id}]
                    edges = []

                workflow = _FakeWorkflow()

            # Build agent map
            result = await db.execute(
                select(Agent).where(Agent.id.in_(
                    [n.get("agent_id") for n in workflow.nodes if n.get("agent_id")]
                ))
            )
            agents_by_id = {a.id: a for a in result.scalars().all()}

            # Create execution record
            execution_id = str(uuid.uuid4())
            execution = Execution(
                id=execution_id,
                workflow_id=workflow.id,
                workflow_name=getattr(workflow, "name", "telegram"),
                status="running",
                trigger="telegram",
                input_text=user_text,
                started_at=datetime.utcnow(),
            )
            db.add(execution)
            await db.commit()

            async def log_cb(**kwargs):
                log = ExecutionLog(**kwargs)
                db.add(log)
                await db.commit()

            output = await executor.run(
                workflow=workflow,
                agents_by_id=agents_by_id,
                input_text=user_text,
                execution_id=execution_id,
                db_log_callback=log_cb,
            )

            execution.status = "completed"
            execution.output_text = str(output)
            execution.completed_at = datetime.utcnow()
            await db.commit()

        # Send response back to Telegram user
        # Telegram max message length is 4096 chars
        response_text = str(output)
        for chunk in _split_message(response_text, 4000):
            await context.bot.send_message(chat_id, chunk)

    except Exception as e:
        logger.exception("Telegram message handler error")
        await context.bot.send_message(chat_id, f"Error processing request: {e}")


def _split_message(text: str, limit: int) -> list[str]:
    """Split long messages into chunks."""
    if len(text) <= limit:
        return [text]
    return [text[i:i + limit] for i in range(0, len(text), limit)]


def build_telegram_app() -> Application | None:
    token = settings.telegram_bot_token
    if not token:
        logger.info("TELEGRAM_BOT_TOKEN not set — Telegram integration disabled.")
        return None

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", handle_start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    return app


async def start_telegram_bot():
    """Start the Telegram bot polling loop as a background coroutine."""
    global _app_instance
    app = build_telegram_app()
    if not app:
        return
    _app_instance = app
    logger.info("Starting Telegram bot in polling mode…")
    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    logger.info("Telegram bot is running.")


async def stop_telegram_bot():
    global _app_instance
    if _app_instance:
        try:
            await _app_instance.updater.stop()
            await _app_instance.stop()
            await _app_instance.shutdown()
        except Exception:
            pass
        _app_instance = None
