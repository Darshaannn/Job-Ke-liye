# CareerPilot — Safe Shutdown Script (Windows PowerShell)
foreach ($port in @(8000, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)" -ErrorAction SilentlyContinue
        if ($cim -and ($cim.CommandLine -match "app\.main:app|uvicorn|vite|Carrier Sathi")) {
            Write-Host "Stopping CareerPilot process $($cim.Name) (PID $($c.OwningProcess)) on port $port..." -ForegroundColor Yellow
            Stop-Process -Id $c.OwningProcess -Force
        } elseif ($cim) {
            Write-Host "Skipping unrelated process $($cim.Name) (PID $($c.OwningProcess)) on port $port." -ForegroundColor Cyan
        }
    }
}
Write-Host "CareerPilot local services stopped." -ForegroundColor Green
