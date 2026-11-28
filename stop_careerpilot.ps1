# CareerPilot — Safe Shutdown Script (Windows PowerShell)
foreach ($port in @(8000, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $proc = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "Stopping $($proc.ProcessName) (PID $($proc.Id)) on port $port..." -ForegroundColor Yellow
            Stop-Process -Id $proc.Id -Force
        }
    }
}
Write-Host "CareerPilot local services stopped." -ForegroundColor Green
