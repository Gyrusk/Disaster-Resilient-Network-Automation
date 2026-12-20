# Start the dashboard with the built-in emulator (Windows). Plug and play:
# creates .venv and installs requirements on first run, then opens the browser.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\run_dashboard.ps1 [-Port 8000]
param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# find Python 3.10+ ("py" launcher first, then "python")
$py = $null
foreach ($cand in @(@("py", "-3"), @("python"))) {
    try {
        $v = & $cand[0] $cand[1..9] -c "import sys; print(sys.version_info >= (3, 10))" 2>$null
        if ($v -eq "True") { $py = $cand; break }
    } catch {}
}
if (-not $py) { Write-Error "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH'." }

$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    Write-Host "First run: creating .venv and installing requirements (about a minute)..."
    & $py[0] $py[1..9] -m venv .venv
}
& $venvPy -c "import fastapi, uvicorn, networkx" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $venvPy -m pip install -q --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Write-Error "pip install failed; check your internet connection." }
}

Write-Host ""
Write-Host "Dashboard: http://localhost:$Port   (press Ctrl+C to stop)"
Start-Process "http://localhost:$Port"
& $venvPy -m uvicorn dashboard.server:app --port $Port
