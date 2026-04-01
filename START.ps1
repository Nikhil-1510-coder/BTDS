# ============================================================
#  BTDS — One-Click PowerShell Launcher
#  Usage:  powershell -ExecutionPolicy Bypass -File START.ps1
# ============================================================

$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "BTDS Launcher"

# ── Resolve project root ──────────────────────────────────────
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Write-Step($msg) {
    Write-Host ""
    Write-Host "  >> $msg" -ForegroundColor Cyan
}
function Write-OK($msg)   { Write-Host "  [OK] $msg"    -ForegroundColor Green  }
function Write-Warn($msg) { Write-Host "  [!!] $msg"    -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "  [XX] $msg"    -ForegroundColor Red    }

Clear-Host
Write-Host ""
Write-Host "  ╔══════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "  ║   BEHAVIORAL THREAT DETECTION SYSTEM  v2.0      ║" -ForegroundColor Cyan
Write-Host "  ╚══════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# ── 1. Python check ───────────────────────────────────────────
Write-Step "Checking Python installation..."
try {
    $pyVer = python --version 2>&1
    Write-OK "Found: $pyVer"
} catch {
    Write-Err "Python not found. Install from https://python.org"
    Pause; exit 1
}

# ── 2. Virtual environment ────────────────────────────────────
Write-Step "Setting up virtual environment..."
$VenvDir = Join-Path $Root "venv"
if (-not (Test-Path $VenvDir)) {
    Write-Warn "Creating new venv..."
    python -m venv venv
    Write-OK "Virtual environment created."
} else {
    Write-OK "Virtual environment exists."
}

# Activate
$ActivateScript = Join-Path $VenvDir "Scripts\Activate.ps1"
if (Test-Path $ActivateScript) {
    & $ActivateScript
    Write-OK "Activated: $VenvDir"
} else {
    Write-Err "Cannot activate venv. Try running as Administrator."
    Pause; exit 1
}

# ── 3. Install dependencies ───────────────────────────────────
Write-Step "Installing / updating dependencies..."
pip install -r requirements.txt --quiet --no-warn-script-location
if ($LASTEXITCODE -ne 0) {
    Write-Warn "pip had warnings (usually safe to ignore)."
} else {
    Write-OK "All dependencies installed."
}

# ── 4. Create required directories ───────────────────────────
Write-Step "Ensuring directories exist..."
@("logs", "alerts", "models") | ForEach-Object {
    $d = Join-Path $Root $_
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}
Write-OK "logs/  alerts/  models/"

# ── 5. Check .env ─────────────────────────────────────────────
Write-Step "Checking environment configuration..."
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $Root ".env.example") $EnvFile
    Write-Warn ".env not found — created from template."
    Write-Warn "Edit .env and add your Gmail credentials before using email alerts."
} else {
    Write-OK ".env file found."
}

# ── 6. Check model ────────────────────────────────────────────
Write-Step "Checking YOLOv8 model..."
$ModelPath = Join-Path $Root "models\yolov8n-pose.pt"
if (-not (Test-Path $ModelPath)) {
    Write-Warn "Model not found — it will be auto-downloaded on first start."
    Write-Warn "This may take a minute on first launch."
} else {
    Write-OK "Model found: models/yolov8n-pose.pt"
}

# ── 7. Launch ─────────────────────────────────────────────────
Write-Host ""
Write-Host "  ┌─────────────────────────────────────────────────┐" -ForegroundColor Green
Write-Host "  │  Dashboard → http://localhost:5000              │" -ForegroundColor Green
Write-Host "  │  Press Ctrl+C to stop the server               │" -ForegroundColor Green
Write-Host "  └─────────────────────────────────────────────────┘" -ForegroundColor Green
Write-Host ""

# Open browser after a short delay
Start-Job -ScriptBlock {
    Start-Sleep -Seconds 3
    Start-Process "http://localhost:5000"
} | Out-Null

# Start the server (blocking)
python app.py

Write-Host ""
Write-Host "  Server stopped." -ForegroundColor Yellow
Pause
