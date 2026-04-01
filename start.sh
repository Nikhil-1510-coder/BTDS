#!/usr/bin/env bash
# ============================================================
#  BTDS — Linux / macOS Launcher
#  Usage:  bash start.sh
# ============================================================

set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

step()  { echo -e "\n${CYAN}  >> $1${NC}"; }
ok()    { echo -e "${GREEN}  [OK] $1${NC}"; }
warn()  { echo -e "${YELLOW}  [!!] $1${NC}"; }
err()   { echo -e "${RED}  [XX] $1${NC}"; }

clear
echo -e "${CYAN}"
echo "  ╔══════════════════════════════════════════════════╗"
echo "  ║   BEHAVIORAL THREAT DETECTION SYSTEM  v2.0      ║"
echo "  ╚══════════════════════════════════════════════════╝"
echo -e "${NC}"

# ── 1. Python ────────────────────────────────────────────────
step "Checking Python..."
if command -v python3 &>/dev/null; then
    ok "Found: $(python3 --version)"
    PYTHON=python3
elif command -v python &>/dev/null; then
    ok "Found: $(python --version)"
    PYTHON=python
else
    err "Python not found. Install python3 and try again."
    exit 1
fi

# ── 2. Virtual environment ───────────────────────────────────
step "Setting up virtual environment..."
if [ ! -d "venv" ]; then
    warn "Creating new venv..."
    $PYTHON -m venv venv
    ok "Virtual environment created."
else
    ok "Virtual environment exists."
fi
source venv/bin/activate
ok "Activated venv."

# ── 3. Install dependencies ──────────────────────────────────
step "Installing dependencies..."
pip install -r requirements.txt -q
ok "Dependencies installed."

# ── 4. Directories ───────────────────────────────────────────
step "Creating required directories..."
mkdir -p logs alerts models
ok "logs/  alerts/  models/"

# ── 5. .env ──────────────────────────────────────────────────
step "Checking .env..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    warn ".env created from template — add your Gmail credentials for email alerts."
else
    ok ".env exists."
fi

# ── 6. Model ─────────────────────────────────────────────────
step "Checking YOLOv8 model..."
if [ ! -f "models/yolov8n-pose.pt" ]; then
    warn "Model not found — will auto-download on first start (may take a minute)."
else
    ok "Model found."
fi

# ── 7. Launch ────────────────────────────────────────────────
echo ""
echo -e "${GREEN}  ┌─────────────────────────────────────────────────┐"
echo -e "  │  Dashboard → http://localhost:5000              │"
echo -e "  │  Press Ctrl+C to stop the server               │"
echo -e "  └─────────────────────────────────────────────────┘${NC}"
echo ""

# Open browser (best-effort)
(sleep 3 && (open "http://localhost:5000" 2>/dev/null || xdg-open "http://localhost:5000" 2>/dev/null)) &

$PYTHON app.py
