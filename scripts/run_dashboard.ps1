# Start the dashboard with the built-in emulator (Windows).
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\run_dashboard.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv .venv
    .\.venv\Scripts\python -m pip install -q -r requirements.txt
}

Write-Host "Dashboard: http://localhost:8000"
Start-Process "http://localhost:8000"
.\.venv\Scripts\python -m uvicorn dashboard.server:app --port 8000
