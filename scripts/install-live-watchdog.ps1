# Install (or remove) the automatic watchdog that keeps the PC-hosted live demo connected.
#
# It registers two per-user Scheduled Tasks (no admin required, same pattern as the existing
# hourly job agent task):
#   * AskMyDocsLiveDemoWatchdog        - starts at logon (20s delay) and runs the watchdog
#                                        loop (checks every -IntervalSeconds, repairs on
#                                        failure, renews localhost.run tunnels after -RenewHours).
#   * AskMyDocsLiveDemoWatchdog-Check  - repeats every 5 minutes; runs the same loop script,
#                                        which is a no-op if the watchdog is already running
#                                        (named mutex) and revives it if it died.
# Both tasks run hidden. Logs: data/live-demo/watchdog.log.
#
# Usage:
#   .\scripts\install-live-watchdog.ps1                 # install + start now
#   .\scripts\install-live-watchdog.ps1 -NoStart        # install only (starts at next logon / 5-min check)
#   .\scripts\install-live-watchdog.ps1 -Uninstall      # remove tasks, stop watchdog, disable auto-restart
param(
    [switch]$Uninstall,
    [switch]$NoStart,
    [int]$IntervalSeconds = 45,
    [double]$RenewHours = 6
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $root "data\live-demo"
$disabledFile = Join-Path $dataDir "watchdog.disabled"
$watchdogPidFile = Join-Path $dataDir "watchdog.pid"
$watchdog = Join-Path $PSScriptRoot "live-demo-watchdog.ps1"
$taskName = "AskMyDocsLiveDemoWatchdog"
$checkTask = "AskMyDocsLiveDemoWatchdog-Check"
$psExe = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

if ($Uninstall) {
    foreach ($name in @($taskName, $checkTask)) {
        try { Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction Stop; Write-Host "Removed scheduled task: $name" }
        catch { Write-Host "Scheduled task not present: $name" }
    }
    Set-Content -Path $disabledFile -Value ("disabled " + (Get-Date).ToString("o")) -Encoding ascii
    if (Test-Path $watchdogPidFile) {
        $wdPid = (Get-Content $watchdogPidFile -Raw).Trim()
        if ($wdPid) { Stop-Process -Id ([int]$wdPid) -Force -ErrorAction SilentlyContinue; Write-Host "Stopped watchdog $wdPid" }
    }
    Remove-Item $watchdogPidFile -ErrorAction SilentlyContinue
    Write-Host "Watchdog uninstalled. The live demo backend/tunnel (if running) was left untouched; use stop-live-demo.ps1 to stop it." -ForegroundColor Yellow
    exit 0
}

# Enable automation (remove the disabled marker left by stop-live-demo.ps1 / -Uninstall).
Remove-Item $disabledFile -ErrorAction SilentlyContinue

$argumentLine = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $watchdog + '" -IntervalSeconds ' + $IntervalSeconds + ' -RenewHours ' + $RenewHours
$action = New-ScheduledTaskAction -Execute $psExe -Argument $argumentLine -WorkingDirectory $root
$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew

# 1. Logon task (runs the watchdog loop).
$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $user
try { $logonTrigger.Delay = "PT20S" } catch { }
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $logonTrigger -Principal $principal -Settings $settings `
    -Description "Keeps the AskMyDocs PC-hosted live portfolio demo connected (auto-reconnect/renew tunnel, republish URL)." -Force | Out-Null
Write-Host "Registered scheduled task: $taskName (at logon, +20s delay, user $user)" -ForegroundColor Green

# 2. Safety-net task every 5 minutes (mutex makes it a no-op when the loop is alive).
$checkTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
try { $checkTrigger.Repetition.Duration = "" } catch { }  # empty duration = repeat indefinitely
Register-ScheduledTask -TaskName $checkTask -Action $action -Trigger $checkTrigger -Principal $principal -Settings $settings `
    -Description "Safety net: ensures the AskMyDocs live demo watchdog is running (5-minute check)." -Force | Out-Null
Write-Host "Registered scheduled task: $checkTask (repeats every 5 minutes)" -ForegroundColor Green

if (-not $NoStart) {
    try {
        Start-ScheduledTask -TaskName $taskName
        Write-Host "Started watchdog task now." -ForegroundColor Green
    } catch {
        Write-Host "Could not start the scheduled task directly ($($_.Exception.Message)); the 5-minute safety task or next logon will start it." -ForegroundColor Yellow
    }
    Start-Sleep -Seconds 4
    $wp = Join-Path $dataDir "watchdog.pid"
    if (Test-Path $wp) { Write-Host "Watchdog running (PID $((Get-Content $wp -Raw).Trim())). Log: data\live-demo\watchdog.log" -ForegroundColor Green }
    else { Write-Host "Watchdog has not written its PID yet; check data\live-demo\watchdog.log in a few seconds." -ForegroundColor Yellow }
}

Write-Host ""
Write-Host "Manage the watchdog:" -ForegroundColor Cyan
Write-Host "  Get-ScheduledTask -TaskName '$taskName','$checkTask' | Select TaskName,State"
Write-Host "  Get-Content data\live-demo\watchdog.log -Tail 20"
Write-Host "  .\scripts\stop-live-demo.ps1          # stops demo + watchdog and disables auto-restart"
Write-Host "  .\scripts\install-live-watchdog.ps1   # re-enables automation + starts watchdog"
Write-Host "  .\scripts\install-live-watchdog.ps1 -Uninstall"
