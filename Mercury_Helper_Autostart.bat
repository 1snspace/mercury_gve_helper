@echo off
title Mercury Helper Autostart

cd /d "C:\GVE\mercury_helper"

powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue; if ($c) { exit 0 } else { exit 1 }"

if %errorlevel%==0 exit /b 0

if not exist ".venv\Scripts\python.exe" exit /b 1

start "MercuryHelper" /min cmd /c "cd /d C:\GVE\mercury_helper && .venv\Scripts\python.exe run.py"

exit /b 0
