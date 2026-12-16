# Start the cafe server so that phones on the same Wi-Fi can reach it.
#
# Usage:
#   .\run_server.ps1
#   .\run_server.ps1 -Port 8080
#
# If PowerShell refuses to run the script:
#   powershell -ExecutionPolicy Bypass -File .\run_server.ps1

param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python was not found on PATH. Install Python 3.11+ and try again." -ForegroundColor Red
    exit 1
}

# Prefer a local virtualenv when it has the dependencies installed.
$pythonExe = "python"
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$venvUvicorn = Join-Path $PSScriptRoot ".venv\Scripts\uvicorn.exe"
if ((Test-Path $venvPython) -and (Test-Path $venvUvicorn)) {
    $pythonExe = $venvPython
}

$previousPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $pythonExe -c "import uvicorn" *> $null
$hasUvicorn = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $previousPreference

if (-not $hasUvicorn) {
    Write-Host "Dependencies are missing." -ForegroundColor Red
    Write-Host "Run: pip install -r requirements.txt" -ForegroundColor Yellow
    Write-Host "(Activate .venv first if you use one.)" -ForegroundColor Yellow
    exit 1
}

$addresses = @(
    Get-NetIPConfiguration |
        Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } |
        ForEach-Object { $_.IPv4Address.IPAddress } |
        Where-Object { $_ -and $_ -notlike "127.*" -and $_ -notlike "169.254.*" } |
        Select-Object -Unique
)

Write-Host ""
Write-Host "  Corner Cafe is starting..." -ForegroundColor Green
Write-Host ""
Write-Host "  On this laptop:  http://localhost:$Port"
foreach ($address in $addresses) {
    Write-Host "  On your phone:   http://${address}:$Port" -ForegroundColor Cyan
}
if ($addresses.Count -eq 0) {
    Write-Host "  No LAN address found. Connect the laptop to Wi-Fi first." -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  Staff board:     /staff"
Write-Host "  API docs:        /docs"
Write-Host ""
Write-Host "  The phone must be on the same Wi-Fi network."
Write-Host "  If it cannot connect, allow Python through Windows Firewall"
Write-Host "  for Private networks (see README.md)."
Write-Host ""

if ($addresses.Count -gt 0) {
    $env:PUBLIC_BASE_URL = "http://$($addresses[0]):$Port"
}

& $pythonExe -m uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
