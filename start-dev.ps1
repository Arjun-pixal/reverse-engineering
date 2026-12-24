# Start Reverse AI Studio locally without Docker (Windows PowerShell)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Applying database migrations (SQLite)..." -ForegroundColor Cyan
Push-Location "$Root\backend"
& ".\.venv\Scripts\alembic.exe" upgrade head
Pop-Location

Write-Host "Starting Backend API on http://localhost:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
)

Write-Host "Starting Frontend Dashboard on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\frontend'; npm run dev"
)

Write-Host ""
Write-Host "Reverse AI Studio is starting (no Docker required):" -ForegroundColor Yellow
Write-Host "  Frontend: http://localhost:5173"
Write-Host "  API Docs: http://localhost:8000/docs"
Write-Host "  Health:   http://localhost:8000/api/v1/health"
