# Start AskMyDocs locally (requires Ollama running with OLLAMA_VULKAN=0).
# Usage:  .\scripts\run.ps1
param(
    [int]$Port = 8010,
    [string]$Model = "qwen3:4b-instruct"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:OLLAMA_VULKAN = "0"
$env:ASKMYDOCS_MODEL = $Model
$env:ASKMYDOCS_PORT = "$Port"

# Make sure Ollama is reachable; start a CPU-only server if it is not.
try {
    Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 2 | Out-Null
    Write-Host "Ollama already running."
} catch {
    Write-Host "Starting Ollama (CPU only, OLLAMA_VULKAN=0)..."
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 5
}

Write-Host "AskMyDocs: http://127.0.0.1:$Port  (model: $Model)"
python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
