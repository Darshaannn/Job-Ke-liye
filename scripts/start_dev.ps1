# CareerPilot Local Startup Script (prevents duplicate processes)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Test-PortListening([int]$Port) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return $null -ne $conn
}

if (Test-PortListening 8000) {
    Write-Host "[Backend] Port 8000 already in use; skipping duplicate start."
} else {
    Write-Host "[Backend] Starting FastAPI on http://127.0.0.1:8000 ..."
    Start-Process -FilePath (Join-Path $RepoRoot ".venv\Scripts\python.exe") `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $RepoRoot -WindowStyle Hidden
}

if (Test-PortListening 5173) {
    Write-Host "[Frontend] Port 5173 already in use; skipping duplicate start."
} else {
    Write-Host "[Frontend] Starting Vite on http://127.0.0.1:5173 ..."
    Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev" `
        -WorkingDirectory (Join-Path $RepoRoot "frontend") -WindowStyle Hidden
}

Write-Host "CareerPilot startup check complete."
