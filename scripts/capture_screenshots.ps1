# Regenerates docs/images/*.png from a running dashboard (http://localhost:8000).
# Usage: start the dashboard, then  powershell -ExecutionPolicy Bypass -File scripts\capture_screenshots.ps1
$ErrorActionPreference = "Continue"   # Chrome writes harmless warnings to stderr
$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root "docs\images"
New-Item -ItemType Directory -Force $out | Out-Null
$browser = @("C:\Program Files\Google\Chrome\Application\chrome.exe",
             "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$base = "http://localhost:8000"

function Invoke-Api($path, $body) {
    Invoke-RestMethod -Method Post -Uri "$base$path" -ContentType "application/json" -Body ($body | ConvertTo-Json) | Out-Null
}
function Save-Shot($name, $url, $w, $h) {
    $file = Join-Path $out $name
    & $browser --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 --force-prefers-reduced-motion `
        "--window-size=$w,$h" --virtual-time-budget=5000 "--screenshot=$file" $url 2>$null | Out-Null
    Start-Sleep -Milliseconds 500
    Write-Host "saved $file"
}

Invoke-Api "/api/restore" @{}
Invoke-Api "/api/config" @{ routing = "dijkstra"; mode = "sdn"; fast_failover = $true; qos = $true; risk_aware = $true; early_warning = $true; load = 1.0 }
Start-Sleep 2
Save-Shot "city.png" "$base/" 1440 900
Save-Shot "openflow.png" "$base/#openflow" 1440 900

Invoke-Api "/api/disaster" @{ scenario = "earthquake" }
Start-Sleep 1
Save-Shot "warning.png" "$base/" 1440 900
Start-Sleep 3
Save-Shot "earthquake.png" "$base/" 1440 900
Invoke-Api "/api/restore" @{}

Invoke-Api "/api/benchmark" @{ seeds = 3 }
do { Start-Sleep 1; $b = Invoke-RestMethod "$base/api/benchmark" } while ($b.running)
Save-Shot "results.png" "$base/#results" 1440 1120
