@echo off
title RAG Knowledge Base System

set PORT=9000

echo =========================================
echo   RAG Knowledge Base System
echo =========================================
echo.

:: Step 1: Check Ollama
echo [1/3] Checking Ollama...
curl -s http://localhost:11434 >nul 2>&1
if errorlevel 1 (
    echo   Starting Ollama...
    start /B "" ollama serve
    timeout /t 3 /nobreak >nul
) else (
    echo   Ollama is running
)

:: Step 2: Start backend on PORT
echo [2/3] Starting backend on port %PORT%...
cd /d "%~dp0backend"
start /B "RAG-Backend" cmd /c "set PORT=%PORT% && python main.py"
cd /d "%~dp0"
timeout /t 3 /nobreak >nul
echo   Backend started

:: Step 3: Start frontend
echo [3/3] Starting frontend on port 3000...
cd /d "%~dp0frontend"
start /B "RAG-Frontend" cmd /c "npm run dev"
cd /d "%~dp0"

echo.
echo =========================================
echo   All services started!
echo   Backend API: http://localhost:%PORT%
echo   Frontend UI: http://localhost:3000
echo   Close this window to stop all services
echo =========================================
echo.

pause
