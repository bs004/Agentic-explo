# AI Agent Orchestration Platform

A multi-agent workflow engine with a visual builder, real-time monitoring, and Telegram integration.

**Stack: 100% Python** — FastAPI backend + Streamlit UI.

---

## Prerequisites

- Python 3.11+

```bash
# macOS
brew install python@3.11
```

---

## How it works

1. `./setup.sh` installs all Python packages automatically
2. It starts two things in the background:
   - **Backend** (port 8000) — handles all AI logic and the database
   - **Website** (port 8501) — the UI you use in the browser
3. Open `http://localhost:8501` to use the app
4. Create agents, build workflows, click **Run**, and watch live logs
5. The only external thing needed is an **API key** (OpenAI or Anthropic) — everything else runs locally for free

---

## Setup & Run

```bash
cp .env.example .env   # add your API key (see below)
./setup.sh
```

Open **http://localhost:8501** in your browser.

Press `Ctrl+C` to stop.

---

## API Keys

Open `.env` and add at least one:

```env
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Manual Setup (if setup.sh fails)

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/pip install -r streamlit_app/requirements.txt
mkdir -p backend/data
```

Terminal 1 — Backend:
```bash
cd backend
PYTHONPATH=$(pwd) ../.venv/bin/uvicorn app.main:app --port 8000 --reload
```

Terminal 2 — UI:
```bash
cd streamlit_app
PYTHONPATH=../backend ../.venv/bin/streamlit run app.py --server.port 8501
```

---

## Telegram (optional)

1. Message **@BotFather** on Telegram → `/newbot` → copy the token
2. Add to `.env`: `TELEGRAM_BOT_TOKEN=123456789:ABC-...`
3. Set any agent's **Channel** to `telegram` in the UI
4. Restart the backend

---

## Run Tests

```bash
source .venv/bin/activate
cd backend
pytest -v
```

---

## Project Structure

```
ai-agent-platform/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routers
│   │   ├── channels/     # Telegram bot
│   │   ├── core/         # Config, DB, seeder
│   │   ├── models/       # SQLAlchemy models
│   │   └── runtime/      # LangGraph executor + tools
│   └── tests/
├── streamlit_app/
│   ├── app.py
│   └── pages/
│       ├── 01_Agents.py
│       ├── 02_Workflows.py
│       ├── 03_Monitor.py
│       └── 04_Channels.py
├── setup.sh
└── .env.example
```
