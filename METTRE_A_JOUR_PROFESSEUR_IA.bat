@echo off
chcp 65001 >nul
title Mise a jour - Professeur IA Local
cd /d "%~dp0"
echo ============================================================
echo   Mise a jour automatique de Professeur IA Local (GitHub)
echo ============================================================
echo.
if exist ".git" (
    git --version >nul 2>&1
    if not errorlevel 1 (
        echo [1/2] Recuperation des nouveautes depuis GitHub...
        git pull --ff-only origin main
        if errorlevel 1 (
            echo Attention: git pull --ff-only a echoue. Utilisation du mode archive...
            goto :pyupdate
        )
        goto :deps
    )
)
:pyupdate
echo [1/2] Telechargement de la derniere version depuis GitHub...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "from app import updater; res = updater.apply_update(); print(res['summary'])"
) else (
    python -c "from app import updater; res = updater.apply_update(); print(res['summary'])"
)
if errorlevel 1 (
    echo.
    echo Echec de la mise a jour. Verifiez votre connexion Internet.
    pause
    exit /b 1
)
:deps
if exist ".venv\Scripts\python.exe" (
    echo [2/2] Verification des dependances Python...
    ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
)
echo.
echo Mise a jour terminee ! Vous pouvez relancer LANCER_PROFESSEUR_IA.bat.
pause
