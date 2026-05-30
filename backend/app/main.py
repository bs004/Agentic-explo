"""FastAPI application entry point."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import init_db
from app.core.events import manager as ws_manager
from app.core.seed import seed_templates
from app.core.database import AsyncSessionLocal
from app.api import agents, workflows, executions, channels

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    async with AsyncSessionLocal() as db:
        await seed_templates(db)
    logger.info("Database initialized and templates seeded.")

    # Start Telegram bot if configured
    telegram_task = None
    try:
        from app.channels.telegram_bot import start_telegram_bot
        telegram_task = asyncio.create_task(start_telegram_bot())
    except Exception as e:
        logger.warning(f"Telegram bot failed to start: {e}")

    yield

    # Shutdown
    if telegram_task:
        telegram_task.cancel()
    try:
        from app.channels.telegram_bot import stop_telegram_bot
        await stop_telegram_bot()
    except Exception:
        pass


app = FastAPI(
    title="AI Agent Orchestration Platform",
    description="Multi-agent workflow engine with LangGraph, Telegram integration, and real-time monitoring.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(agents.router, prefix="/api")
app.include_router(workflows.router, prefix="/api")
app.include_router(executions.router, prefix="/api")
app.include_router(channels.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


@app.websocket("/ws/monitor")
async def websocket_monitor(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive; we only push from server
            data = await websocket.receive_text()
            # Echo ping/pong
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
