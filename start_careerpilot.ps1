# CareerPilot — Local Startup Script (Windows PowerShell)
$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Write-Host "ERROR: .env file not found. Copy .env.example to .env and configure PostgreSQL." -ForegroundColor Red
    exit 1
}

Write-Host "Checking database migrations..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Database migration failed. Verify PostgreSQL 18 is running and DATABASE_URL in .env is valid." -ForegroundColor Red
    exit 1
}

# Prevent duplicate processes on ports 8000 and 5173
$port8000 = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $port8000) {
    Write-Host "Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
    Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WindowStyle Minimized
} else {
    Write-Host "Backend already running on port 8000." -ForegroundColor Yellow
}

$port5173 = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if (-not $port5173) {
    Write-Host "Starting Vite frontend on http://127.0.0.1:5173 ..." -ForegroundColor Green
    Start-Process -FilePath "npm.cmd" -ArgumentList "run dev" -WorkingDirectory "frontend" -WindowStyle Minimized
} else {
    Write-Host "Frontend already running on port 5173." -ForegroundColor Yellow
}

Write-Host "`nCareerPilot is ready at: http://127.0.0.1:5173" -ForegroundColor Cyan
