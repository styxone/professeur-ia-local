@echo off
title Professeur IA Local (http://127.0.0.1:8000)
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [INFO] First run detected - launching automated installer...
    call "%~dp0INSTALLER_PROFESSEUR_IA.bat"
    if errorlevel 1 exit /b 1
)
echo Starting Professeur IA Local on http://127.0.0.1:8000 ...
start "" /b powershell.exe -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000'"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" -Semantic
if errorlevel 1 pause
