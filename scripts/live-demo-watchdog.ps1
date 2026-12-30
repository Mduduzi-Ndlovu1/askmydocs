# AskMyDocs live-demo watchdog: keeps the PC-hosted "Ask my portfolio" backend reachable.
#
# Runs as a loop (default) or a single check (-Once). Each cycle:
#   1. Checks the local demo backend (http://127.0.0.1:<Port>/api/ready).
#   2. Checks the public HTTPS tunnel URL recorded in data/live-demo/pids.json (/api/health).
#   3. If either fails (tunnel dropped, backend died, PC/network was offline at boot), it
#      restarts the demo backend + tunnel via live-demo.ps1 -Publish (which also verifies
#      the new public URL and pushes it to the portfolio site so GitHub Pages follows it).
#   4. If everything is healthy but the site's liveApiUrl differs from the working URL, it
#      runs live-demo.ps1 -PublishOnly (commits + pushes the config).
#   5. Proactively renews ephemeral localhost.run SSH tunnels older than -RenewHours.
#   6. Exits (and stays off) while data/live-demo/watchdog.disabled exists — written by
#      stop-live-demo.ps1 and removed by install-live-watchdog.ps1.
#
# Single instance: a named mutex prevents the logon task and the 5-minute safety-net task
# from overlapping. Log: data/live-demo/watchdog.log. PID: data/live-demo/watchdog.pid.
param(
    [int]$IntervalSeconds = 45,
    [double]$RenewHours = 6,
    [int]$Port = 8013,
    [switch]$Once
)
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $root "data\live-demo"
$logDir = Join-Path $dataDir "logs"
$pidFile = Join-Path $dataDir "pids.json"
$urlFile = Join-Path $dataDir "tunnel-url.txt"
$providerFile = Join-Path $dataDir "provider.txt"
$disabledFile = Join-Path $dataDir "watchdog.disabled"
$watchdogPidFile = Join-Path $dataDir "watchdog.pid"
$logFile = Join-Path $dataDir "watchdog.log"
$siteConfig = Join-Path (Split-Path -Parent $root) "portfolio-site\assets\portfolio-config.js"
$liveScript = Join-Path $PSScriptRoot "live-demo.ps1"
New-Item -ItemType Directory -Force -Path $dataDir, $logDir | Out-Null

$script:lastOkLog = [datetime]::MinValue

function Write-WatchdogLog([string]$Message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $Message"
    try {
        if ((Test-Path $logFile) -and ((Get-Item $logFile).Length -gt 524288)) { Move-Item $logFile "$logFile.old" -Force -ErrorAction SilentlyContinue }
        Add-Content -Path $logFile -Value $line -Encoding utf8
    } catch { }
    Write-Host $line
}

function Test-Url([string]$Url, [int]$TimeoutSec = 8) {
    try {
        $code = & curl.exe -s -m $TimeoutSec -o NUL -w "%{http_code}" $Url 2>$null
        return ($code -eq "200")
    } catch { return $false }
}

function Get-LiveState {
    if (-not (Test-Path $pidFile)) { return $null }
    try { return (Get-Content $pidFile -Raw | ConvertFrom-Json) } catch { return $null }
}

function Get-SiteLiveApiUrl {
    if (-not (Test-Path $siteConfig)) { return "" }
    $m = [regex]::Match((Get-Content $siteConfig -Raw), '(?m)^\s*liveApiUrl:\s*"([^"]*)"')
    if ($m.Success) { return $m.Groups[1].Value }
    return ""
}

function Get-ProviderArg([string]$provider) {
    if ($provider -eq "localhost.run" -or $provider -eq "ssh") { return "ssh" }
    if ($provider -eq "cloudflared") { return "cloudflared" }
    return "auto"
}

function Invoke-LiveScript([string[]]$Arguments, [string]$Label) {
    # IMPORTANT: do not capture the nested script through a pipeline (& powershell ... 2>&1):
    # the backend/tunnel processes it spawns would keep the pipe open and this watchdog would
    # block forever. Run it detached with file redirection and -Wait on the script process only.
    $outFile = Join-Path $logDir "watchdog-live-out.log"
    $errFile = Join-Path $logDir "watchdog-live-err.log"
    Remove-Item $outFile, $errFile -ErrorAction SilentlyContinue
    $env:ASKMYDOCS_KEEP_WATCHDOG = "1"
    try {
        $argString = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $liveScript + '" ' + ($Arguments -join ' ')
        # Do NOT use Start-Process -Wait: it waits for the whole descendant process tree, which
        # includes the long-lived backend and tunnel the script just started. Wait only for the
        # nested script process itself.
        $proc = Start-Process -FilePath "powershell.exe" -ArgumentList $argString -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput $outFile -RedirectStandardError $errFile
        if (-not $proc.WaitForExit(300000)) {
            Write-WatchdogLog "  [$Label] nested script timed out after 300s; killing it."
            try { $proc.Kill() } catch { }
            $code = 124
        } else {
            $code = $proc.ExitCode
        }
        foreach ($f in @($outFile, $errFile)) {
            if (Test-Path $f) {
                foreach ($line in (Get-Content $f -ErrorAction SilentlyContinue)) {
                    $text = ([string]$line).Trim()
                    if ($text) { Write-WatchdogLog "  [$Label] $text" }
                }
            }
        }
        return $code
    } catch {
        Write-WatchdogLog "  [$Label] exception: $($_.Exception.Message)"
        return 1
    } finally {
        Remove-Item Env:ASKMYDOCS_KEEP_WATCHDOG -ErrorAction SilentlyContinue
    }
}

function Invoke-Repair([string]$Reason, [string]$ProviderArg) {
    Write-WatchdogLog "REPAIR needed: $Reason. Restarting demo backend + tunnel (provider=$ProviderArg)..."
    $code = Invoke-LiveScript @("-Publish", "-Provider", $ProviderArg, "-Port", "$Port") "live-demo"
    $state = Get-LiveState
    $newUrl = if ($state) { $state.publicUrl } else { "" }
    if ($state -and (Test-Url "http://127.0.0.1:$Port/api/ready" 6) -and $newUrl -and (Test-Url "$newUrl/api/health" 12)) {
        Write-WatchdogLog "REPAIRED: live again at $newUrl (provider: $($state.provider)); site liveApiUrl=$(Get-SiteLiveApiUrl)"
        $script:lastOkLog = Get-Date
        return $true
    }
    Write-WatchdogLog "REPAIR FAILED (exit $code${newUrl}: $(if ($newUrl) { $newUrl } else { 'no url' })). Will retry in ${IntervalSeconds}s."
    return $false
}

function Invoke-WatchdogCycle {
    if (Test-Path $disabledFile) { return $false }
    $state = Get-LiveState
    $publicUrl = ""
    if ($state) { $publicUrl = [string]$state.publicUrl }
    if (-not $publicUrl -and (Test-Path $urlFile)) { $publicUrl = (Get-Content $urlFile -Raw).Trim() }
    $provider = if (Test-Path $providerFile) { (Get-Content $providerFile -Raw).Trim() } else { "" }
    if (-not $provider -and $state) { $provider = [string]$state.provider }
    if (-not $provider) { $provider = "localhost.run" }
    $providerArg = Get-ProviderArg $provider
    $siteUrl = Get-SiteLiveApiUrl

    $localOk = Test-Url "http://127.0.0.1:$Port/api/ready" 6
    $publicOk = $false
    if ($publicUrl) {
        $publicOk = Test-Url "$publicUrl/api/health" 10
        if (-not $publicOk) { Start-Sleep -Seconds 4; $publicOk = Test-Url "$publicUrl/api/health" 10 }  # one retry for transient blips
    }

    if (-not $localOk -or -not $publicOk) {
        $reason = if (-not $localOk) { "local backend not ready on :$Port" } else { "public tunnel unreachable ($publicUrl)" }
        Invoke-Repair $reason $providerArg | Out-Null
        return $true
    }

    # Healthy: make sure GitHub Pages points at the working URL.
    if ($siteUrl -ne $publicUrl) {
        Write-WatchdogLog "Site liveApiUrl ('$siteUrl') differs from working tunnel ('$publicUrl'). Publishing..."
        $code = Invoke-LiveScript @("-PublishOnly") "publish"
        $nowUrl = Get-SiteLiveApiUrl
        if ($code -eq 0 -and $nowUrl -eq $publicUrl) {
            Write-WatchdogLog "PUBLISHED: site liveApiUrl now $nowUrl"
        } else {
            Write-WatchdogLog "PUBLISH FAILED (exit $code, site liveApiUrl='$nowUrl'). Will retry in ${IntervalSeconds}s."
        }
        return $true
    }

    # Proactive renewal for ephemeral localhost.run SSH tunnels.
    $age = $null
    if ($provider -eq "localhost.run" -and $RenewHours -gt 0) {
        $started = $null
        if ($state -and $state.PSObject.Properties.Name -contains "startedAt") { $started = [string]$state.startedAt }
        if ($started) { try { $age = (Get-Date) - [datetime]$started } catch { $age = $null } }
        if (-not $age -and (Test-Path $pidFile)) { $age = (Get-Date) - (Get-Item $pidFile).LastWriteTime }
        if ($age -and $age.TotalHours -ge $RenewHours) {
            Invoke-Repair ("proactive tunnel renewal (age " + [math]::Round($age.TotalHours, 1) + "h >= ${RenewHours}h)") $providerArg | Out-Null
            return $true
        }
    }

    if (((Get-Date) - $script:lastOkLog).TotalMinutes -ge 15) {
        $ageText = if ($age) { ", tunnel age " + [math]::Round($age.TotalHours, 1) + "h" } else { "" }
        Write-WatchdogLog "OK: backend ready, tunnel reachable ($publicUrl), site in sync$ageText"
        $script:lastOkLog = Get-Date
    }
    return $true
}

# ---------------------------------------------------------------- single instance
$mutex = New-Object System.Threading.Mutex($false, "AskMyDocsLiveDemoWatchdog")
$acquired = $false
try { $acquired = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
if (-not $acquired) {
    if (-not $Once) { Write-WatchdogLog "Another watchdog instance is already running; exiting." }
    exit 0
}

try {
    if (Test-Path $disabledFile) {
        if (-not $Once) { Write-WatchdogLog "Watchdog disabled marker present ($disabledFile); exiting." }
        exit 0
    }
    Set-Content -Path $watchdogPidFile -Value "$PID" -Encoding ascii
    Write-WatchdogLog "Watchdog started (PID $PID, once=$Once, interval=${IntervalSeconds}s, renew=${RenewHours}h, port=$Port)"
    while ($true) {
        if (Test-Path $disabledFile) { Write-WatchdogLog "Watchdog disabled marker created; exiting."; break }
        try { Invoke-WatchdogCycle | Out-Null } catch { Write-WatchdogLog "Cycle error: $($_.Exception.Message)" }
        if ($Once) { break }
        Start-Sleep -Seconds $IntervalSeconds
    }
} finally {
    try { if ((Test-Path $watchdogPidFile) -and ((Get-Content $watchdogPidFile -Raw).Trim() -eq "$PID")) { Remove-Item $watchdogPidFile -ErrorAction SilentlyContinue } } catch { }
    try { $mutex.ReleaseMutex() } catch { }
    $mutex.Dispose()
}
