# Make the GitHub Pages "Ask my portfolio" widget LIVE using this PC as the backend.
#
# What it does:
#   1. Ensures Ollama is running (starts it CPU-only with OLLAMA_VULKAN=0 if needed).
#   2. Starts AskMyDocs in read-only PUBLIC DEMO mode on 127.0.0.1:<Port> with:
#        - corpus = portfolio-docs/ (re-ingested on start)
#        - visitor routes public + rate limited (real visitor IPs via Cloudflare tunnel)
#        - uploads / delete / reset disabled (403)
#        - admin key stored in data/live-demo/admin.key (for /api/metrics + /api/audit)
#   3. Opens an HTTPS tunnel to your PC:
#        - Cloudflare quick tunnel first (cloudflared, per-visitor rate-limit buckets),
#        - automatic fallback to a localhost.run SSH tunnel (no account; shared bucket).
#      Only AskMyDocs is exposed (never Ollama); no router ports are opened.
#   4. Verifies the public URL answers /api/health BEFORE using it.
#   5. Prints the public URL. With -Publish it updates ../portfolio-site/assets/portfolio-config.js
#      (liveApiUrl) and commits + pushes so GitHub Pages calls this PC.
#
# For hands-off operation use scripts/install-live-watchdog.ps1 (auto-reconnect on tunnel
# drop / PC restart). A quick-tunnel URL is temporary; the watchdog reconnects and
# republishes a fresh URL automatically.
#
# Usage:
#   .\scripts\live-demo.ps1                      # start demo backend + tunnel (auto provider), print URL
#   .\scripts\live-demo.ps1 -Publish             # also point the live GitHub Pages widget at this PC
#   .\scripts\live-demo.ps1 -Provider ssh        # force the localhost.run SSH tunnel (no account)
#   .\scripts\live-demo.ps1 -NoTunnel            # local demo backend only (no tunnel)
#   .\scripts\live-demo.ps1 -PublishOnly         # push the already-recorded working URL to the site
#   .\scripts\stop-live-demo.ps1                 # stop everything (disables the watchdog too)
param(
    [int]$Port = 8013,
    [int]$RateLimit = 10,
    [ValidateSet("auto", "cloudflared", "ssh")]
    [string]$Provider = "auto",
    [switch]$Publish,
    [switch]$PublishOnly,
    [switch]$NoTunnel
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$site = Join-Path (Split-Path -Parent $root) "portfolio-site"
$siteConfig = Join-Path $site "assets\portfolio-config.js"
$dataDir = Join-Path $root "data\live-demo"
$logDir = Join-Path $dataDir "logs"
$toolsDir = Join-Path $root "tools"
$pidFile = Join-Path $dataDir "pids.json"
$urlFile = Join-Path $dataDir "tunnel-url.txt"
$providerFile = Join-Path $dataDir "provider.txt"
$adminKeyFile = Join-Path $dataDir "admin.key"
New-Item -ItemType Directory -Force -Path $dataDir, $logDir, $toolsDir | Out-Null
Set-Location $root
$env:OLLAMA_VULKAN = "0"
$env:PYTHONIOENCODING = "utf-8"

function Test-Url([string]$Url, [int]$TimeoutSec = 3) {
    # curl.exe is fast and reliable here; Windows PowerShell's Invoke-WebRequest can stall
    # for many seconds against fresh quick-tunnel hostnames.
    try {
        $code = & curl.exe -s -m $TimeoutSec -o NUL -w "%{http_code}" $Url 2>$null
        return ($code -eq "200")
    } catch { return $false }
}

function Publish-LiveUrl([string]$PublicUrl) {
    if (-not $PublicUrl) { return $false }
    if (-not (Test-Path $siteConfig)) { Write-Host "portfolio-config.js not found at $siteConfig" -ForegroundColor Yellow; return $false }
    $config = Get-Content $siteConfig -Raw
    # Anchored to the actual config assignment (not the comment examples).
    $replacement = '${1}liveApiUrl: "' + $PublicUrl + '"'
    $updated = [regex]::Replace($config, '(?m)^(\s*)liveApiUrl:\s*"[^"]*"', $replacement)
    if ($updated -eq $config) { return $true }  # already pointing at this URL
    Set-Content -Path $siteConfig -Value $updated -Encoding utf8 -NoNewline
    Push-Location $site
    try {
        $previousPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $env:GIT_TERMINAL_PROMPT = "0"
        git add assets/portfolio-config.js 2>$null | Out-Null
        git commit -q -m "chore: live AskMyDocs backend via PC tunnel ($PublicUrl)" 2>$null | Out-Null
        git push origin main 2>$null | Out-Null
        $pushExit = $LASTEXITCODE
        $ErrorActionPreference = $previousPref
        if ($pushExit -eq 0) {
            Write-Host "Published liveApiUrl to portfolio-site and pushed (GitHub Pages redeploys in ~30-60 s)." -ForegroundColor Green
            return $true
        }
        Write-Host "Updated portfolio-config.js locally but git push failed (exit $pushExit). Push manually." -ForegroundColor Yellow
        return $false
    } finally { Pop-Location }
}

if ($PublishOnly) {
    $u = ""
    if (Test-Path $pidFile) { try { $u = (Get-Content $pidFile -Raw | ConvertFrom-Json).publicUrl } catch { } }
    if (-not $u -and (Test-Path $urlFile)) { $u = (Get-Content $urlFile -Raw).Trim() }
    if (-not $u) { Write-Host "No live URL recorded (pids.json / tunnel-url.txt)."; exit 1 }
    if (-not (Test-Url "$u/api/health" 10)) { Write-Host "Recorded URL is not reachable: $u"; exit 1 }
    if (Publish-LiveUrl $u) { exit 0 } else { exit 1 }
}

# ---------------------------------------------------------------- stop a previous live-demo run
# -KeepWatchdog: never stop or disable the watchdog from here (it may be our caller).
$stopScript = Join-Path $PSScriptRoot "stop-live-demo.ps1"
if (Test-Path $pidFile) {
    Write-Host "Stopping previous live-demo processes..." -ForegroundColor DarkGray
    & $stopScript -KeepWatchdog | Out-Null
}

# ---------------------------------------------------------------- Ollama
if (-not (Test-Url "http://127.0.0.1:11434/api/tags")) {
    Write-Host "Starting Ollama (CPU mode, OLLAMA_VULKAN=0)..." -ForegroundColor Yellow
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    $ok = $false
    for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Seconds 1; if (Test-Url "http://127.0.0.1:11434/api/tags") { $ok = $true; break } }
    if (-not $ok) { throw "Ollama did not start on 127.0.0.1:11434. Start 'ollama serve' manually and retry." }
}
Write-Host "Ollama is up." -ForegroundColor Green

# ---------------------------------------------------------------- admin key (never printed in full)
if ($env:ASKMYDOCS_ADMIN_KEY) {
    $adminKey = $env:ASKMYDOCS_ADMIN_KEY
} elseif (Test-Path $adminKeyFile) {
    $adminKey = (Get-Content $adminKeyFile -Raw).Trim()
} else {
    $adminKey = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
}
Set-Content -Path $adminKeyFile -Value $adminKey -NoNewline -Encoding ascii

# ---------------------------------------------------------------- demo backend
$effectiveRateLimit = $RateLimit
if (-not $PSBoundParameters.ContainsKey("RateLimit") -and $Provider -eq "ssh") { $effectiveRateLimit = 20 }
$env:ASKMYDOCS_ENV = "production"
$env:ASKMYDOCS_DEMO_MODE = "true"
$env:ASKMYDOCS_DEMO_DOCS = Join-Path $root "portfolio-docs"
$env:ASKMYDOCS_SALES_MODE = "true"
$env:ASKMYDOCS_ADMIN_KEY = $adminKey
$env:ASKMYDOCS_API_KEYS = ""
$env:ASKMYDOCS_CORS_ORIGINS = "https://mduduzi-ndlovu1.github.io,http://127.0.0.1:8020,http://127.0.0.1:8021"
$env:ASKMYDOCS_RATE_LIMIT_PER_MINUTE = "$effectiveRateLimit"
$env:ASKMYDOCS_TRUST_PROXY_HEADERS = "true"
$env:ASKMYDOCS_DATA_DIR = $dataDir
$env:ASKMYDOCS_LOG_DIR = $logDir
$env:ASKMYDOCS_MODEL = $(if ($env:ASKMYDOCS_MODEL) { $env:ASKMYDOCS_MODEL } else { "qwen3:4b-instruct" })
if (-not $env:TYPESAFE_API_KEY) { $env:TYPESAFE_API_KEY = "" }

$server = Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port", "--log-level", "warning" `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "server.out.log") -RedirectStandardError (Join-Path $logDir "server.err.log")

$ready = $false
for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Milliseconds 500; if (Test-Url "http://127.0.0.1:$Port/api/ready") { $ready = $true; break } }
if (-not $ready) {
    Write-Host (Get-Content (Join-Path $logDir "server.err.log") -Tail 20 -ErrorAction SilentlyContinue)
    throw "Demo server did not become ready on 127.0.0.1:$Port"
}
Write-Host "Demo backend ready (read-only public profile): http://127.0.0.1:$Port" -ForegroundColor Green

# ---------------------------------------------------------------- tunnel
$publicUrl = ""
$tunnelPid = $null
$providerUsed = "none"
if (-not $NoTunnel) {
    if ($Provider -ne "ssh") {
        $cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -First 1).Source
        if (-not $cloudflared) {
            $localExe = Join-Path $toolsDir "cloudflared.exe"
            if (-not (Test-Path $localExe)) {
                Write-Host "Downloading cloudflared (free Cloudflare Tunnel client, ~56 MB)..." -ForegroundColor Yellow
                Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $localExe -UseBasicParsing
            }
            $cloudflared = $localExe
        }
        $tunnelOut = Join-Path $logDir "tunnel.out.log"
        $tunnelErr = Join-Path $logDir "tunnel.err.log"
        $maxAttempts = if ($Provider -eq "auto") { 2 } else { 4 }
        for ($attempt = 1; $attempt -le $maxAttempts -and -not $publicUrl; $attempt++) {
            Remove-Item $tunnelOut, $tunnelErr -ErrorAction SilentlyContinue
            $tunnel = Start-Process -FilePath $cloudflared -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port" `
                -WindowStyle Hidden -PassThru -RedirectStandardOutput $tunnelOut -RedirectStandardError $tunnelErr
            $tunnelPid = $tunnel.Id
            $candidate = ""
            for ($i = 0; $i -lt 45 -and -not $candidate; $i++) {
                Start-Sleep -Seconds 1
                $text = ""
                if (Test-Path $tunnelOut) { $text += (Get-Content $tunnelOut -Raw -ErrorAction SilentlyContinue) }
                if (Test-Path $tunnelErr) { $text += (Get-Content $tunnelErr -Raw -ErrorAction SilentlyContinue) }
                $m = [regex]::Match($text, "https://[a-z0-9-]+\.trycloudflare\.com")
                if ($m.Success) { $candidate = $m.Value }
            }
            if (-not $candidate) {
                Write-Host "Cloudflare tunnel attempt $attempt did not report a URL; retrying..." -ForegroundColor Yellow
                Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
                $tunnelPid = $null
                continue
            }
            # Quick-tunnel hostnames occasionally fail or delay DNS registration; verify
            # reachability through the public URL before publishing it to the site.
            $reachable = $false
            for ($i = 0; $i -lt 25; $i++) {
                if (Test-Url "$candidate/api/health" 5) { $reachable = $true; break }
                Start-Sleep -Seconds 1
            }
            if ($reachable) {
                $publicUrl = $candidate
                $providerUsed = "cloudflared"
                Write-Host "Public HTTPS tunnel reachable (Cloudflare, per-visitor IP buckets): $publicUrl" -ForegroundColor Green
            } else {
                Write-Host "Cloudflare tunnel attempt $attempt got $candidate but it was not reachable (DNS/route); retrying..." -ForegroundColor Yellow
                Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
                $tunnelPid = $null
            }
        }
    }

    # Fallback: SSH tunnel via localhost.run (no account needed, uses port 22). Useful when
    # Cloudflare quick-tunnel DNS is slow. localhost.run does not forward client IPs, so all
    # visitors share one rate-limit bucket (raise -RateLimit if needed; default 20 for ssh).
    if (-not $publicUrl -and $Provider -ne "cloudflared") {
        $sshExe = (Get-Command ssh -ErrorAction SilentlyContinue | Select-Object -First 1).Source
        if ($sshExe) {
            Write-Host "Trying SSH tunnel via localhost.run..." -ForegroundColor Yellow
            $sshOut = Join-Path $logDir "ssh-tunnel.out.log"
            $sshErr = Join-Path $logDir "ssh-tunnel.err.log"
            Remove-Item $sshOut, $sshErr -ErrorAction SilentlyContinue
            $sshProc = Start-Process -FilePath $sshExe -ArgumentList "-T", "-R", "80:127.0.0.1:$Port", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=NUL", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30", "nokey@localhost.run" `
                -WindowStyle Hidden -PassThru -RedirectStandardOutput $sshOut -RedirectStandardError $sshErr
            $candidate = ""
            for ($i = 0; $i -lt 30 -and -not $candidate; $i++) {
                Start-Sleep -Seconds 1
                $text = ""
                if (Test-Path $sshOut) { $text += (Get-Content $sshOut -Raw -ErrorAction SilentlyContinue) }
                if (Test-Path $sshErr) { $text += (Get-Content $sshErr -Raw -ErrorAction SilentlyContinue) }
                $m = [regex]::Match($text, "https://[a-z0-9]+\.app\.lhr\.life")
                if ($m.Success) { $candidate = $m.Value }
            }
            if ($candidate) {
                $reachable = $false
                for ($i = 0; $i -lt 25; $i++) {
                    if (Test-Url "$candidate/api/health" 6) { $reachable = $true; break }
                    Start-Sleep -Seconds 1
                }
                if ($reachable) {
                    $publicUrl = $candidate
                    $tunnelPid = $sshProc.Id
                    $providerUsed = "localhost.run"
                    Write-Host "Public HTTPS tunnel reachable (localhost.run): $publicUrl" -ForegroundColor Green
                }
            }
            if (-not $publicUrl) {
                Stop-Process -Id $sshProc.Id -Force -ErrorAction SilentlyContinue
                Write-Host "SSH tunnel did not become reachable." -ForegroundColor Yellow
            }
        } else {
            Write-Host "ssh.exe not found; skipping localhost.run fallback." -ForegroundColor Yellow
        }
    }

    if (-not $publicUrl) {
        if (Test-Path (Join-Path $logDir "tunnel.err.log")) { Get-Content (Join-Path $logDir "tunnel.err.log") -Tail 10 -ErrorAction SilentlyContinue }
        throw "No reachable tunnel URL. Try -Provider ssh, or use a named Cloudflare Tunnel / Tailscale Funnel (see docs/PORTFOLIO-ASSISTANT.md)."
    }
    Set-Content -Path $urlFile -Value $publicUrl -Encoding ascii
    Set-Content -Path $providerFile -Value $providerUsed -Encoding ascii
}

@{
    serverPid = $server.Id
    tunnelPid = $tunnelPid
    port = $Port
    publicUrl = $publicUrl
    provider = $providerUsed
    startedAt = (Get-Date).ToString("o")
} | ConvertTo-Json | Set-Content -Path $pidFile -Encoding utf8

Write-Host ""
Write-Host "Live demo is running:" -ForegroundColor Cyan
Write-Host "  Local API : http://127.0.0.1:$Port/api/health"
if ($publicUrl) { Write-Host "  Public API: $publicUrl/api/health  (provider: $providerUsed)" }
Write-Host "  Admin key : stored in data/live-demo/admin.key (for /api/metrics and /api/audit only)"
Write-Host "  Rate limit: $effectiveRateLimit requests/minute (Cloudflare tunnels give per-visitor buckets; localhost.run shares one bucket)"
if (-not $publicUrl) { Write-Host "  (no tunnel started: -NoTunnel)" }

# ---------------------------------------------------------------- optional: publish URL to the portfolio site
if ($Publish) {
    if (-not $publicUrl) { throw "-Publish requires a tunnel URL (remove -NoTunnel)." }
    if (-not (Publish-LiveUrl $publicUrl)) { throw "Publishing liveApiUrl to portfolio-site failed." }
}
elseif ($publicUrl) {
    Write-Host ""
    Write-Host "To go live on GitHub Pages:"
    Write-Host "  .\scripts\live-demo.ps1 -Publish     (restarts and updates liveApiUrl + pushes)"
    Write-Host ("  - or set liveApiUrl: " + [char]34 + $publicUrl + [char]34 + " in ..\portfolio-site\assets\portfolio-config.js and push.")
}
