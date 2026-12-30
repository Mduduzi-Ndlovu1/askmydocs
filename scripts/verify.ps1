# Run the full AskMyDocs verification suite.
# Usage:
#   .\scripts\verify.ps1                  # everything (needs Ollama + qwen3:4b-instruct for browser E2E)
#   .\scripts\verify.ps1 -SkipBrowserE2E  # fast checks only: pytest + router eval + jev check
param(
    [switch]$SkipBrowserE2E
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:OLLAMA_VULKAN = "0"
$env:PYTHONIOENCODING = "utf-8"

Write-Host "==> pytest: unit, API, jev router and enterprise tests (stub LLM)" -ForegroundColor Cyan
python -m pytest -q -p no:warnings
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> jev router evaluation (deterministic local fallback, 37 labelled cases)" -ForegroundColor Cyan
python -m evals.router_eval
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (Get-Command jev -ErrorAction SilentlyContinue) {
    Write-Host "==> jev check app/jev/router.jev" -ForegroundColor Cyan
    jev check app\jev\router.jev
} else {
    Write-Host "    jev CLI not installed - skipping page parse check (npm install -g jev-repl)" -ForegroundColor Yellow
}

if (-not $SkipBrowserE2E) {
    try {
        Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 3 | Out-Null
    } catch {
        Write-Host "Ollama is not reachable on 127.0.0.1:11434 - start it (with OLLAMA_VULKAN=0 if needed) before running browser E2E." -ForegroundColor Yellow
        exit 1
    }

    Write-Host "==> enterprise E2E: boots production-configured servers on :8011/:8012 + real model" -ForegroundColor Cyan
    node e2e\enterprise-e2e.mjs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "==> Mode A widget E2E: static portfolio site + precomputed cited answers" -ForegroundColor Cyan
    node e2e\portfolio-widget-e2e.mjs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "==> Mode B E2E: read-only demo profile + live widget hook + real model" -ForegroundColor Cyan
    node e2e\demo-mode-e2e.mjs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "==> dev E2E: browser journey against a dev server on :8010 + real model" -ForegroundColor Cyan
    try {
        Invoke-WebRequest -Uri "http://127.0.0.1:8010/api/health" -UseBasicParsing -TimeoutSec 3 | Out-Null
    } catch {
        Write-Host "    starting dev server on http://127.0.0.1:8010 ..."
        Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010" -WindowStyle Hidden
        Start-Sleep -Seconds 4
    }
    node e2e\e2e.mjs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "All verification steps passed." -ForegroundColor Green
