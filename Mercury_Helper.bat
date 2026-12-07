@echo off
title Mercury Helper

cd /d "C:\GVE\mercury_helper"

if not exist ".venv\Scripts\python.exe" (
  echo ERROR: .venv not found
  timeout /t 10 >nul
  exit /b 1
)

start "MercuryHelper" /min cmd /c "cd /d C:\GVE\mercury_helper && .venv\Scripts\python.exe run.py"

timeout /t 3 /nobreak >nul

powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/docs' -UseBasicParsing -TimeoutSec 5; if ($r.StatusCode -eq 200) { Write-Host 'SERVICE STARTED' -ForegroundColor Green } else { Write-Host 'START ERROR' -ForegroundColor Red } } catch { Write-Host 'START ERROR' -ForegroundColor Red }"

timeout /t 10 >nul
exit /b 0
