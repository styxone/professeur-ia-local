@echo off
title Professeur IA Local - Automated Setup
cd /d "%~dp0"
echo =================================================================
echo   Professeur IA Local - All-in-One Windows Installer
echo   Installing prerequisites (Python, Ollama), dependencies & voices
echo =================================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup-professeur-ia.ps1" %*
if errorlevel 1 (
    echo.
    echo [ERROR] Installation encountered an error. Review the message above.
    pause
    exit /b 1
)
echo.
pause
