# Stop the PC-hosted live demo.
# Usage:
#   .\scripts\stop-live-demo.ps1                 # stop backend + tunnel + watchdog; disables auto-restart
#   .\scripts\stop-live-demo.ps1 -KeepWatchdog   # stop backend + tunnel only (used internally on restarts)
#   .\scripts\stop-live-demo.ps1 -ResetSite      # also set liveApiUrl back to "" (Mode A) and push
#   .\scripts\stop-live-demo.ps1 -ResetSite -KeepWatchdog  # reset site while watchdog keeps running
param(
    [switch]$ResetSite,
    [switch]$KeepWatchdog
)
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$site = Join-Path (Split-Path -Parent $root) "portfolio-site"
$dataDir = Join-Path $root "data\live-demo"
$pidFile = Join-Path $dataDir "pids.json"
$watchdogPidFile = Join-Path $dataDir "watchdog.pid"
$disabledFile = Join-Path $dataDir "watchdog.disabled"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

if (-not $KeepWatchdog) {
    # Disable auto-restart first so scheduled tasks / a running watchdog do not revive the demo.
    Set-Content -Path $disabledFile -Value ("disabled " + (Get-Date).ToString("o")) -Encoding ascii
    if (Test-Path $watchdogPidFile) {
        $wdPid = (Get-Content $watchdogPidFile -Raw).Trim()
        if ($wdPid) { Stop-Process -Id ([int]$wdPid) -Force -ErrorAction SilentlyContinue; Write-Host "Stopped watchdog $wdPid" }
    }
    # Fallback for a watchdog process without a PID file: the installer invokes it with this
    # exact argument shape, so only real watchdog invocations match (not shells that merely
    # mention the script name in their command text).
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'live-demo-watchdog\.ps1"\s+-IntervalSeconds' } | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Stopped watchdog process $($_.ProcessId)"
    }
    Remove-Item $watchdogPidFile -ErrorAction SilentlyContinue
}

if (Test-Path $pidFile) {
    try {
        $info = Get-Content $pidFile -Raw | ConvertFrom-Json
        foreach ($procId in @($info.serverPid, $info.tunnelPid)) {
            if ($procId) {
                try { Stop-Process -Id ([int]$procId) -Force -ErrorAction SilentlyContinue; Write-Host "Stopped process $procId" } catch { }
            }
        }
    } catch { Write-Host "Could not read $pidFile" }
    Remove-Item $pidFile -ErrorAction SilentlyContinue
}

# Fallback cleanup: any uvicorn on the live-demo port, leftover cloudflared or SSH tunnels.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'uvicorn app\.main:app' -and $_.CommandLine -match '--port 8013' } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Stopped uvicorn $($_.ProcessId)"
}
Get-Process cloudflared -ErrorAction SilentlyContinue | ForEach-Object {
    $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$($_.Id)" -ErrorAction SilentlyContinue).CommandLine
    if ($cmd -match 'tunnel' -and $cmd -match '127\.0\.0\.1:8013') {
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue; Write-Host "Stopped cloudflared $($_.Id)"
    }
}
Get-CimInstance Win32_Process -Filter "Name='ssh.exe'" | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match 'localhost\.run' -and $_.CommandLine -match '8013' } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Stopped ssh tunnel $($_.ProcessId)"
}
Write-Host "Live demo stopped. The GitHub Pages widget falls back to the precomputed Mode A answers." -ForegroundColor Yellow

if ($ResetSite) {
    $configPath = Join-Path $site "assets\portfolio-config.js"
    if (Test-Path $configPath) {
        $config = Get-Content $configPath -Raw
        $updated = [regex]::Replace($config, '(?m)^(\s*)liveApiUrl:\s*"[^"]*"', '${1}liveApiUrl: ""')
        if ($updated -ne $config) {
            Set-Content -Path $configPath -Value $updated -Encoding utf8 -NoNewline
            Push-Location $site
            try {
                $previousPref = $ErrorActionPreference
                $ErrorActionPreference = "Continue"
                $env:GIT_TERMINAL_PROMPT = "0"
                git add assets/portfolio-config.js 2>$null | Out-Null
                git commit -q -m "chore: revert liveApiUrl to Mode A (precomputed)" 2>$null | Out-Null
                git push origin main 2>$null | Out-Null
                $ErrorActionPreference = $previousPref
                Write-Host "Reverted portfolio-config.js to Mode A and pushed." -ForegroundColor Green
            } finally { Pop-Location }
        } else {
            Write-Host "Portfolio site already in Mode A (liveApiUrl is empty)."
        }
    }
}
