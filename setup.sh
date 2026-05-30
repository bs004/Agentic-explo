#!/usr/bin/env bash
# AI Agent Orchestration Platform — one-command local setup (Python-only stack)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
STREAMLIT="$ROOT/streamlit_app"
VENV="$ROOT/.venv"

# ── Colors ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; RESET='\033[0m'
info()    { echo -e "${CYAN}[setup]${RESET} $*"; }
success() { echo -e "${GREEN}[✓]${RESET} $*"; }
warn()    { echo -e "${YELLOW}[!]${RESET} $*"; }
error()   { echo -e "${RED}[✗]${RESET} $*" >&2; exit 1; }

# ── Prerequisites ─────────────────────────────────────────────────────────────
command -v python3 >/dev/null 2>&1 || error "python3 not found — install Python 3.11+"

PY_VER=$(python3 -c "import sys; print(sys.version_info.minor)")
[ "$PY_VER" -ge 11 ] || warn "Python 3.11+ recommended (found 3.$PY_VER)"

# ── .env ──────────────────────────────────────────────────────────────────────
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  warn ".env created from .env.example — add your API keys before running."
else
  info ".env already exists — skipping."
fi

# ── Single virtualenv for backend + frontend ──────────────────────────────────
info "Setting up Python virtual environment…"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
  success "venv created at $VENV"
fi

source "$VENV/bin/activate"
pip install --quiet --upgrade pip

info "Installing backend dependencies…"
pip install --quiet -r "$BACKEND/requirements.txt"

info "Installing Streamlit UI dependencies…"
pip install --quiet -r "$STREAMLIT/requirements.txt"

success "All Python dependencies installed."

# ── Data directory ────────────────────────────────────────────────────────────
mkdir -p "$BACKEND/data"

# ── Load .env ─────────────────────────────────────────────────────────────────
set -a
# shellcheck source=/dev/null
[ -f "$ROOT/.env" ] && source "$ROOT/.env"
set +a

# ── Launch ────────────────────────────────────────────────────────────────────
info "Starting services…"

# Backend API
cd "$BACKEND"
PYTHONPATH="$BACKEND" uvicorn app.main:app --reload --port 8000 --log-level warning &
BACKEND_PID=$!

# Wait for backend to be ready (max 10 s)
info "Waiting for backend to be ready…"
for i in $(seq 1 20); do
  sleep 0.5
  if curl -sf http://localhost:8000/api/health >/dev/null 2>&1; then
    success "Backend is ready."
    break
  fi
done

# Streamlit UI
cd "$STREAMLIT"
PYTHONPATH="$BACKEND" streamlit run app.py --server.port 8501 --server.headless true &
STREAMLIT_PID=$!

cd "$ROOT"

cleanup() {
  info "Shutting down…"
  kill $BACKEND_PID $STREAMLIT_PID 2>/dev/null || true
  wait $BACKEND_PID $STREAMLIT_PID 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo ""
success "Platform is running! (Python-only stack)"
echo ""
echo "  UI (Streamlit) →  http://localhost:8501"
echo "  Backend API    →  http://localhost:8000"
echo "  API docs       →  http://localhost:8000/docs"
echo ""
echo "  Press Ctrl+C to stop."
echo ""

wait
