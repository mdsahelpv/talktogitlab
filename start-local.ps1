# TalkToGitLab Local Development Starter Script
# This script attempts to run the application components locally, bypassing Docker.
# NOTE: This requires Python and Node.js to be installed on your machine.
# NOTE: Since we are not using Docker, you will need local instances of PostgreSQL, Redis, and Qdrant 
#       running on the default ports for the backend to function fully, OR you can update 
#       the environment variables in this script to point to your existing services.

$ErrorActionPreference = "Stop"

function Check-Command ($cmd) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        Write-Error "$cmd is not installed or not in your PATH. Please install it to proceed."
        exit 1
    }
}

Check-Command "python"
Check-Command "npm"

$ScriptDir = $PSScriptRoot
$BackendDir = Join-Path $ScriptDir "backend"
$FrontendDir = Join-Path $ScriptDir "frontend"

Write-Host "=== Starting TalkToGitLab Locally ===" -ForegroundColor Cyan

# --- Backend Setup ---
Write-Host "`n[Backend] Setting up..." -ForegroundColor Yellow
Push-Location $BackendDir

# Create venv if missing
if (-not (Test-Path ".venv")) {
    Write-Host "[Backend] Creating Python virtual environment..."
    python -m venv .venv
}

$VenvPython = ".\.venv\Scripts\python.exe"
$VenvPip = ".\.venv\Scripts\pip.exe"
$VenvUvicorn = ".\.venv\Scripts\uvicorn.exe"

# Install dependencies
if (-not (Test-Path $VenvUvicorn)) {
    Write-Host "[Backend] Installing dependencies (this may take a while)..."
    & $VenvPip install -r requirements.txt
} else {
    Write-Host "[Backend] Dependencies likely installed, skipping (delete .venv to force reinstall)."
}

# Environment Variables for Local Dev
# Using SQLite and in-memory Qdrant for standalone execution without external services
$Env:DATABASE_URL = "sqlite:///./local_dev.db"
$Env:REDIS_URL = "redis://localhost:6379" # Redis might still be needed or can be mocked?
$Env:QDRANT_URL = ":memory:" # Run Qdrant in-memory
# Disable some prod-only settings if needed, or keeping defaults
$Env:PYTHONPATH = $BackendDir

# Start Backend
Write-Host "[Backend] Starting Server in new window..." -ForegroundColor Green
$BackendCmd = "
    Write-Host 'Starting Backend...';
    `$Env:DATABASE_URL='$Env:DATABASE_URL';
    `$Env:REDIS_URL='$Env:REDIS_URL';
    `$Env:QDRANT_URL='$Env:QDRANT_URL';
    & '$VenvUvicorn' app.main:app --host 0.0.0.0 --port 8000 --reload; 
    Read-Host 'Backend Process Stopped. Press Enter to close...'
"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendCmd

Pop-Location

# --- Frontend Setup ---
Write-Host "`n[Frontend] Setting up..." -ForegroundColor Yellow
Push-Location $FrontendDir

# Install node modules if missing
if (-not (Test-Path "node_modules")) {
    Write-Host "[Frontend] Installing dependencies..."
    npm install
}

# Start Frontend
Write-Host "[Frontend] Starting Server in new window..." -ForegroundColor Green
$FrontendCmd = "
    Write-Host 'Starting Frontend...';
    npm run dev; 
    Read-Host 'Frontend Process Stopped. Press Enter to close...'
"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendCmd

Pop-Location

Write-Host "`n=== Launch Initiated ===" -ForegroundColor Cyan
Write-Host "Backend expected at: http://localhost:8000"
Write-Host "Frontend expected at: http://localhost:5173 (or similar, check frontend window)"
Write-Host "NOTE: If the Backend fails to connect to DB/Redis, ensure you have local instances running or configured."
