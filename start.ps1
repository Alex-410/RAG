# RAG Knowledge Base System — One-click Start
# Right-click → "Run with PowerShell" or run in terminal

$PORT = 9000
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "========================================"
Write-Host "  RAG Knowledge Base System"
Write-Host "========================================"
Write-Host ""

# Step 1: Ollama
Write-Host "[1/3] Checking Ollama..."
try {
    $null = Invoke-WebRequest -Uri "http://localhost:11434" -TimeoutSec 2 -ErrorAction Stop
    Write-Host "  Ollama is running"
} catch {
    Write-Host "  Starting Ollama..."
    $ollama = Start-Process -FilePath "ollama" -ArgumentList "serve" -NoNewWindow -PassThru
    Start-Sleep -Seconds 3
}

# Step 2: Backend
Write-Host "[2/3] Starting backend on port $PORT..."
$env:PORT = $PORT
$backend = Start-Process -FilePath "python" -WorkingDirectory "$ScriptDir\backend" -ArgumentList "main.py" -NoNewWindow -PassThru
Start-Sleep -Seconds 2
Write-Host "  Backend started"

# Step 3: Frontend
Write-Host "[3/3] Starting frontend on port 3000..."
$frontend = Start-Process -FilePath "npm" -WorkingDirectory "$ScriptDir\frontend" -ArgumentList "run dev" -NoNewWindow -PassThru

Write-Host ""
Write-Host "========================================"
Write-Host "  All services started!"
Write-Host "  Backend API: http://localhost:$PORT"
Write-Host "  Frontend UI: http://localhost:3000"
Write-Host "  Press Ctrl+C to stop all services"
Write-Host "========================================"
Write-Host ""

# Wait for user input
Read-Host "Press Enter to stop services"

# Cleanup
if ($backend -and !$backend.HasExited) { $backend.Kill() }
if ($frontend -and !$frontend.HasExited) { $frontend.Kill() }
try { $ollama.Kill() } catch {}
