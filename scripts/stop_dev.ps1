# CareerPilot Local Shutdown Script
$ErrorActionPreference = "SilentlyContinue"

foreach ($port in @(8000, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($pidVal in $pids) {
            Write-Host "Stopping process PID $pidVal listening on port $port ..."
            Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
        }
    } else {
        Write-Host "No listener found on port $port."
    }
}

Write-Host "CareerPilot shutdown complete."
