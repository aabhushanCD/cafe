param(
    [int]$Port = 8000
)

$listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
if ($listeners.Count -eq 0) {
    Write-Host "No server is listening on port $Port."
    exit 0
}

$processIds = $listeners | Select-Object -ExpandProperty OwningProcess -Unique
foreach ($processId in $processIds) {
    Write-Host "Stopping server on port $Port (PID $processId)..."
    taskkill /PID $processId /T /F 2>$null | Out-Null
}

Start-Sleep -Milliseconds 400
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port $Port is still in use." -ForegroundColor Yellow
} else {
    Write-Host "Port $Port is free." -ForegroundColor Green
}
